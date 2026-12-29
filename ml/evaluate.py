"""Score the chosen models on the test set and write the report and the app's model file.

    python evaluate.py

The first run records the test results. Later runs must give the same results, so the
test set cannot be used to try something else.
"""

import hashlib
import itertools
import json
from datetime import date
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

import models as m
from download import MANIFEST
from prepare import inputs, load
from report import write_card, write_report
from rules import APP_INPUTS, SPLITS, SUB_TYPES, WINDOW_DAYS, check_windows
from train import FITTED, HERE, VALIDATION, describe

TEST = HERE / "reports" / "test.json"
APP_MODEL = HERE.parent / "backend" / "predictions" / "model"
MODEL_VERSION = "1.0"


def score(rows, fitted, chosen):
    x, delayed = inputs(rows), m.is_delayed(rows, chosen["risk"]["thresholds"])
    probability = m.risk_of(fitted["risks"][chosen["risk"]["chosen"]], x)
    return {
        "estimate": {
            name: m.estimate_scores(rows, m.estimate_days(model, x))
            for name, model in fitted["estimates"].items()
        },
        "risk": {
            name: m.risk_scores(delayed, m.risk_of(model, x), chosen["risk"]["cutoffs"])
            for name, model in fitted["risks"].items()
        },
        "calibration_error": m.calibration(delayed, probability)[0],
    }


def same(old, new):
    if isinstance(old, dict):
        return old.keys() == new.keys() and all(same(old[key], new[key]) for key in old)
    if isinstance(old, float) or isinstance(new, float):
        return old is not None and new is not None and abs(old - new) <= 0.001
    return old == new


def app_table(fitted, chosen):
    """Every possible input and its answer.

    The app has only 29 sub-types x 7 weekdays x 24 hours, so the exact answers fit in a small
    file. The web app then needs no ML library and never has to load a pickle.
    """
    grid = pd.DataFrame(
        [
            (*codes, weekday, hour)
            for codes, weekday, hour in itertools.product(SUB_TYPES.values(), range(7), range(24))
        ],
        columns=APP_INPUTS,
    )
    grid["days"] = m.estimate_days(fitted["estimates"][chosen["estimate"]["chosen"]], grid)
    grid["risk"] = m.risk_of(fitted["risks"][chosen["risk"]["chosen"]], grid[APP_INPUTS])
    return {
        # Position in each list: weekday (Monday is 0) x 24 + hour.
        sub_type: {
            "category": rows["category"].iloc[0],
            "days": [round(float(value), 2) for value in rows["days"]],
            "risk": [round(float(value), 4) for value in rows["risk"]],
        }
        for sub_type, rows in grid.groupby("sub_type")
    }


def write_app_model(fitted, chosen, test, manifest):
    APP_MODEL.mkdir(parents=True, exist_ok=True)
    model = json.dumps(app_table(fitted, chosen), sort_keys=True) + "\n"
    (APP_MODEL / "model.json").write_text(model, encoding="utf-8", newline="\n")
    metadata = {
        "version": MODEL_VERSION,
        "sha256": hashlib.sha256(model.encode()).hexdigest(),
        "estimate_model": chosen["estimate"]["chosen"],
        "risk_model": chosen["risk"]["chosen"],
        "window_days": WINDOW_DAYS,
        "thresholds": chosen["risk"]["thresholds"],
        "cutoffs": chosen["risk"]["cutoffs"],
        "show_probability": chosen["risk"]["show_probability"],
        "importance": chosen["importance"],
        "data_downloaded": manifest["downloaded"],
        "splits": {name: [str(first), str(last)] for name, (first, last) in SPLITS.items()},
        "test_mae": test["all"]["estimate"][chosen["estimate"]["chosen"]]["mae"],
        "test_pr_auc": test["all"]["risk"][chosen["risk"]["chosen"]]["pr_auc"],
        "libraries": {
            name: version(name) for name in ("numpy", "pandas", "scikit-learn", "xgboost-cpu")
        },
    }
    text = json.dumps(metadata, indent=2) + "\n"
    (APP_MODEL / "metadata.json").write_text(text, encoding="utf-8", newline="\n")


def main():
    check_windows()
    chosen = json.loads(VALIDATION.read_text(encoding="utf-8"))
    manifest = json.loads(Path(MANIFEST).read_text())
    fitted = joblib.load(FITTED)
    rows = load("test")
    result = {
        "data": describe(rows),
        "all": score(rows, fitted, chosen),
        "without_same_instant": score(rows[~rows["same_instant"]], fitted, chosen),
    }
    if TEST.exists():
        earlier = json.loads(TEST.read_text(encoding="utf-8"))
        if not same({k: v for k, v in earlier.items() if k != "scored"}, result):
            raise SystemExit("These test results differ from the recorded ones. Not overwriting.")
        result = earlier
        print("The recorded test results were repeated.")
    else:
        result["scored"] = str(date.today())
        TEST.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("Test results recorded.")
    write_app_model(fitted, chosen, result, manifest)
    write_report(chosen, result, manifest)
    write_card(chosen, result, manifest)
    best = result["all"]["estimate"][chosen["estimate"]["chosen"]]
    print(f"Test MAE {np.round(best['mae'], 2)} days")


if __name__ == "__main__":
    main()
