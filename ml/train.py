"""Train every model and choose with the validation set. Never reads the test set.

    python train.py

Writes reports/validation.json, which fixes every choice before evaluate.py runs.
"""

import json
from pathlib import Path

import joblib
import numpy as np

import models as m
from prepare import OUTCOMES, inputs, load
from rules import (
    APP_INPUTS,
    HIGH_MIN_ROWS,
    HIGH_PRECISION,
    MAX_CALIBRATION_ERROR,
    MIN_IMPROVEMENT,
    OFFLINE_INPUTS,
    SEED,
    TUNING_ROWS,
    check_windows,
)

HERE = Path(__file__).parent
VALIDATION = HERE / "reports" / "validation.json"
FITTED = HERE / "data" / "fitted.joblib"
# Only for judging how much the risk model adds. The ML plan's baseline is the category share.
RISK_LOOKUPS = {
    "category + sub-type share": ["category", "sub_type"],
    "sub-type + weekday share": ["sub_type", "weekday"],
}
SIMPLE_ESTIMATES = ["category median", "category + sub-type median"]


def describe(rows):
    """Counts to compare with the ML plan, and groups that need a second look."""
    per_day = rows.dropna(subset=["closed_on"]).groupby(["category", "closed_on"]).size()
    busiest = per_day.groupby("category").agg(["max", "median"])
    return {
        "rows": len(rows),
        "outcomes": {name: int((rows["outcome"] == name).sum()) for name in OUTCOMES},
        "same_instant": int(rows["same_instant"].sum()),
        "same_instant_by_category": {
            name: int(count)
            for name, count in rows.groupby("category")["same_instant"].sum().items()
        },
        "recorded_as_60": round(float((rows["days"] == 60).mean()), 4),
        "busiest_closing_day": {
            name: {"closures": int(row["max"]), "usual": int(row["median"])}
            for name, row in busiest.iterrows()
        },
    }


def tune(build, grid, names, train, target, score):
    """Pick settings on a sample of the training rows, then fit once on all of them."""
    sample = np.random.default_rng(SEED).choice(len(train), min(TUNING_ROWS, len(train)), False)
    tried = []
    for settings in grid:
        model = build(names, **settings).fit(inputs(train, names).iloc[sample], target[sample])
        tried.append((score(model), settings))
        print(f"  {build.__name__} {settings}: {tried[-1][0]:.4f}", flush=True)
    best = max(tried, key=lambda item: item[0])[1]
    return build(names, **best).fit(inputs(train, names), target), best


def choose_estimate(mae):
    """The rule fixed in the ML plan, section 7."""
    simple = min(SIMPLE_ESTIMATES, key=mae.get)
    complex_ = min((name for name in mae if name not in SIMPLE_ESTIMATES), key=mae.get)
    return complex_ if mae[complex_] <= mae[simple] * (1 - MIN_IMPROVEMENT) else simple


def choose_cutoffs(delayed, probability):
    """High is the lowest cut-off that is precise enough. Medium is above the average risk."""
    high = None
    for cutoff in sorted(set(np.round(probability, 3))):
        flagged = probability >= cutoff
        if flagged.sum() < HIGH_MIN_ROWS:
            break
        if delayed[flagged].mean() >= HIGH_PRECISION:
            high = float(cutoff)
            break
    medium = round(float(delayed.mean()), 3)
    return {"medium": medium, "high": max(high, medium)} if high else {"medium": medium}


def main():
    check_windows()
    train, validation = load("train"), load("validation")
    result = {"data": {"train": describe(train), "validation": describe(validation)}}
    days = train["days"].to_numpy()
    x_validation = inputs(validation)

    def negative_mae(model, names=APP_INPUTS):
        predicted = m.estimate_days(model, inputs(validation, names))
        return -np.abs(predicted - validation["days"].to_numpy()).mean()

    print("Estimate", flush=True)
    estimates = {
        "category median": m.GroupValue(["category"], "median").fit(inputs(train), days),
        "category + sub-type median": m.GroupValue(["category", "sub_type"], "median").fit(
            inputs(train), days
        ),
    }
    settings = {}
    for name, build, grid in (
        ("random forest", m.forest_estimate, m.FOREST_GRID),
        ("xgboost", m.boosted_estimate, m.BOOSTED_GRID),
    ):
        estimates[name], settings[name] = tune(build, grid, APP_INPUTS, train, days, negative_mae)
    scores = {
        name: m.estimate_scores(validation, m.estimate_days(model, x_validation))
        for name, model in estimates.items()
    }
    chosen = choose_estimate({name: score["mae"] for name, score in scores.items()})
    result["estimate"] = {"scores": scores, "settings": settings, "chosen": chosen}

    print("Delay risk", flush=True)
    thresholds = m.delay_thresholds(train)
    slow, slow_validation = m.is_delayed(train, thresholds), m.is_delayed(validation, thresholds)

    def pr_auc(model, names=APP_INPUTS):
        probability = m.risk_of(model, inputs(validation, names))
        return m.average_precision_score(slow_validation, probability)

    risks = {"category share": m.GroupValue(["category"], "mean").fit(inputs(train), slow)}
    risk_settings = {}
    for name, build, grid in (
        ("random forest", m.forest_risk, m.FOREST_GRID),
        ("xgboost", m.boosted_risk, m.BOOSTED_GRID),
    ):
        risks[name], risk_settings[name] = tune(build, grid, APP_INPUTS, train, slow, pr_auc)
    probabilities = {name: m.risk_of(model, x_validation) for name, model in risks.items()}
    best_risk = max(risks, key=lambda name: pr_auc(risks[name]))
    cutoffs = choose_cutoffs(slow_validation, probabilities[best_risk])
    error, bins = m.calibration(slow_validation, probabilities[best_risk])
    result["risk"] = {
        "thresholds": {name: round(value, 4) for name, value in thresholds.items()},
        "scores": {
            name: m.risk_scores(slow_validation, probability, cutoffs)
            for name, probability in probabilities.items()
        },
        "lookups": {
            name: round(float(pr_auc(m.GroupValue(keys, "mean").fit(inputs(train), slow))), 4)
            for name, keys in RISK_LOOKUPS.items()
        },
        "settings": risk_settings,
        "chosen": best_risk,
        "cutoffs": cutoffs,
        "calibration_error": error,
        "calibration": bins,
        "show_probability": error <= MAX_CALIBRATION_ERROR,
    }

    result["importance"] = {
        "estimate": m.importance(
            lambda rows: (
                -np.abs(
                    m.estimate_days(estimates[chosen], rows) - validation["days"].to_numpy()
                ).mean()
            ),
            x_validation,
        ),
        "risk": m.importance(
            lambda rows: m.average_precision_score(
                slow_validation, m.risk_of(risks[best_risk], rows)
            ),
            x_validation,
        ),
    }

    print("Offline comparison with inputs the app does not use", flush=True)
    wide, _ = tune(
        m.boosted_estimate,
        m.BOOSTED_GRID,
        OFFLINE_INPUTS,
        train,
        days,
        lambda model: negative_mae(model, OFFLINE_INPUTS),
    )
    wide_risk, _ = tune(
        m.boosted_risk,
        m.BOOSTED_GRID,
        OFFLINE_INPUTS,
        train,
        slow,
        lambda model: pr_auc(model, OFFLINE_INPUTS),
    )
    result["offline"] = {
        "mae": round(-negative_mae(wide, OFFLINE_INPUTS), 4),
        "pr_auc": round(float(pr_auc(wide_risk, OFFLINE_INPUTS)), 4),
    }

    VALIDATION.parent.mkdir(exist_ok=True)
    VALIDATION.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    joblib.dump({"estimates": estimates, "risks": risks}, FITTED)
    print(f"Chosen: {chosen} for the estimate, {best_risk} for delay risk")


if __name__ == "__main__":
    main()
