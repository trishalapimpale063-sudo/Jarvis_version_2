"""Time-series forecasting with rolling-origin backtesting against naive baselines.

Candidates: naive (last value), seasonal naive, mean, drift, linear trend (+ seasonal
dummies), and a Ridge model on lagged values applied recursively. Every candidate is scored
on the same expanding-window backtest folds (origin moves forward by the horizon); the test
window of each fold is never seen during fitting. MASE scales errors by the in-sample
one-step (seasonal) naive MAE. Prediction intervals are empirical quantiles of backtest
errors per horizon step; their coverage on the backtest is reported and is optimistic.

Forecasts are statistical extrapolations of past patterns, not guarantees.
"""

from typing import Any

import numpy as np
import pandas as pd

from ..schemas import TaskError
from .evaluation import forecast_metrics

SEASON = {"D": 7, "B": 5, "W": 52, "M": 12, "MS": 12, "ME": 12, "Q": 4, "QS": 4, "QE": 4, "h": 24, "H": 24}


def infer_freq(index: pd.DatetimeIndex) -> str | None:
    """pd.infer_freq as a string, using pandas' future offset behaviour (no deprecation warning)."""
    with pd.option_context("future.infer_freq_returns_offset", True):
        off = pd.infer_freq(index)
    return off.freqstr if off is not None else None


def season_for(freq: str | None) -> int | None:
    if not freq:
        return None
    base = freq.split("-")[0].lstrip("0123456789")
    return SEASON.get(base)


def prepare(df: pd.DataFrame, time_col: str, value_col: str, aggregate: str = "mean") -> tuple[pd.Series, dict]:
    data = df[[time_col, value_col]].dropna()
    notes: dict[str, Any] = {"rows_dropped_missing": int(len(df) - len(data))}
    if not len(data):
        raise TaskError("insufficient_data", "No complete (time, value) rows.")
    dup = int(data[time_col].duplicated().sum())
    if dup:
        data = data.groupby(time_col, as_index=False)[value_col].agg(aggregate)
        notes["duplicate_timestamps_aggregated"] = {"count": dup, "method": aggregate}
    s = data.sort_values(time_col).set_index(time_col)[value_col].astype(float)
    freq = None
    if isinstance(s.index, pd.DatetimeIndex) and len(s) >= 3:
        freq = infer_freq(s.index)
        if freq is None:
            full = pd.date_range(s.index[0], s.index[-1], freq=pd.tseries.frequencies.to_offset(pd.Series(s.index).diff().mode().iloc[0]))
            missing = len(full.difference(s.index))
            notes["irregular_spacing"] = f"No regular frequency could be inferred; {missing} expected timestamps appear to be missing. Positions are used as time steps."
    notes["frequency"] = freq
    return s, notes


def _fit_predict(name: str, y: np.ndarray, h: int, m: int | None) -> np.ndarray:
    n = len(y)
    if name == "naive":
        return np.repeat(y[-1], h)
    if name == "seasonal_naive":
        return np.array([y[n - m + (i % m)] for i in range(h)])
    if name == "mean":
        return np.repeat(y.mean(), h)
    if name == "drift":
        slope = (y[-1] - y[0]) / (n - 1) if n > 1 else 0.0
        return y[-1] + slope * np.arange(1, h + 1)
    if name == "linear_trend":
        from sklearn.linear_model import LinearRegression

        def feats(t: np.ndarray) -> np.ndarray:
            cols = [t[:, None]]
            if m:
                cols.append(np.eye(m)[t % m][:, 1:])
            return np.hstack(cols)

        t = np.arange(n)
        model = LinearRegression().fit(feats(t), y)
        return model.predict(feats(np.arange(n, n + h)))
    if name == "lag_ridge":
        from sklearn.linear_model import Ridge

        p = min(max(m or 3, 3), max(1, n // 3))
        X = np.array([y[i - p:i] for i in range(p, n)])
        if len(X) < 5:
            raise ValueError("too short for lags")
        model = Ridge(alpha=1.0).fit(np.hstack([X, np.arange(p, n)[:, None]]), y[p:])
        hist = list(y)
        out = []
        for step in range(h):
            x = np.array(hist[-p:] + [n + step])[None, :]
            nxt = float(model.predict(x)[0])
            out.append(nxt)
            hist.append(nxt)
        return np.array(out)
    raise ValueError(name)


def forecast(series: pd.Series, horizon: int, season: int | None = None, folds: int = 3, levels: tuple[float, ...] = (0.8, 0.95)) -> dict:
    y = series.to_numpy(dtype=float)
    n = len(y)
    m = season
    if horizon < 1:
        raise TaskError("invalid_inputs", "horizon must be at least 1.")
    warmup = max(8, 2 * (m or 0))
    possible = (n - warmup) // horizon
    if possible < 1:
        raise TaskError("insufficient_data", f"{n} observations are too few to backtest a {horizon}-step forecast (need at least {horizon + warmup}).")
    folds = min(folds, possible)
    candidates = ["naive", "mean", "drift", "linear_trend", "lag_ridge"]
    if m and n >= 2 * m + folds * horizon:
        candidates.insert(1, "seasonal_naive")
    else:
        m = None  # too short for a seasonal model: two full seasons plus the backtest windows are needed
    first_train = y[: n - folds * horizon]
    lag = m if m and len(first_train) > m else 1
    scale = float(np.mean(np.abs(first_train[lag:] - first_train[:-lag]))) if len(first_train) > lag else None
    results: dict[str, dict] = {}
    errors: dict[str, list[np.ndarray]] = {c: [] for c in candidates}
    for c in candidates:
        fold_metrics = []
        for k in range(folds):
            cut = n - (folds - k) * horizon
            train, test = y[:cut], y[cut: cut + horizon]
            try:
                pred = _fit_predict(c, train, len(test), m)
            except (ValueError, IndexError, np.linalg.LinAlgError):
                fold_metrics = []
                break
            errors[c].append(pred - test)
            fold_metrics.append(forecast_metrics(test, pred, scale))
        if fold_metrics:
            results[c] = {k: float(np.mean([f[k] for f in fold_metrics])) for k in fold_metrics[0] if k != "n"} | {"folds": len(fold_metrics)}
    if not results:
        raise TaskError("insufficient_data", "No forecasting method could be backtested on this series.")
    best = min(results, key=lambda c: results[c]["mae"])
    base = "seasonal_naive" if "seasonal_naive" in results else "naive"
    improvement = 1 - results[best]["mae"] / results[base]["mae"] if results[base]["mae"] > 0 else 0.0
    point = _fit_predict(best, y, horizon, m)
    err = np.vstack(errors[best]) if errors[best] else np.zeros((1, horizon))
    intervals = {}
    coverage = {}
    for lv in levels:
        lo_q, hi_q = np.quantile(err, (1 - lv) / 2, axis=0), np.quantile(err, 1 - (1 - lv) / 2, axis=0)
        # errors = pred - actual, so actual = pred - error
        intervals[str(lv)] = {"low": (point - hi_q).tolist(), "high": (point - lo_q).tolist()}
        inside = (err >= lo_q) & (err <= hi_q)
        coverage[str(lv)] = float(inside.mean())
    future_index = None
    if isinstance(series.index, pd.DatetimeIndex):
        freq = infer_freq(series.index) if len(series) >= 3 else None
        if freq:
            future_index = [d.isoformat() for d in pd.date_range(series.index[-1], periods=horizon + 1, freq=freq)[1:]]
    return {
        "observations": n,
        "horizon": horizon,
        "season_length": m,
        "backtest": {"folds": folds, "scheme": f"expanding window, origin advanced by {horizon} step(s) per fold", "mase_scale": scale, "results": results},
        "selected": best,
        "baseline": base,
        "improvement_over_baseline_mae": float(improvement),
        "forecast": {"index": future_index or list(range(n, n + horizon)), "point": point.tolist(), "intervals": intervals},
        "interval_method": "empirical quantiles of backtest errors per horizon step (" + str(err.shape[0]) + " fold(s)); few folds make them unstable",
        "interval_backtest_coverage": coverage,
        "history_tail": {"index": [i.isoformat() if hasattr(i, "isoformat") else i for i in series.index[-60:]], "values": y[-60:].tolist()},
    }
