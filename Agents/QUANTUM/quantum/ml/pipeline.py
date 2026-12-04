"""Model factory, leakage-safe preprocessing pipelines and bounded candidate selection.

All estimators are scikit-learn implementations; nothing standard is re-implemented.
Preprocessing lives inside the Pipeline, so imputation, scaling and encoding are fitted on
whatever data the pipeline is fitted on (training folds only during cross-validation).
"""

from typing import Any

from ..schemas import TaskError

CLASSIFIERS = ("dummy", "logistic_regression", "naive_bayes", "knn", "decision_tree", "svm", "random_forest", "hist_gradient_boosting", "gradient_boosting")
REGRESSORS = ("dummy", "linear_regression", "ridge", "knn", "decision_tree", "svm", "random_forest", "hist_gradient_boosting", "gradient_boosting")
# Simplicity order used by the one-standard-error selection rule (lower = simpler / more interpretable).
COMPLEXITY = {"dummy": 0, "linear_regression": 1, "ridge": 1, "logistic_regression": 1, "naive_bayes": 2, "knn": 3, "decision_tree": 3, "svm": 4, "random_forest": 5, "gradient_boosting": 6, "hist_gradient_boosting": 6}
SCALE_SENSITIVE = {"logistic_regression", "linear_regression", "ridge", "knn", "svm"}
INTERPRETABLE = {"dummy", "linear_regression", "ridge", "logistic_regression", "decision_tree"}
NUMERIC_TYPES = {"numeric", "integer", "binary"}
CATEGORICAL_TYPES = {"categorical", "boolean"}

SEARCH_SPACES: dict[str, dict[str, list]] = {
    "logistic_regression": {"model__C": [0.01, 0.1, 1.0, 10.0, 100.0]},
    "ridge": {"model__alpha": [0.01, 0.1, 1.0, 10.0, 100.0]},
    "decision_tree": {"model__max_depth": [2, 3, 4, 5, 6, 8, 10], "model__min_samples_leaf": [1, 5, 10, 20]},
    "random_forest": {"model__max_depth": [None, 4, 8, 16], "model__min_samples_leaf": [1, 2, 5, 10], "model__max_features": ["sqrt", 0.5, 1.0]},
    "hist_gradient_boosting": {"model__learning_rate": [0.03, 0.1, 0.3], "model__max_depth": [None, 3, 6], "model__min_samples_leaf": [10, 20, 50]},
    "gradient_boosting": {"model__learning_rate": [0.03, 0.1, 0.3], "model__max_depth": [2, 3, 4], "model__n_estimators": [50, 100]},
    "knn": {"model__n_neighbors": [3, 5, 9, 15, 25], "model__weights": ["uniform", "distance"]},
    "svm": {"model__C": [0.1, 1.0, 10.0], "model__gamma": ["scale", 0.01, 0.1]},
    "svm_classifier": {"model__estimator__C": [0.1, 1.0, 10.0], "model__estimator__gamma": ["scale", 0.01, 0.1]},
}


def build_model(name: str, classification: bool, seed: int, n_jobs: int = 1, small: bool = False, params: dict | None = None) -> Any:
    from sklearn import calibration, dummy, ensemble, linear_model, naive_bayes, neighbors, svm, tree

    allowed = CLASSIFIERS if classification else REGRESSORS
    if name not in allowed:
        raise TaskError("invalid_inputs", f"Model '{name}' is not available for {'classification' if classification else 'regression'}. Choose from {', '.join(allowed)}.")
    trees = 50 if small else 100
    if classification:
        model = {
            "dummy": lambda: dummy.DummyClassifier(strategy="most_frequent"),
            "logistic_regression": lambda: linear_model.LogisticRegression(max_iter=2000, random_state=seed),
            "naive_bayes": lambda: naive_bayes.GaussianNB(),
            "knn": lambda: neighbors.KNeighborsClassifier(n_neighbors=5),
            "decision_tree": lambda: tree.DecisionTreeClassifier(max_depth=5, random_state=seed),
            "svm": lambda: calibration.CalibratedClassifierCV(svm.SVC(random_state=seed), ensemble=False),
            "random_forest": lambda: ensemble.RandomForestClassifier(n_estimators=trees, random_state=seed, n_jobs=n_jobs),
            "hist_gradient_boosting": lambda: ensemble.HistGradientBoostingClassifier(random_state=seed),
            "gradient_boosting": lambda: ensemble.GradientBoostingClassifier(random_state=seed),
        }[name]()
    else:
        model = {
            "dummy": lambda: dummy.DummyRegressor(strategy="mean"),
            "linear_regression": lambda: linear_model.LinearRegression(),
            "ridge": lambda: linear_model.Ridge(alpha=1.0),
            "knn": lambda: neighbors.KNeighborsRegressor(n_neighbors=5),
            "decision_tree": lambda: tree.DecisionTreeRegressor(max_depth=5, random_state=seed),
            "svm": lambda: svm.SVR(),
            "random_forest": lambda: ensemble.RandomForestRegressor(n_estimators=trees, random_state=seed, n_jobs=n_jobs),
            "hist_gradient_boosting": lambda: ensemble.HistGradientBoostingRegressor(random_state=seed),
            "gradient_boosting": lambda: ensemble.GradientBoostingRegressor(random_state=seed),
        }[name]()
    if params:
        if classification and name == "svm":
            params = {f"estimator__{k.removeprefix('estimator__')}": v for k, v in params.items()}
        model.set_params(**params)
    return model


def split_features(types: dict[str, str], features: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Return (numeric, categorical, excluded) feature lists."""
    num = [f for f in features if types.get(f) in NUMERIC_TYPES]
    cat = [f for f in features if types.get(f) in CATEGORICAL_TYPES]
    excluded = [f for f in features if f not in num and f not in cat]
    return num, cat, excluded


def preprocessor(ds_or_types: Any, features: list[str], model: Any, model_name: str | None = None) -> Any:
    """Pipeline(ColumnTransformer -> model). Accepts a Dataset or a {column: semantic type} map."""
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

    types = ds_or_types if isinstance(ds_or_types, dict) else {c: m["type"] for c, m in ds_or_types.meta["columns"].items()}
    num, cat, excluded = split_features(types, features)
    if not num and not cat:
        raise TaskError("no_usable_features", f"None of the features are numeric or categorical (excluded: {', '.join(excluded[:8])}). Engineer date or text features first.")
    name = model_name or type(model).__name__
    scale = any(k in name.lower() for k in ("logistic", "linear", "ridge", "kneighbors", "svc", "svr", "knn", "svm"))
    num_steps = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    to_float = FunctionTransformer(lambda X: X.astype("float64"), feature_names_out="one-to-one")
    to_str = FunctionTransformer(lambda X: X.astype("object").where(X.notna(), "__missing__").astype(str), feature_names_out="one-to-one")
    transformers = []
    if num:
        transformers.append(("num", Pipeline([("float", to_float), *num_steps]), num))
    if cat:
        transformers.append(("cat", Pipeline([("str", to_str), ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist", max_categories=25, sparse_output=False))]), cat))
    return Pipeline([("prep", ColumnTransformer(transformers, remainder="drop", verbose_feature_names_out=True)), ("model", model)])


def choose_candidates(classification: bool, rows: int, features: int, interpretability: str, max_candidates: int, requested: list[str] | None = None) -> tuple[list[str], list[str]]:
    """Bounded, justified candidate list (baseline excluded). Returns (candidates, reasons)."""
    allowed = CLASSIFIERS if classification else REGRESSORS
    if requested:
        bad = [r for r in requested if r not in allowed]
        if bad:
            raise TaskError("invalid_inputs", f"Unknown model(s) {', '.join(bad)}. Choose from {', '.join(allowed)}.")
        chosen = [r for r in dict.fromkeys(requested) if r != "dummy"]
        return chosen, [f"Candidates requested explicitly: {', '.join(chosen)}."]
    reasons = []
    simple = "logistic_regression" if classification else "ridge"
    chosen = [simple]
    reasons.append(f"{simple}: interpretable linear reference that often performs well on tabular data.")
    chosen.append("decision_tree")
    reasons.append("decision_tree (depth 5): interpretable rules; captures interactions.")
    if interpretability != "high":
        chosen.append("random_forest")
        reasons.append("random_forest: robust non-linear ensemble with little tuning.")
        if rows >= 200:
            chosen.append("hist_gradient_boosting")
            reasons.append("hist_gradient_boosting: strong on larger tabular data; handles missing values natively.")
        if rows <= 20000 and features <= 50:
            chosen.append("knn")
            reasons.append("knn: distance-based alternative for low-dimensional data.")
        if classification and rows <= 5000:
            chosen.append("naive_bayes")
            reasons.append("naive_bayes: fast probabilistic baseline for small samples.")
        if rows <= 3000 and features <= 100:
            chosen.append("svm")
            reasons.append("svm: kernel method, practical only for small samples (quadratic cost).")
    else:
        reasons.append("High interpretability requested: ensembles and kernel methods excluded.")
    if len(chosen) > max_candidates:
        reasons.append(f"Trimmed to the authorised {max_candidates} candidates (simplest first).")
        chosen = sorted(chosen, key=lambda m: COMPLEXITY[m])[:max_candidates]
    return chosen, reasons
