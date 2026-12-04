"""Ordinary least squares with classical inference and assumption diagnostics.

Coefficients by least squares (numpy.linalg.lstsq); standard errors from sigma^2 (X'X)^-1 using
the pseudo-inverse; t-tests and 95% intervals with n - p degrees of freedom; overall F-test.
Diagnostics: Shapiro-Wilk on residuals, Breusch-Pagan (LM = n R^2 of the squared-residual
regression, chi-square with p - 1 df), variance inflation factors and the condition number.
Validated against scipy.stats.linregress for the one-predictor case (tests/unit/test_stats.py).
Coefficients describe conditional associations in these data, not causal effects.
"""

import numpy as np
import pandas as pd
from scipy import stats

from ..schemas import TaskError


def design(df: pd.DataFrame, predictors: list[str], types: dict[str, str]) -> tuple[np.ndarray, list[str]]:
    parts, names = [np.ones((len(df), 1))], ["intercept"]
    for c in predictors:
        if types.get(c) in {"numeric", "integer", "binary"}:
            parts.append(df[[c]].astype(float).to_numpy())
            names.append(c)
        elif types.get(c) in {"categorical", "boolean"}:
            levels = sorted(df[c].dropna().astype(str).unique())
            if len(levels) > 30:
                raise TaskError("invalid_inputs", f"'{c}' has {len(levels)} categories; too many for dummy coding in OLS.")
            for lv in levels[1:]:
                parts.append((df[c].astype(str) == lv).astype(float).to_numpy()[:, None])
                names.append(f"{c}[{lv}] vs {levels[0]}")
        else:
            raise TaskError("invalid_inputs", f"Predictor '{c}' has unsupported type {types.get(c)}.")
    return np.hstack(parts), names


def ols(df: pd.DataFrame, outcome: str, predictors: list[str], types: dict[str, str], alpha: float = 0.05) -> dict:
    data = df[[outcome, *predictors]].dropna()
    dropped = len(df) - len(data)
    if types.get(outcome) not in {"numeric", "integer", "binary"}:
        raise TaskError("invalid_inputs", f"The outcome '{outcome}' must be numeric for OLS.")
    X, names = design(data, predictors, types)
    y = data[outcome].astype(float).to_numpy()
    n, p = X.shape
    if n <= p + 1:
        raise TaskError("insufficient_data", f"{n} complete rows for {p} parameters; OLS needs more rows than parameters.")
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    fitted = X @ beta
    resid = y - fitted
    dof = n - p
    sigma2 = resid @ resid / dof
    xtx_inv = np.linalg.pinv(X.T @ X)
    se = np.sqrt(np.clip(np.diag(xtx_inv) * sigma2, 0, None))
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(se > 0, beta / se, np.nan)
    pvals = 2 * stats.t.sf(np.abs(t), dof)
    tcrit = stats.t.ppf(1 - alpha / 2, dof)
    ss_res = resid @ resid
    ss_tot = ((y - y.mean()) ** 2).sum()
    r2 = 1 - ss_res / ss_tot if ss_tot else 0.0
    adj = 1 - (1 - r2) * (n - 1) / dof
    f = ((ss_tot - ss_res) / (p - 1)) / sigma2 if p > 1 and sigma2 > 0 else None
    f_p = float(stats.f.sf(f, p - 1, dof)) if f is not None else None
    coefs = [{"term": names[i], "estimate": float(beta[i]), "std_error": float(se[i]), "t": float(t[i]), "p_value": float(pvals[i]),
              "ci_low": float(beta[i] - tcrit * se[i]), "ci_high": float(beta[i] + tcrit * se[i])} for i in range(p)]
    diag = diagnostics(X, resid, names)
    return {"outcome": outcome, "predictors": predictors, "n": int(n), "rows_dropped_missing": int(dropped), "parameters": int(p), "df_residual": int(dof),
            "coefficients": coefs, "r_squared": float(r2), "adj_r_squared": float(adj), "residual_std_error": float(np.sqrt(sigma2)),
            "f_statistic": float(f) if f is not None else None, "f_p_value": f_p, "diagnostics": diag, "alpha": alpha,
            "interpretation_note": "Each coefficient is the expected change in the outcome per unit of the predictor holding the other predictors fixed, in these observational data; it is an association, not a causal effect."}


def diagnostics(X: np.ndarray, resid: np.ndarray, names: list[str]) -> dict:
    n, p = X.shape
    out: dict = {}
    sample = resid if n <= 5000 else np.random.default_rng(0).choice(resid, 5000, replace=False)
    if n >= 3 and np.ptp(resid) > 0:
        sw = stats.shapiro(sample)
        out["residual_normality"] = {"test": "shapiro_wilk", "p_value": float(sw.pvalue), "ok": bool(sw.pvalue >= 0.05 or n >= 100),
                                     "note": "With n >= 100, mild non-normality has little effect on coefficient inference."}
    if p > 1:
        e2 = resid**2
        g, *_ = np.linalg.lstsq(X, e2, rcond=None)
        fit = X @ g
        r2 = 1 - ((e2 - fit) ** 2).sum() / ((e2 - e2.mean()) ** 2).sum() if np.ptp(e2) > 0 else 0.0
        lm = n * r2
        out["heteroscedasticity"] = {"test": "Breusch-Pagan (LM form)", "statistic": float(lm), "p_value": float(stats.chi2.sf(lm, p - 1)), "ok": bool(stats.chi2.sf(lm, p - 1) >= 0.05),
                                     "note": "If violated, standard errors are unreliable; prefer robust (HC) errors or a transformation."}
        vif = []
        for j in range(1, p):
            others = np.delete(X, j, axis=1)
            b, *_ = np.linalg.lstsq(others, X[:, j], rcond=None)
            res = X[:, j] - others @ b
            tot = ((X[:, j] - X[:, j].mean()) ** 2).sum()
            r2j = 1 - (res @ res) / tot if tot else 1.0
            vif.append({"term": names[j], "vif": float(1 / (1 - r2j)) if r2j < 1 else None})
        out["vif"] = vif
        out["multicollinearity_flag"] = [v["term"] for v in vif if v["vif"] is None or v["vif"] > 10]
    sv = np.linalg.svd(X, compute_uv=False)
    out["condition_number"] = float(sv.max() / sv.min()) if sv.min() > 0 else None
    return out
