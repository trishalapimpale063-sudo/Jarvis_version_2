"""Scientific experiment planning. Output is a PROPOSED plan; nothing is executed.

A plan states objective, a testable hypothesis, independent / dependent variables, control
condition, metrics, sampling and sample size (from a power analysis when an effect size and
outcome type are supplied), confounders and how each is controlled, stopping criteria,
expected resource use and reproducibility requirements. Kinds: controlled comparison, A/B
test, ablation, parameter sweep, repeated trials, baseline comparison, multi-agent comparison.
"""

from typing import Any

from ..schemas import TaskError
from ..stats.inference import power_two_proportions, power_two_sample

CONFOUNDERS = {
    "ab_test": ["novelty effects in the first days", "seasonality / day-of-week", "users exposed to both variants (contamination)", "unequal traffic quality between arms"],
    "ablation": ["random-seed variation between runs", "changes in data or library versions between runs", "interaction between removed components"],
    "parameter_sweep": ["random-seed variation", "multiple comparisons across many settings", "tuning on the evaluation set"],
    "model_benchmark": ["prompt wording differences", "temperature / sampling settings", "provider-side model updates during the run", "response-length limits", "evaluator bias in rubric scoring"],
    "multi_agent": ["different underlying models per configuration", "different tool permissions or evidence", "unequal token budgets", "order effects and caching", "evaluator awareness of the configuration"],
    "controlled_comparison": ["selection bias in assigning units to conditions", "measurement differences between conditions", "time trends"],
    "repeated_trials": ["non-determinism of hardware or libraries", "warm-up / caching effects"],
    "baseline_comparison": ["a weak or unrepresentative baseline", "different data splits for baseline and candidate"],
}
CONTROLS = {
    "novelty effects in the first days": "run for at least two full weekly cycles; analyse with and without the first days",
    "seasonality / day-of-week": "run both arms simultaneously over whole weeks",
    "users exposed to both variants (contamination)": "randomise by user, not by session",
    "random-seed variation between runs": "repeat each configuration with >= 5 seeds and report mean and spread",
    "random-seed variation": "repeat each setting with >= 5 seeds",
    "multiple comparisons across many settings": "pre-register the primary comparison; correct with Holm or Benjamini-Hochberg",
    "tuning on the evaluation set": "tune on validation folds; evaluate once on a held-out test set",
    "prompt wording differences": "use identical prompts for every model",
    "temperature / sampling settings": "fix temperature = 0 (or the same value) and record it",
    "provider-side model updates during the run": "record the provider-reported model identifier per response; run all models in one window",
    "different underlying models per configuration": "hold the underlying model constant across configurations",
    "different tool permissions or evidence": "give every configuration the same tools and evidence",
    "unequal token budgets": "fix the same total token budget per task, or report cost-normalised results",
    "order effects and caching": "randomise task order per configuration; disable response caching",
    "evaluator awareness of the configuration": "blind the evaluator to which configuration produced each answer",
    "evaluator bias in rubric scoring": "use reference answers or two independent raters with an agreement statistic",
}


def design(spec: dict[str, Any]) -> dict:
    kind = spec.get("kind", "controlled_comparison")
    if kind not in CONFOUNDERS:
        raise TaskError("invalid_inputs", f"kind must be one of {', '.join(CONFOUNDERS)}.")
    objective = spec["objective"]
    iv = spec.get("independent_variables") or []
    dv = spec.get("dependent_variables") or []
    if not iv or not dv:
        raise TaskError("missing_inputs", "State at least one independent variable (what you change) and one dependent variable (what you measure).")
    hypothesis = spec.get("hypothesis") or f"Changing {iv[0]} changes {dv[0]}."
    null = spec.get("null_hypothesis") or f"{iv[0]} has no effect on {dv[0]}."
    sample: dict[str, Any] = {"unit": spec.get("unit", "task" if kind in {"model_benchmark", "multi_agent"} else "participant / observation")}
    outcome = spec.get("outcome_type")
    alpha = float(spec.get("alpha", 0.05))
    power = float(spec.get("power", 0.8))
    if outcome == "continuous" and spec.get("effect_size"):
        p = power_two_sample(effect_size=float(spec["effect_size"]), power=power, alpha=alpha)
        sample.update(per_group=p["n_per_group"], total=p["n_per_group"] * int(spec.get("arms", 2)), power_analysis=p)
    elif outcome == "binary" and spec.get("baseline_rate") and spec.get("target_rate"):
        p = power_two_proportions(float(spec["baseline_rate"]), float(spec["target_rate"]), power, alpha)
        sample.update(per_group=p["n_per_group"], total=p["n_per_group"] * int(spec.get("arms", 2)), power_analysis=p)
    else:
        sample["note"] = "No effect size supplied, so no sample size was computed. Supply outcome_type plus effect_size (continuous) or baseline_rate and target_rate (binary)."
    confounders = list(dict.fromkeys([*CONFOUNDERS[kind], *spec.get("known_confounders", [])]))
    analysis = {
        "ab_test": "two-proportion test or Welch's t-test on the primary metric; report effect size with 95% CI",
        "ablation": "paired comparison of each ablated configuration against the full system over the same tasks and seeds (Wilcoxon signed-rank), Holm-corrected",
        "parameter_sweep": "metric vs parameter curve with seed spread; select on validation, confirm once on test",
        "model_benchmark": "per-category accuracy with Wilson 95% CIs; paired McNemar test between models on the same items",
        "multi_agent": "per-configuration accuracy, completion, unsupported-claim rate, latency and tokens; paired McNemar (correctness) and Wilcoxon (latency) against configuration A",
        "controlled_comparison": "test chosen by statistical_test_selector for the outcome type; effect size with CI",
        "repeated_trials": "mean, standard deviation and range across trials; coefficient of variation",
        "baseline_comparison": "same splits and metric for baseline and candidate; paired difference with CI",
    }[kind]
    return {
        "status": "PROPOSED — not executed. No data were collected and no result exists yet.",
        "kind": kind,
        "objective": objective,
        "hypothesis": hypothesis,
        "null_hypothesis": null,
        "independent_variables": iv,
        "dependent_variables": dv,
        "control_condition": spec.get("control") or ("current production configuration" if kind in {"ab_test", "ablation"} else "baseline condition"),
        "primary_metric": spec.get("primary_metric") or dv[0],
        "secondary_metrics": dv[1:],
        "sampling": sample,
        "randomisation": spec.get("randomisation") or "randomly assign units to conditions with a recorded seed",
        "confounders": [{"factor": c, "control": CONTROLS.get(c, "measure it and include it in the analysis, or hold it constant")} for c in confounders],
        "analysis_plan": analysis,
        "alpha": alpha,
        "stopping_criteria": spec.get("stopping") or ["stop when the pre-computed sample size is reached (no early peeking without a sequential design)",
                                                       "stop immediately if a safety, privacy or cost limit is breached"],
        "expected_resources": spec.get("resources") or {"note": "estimate tokens/compute per unit x units; QUANTUM refuses paid execution without an explicit spending limit"},
        "reproducibility": ["record dataset version hashes", "record code, library and model versions", "fix and record random seeds", "store raw per-unit results, not only aggregates",
                            "pre-register the hypothesis, metric and analysis before collecting data"],
        "ethics": "Obtain consent where people are involved; do not experiment on users without disclosure appropriate to the context.",
    }
