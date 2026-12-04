"""Typed tool registry. Every tool is a predefined, validated computation.

There is no unrestricted code-execution tool: no model output or task data can run code.
Tools run only when granted in both ``request.allowed_tools`` and the host
``ExecutionContext.allowed_tools``; tools with a ``permission`` also need that host grant.
"""

from .contracts import COLUMN, COLUMNS, DATASET_REF, SEED, Tool, enum, obj
from .ml.pipeline import CLASSIFIERS, REGRESSORS
from .tools import data_tools as d
from .tools import eval_tools as e
from .tools import ml_tools as m
from .tools import ops_tools as o
from .tools import stats_tools as s

MODELS = enum(*sorted(set(CLASSIFIERS) | set(REGRESSORS)))
SPLIT = {"split": enum("auto", "random", "group", "time"), "group_column": COLUMN, "time_column": COLUMN, "test_size": {"type": "number", "minimum": 0.1, "maximum": 0.5},
         "folds": {"type": "integer", "minimum": 2, "maximum": 10}, "seed": SEED, "features": COLUMNS, "exclude": COLUMNS, "task": enum("auto", "classification", "regression"),
         "positive_label": {"type": ["string", "number", "boolean"]}, "allow_leakage_risk": {"type": "boolean"}, "experiment": {"type": "string", "maxLength": 80}}
BASELINE = obj({"dataset": DATASET_REF, "target": COLUMN, **SPLIT}, ["dataset", "target"])
CV = obj({"dataset": DATASET_REF, "target": COLUMN, "model": MODELS, **SPLIT}, ["dataset", "target", "model"])
SEARCH = obj({"dataset": DATASET_REF, "target": COLUMN, "model": MODELS, "iterations": {"type": "integer", "minimum": 1, "maximum": 200}, **SPLIT}, ["dataset", "target", "model", "iterations"])


async def _baseline(inputs: dict, state):  # noqa: ANN001
    return await m.train({**inputs, "baseline_only": True}, state)


async def _cv(inputs: dict, state):  # noqa: ANN001
    rest = {k: v for k, v in inputs.items() if k != "model"}
    return await m.train({**rest, "candidates": [inputs["model"]]}, state)


async def _search(inputs: dict, state):  # noqa: ANN001
    rest = {k: v for k, v in inputs.items() if k not in {"model", "iterations"}}
    return await m.train({**rest, "candidates": [inputs["model"]], "search_iterations": inputs["iterations"], "search_model": inputs["model"]}, state)


SMALL = {"cpu": "linear in rows x columns", "network": "none", "files": "none"}
TRAIN_LIMITS = {"isolation": "child process killed at the budget's time/RAM limit", "candidates": "budget.max_candidates", "search_iterations": "budget.max_search_iterations", "network": "none"}

TOOLS = [
    Tool("dataset_loader", "Load a host-supplied CSV/TSV/JSON/JSONL/XLSX/Parquet/SQLite snapshot (or inline table) into a typed, read-only analysis view with provenance.", d.LOADER, d.load_dataset,
         "Magic-byte and extension format detection (serialized-object formats refused); BOM/UTF-8/cp1252 encoding detection; csv.Sniffer delimiter; per-column type inference (>=95% parseable numeric, >=90% dates); seeded reservoir sampling beyond max_rows; SHA-256 version.",
         "Hash of the supplied bytes re-checked after parsing; fixture files with known types, encodings and row counts.", "data", None, {"file_mb": "budget.max_file_mb", "rows": "budget.max_rows", "columns": "budget.max_columns"}),
    Tool("data_schema_validator", "Check a dataset against a declared schema: required columns, types, categories, ranges, nullability, uniqueness.", d.VALIDATOR, d.validate_schema,
         "Rule comparison per column against the declared schema.", "Fixtures with planted violations of each rule.", "data", None, SMALL),
    Tool("data_quality_auditor", "Detect missing, duplicate, mistyped, inconsistent, out-of-range, constant, redundant, leaking, imbalanced, sensitive and instruction-like data; classify by impact; change nothing.", d.AUDIT, d.audit,
         "Exact counts; case/space-normalised label variants; unit-suffix regex; MAD robust z > 10 for extremes; |r| >= 0.98 redundancy; single-feature purity/AUC/correlation for leakage; regex+Luhn PII screening.",
         "Fixture with planted problems of every kind (tests/unit/test_data.py).", "data", None, SMALL),
    Tool("missing_value_analyzer", "Missing-value counts, complete rows, co-missingness and missingness patterns.", d.DATASET_ONLY, d.missing,
         "Counts of isna; co-missing pairs vs the count expected under independence (n_a n_b / N).", "Hand-counted fixture.", "data", None, SMALL),
    Tool("descriptive_statistics", "Mean, median, mode, min, max, range, variance, SD, quartiles, IQR, percentiles, skewness; frequencies; date coverage; optional group comparison and trend.", d.DESCRIBE, d.describe,
         "NumPy/SciPy: sample variance (ddof=1), type-7 quantiles, bias-corrected skewness; Spearman rho vs time order for trends.", "Compared with Python statistics module and hand calculations.", "statistics", None, SMALL),
    Tool("correlation_calculator", "Pearson and Spearman correlations with p-values, Fisher-z intervals and n, labelled as associations.", d.CORRELATE, d.correlate,
         "scipy.stats.pearsonr (with confidence_interval) and spearmanr on pairwise-complete data.", "Compared with numpy.corrcoef and known constructed data.", "statistics", None, {"columns": 30}),
    Tool("preprocessing_pipeline", "Apply recorded, reproducible preprocessing steps to a copy (impute, dedupe, convert types/units, normalise categories/text, scale, encode, transform, clip).", d.PREPROCESS, d.preprocess,
         "Each step logged with input/output hash, affected records, parameters and reason; destructive steps need a reason; replay must reproduce the output hash.",
         "Replay hash equality; per-operation fixtures.", "data", None, {"steps": 30}),
    Tool("feature_analyzer", "Flag leakage, duplicates, near-constant, sparse, high-cardinality, sensitive and prediction-time-unavailable features; rank by mutual information; engineer declared features and test whether they help.", d.FEATURES, d.analyze_features,
         "Rule flags; scikit-learn mutual information (seeded); declared date/interaction/lag/text features; paired k-fold comparison with the same folds and model.", "Planted-leak fixture; engineered-feature fixture.", "features", None, {"new_features": 40}),
    Tool("statistical_test_selector", "Recommend a test from goal, outcome type, groups and pairing (or infer them from a dataset).", s.SELECT, s.select,
         "Documented decision rules (difference/association/prediction x continuous/categorical x groups x pairing).", "Table-driven unit tests.", "statistics", None, SMALL),
    Tool("hypothesis_test", "Run hypothesis tests with assumption checks, effect sizes and intervals; adjust p-values; bootstrap intervals; power analysis.", s.TEST, s.hypothesis,
         "SciPy: Welch t / Mann-Whitney / paired t / Wilcoxon / ANOVA (Welch) / Kruskal-Wallis / Tukey HSD / chi-square / Fisher / Pearson / Spearman / binomial; Shapiro-Wilk and Levene checks; Holm, Bonferroni, BH; BCa bootstrap; noncentral-t power.",
         "Compared with direct SciPy calls and published textbook values.", "statistics", None, {"values": 1_000_000, "resamples": 10_000}),
    Tool("regression_analyzer", "OLS regression with coefficients, SEs, intervals, R², F-test and diagnostics (residual normality, Breusch-Pagan, VIF, condition number).", s.REGRESSION, s.regression,
         "numpy least squares; classical SEs from sigma²(X'X)^-1; dummy coding for categories.", "Compared with scipy.stats.linregress and a closed-form example.", "statistics", None, SMALL),
    Tool("baseline_model_trainer", "Train only the baseline (majority/mean dummy) and one linear model with a held-out evaluation.", BASELINE, _baseline,
         "As model_trainer with candidates [logistic_regression | ridge].", "Synthetic separable data: linear beats dummy.", "machine_learning", "model_training", TRAIN_LIMITS),
    Tool("model_trainer", "Bounded supervised learning: leakage gate, baseline, justified candidates, CV on the training split, optional bounded search, one-SE selection, single held-out test, diagnostics, interpretation.", m.TRAIN, m.train,
         "scikit-learn Pipelines (imputation, scaling, one-hot inside folds); Stratified/Group/TimeSeries splits; one-standard-error rule; permutation importance and partial dependence on the test split.",
         "Synthetic classification/regression with known structure; leakage and overfitting scenarios.", "machine_learning", "model_training", TRAIN_LIMITS),
    Tool("cross_validation_runner", "Cross-validate one named model (with baseline) and report fold scores and held-out performance.", CV, _cv,
         "As model_trainer with a single candidate.", "Fold scores compared with sklearn cross_val_score.", "machine_learning", "model_training", TRAIN_LIMITS),
    Tool("hyperparameter_search", "Bounded randomized search for one model on the training split's CV folds.", SEARCH, _search,
         "RandomizedSearchCV over a fixed small space; iterations capped by the budget; test split untouched.", "Iteration cap and test isolation unit tests.", "machine_learning", "model_training", TRAIN_LIMITS),
    Tool("model_evaluator", "Metrics for supplied predictions (classification/regression) or a generalisation diagnosis from train/validation scores.", m.EVALUATE, m.evaluate,
         "scikit-learn metrics; calibration bins; train-validation gap with tolerance and learning-curve peak detection.", "Hand-computed confusion matrices; overfitting scenario.", "machine_learning", None, SMALL),
    Tool("forecasting_analyzer", "Rolling-origin backtest of naive, seasonal naive, mean, drift, trend and lag models; forecast with empirical intervals.", m.FORECAST, m.forecast,
         "Expanding-window backtest; MAE/RMSE/sMAPE/MASE; selection by MAE; empirical error-quantile intervals.", "Seasonal synthetic series where seasonal naive must beat naive.", "forecasting", None, {"horizon": 365}),
    Tool("anomaly_detector", "Flag unusual values (robust z, IQR, z-score, rolling residual) or rows (IsolationForest) with baseline, deviation and explanations — never labelled as errors or attacks.", m.ANOMALY, m.anomalies,
         "Iglewicz-Hoaglin modified z (3.5); Tukey fences; rolling-median residual; IsolationForest (seeded).", "Planted outliers at known positions.", "anomaly", None, SMALL),
    Tool("clustering_analyzer", "Standardise, reduce with PCA (95% variance) and run K-means over a bounded k range; report silhouette, Davies-Bouldin and profiles.", m.CLUSTER, m.cluster,
         "scikit-learn StandardScaler, PCA, KMeans (n_init 10, seeded); k by silhouette.", "Blobs with known k.", "machine_learning", "model_training", TRAIN_LIMITS),
    Tool("visualization_generator", "Machine-readable chart specs (histogram, bar, line, scatter, box, heatmap) with integrity checks; optional SVG export.", o.VIZ, o.visualize,
         "Aggregates computed from the data; zero baselines for bars; <=500 marks with stated sampling.", "Counts reconcile with data; SVG parses as XML.", "visualization", None, {"charts": 12, "marks": 500}),
    Tool("drift_detector", "Compare two datasets for distribution, missingness and schema drift; optional performance change.", o.DRIFT, o.drift,
         "PSI (10 baseline quantile bins), two-sample KS, chi-square, missing-rate deltas.", "Shifted synthetic sample must be flagged; identical sample must not.", "mlops", None, {"columns": 200}),
    Tool("experiment_designer", "Produce a PROPOSED experiment plan: hypothesis, variables, controls, sample size, confounders, analysis, stopping rules, reproducibility.", o.EXPERIMENT, o.design_experiment,
         "Template per experiment kind; power analysis for sample size.", "Power figures compared with published tables.", "experiments", None, SMALL),
    Tool("experiment_tracker", "List, compare and check reproducibility of tracked runs in the host workspace.", o.TRACKER, o.track,
         "SQLite queries; metric-path comparison with tolerance.", "Two identical seeded runs must reproduce.", "experiments", None, {"runs": 200}),
    Tool("resource_profiler", "Report hardware, the authorised budget and a workload estimate with any budget violations.", o.RESOURCES, o.resources,
         "psutil/OS inspection; coarse cost model per model family.", "Budget violations unit tests.", "runtime", None, SMALL),
    Tool("method_reference", "Retrieve curated method notes (statistics, ML, evaluation, responsible AI) with sources.", o.REFERENCE, o.reference,
         "Lexical retrieval over 27 original notes.", "Query-to-note tests.", "knowledge", None, SMALL),
    Tool("model_registry", "List registered model versions and their approval status (read-only).", o.REGISTRY_LIST, o.registry_list,
         "SQLite registry query.", "Register/approve/rollback unit tests.", "mlops", None, SMALL),
    Tool("analytical_report_generator", "Assemble a Markdown report of this task's findings, calculations, limitations and sources; optional artifact export.", o.REPORT, o.report,
         "Template assembly from the task result.", "Report contains every finding.", "reporting", None, SMALL),
    Tool("ai_benchmark_runner", "Run a benchmark suite against models through the gateway (spending-gated) or score recorded responses; per-category accuracy with Wilson CIs, latency, tokens, cost, McNemar comparisons.", e.BENCH, e.benchmark,
         "Deterministic scorers (exact, numeric tolerance, choice, contains, regex, JSON schema, tool call, rubric proxy); Wilson intervals; exact McNemar.", "Mock gateway with scripted answers; known score fixtures.", "evaluation", None,
         {"items": 500, "models": 10, "calls": "request.max_model_calls", "cost": "host spending_limit_usd"}),
    Tool("specialist_evaluation_runner", "Evaluate specialist AgentResults against each agent's domain rubric; per-criterion and per-category results only.", e.AGENTS, e.evaluate_agents,
         "Protocol, citation, budget checks for all agents plus domain criteria (ATLAS calculations, FORGE root cause/tests, ORACLE citations/facts, ...).", "Controlled good/bad outputs per agent.", "evaluation", None, {"records": 500}),
    Tool("multi_agent_experiment_analyzer", "Analyse controlled JARVIS configuration comparisons (direct vs specialists vs review) with control checks and paired tests.", e.MULTI, e.multi,
         "Wilson CIs, exact McNemar vs reference, Wilcoxon for latency, token ratios, confound detection.", "Scenario fixture with known benefits and drawbacks.", "evaluation", None, {"results": 5000}),
    Tool("routing_recommender", "Propose evidence-based model routing per task category from benchmark aggregates (approval required, nothing changed).", e.ROUTE, e.route,
         "Accuracy within tolerance and lower CI bound, then cost, then latency; deterministic tools for exact calculation categories.", "Fixture where the cheap model is adequate for one category only.", "evaluation", None, SMALL),
    Tool("failure_analyzer", "Classify AI failures (broken output, wrong calculation, fabricated citation, hallucination, permission violation, timeout, false success, ...) with causes, experiments and owners.", e.FAILURES, e.failures,
         "Deterministic detectors on supplied expected/actual records.", "One planted record per category.", "evaluation", None, {"records": 1000}),
    Tool("model_comparison_engine", "Pairwise statistical comparison of models on shared items (McNemar for correct/incorrect, Wilcoxon for scores) with multiple-comparison correction.", e.COMPARE, e.compare_models,
         "Exact McNemar via binomial test on discordant pairs; Wilcoxon signed-rank; Holm/Bonferroni/BH.", "Known discordant-pair fixture.", "evaluation", None, {"models": 20}),
]
REGISTRY = {t.name: t for t in TOOLS}

TOOL_TESTS = {
    "dataset_loader": "tests.unit.test_data.IngestionTests",
    "data_schema_validator": "tests.unit.test_data.QualityTests.test_schema_validation",
    "data_quality_auditor": "tests.unit.test_data.QualityTests",
    "missing_value_analyzer": "tests.unit.test_data.ProfilingTests.test_missing_patterns",
    "descriptive_statistics": "tests.unit.test_data.ProfilingTests",
    "correlation_calculator": "tests.unit.test_data.ProfilingTests.test_correlation",
    "preprocessing_pipeline": "tests.unit.test_data.PreprocessingTests",
    "feature_analyzer": "tests.unit.test_data.FeatureTests",
    "statistical_test_selector": "tests.unit.test_stats.SelectionTests",
    "hypothesis_test": "tests.unit.test_stats.InferenceTests",
    "regression_analyzer": "tests.unit.test_stats.RegressionTests",
    "baseline_model_trainer": "tests.integration.test_scenarios.ScenarioTests.test_04_machine_learning",
    "model_trainer": "tests.unit.test_ml.TrainingTests",
    "cross_validation_runner": "tests.unit.test_ml.TrainingTests.test_cv_runner_matches_sklearn",
    "hyperparameter_search": "tests.unit.test_ml.TrainingTests.test_search_bounded",
    "model_evaluator": "tests.unit.test_ml.EvaluationTests",
    "forecasting_analyzer": "tests.unit.test_ml.ForecastTests",
    "anomaly_detector": "tests.unit.test_ml.AnomalyTests",
    "clustering_analyzer": "tests.unit.test_ml.ClusteringTests",
    "visualization_generator": "tests.unit.test_ops.VisualizationTests",
    "drift_detector": "tests.unit.test_ops.DriftTests",
    "experiment_designer": "tests.unit.test_ops.ExperimentTests",
    "experiment_tracker": "tests.unit.test_ops.TrackingTests",
    "resource_profiler": "tests.unit.test_runtime.BudgetTests",
    "method_reference": "tests.unit.test_ops.KnowledgeTests",
    "model_registry": "tests.unit.test_ops.RegistryTests",
    "analytical_report_generator": "tests.integration.test_agent.AgentTests.test_report_generation",
    "ai_benchmark_runner": "tests.unit.test_eval.BenchmarkTests",
    "specialist_evaluation_runner": "tests.unit.test_eval.AgentEvaluationTests",
    "multi_agent_experiment_analyzer": "tests.unit.test_eval.MultiAgentTests",
    "routing_recommender": "tests.unit.test_eval.RoutingTests",
    "failure_analyzer": "tests.unit.test_eval.FailureTests",
    "model_comparison_engine": "tests.unit.test_eval.ComparisonTests",
}
assert set(TOOL_TESTS) == set(REGISTRY), "every tool needs a test reference"
