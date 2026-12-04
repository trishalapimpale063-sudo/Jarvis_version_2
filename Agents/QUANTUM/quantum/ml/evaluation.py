"""Evaluation metrics chosen by problem type, plus generalisation (overfitting) diagnostics.

Metric definitions follow scikit-learn (reports/MACHINE_LEARNING_CAPABILITIES.md). Accuracy is
never reported alone for imbalanced classes; balanced accuracy, per-class recall, macro F1 and
PR-AUC accompany it. Calibration uses 10 equal-width probability bins (expected calibration
error = sum over bins of |accuracy - confidence| weighted by bin size).
"""

from typing import Any

import numpy as np

from ..schemas import TaskError


def classification_metrics(y_true: Any, y_pred: Any, proba: Any = None, classes: list | None = None) -> dict:
    from sklearn import metrics as m

    y_true = np.asarray(y_true).astype(str)
    y_pred = np.asarray(y_pred).astype(str)
    labels = [str(c) for c in (classes if classes is not None else sorted(set(y_true) | set(y_pred)))]
    counts = {c: int((y_true == c).sum()) for c in labels}
    out: dict[str, Any] = {
        "n": int(len(y_true)),
        "accuracy": float(m.accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(m.balanced_accuracy_score(y_true, y_pred)),
        "precision_macro": float(m.precision_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        "recall_macro": float(m.recall_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        "f1_macro": float(m.f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        "f1_weighted": float(m.f1_score(y_true, y_pred, labels=labels, average="weighted", zero_division=0)),
        "class_counts": counts,
        "majority_class_rate": float(max(counts.values()) / len(y_true)) if len(y_true) else None,
        "labels": labels,
        "confusion_matrix": m.confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }
    p, r, f, s = m.precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    out["per_class"] = {c: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i])} for i, c in enumerate(labels)}
    if proba is not None:
        proba = np.asarray(proba, dtype=float)
        present = [c for c in labels if counts[c] > 0]
        try:
            if len(labels) == 2 and len(present) == 2:
                pos = labels[1]
                score = proba[:, 1] if proba.ndim == 2 else proba
                truth = (y_true == pos).astype(int)
                out["positive_class"] = pos
                out["roc_auc"] = float(m.roc_auc_score(truth, score))
                out["pr_auc"] = float(m.average_precision_score(truth, score))
                out["pr_auc_baseline"] = float(truth.mean())
                out["brier_score"] = float(m.brier_score_loss(truth, score))
                out["calibration"] = calibration(truth, score)
            elif len(labels) > 2 and len(present) == len(labels) and proba.ndim == 2:
                out["roc_auc_ovr_macro"] = float(m.roc_auc_score(y_true, proba, multi_class="ovr", average="macro", labels=labels))
                onehot = np.stack([(y_true == c).astype(int) for c in labels], axis=1)
                out["pr_auc_macro"] = float(m.average_precision_score(onehot, proba, average="macro"))
            if proba.ndim == 2:
                out["log_loss"] = float(m.log_loss(y_true, np.clip(proba, 1e-15, 1), labels=labels))
        except ValueError as exc:
            out["probability_metrics_error"] = str(exc)[:200]
    return out


def calibration(truth: np.ndarray, score: np.ndarray, bins: int = 10) -> dict:
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(score, edges[1:-1]), 0, bins - 1)
    table, ece = [], 0.0
    for b in range(bins):
        mask = idx == b
        if mask.any():
            conf, acc, n = float(score[mask].mean()), float(truth[mask].mean()), int(mask.sum())
            ece += n / len(score) * abs(acc - conf)
            table.append({"bin": [float(edges[b]), float(edges[b + 1])], "n": n, "mean_predicted": conf, "observed_rate": acc})
    return {"expected_calibration_error": float(ece), "bins": table}


def regression_metrics(y_true: Any, y_pred: Any) -> dict:
    from sklearn import metrics as m

    y = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    err = p - y
    abs_err = np.abs(err)
    out = {
        "n": int(len(y)),
        "mae": float(m.mean_absolute_error(y, p)),
        "mse": float(m.mean_squared_error(y, p)),
        "rmse": float(np.sqrt(m.mean_squared_error(y, p))),
        "r2": float(m.r2_score(y, p)) if len(y) > 1 else None,
        "median_absolute_error": float(np.median(abs_err)),
        "max_error": float(abs_err.max()),
        "residual_mean": float(err.mean()),
        "residual_std": float(err.std(ddof=1)) if len(err) > 1 else None,
        "abs_error_p90": float(np.percentile(abs_err, 90)),
        "abs_error_p95": float(np.percentile(abs_err, 95)),
        "target_std": float(y.std(ddof=1)) if len(y) > 1 else None,
    }
    if np.all(y != 0):
        out["mape"] = float(np.mean(abs_err / np.abs(y)))
    return out


def clustering_metrics(X: Any, labels: Any, truth: Any = None) -> dict:
    from sklearn import metrics as m

    labels = np.asarray(labels)
    k = len(set(labels) - {-1})
    out: dict[str, Any] = {"clusters": k, "sizes": {str(c): int((labels == c).sum()) for c in sorted(set(labels))}}
    if 2 <= k < len(labels):
        sample = min(len(labels), 5000)
        out["silhouette"] = float(m.silhouette_score(X, labels, sample_size=sample, random_state=0))
        out["davies_bouldin"] = float(m.davies_bouldin_score(X, labels))
        out["calinski_harabasz"] = float(m.calinski_harabasz_score(X, labels))
    if truth is not None:
        out["adjusted_rand_index"] = float(m.adjusted_rand_score(truth, labels))
        out["normalized_mutual_information"] = float(m.normalized_mutual_info_score(truth, labels))
    return out


def forecast_metrics(actual: Any, forecast: Any, naive_scale: float | None = None) -> dict:
    a = np.asarray(actual, dtype=float)
    f = np.asarray(forecast, dtype=float)
    err = f - a
    out = {"n": int(len(a)), "mae": float(np.abs(err).mean()), "rmse": float(np.sqrt((err**2).mean())), "bias": float(err.mean())}
    denom = np.abs(a) + np.abs(f)
    out["smape"] = float(np.mean(np.where(denom == 0, 0, 2 * np.abs(err) / np.where(denom == 0, 1, denom))))
    if np.all(a != 0):
        out["mape"] = float(np.mean(np.abs(err) / np.abs(a)))
    if naive_scale:
        out["mase"] = float(np.abs(err).mean() / naive_scale)
    return out


HIGHER_IS_BETTER = {"accuracy", "balanced_accuracy", "f1", "f1_macro", "f1_weighted", "precision", "recall", "roc_auc", "pr_auc", "r2", "auc", "silhouette"}
LOWER_IS_BETTER = {"mae", "mse", "rmse", "log_loss", "brier_score", "mape", "smape", "error", "loss"}


def generalization(train: list[float] | float, validation: list[float] | float, metric: str, higher_is_better: bool | None = None, test: float | None = None, tolerance: float | None = None) -> dict:
    """Diagnose overfitting / underfitting from train vs validation scores (supplied or computed)."""
    tr = np.atleast_1d(np.asarray(train, dtype=float))
    va = np.atleast_1d(np.asarray(validation, dtype=float))
    if higher_is_better is None:
        key = metric.lower()
        if key in HIGHER_IS_BETTER or any(key.startswith(h) for h in HIGHER_IS_BETTER):
            higher_is_better = True
        elif key in LOWER_IS_BETTER or any(key.startswith(h) for h in LOWER_IS_BETTER):
            higher_is_better = False
        else:
            raise TaskError("invalid_inputs", f"State whether higher '{metric}' is better (higher_is_better).")
    t, v = float(tr.mean()), float(va.mean())
    gap = (t - v) if higher_is_better else (v - t)
    scale = abs(t) if abs(t) > 1e-12 else 1.0
    relative = gap / scale
    bounded = metric.lower() in HIGHER_IS_BETTER
    tol = tolerance if tolerance is not None else (0.05 if bounded else 0.10)
    severity_gap = gap if bounded else relative
    if severity_gap > 2 * tol:
        verdict = "overfitting"
    elif severity_gap > tol:
        verdict = "possible_overfitting"
    elif severity_gap < -tol:
        verdict = "validation_better_than_training (check for leakage between splits or an easy validation set)"
    else:
        verdict = "consistent"
    out = {
        "metric": metric,
        "higher_is_better": higher_is_better,
        "train_mean": t,
        "validation_mean": v,
        "validation_std": float(va.std(ddof=1)) if len(va) > 1 else None,
        "gap": gap,
        "relative_gap": relative,
        "tolerance": tol,
        "verdict": verdict,
    }
    if bounded and higher_is_better and t < 0.6 and metric.lower() in {"accuracy", "balanced_accuracy", "roc_auc", "auc"}:
        out["underfitting_note"] = "Training score itself is low: the model may be too simple or the features uninformative."
    if test is not None:
        out["test"] = float(test)
        out["test_vs_validation"] = float(test - v) if higher_is_better else float(v - test)
    if len(tr) > 1 and len(tr) == len(va):
        out["curve"] = [{"step": i, "train": float(a), "validation": float(b)} for i, (a, b) in enumerate(zip(tr, va, strict=True))]
        best = int(np.argmax(va) if higher_is_better else np.argmin(va))
        out["best_validation_step"] = best
        if best < len(va) - 1:
            later = va[best + 1:]
            worse = (later < va[best]) if higher_is_better else (later > va[best])
            if worse.all() and ((tr[best + 1:] >= tr[best]) if higher_is_better else (tr[best + 1:] <= tr[best])).all():
                out["curve_verdict"] = f"Validation score peaks at step {best} and worsens afterwards while training keeps improving: classic overfitting; stop or regularise at step {best}."
    return out
