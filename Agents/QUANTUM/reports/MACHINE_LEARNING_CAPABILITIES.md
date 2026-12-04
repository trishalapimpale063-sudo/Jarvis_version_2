# Machine learning capabilities

Status: VERIFIED on synthetic data (`tests/unit/test_ml.py`, scenarios 4–6 and 10, evaluation `machine_learning` section). Nothing has been validated on real production data.

## Algorithms (scikit-learn 1.9.1; nothing re-implemented)

| Family | Classification | Regression | Notes |
|---|---|---|---|
| Baseline | DummyClassifier (most frequent) | DummyRegressor (mean) | always trained and reported |
| Linear | LogisticRegression | LinearRegression, Ridge | JSON-only safe artifact (coefficients and preprocessing) |
| Naive Bayes | GaussianNB | — | small samples only |
| k-NN | KNeighbors | KNeighbors | ≤ 20,000 rows, ≤ 50 encoded features |
| Decision tree | depth 5 | depth 5 | interpretable |
| SVM | SVC wrapped in CalibratedClassifierCV | SVR | ≤ 3,000 rows (quadratic cost); uses the calibrated wrapper, as `SVC(probability=True)` is deprecated in 1.9 |
| Random forest | 100 trees (50 in quick evaluations) | same | `n_jobs` capped by the budget |
| Gradient boosting | HistGradientBoosting, GradientBoosting | same | HGB from 200 rows |
| Unsupervised | KMeans (k by silhouette, with a uniform-data null reference), PCA (95% variance), IsolationForest | | |

Deep learning: NOT_IMPLEMENTED by design. No framework is installed, the machine has no CUDA GPU (Intel integrated graphics only), and tree ensembles are the evidence-backed choice for tabular data (Grinsztajn et al., 2022). See RESOURCE_REQUIREMENTS for the activation procedure.

## Training protocol (`model_trainer`; also `baseline_model_trainer`, `cross_validation_runner`, `hyperparameter_search`)

1. Validate the target. Choose classification or regression automatically, or as requested.
2. **Leakage gate:** features that determine the target (purity ≥ 99%, single-feature AUC ≥ 0.995 or |r| ≥ 0.98) are excluded unless `allow_leakage_risk` is set. Identifiers are excluded. Date and text columns are reported as needing engineered features.
3. **Pre-flight budget check** (rows, columns, candidates, search iterations, estimated time and RAM). A request over budget is declined as `blocked` with `requires_confirmation`, and nothing runs.
4. Split once: stratified random, group-aware (GroupShuffleSplit) or time-ordered.
5. Cross-validate the baseline and each candidate on the **training split only** (StratifiedKFold, GroupKFold or TimeSeriesSplit). Preprocessing (median imputation with missingness indicators, scaling for scale-sensitive models, one-hot encoding with at most 25 categories) is inside the Pipeline, so it is refitted per fold.
6. Optional bounded RandomizedSearchCV on the same folds, capped by `max_search_iterations` (labelled "best-of-n CV score is optimistic").
7. Select with the **one-standard-error rule**: the simplest model within one SE of the best CV score.
8. Refit the selected model and the baseline on the training split. Evaluate **once** on the held-out test split.
9. Diagnostics: train vs CV vs test gap (overfitting verdict), permutation importance on the test split, coefficients or impurity importance (with bias warnings), partial dependence for the top numeric features, the 10 worst failure examples, per-segment accuracy or MAE, calibration (Brier, ECE), and captured library warnings.
10. With `artifact_write`: an experiment run is tracked, and the model is registered as a **candidate** when `register_as` is given (approval is a separate user action).

Candidate choice is bounded and justified (`choose_candidates`). `interpretability: "high"` restricts candidates to linear models and trees.

## Metrics

Classification: accuracy, balanced accuracy, macro precision, recall and F1, weighted F1, per-class metrics, confusion matrix, ROC-AUC (binary; macro one-vs-rest for multiclass), PR-AUC with its no-skill baseline, log loss, Brier score, and calibration bins with ECE. When the majority class exceeds 80%, a limitation states that accuracy alone misleads. Regression: MAE, MSE, RMSE, R², median AE, max error, error percentiles and residual statistics. Clustering: silhouette, Davies-Bouldin, Calinski-Harabasz, and ARI/NMI when labels exist. Forecasting: MAE, RMSE, bias, sMAPE, MAPE (no zeros), MASE.

`model_evaluator` diagnoses supplied train/validation scores or learning curves (scenario 6). The fixture curve (validation peaks at step 2 while training keeps improving) is reported as "classic overfitting; stop or regularise at step 2".

## Measured results (synthetic data, `evaluations/results.json`)

| Experiment | Result |
|---|---|
| Churn (500 rows, 30% positive), 5 seeds, held-out balanced accuracy | 0.879 ± 0.030 (0.847–0.928) vs baseline 0.500; the selected model varies by seed (random forest, kNN, SVM), all within one SE |
| Same seed run twice | identical test metrics (reproducible) |
| Leakage dataset: gate on vs leak forced in | 0.827 vs 1.000 — the leak would have produced a falsely perfect model |
| CV fold scores vs an independent `sklearn.cross_val_score` | identical (rtol 1e-12) |
| Regression with time split | R² > 0.8; RMSE below half the baseline |
| Blobs (k = 3) clustering | k = 3, silhouette > 0.5, ARI > 0.9 |
| Uniform noise clustering | warned: silhouette no better than the uniform-data reference |

## Forecasting (`forecasting_analyzer`)

Candidates: naive, seasonal naive, mean, drift, linear trend with seasonal dummies, and Ridge on lags (recursive). Evaluation uses an expanding-window rolling-origin backtest (the test window is never seen in fitting) and selection by MAE against the naive or seasonal-naive baseline. Intervals are empirical quantiles of backtest errors (80% and 95%), with their in-sample coverage reported as optimistic. On the synthetic demand series: linear trend MAE 2.48 vs seasonal naive 4.86 vs naive 68.4, MASE 0.635. On a random walk, no method beats naive by more than 25%, and the report says the naive forecast is the honest choice.

## Anomaly detection (`anomaly_detector`)

Robust z (MAD, 3.5; mean absolute deviation fallback when MAD = 0), IQR fences, classical z (warns on non-normal data), rolling-median residual (time series), and IsolationForest (seeded, in the sandbox). Each anomaly reports the observation, method, baseline, deviation, possible explanations, evidence and a recommended investigation. Nothing is labelled an error, fraud or attack. Evaluation over 200 datasets with 3 planted outliers each: recall 1.00, false-positive rate 0.06%.
