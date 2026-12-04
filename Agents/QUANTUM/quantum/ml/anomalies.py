"""Anomaly detection for legitimate data analysis and system monitoring.

Univariate: IQR fences (Tukey, k = 1.5), robust z-score (0.6745 (x - median) / MAD, threshold
3.5, Iglewicz and Hoaglin), classical z-score (threshold 3; reported as unreliable when the
data are clearly non-normal). Time series: residuals from a centred rolling median, scored
with a robust z. Multivariate: IsolationForest (seeded) via ml.worker.anomaly_job.

An anomaly is an observation that differs from a stated baseline. It is never labelled as
an error, an attack or a failure: possible explanations are listed and investigation is
recommended. People are not profiled; for security investigations JARVIS should involve SENTINEL.
"""

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

EXPLANATIONS = {
    "high": ["a genuine rare event (peak demand, incident, promotion)", "a data-entry or unit error (e.g. extra digit, grams vs kilograms)", "a change in measurement or logging", "a mix of two different populations"],
    "low": ["a genuine drop (outage, holiday, stock-out)", "missing data recorded as zero or a placeholder", "a unit or scaling error", "a change in measurement or logging"],
}


def univariate(values: pd.Series, method: str = "robust_z", threshold: float | None = None) -> dict:
    v = values.dropna().astype(float)
    x = v.to_numpy()
    if len(x) < 5:
        return {"method": method, "flagged": [], "note": "fewer than 5 values"}
    med = float(np.median(x))
    q1, q3 = np.percentile(x, [25, 75])
    iqr = q3 - q1
    baseline: dict[str, Any] = {"median": med, "q1": float(q1), "q3": float(q3), "iqr": float(iqr), "n": len(x)}
    if method == "iqr":
        k = threshold or 1.5
        lo, hi = q1 - k * iqr, q3 + k * iqr
        mask = (x < lo) | (x > hi)
        dev = np.where(x > hi, (x - hi) / (iqr or 1), np.where(x < lo, (x - lo) / (iqr or 1), 0))
        baseline.update(lower_fence=float(lo), upper_fence=float(hi), k=k)
        unit = "IQRs beyond the fence"
    elif method == "zscore":
        t = threshold or 3.0
        sd = x.std(ddof=1)
        dev = (x - x.mean()) / sd if sd > 0 else np.zeros_like(x)
        mask = np.abs(dev) > t
        baseline.update(mean=float(x.mean()), std=float(sd), threshold=t)
        if len(x) >= 8:
            p = stats.shapiro(x if len(x) <= 5000 else x[:5000]).pvalue
            baseline["normality_p"] = float(p)
            if p < 0.05:
                baseline["warning"] = "Data are not normal; z-scores are distorted by the outliers they look for. Prefer robust_z or iqr."
        unit = "standard deviations from the mean"
    else:
        t = threshold or 3.5
        mad = float(np.median(np.abs(x - med)))
        if mad == 0:
            mad_alt = float(np.mean(np.abs(x - med)))
            dev = (x - med) / (1.253314 * mad_alt) if mad_alt > 0 else np.zeros_like(x)
            baseline["note"] = "MAD is 0 (over half the values are identical); mean absolute deviation used instead."
        else:
            dev = 0.6745 * (x - med) / mad
        mask = np.abs(dev) > t
        baseline.update(mad=mad, threshold=t)
        unit = "robust standard deviations (MAD-based) from the median"
        method = "robust_z"
    idx = v.index.to_numpy()
    flagged = [{"row": _row(idx[i]), "value": float(x[i]), "deviation": float(dev[i]), "direction": "high" if dev[i] > 0 else "low"} for i in np.where(mask)[0]]
    flagged.sort(key=lambda f: -abs(f["deviation"]))
    return {"method": method, "baseline": baseline, "deviation_unit": unit, "flagged": flagged, "rate": float(mask.mean())}


def rolling(values: pd.Series, window: int = 7, threshold: float = 3.5) -> dict:
    v = values.astype(float)
    med = v.rolling(window, center=True, min_periods=max(3, window // 2)).median()
    resid = v - med
    r = resid.dropna()
    if len(r) < 5:
        return {"method": "rolling_median_residual", "flagged": [], "note": "fewer than 5 residuals"}
    centre = np.median(r)
    mad = float(np.median(np.abs(r - centre)))
    if mad > 0:
        z = 0.6745 * (r - centre) / mad
    else:  # over half the residuals identical (smooth or flat signal): mean absolute deviation, as in univariate()
        mean_ad = float(np.mean(np.abs(r - centre)))
        if mean_ad == 0:
            return {"method": "rolling_median_residual", "flagged": [], "note": "residuals have no spread; nothing to score"}
        z = (r - centre) / (1.253314 * mean_ad)
    flagged = [{"row": _row(i), "value": float(v[i]), "expected": float(med[i]), "deviation": float(z[i]), "direction": "high" if z[i] > 0 else "low"} for i in z.index[np.abs(z) > threshold]]
    flagged.sort(key=lambda f: -abs(f["deviation"]))
    return {"method": "rolling_median_residual", "baseline": {"window": window, "residual_mad": mad, "threshold": threshold}, "deviation_unit": "robust z of the residual from the local median", "flagged": flagged,
            "rate": float((np.abs(z) > threshold).mean())}


def _row(i: Any) -> Any:
    if isinstance(i, (np.integer, int)):
        return int(i)
    return i.isoformat() if hasattr(i, "isoformat") else str(i)


def describe(flag: dict, column: str, method: str, baseline: dict, unit: str) -> dict:
    return {
        "observation": {"row": flag["row"], "column": column, "value": flag["value"], **({"expected": flag["expected"]} if "expected" in flag else {})},
        "method": method,
        "baseline": baseline,
        "deviation": f"{flag['deviation']:.3g} {unit}",
        "possible_explanations": EXPLANATIONS[flag["direction"]],
        "evidence": f"Value {flag['value']:.6g} vs baseline median {baseline.get('median', baseline.get('mean', float('nan'))):.6g}" if "median" in baseline or "mean" in baseline else f"Value {flag['value']:.6g}",
        "recommended_investigation": "Check the source record and its collection context; confirm units; compare with neighbouring records; decide explicitly whether to keep, correct or exclude it (QUANTUM changed nothing).",
    }
