# Data science capabilities

Status: VERIFIED by unit tests (`tests/unit/test_data.py`, 25 tests) and the evaluation suite unless marked otherwise.

## Ingestion (`dataset_loader`)

| Format | Status | Notes |
|---|---|---|
| CSV, TSV (delimiter sniffing) | VERIFIED | chunked reading; seeded reservoir sampling beyond `max_rows` (uniformity checked by a KS test); full-pass exact missing counts when sampled |
| JSON (records, `{columns, rows}`, `{data:[...]}`), JSON Lines | VERIFIED | strict JSON (duplicate keys and NaN rejected) |
| XLSX | VERIFIED | openpyxl with defusedxml; ZIP-bomb guard (expanded size > 20 × file budget refused); macros reported, never executed |
| SQLite | VERIFIED | deserialised in memory; read-only authoriser (SELECT/READ only); table must be named when several exist |
| Parquet | BLOCKED | needs the optional `pyarrow` extra (not installed); the missing-dependency message is tested |
| Inline tables (`context.data`) | VERIFIED | for small data inside the 100 KB request limit |
| pickle, joblib, dill, .npy/.npz, HDF5, .pt/.pth/.ckpt/.keras, legacy .xls | Refused | detected by extension **and** magic bytes (a pickle renamed `.csv` is refused) |

Encoding detection: BOM → strict UTF-8 → cp1252 → Latin-1, with the method reported. Provenance per dataset: name, format, encoding, delimiter/sheet/table, SHA-256 and version, size, total and analysed rows, sample method, per-column metadata, declared units, collection date, synthetic flag, and transformation history. The host's original bytes are hashed again after parsing (`original_unmodified` check).

Type inference per column: numeric (≥ 95% parseable, `$` and thousands separators handled), integer, binary, boolean, datetime (≥ 90% parseable), categorical, text, identifier, empty. Values that cannot be coerced are recorded as transformations with examples, never silently dropped.

## Data quality (`data_quality_auditor`, `data_schema_validator`, `missing_value_analyzer`)

Detects: missing values; unparseable values; duplicate rows and columns; constant and near-constant columns; invalid categories (declared) and rare labels (possible typos); case and spacing variants; whitespace padding; mixed unit suffixes; future and pre-1900 dates; declared-range violations; implausible ages, percentages and negative quantities; extreme values (robust z > 10); near-duplicate features (|r| ≥ 0.98); class imbalance; target leakage (single-feature purity, AUC or correlation); post-outcome feature names; personal and sensitive data (names, regex, Luhn-checked card numbers, Aadhaar/PAN shapes, protected attributes); instruction-like text.

Each issue states its severity (critical, high, medium, low, info) and category: `confirmed` defect, `suspected` problem, `statistical_anomaly`, or `risk`. Outliers are anomalies, never automatically errors. Nothing is changed or removed.

Evaluation on the planted-problem dataset (with a declared schema): **8/8 planted issues detected, no unplanted reports**.

## Exploratory analysis (`descriptive_statistics`, `correlation_calculator`)

Numeric: count, missing, mean, median, mode (with "no repeated value" handling), min, max, range, variance and SD (n − 1), Q1/Q3 (type 7), IQR, 5th/95th percentiles, bias-corrected skewness and excess kurtosis, and IQR-fence outlier counts. Categorical: frequencies and shares, distinct and singleton counts. Dates: span, inferred frequency, gaps. Also: group comparisons, monotonic trends against time (Spearman, labelled "not a forecast"), missingness co-occurrence against independence, and Pearson and Spearman correlations with Fisher-z CIs and n. Every correlation finding is labelled `[Correlation, not causation]`. Under 30 rows, results are labelled imprecise.

Accuracy: mean, median, SD, variance and quartiles match Python's `statistics` module exactly; skewness matches the G1 formula to 1e-10.

## Preprocessing (`preprocessing_pipeline`)

Operations: drop duplicates, drop columns, drop rows with missing values, impute (mean, median, most frequent, constant), convert type, normalise categories (case, spacing, explicit mapping), convert units (explicit factors; unknown units refused), scale (standard, min-max, robust), encode (one-hot with a category cap, ordinal), transform (log, log1p, sqrt, square, with domain checks), normalise text, clip outliers.

Every step logs the input version, operation, columns, affected records, rows before and after, parameters, reason, output version, limitations, and whether parameters were learned from the full data. Destructive steps require a stated reason. Replaying the pipeline must reproduce the output hash (VERIFIED). Output goes to a new dataset reference, and the input is never overwritten. CSV export to the workspace is available with `artifact_write`. For modelling, imputation, scaling and encoding are refitted inside the training pipeline on training folds only.

## Feature engineering (`feature_analyzer`)

Flags identifiers, constants, near-constants, sparse features (> 50% missing or > 95% zeros), high cardinality, sensitive attributes, declared and name-suggested unavailability at prediction time, duplicates and leakage. Ranks features by seeded mutual information (labelled as dependence, not causal importance). Engineers declared features only (date parts, explicit interactions, lags, text length and word count; maximum 40 new features). `evaluate_added` compares cross-validated scores with and without the new features on identical folds. In tests, a genuine interaction is credited and a pure-noise feature is not.

## Visualization specs (`visualization_generator`)

Format `quantum-viz-1` (provisional, carried in `calculations[]` with `name` prefixed `visualization:`):

```json
{"spec_version": "quantum-viz-1", "chart_type": "histogram", "title": "...", "dataset": {"ref", "name", "version", "synthetic"},
 "data_kind": "observed | computed | forecast | illustrative", "x": {"field", "label", "type", "unit"}, "y": {...},
 "aggregation": "count per bin", "data": [...], "ranges": {...}, "scale": {"y_zero_baseline": true}, "legend": [...],
 "provenance": "...", "limitations": [...], "integrity": {"counts_sum": 300, "non_missing": 300, "consistent": true}}
```

Chart types: histogram, bar, line, scatter, box, heatmap (correlation), confusion_matrix, residuals, forecast (observed and forecast rows marked, with intervals), model_comparison, and generic bars (resource or benchmark data). Integrity rules: bar and histogram axes start at zero; at most 500 marks (sampling disclosed); aggregates reconcile with the data. Static export: a dependency-free SVG renderer (VERIFIED: output parses as XML). Matplotlib is not required.
