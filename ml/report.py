"""Write reports/report.md and reports/model_card.md from the recorded numbers."""

from pathlib import Path

from rules import (
    HIGH_MIN_ROWS,
    HIGH_PRECISION,
    MAX_CALIBRATION_ERROR,
    MIN_IMPROVEMENT,
    SPLITS,
    TUNING_ROWS,
)

REPORTS = Path(__file__).parent / "reports"

# From docs/ML_PLAN.md, section 4: within window, later, no date, impossible date, total.
PLAN = {
    "train": (282_992, 8_054, 9_711, 668, 301_425),
    "validation": (100_711, 2_763, 3_502, 298, 107_274),
    "test": (88_292, 2_173, 3_057, 121, 93_643),
}
NAMES = {
    "drainage": "Drainage",
    "garbage": "Garbage",
    "road": "Pothole / road",
    "streetlight": "Streetlight",
    "traffic-signal": "Traffic signal",
    "tree": "Tree",
    "water-leakage": "Water leakage",
}


def table(headings, rows):
    lines = ["| " + " | ".join(headings) + " |", "|" + "---|" * len(headings)]
    return "\n".join(lines + ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows])


def percent(value):
    return "none flagged" if value is None else f"{value:.1%}"


def data_section(data):
    rows = []
    for split, planned in PLAN.items():
        found = data[split]
        numbers = [*found["outcomes"].values(), found["rows"]]
        for label, values in (("plan", planned), ("downloaded", numbers)):
            rows.append([f"{split.title()}, {label}", *(f"{value:,}" for value in values)])
    headings = ["Set", "Closed within 60 days", "Closed later", "No date", "Impossible date"]
    return table([*headings, "Total"], rows)


def estimate_section(scores):
    return table(
        ["Model", "MAE (days)", "Median error (days)"],
        [[name, f"{s['mae']:.2f}", f"{s['median_error']:.2f}"] for name, s in scores.items()],
    )


def category_section(scores, measure):
    return table(
        ["Category", *scores],
        [
            [label, *(f"{s['by_category'][code][measure]:.2f}" for s in scores.values())]
            for code, label in NAMES.items()
        ],
    )


def risk_section(scores):
    def level(score, name):
        if name not in score:
            return "not used"
        part = score[name]
        return f"{percent(part['precision'])} / {percent(part['recall'])} ({part['flagged']:,})"

    return table(
        ["Model", "PR-AUC", "Medium or above: precision / recall (flagged)", "High: same"],
        [
            [name, f"{s['pr_auc']:.3f}", level(s, "medium"), level(s, "high")]
            for name, s in scores.items()
        ],
    )


def write_report(chosen, test, manifest):
    estimate, risk = chosen["estimate"], chosen["risk"]
    data = {**chosen["data"], "test": test["data"]}
    scores = estimate["scores"]
    lookup = min(scores["category median"]["mae"], scores["category + sub-type median"]["mae"])
    learned = min(scores["random forest"]["mae"], scores["xgboost"]["mae"])
    alone = test["without_same_instant"]
    best = estimate["chosen"]
    splits = "; ".join(f"{name} {first} to {last}" for name, (first, last) in SPLITS.items())
    importance = [
        [name, *(f"{chosen['importance'][task].get(name, 0):.3f}" for task in ("estimate", "risk"))]
        for name in chosen["importance"]["risk"]
    ]
    bins = [
        [f"{row['rows']:,}", f"{row['predicted']:.1%}", f"{row['actual']:.1%}"]
        for row in risk["calibration"]
    ]
    busiest = [
        [
            label,
            *(
                f"{data['train']['busiest_closing_day'][code][key]:,}"
                for key in ("usual", "closures")
            ),
            f"{data['train']['same_instant_by_category'][code]:,}",
        ]
        for code, label in NAMES.items()
    ]
    model_score = risk["scores"][risk["chosen"]]["pr_auc"]
    gain = model_score - max(risk["lookups"].values())
    lookups = table(
        ["Validation", "PR-AUC"],
        [
            *([name, f"{value:.3f}"] for name, value in risk["lookups"].items()),
            [risk["chosen"], f"{model_score:.3f}"],
        ],
    )
    top = test["all"]["risk"][risk["chosen"]]["high"]
    text = f"""# Evaluation report

Written by `evaluate.py`. Method and definitions: [ML plan](../../docs/ML_PLAN.md).
Data: NYC 311, downloaded {manifest["downloaded"]}. Sets by filing date: {splits}.

**Every time is capped at 60 days**, including in the error figures. Unresolved complaints count as 60.

## Result

- **Time estimate: {best}.** The best machine learning model changed validation MAE by {learned / lookup - 1:+.1%} against the best median. The rule set in advance needed a cut of at least {MIN_IMPROVEMENT:.0%}. Test MAE: {test["all"]["estimate"][best]["mae"]:.2f} days.
- **Delay risk: {risk["chosen"]}.** Test PR-AUC {test["all"]["risk"][risk["chosen"]]["pr_auc"]:.3f}, against {test["all"]["risk"]["category share"]["pr_auc"]:.3f} for the category baseline and {test["all"]["risk"][risk["chosen"]]["delayed_share"]:.3f} for guessing at random.

## Data check

{data_section(data)}

Two Illegal Dumping rows with an unmatched sub-type explain the difference of 2 in training, as the plan expected.

## Time estimate

Validation, used to choose:

{estimate_section(scores)}

Test, scored once on {test["scored"]}:

{estimate_section(test["all"]["estimate"])}

Test MAE in days for each category:

{category_section(test["all"]["estimate"], "mae")}

Test median error in days for each category:

{category_section(test["all"]["estimate"], "median_error")}

## Delay risk

A complaint is delayed if it takes at least as long as its category's threshold:

{table(["Category", "Threshold (days)"], [[label, f"{risk['thresholds'][code]:.2f}"] for code, label in NAMES.items()])}

Validation ({percent(risk["scores"][risk["chosen"]]["delayed_share"])} delayed):

{risk_section(risk["scores"])}

Test ({percent(test["all"]["risk"][risk["chosen"]]["delayed_share"])} delayed):

{risk_section(test["all"]["risk"])}

### How much the model adds

The category baseline is weak, because it gives every complaint in a category the same risk. Simple lookup tables that also use the sub-type come much closer to the model:

{lookups}

These tables were added after the test set had been scored, so they are compared on validation only and took no part in choosing the model. The chosen model is ahead of the best one by {gain:.3f}. Most of the improvement over the category baseline therefore comes from knowing the sub-type, not from machine learning. High finds only {percent(top["recall"])} of the delayed complaints in the test set, so most delays are not flagged.

Cut-offs, chosen on validation: {", ".join(f"{name.title()} from {value:.3f}" for name, value in risk["cutoffs"].items())}. High is the lowest cut-off with at least {HIGH_PRECISION:.0%} precision on {HIGH_MIN_ROWS} or more rows. Medium is the average share of delayed complaints.

### Calibration

{table(["Validation rows", "Predicted", "Actually delayed"], bins)}

Average gap: {risk["calibration_error"]:.3f} on validation, {test["all"]["calibration_error"]:.3f} on test. The app shows probabilities only if the validation gap is {MAX_CALIBRATION_ERROR} or less, so it {"shows them" if risk["show_probability"] else "shows only Low, Medium or High"}.

## Which inputs matter

How much worse the validation score gets when one input is shuffled: extra days of MAE for the estimate, lost PR-AUC for risk. Category and sub-type overlap, so their figures should be read together.

{table(["Input", "Estimate", "Delay risk"], importance)}

Adding month, borough and reporting channel, which the app does not use, gives a validation MAE of {chosen["offline"]["mae"]:.2f} with XGBoost and a PR-AUC of {chosen["offline"]["pr_auc"]:.3f}.

## Unusual records

{table(["Category", "Usual closures a day", "Busiest day", "Opened and closed at the same instant"], busiest)}

Training set. Closures cluster on some days, which suggests bulk closing. Same-instant closures may be automatic. The rule for both is to keep them, because nothing in the data proves which ones are wrong. Closing dates before the opening date are treated as unresolved.

Test results without same-instant closures: {best} MAE {alone["estimate"][best]["mae"]:.2f} days; {risk["chosen"]} PR-AUC {alone["risk"][risk["chosen"]]["pr_auc"]:.3f}.

## Settings

Settings were tried on {TUNING_ROWS:,} training rows and compared on validation, then the best was fitted on the full training set.

{table(["Model", "Estimate", "Delay risk"], [[name, estimate["settings"][name], risk["settings"][name]] for name in risk["settings"]])}
"""
    (REPORTS / "report.md").write_text(text, encoding="utf-8", newline="\n")


def write_card(chosen, test, manifest):
    estimate, risk = chosen["estimate"]["chosen"], chosen["risk"]["chosen"]
    top = test["all"]["risk"][risk]["high"]
    text = f"""# Model card

| | |
|---|---|
| Estimate | {estimate}: days from report to closure, up to "60+" |
| Delay risk | {risk}: chance of being unusually slow for the category |
| Inputs | Category, sub-type, weekday and hour of the report |
| Data | NYC 311 Service Requests, downloaded {manifest["downloaded"]} |
| Test period | {SPLITS["test"][0]} to {SPLITS["test"][1]}, {test["data"]["rows"]:,} complaints |
| Test MAE | {test["all"]["estimate"][estimate]["mae"]:.2f} days, with times capped at 60 |
| Test PR-AUC | {test["all"]["risk"][risk]["pr_auc"]:.3f}; random guessing gives {test["all"]["risk"][risk]["delayed_share"]:.3f} |

**Use:** helps an admin see which complaints may be slow. It never sets a priority or a deadline.

**Do not use it** to judge officers, to promise citizens a date, or as evidence about any city other than New York.

## Limits

- Delay risk is weak. High is right {percent(top["precision"])} of the time and finds {percent(top["recall"])} of delayed complaints. A lookup by sub-type and weekday does almost as well.
- It has never been used in real work. Nothing shows that it makes repairs faster.
- Trained on New York City. No accuracy is claimed for Ahmedabad.
- "Closed" in New York does not always mean repaired.
- It cannot tell 70 days from 300: both count as 60.
- The test covers autumn and early winter only.
- New York publishes the latest category of a complaint, not the original. If staff corrected it later, the model saw the corrected value.
- Delay risk is not the chance of missing a SmartCity deadline.
- Public property and Other have no matching data, so they get no estimate.

Full results: [report.md](report.md).
"""
    (REPORTS / "model_card.md").write_text(text, encoding="utf-8", newline="\n")
