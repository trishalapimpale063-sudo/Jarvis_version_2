"""Pre-flight workload estimates and budget checks.

Estimates are deliberately coarse (documented in reports/RESOURCE_REQUIREMENTS.md). They
decide whether to *start* a workload; the watched child process (sandbox.py) enforces the
real limits while it runs. A request that exceeds a hard limit is declined, never trimmed
silently.
"""

from dataclasses import asdict

from ..schemas import ResourceBudget

# Seconds per (row x encoded feature) for one fit with default QUANTUM settings, measured
# order-of-magnitude on a 14-core laptop CPU (see reports/PERFORMANCE.md); per-model factors.
FIT_COST = {
    "dummy": 1e-9,
    "linear_regression": 2e-8,
    "ridge": 2e-8,
    "logistic_regression": 2e-7,
    "naive_bayes": 2e-8,
    "decision_tree": 3e-7,
    "random_forest": 1.2e-5,
    "gradient_boosting": 6e-6,
    "hist_gradient_boosting": 2e-6,
    "knn": 5e-8,
    "svm": 4e-9,  # multiplied by rows again: kernel SVMs scale roughly quadratically
    "kmeans": 5e-7,
    "pca": 5e-8,
    "isolation_forest": 2e-6,
}
QUADRATIC = {"svm"}
PROCESS_BASELINE_MB = 300  # Python + NumPy/pandas/SciPy/scikit-learn imported in the worker


def estimate_training(rows: int, features: int, candidates: list[str], folds: int, search_iterations: int = 0) -> dict:
    cells = max(1, rows) * max(1, features)
    fits_each = folds + 1
    seconds = 0.0
    per_model = {}
    for name in candidates:
        per_fit = FIT_COST.get(name, 1e-6) * cells * (rows if name in QUADRATIC else 1)
        n_fits = fits_each + (search_iterations * folds if name not in {"dummy"} and search_iterations else 0)
        per_model[name] = round(per_fit * n_fits, 3)
        seconds += per_fit * n_fits
    data_mb = cells * 8 * 5 / 2**20  # raw + encoded + train/test + one CV fold copy
    model_mb = 0.0
    if any(c in candidates for c in ("random_forest", "isolation_forest")):
        model_mb = 100 * min(rows, 2**16) * 64 / 2**20
    if "knn" in candidates or "svm" in candidates:
        model_mb += cells * 8 / 2**20
    return {
        "rows": rows,
        "encoded_features": features,
        "candidates": candidates,
        "folds": folds,
        "search_iterations": search_iterations,
        "estimated_seconds": round(seconds + 2.5, 2),  # + worker start-up
        "estimated_seconds_per_model": per_model,
        "estimated_peak_ram_mb": round(PROCESS_BASELINE_MB + data_mb + model_mb, 1),
        "method": "coarse linear cost model per model family (quadratic for kernel SVM); an estimate, not a measurement",
    }


def violations(budget: ResourceBudget, *, rows: int = 0, columns: int = 0, candidates: int = 0, search_iterations: int = 0,
               estimate: dict | None = None, workers: int | None = None, gpu: bool = False, disk_mb: float = 0) -> list[str]:
    out = []
    if rows > budget.max_rows:
        out.append(f"{rows} rows exceed the authorised maximum of {budget.max_rows}")
    if columns > budget.max_columns:
        out.append(f"{columns} columns exceed the authorised maximum of {budget.max_columns}")
    if candidates > budget.max_candidates:
        out.append(f"{candidates} candidate models exceed the authorised maximum of {budget.max_candidates}")
    if search_iterations > budget.max_search_iterations:
        out.append(f"{search_iterations} hyperparameter-search iterations exceed the authorised maximum of {budget.max_search_iterations}")
    if workers is not None and workers > budget.max_workers:
        out.append(f"{workers} workers exceed the authorised maximum of {budget.max_workers}")
    if gpu and not budget.allow_gpu:
        out.append("GPU use was requested but the budget does not authorise a GPU")
    if disk_mb > budget.max_disk_mb:
        out.append(f"{disk_mb:.1f} MB of artifacts exceed the authorised {budget.max_disk_mb} MB")
    if estimate:
        if estimate["estimated_peak_ram_mb"] > budget.max_ram_mb:
            out.append(f"estimated peak RAM {estimate['estimated_peak_ram_mb']} MB exceeds the authorised {budget.max_ram_mb} MB")
        if estimate["estimated_seconds"] > budget.max_train_seconds:
            out.append(f"estimated training time {estimate['estimated_seconds']} s exceeds the authorised {budget.max_train_seconds} s")
    return out


def describe(budget: ResourceBudget) -> dict:
    return asdict(budget)
