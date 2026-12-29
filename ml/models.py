"""The models compared in the ML plan, and the measures used to compare them."""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBClassifier, XGBRegressor

from rules import DELAY_PERCENTILE, MAX_THRESHOLD, MIN_THRESHOLD, SEED

TEXT_INPUTS = {"category", "sub_type", "borough", "channel"}


class GroupValue:
    """A lookup table: one value for each group, learned from training rows."""

    def __init__(self, keys, statistic):
        self.keys = keys
        self.statistic = statistic

    def fit(self, rows, target):
        values = pd.Series(np.asarray(target), index=rows.index)
        self.table = values.groupby([rows[key] for key in self.keys]).agg(self.statistic)
        self.fallback = values.agg(self.statistic)
        return self

    def predict(self, rows):
        index = pd.MultiIndex.from_frame(rows[self.keys])
        if len(self.keys) == 1:
            index = rows[self.keys[0]]
        return self.table.reindex(index).fillna(self.fallback).to_numpy()


def _pipeline(model, names):
    encoder = ColumnTransformer(
        [("text", OneHotEncoder(handle_unknown="ignore"), [n for n in names if n in TEXT_INPUTS])],
        remainder="passthrough",
        sparse_threshold=0,
    )
    return make_pipeline(encoder, model)


# Both estimators minimise absolute error, the measure they are judged by.
def forest_estimate(names, **settings):
    model = RandomForestRegressor(
        n_estimators=100,
        criterion="absolute_error",
        max_samples=0.3,
        n_jobs=-1,
        random_state=SEED,
        **settings,
    )
    return _pipeline(model, names)


def boosted_estimate(names, **settings):
    model = XGBRegressor(objective="reg:absoluteerror", n_jobs=-1, random_state=SEED, **settings)
    return _pipeline(model, names)


def forest_risk(names, **settings):
    model = RandomForestClassifier(
        n_estimators=200, max_samples=0.3, n_jobs=-1, random_state=SEED, **settings
    )
    return _pipeline(model, names)


def boosted_risk(names, **settings):
    model = XGBClassifier(objective="binary:logistic", n_jobs=-1, random_state=SEED, **settings)
    return _pipeline(model, names)


FOREST_GRID = [{"min_samples_leaf": leaf} for leaf in (20, 100, 300)]
BOOSTED_GRID = [
    {"max_depth": depth, "n_estimators": trees, "learning_rate": 0.1}
    for depth in (3, 6)
    for trees in (100, 300)
]


def estimate_days(model, rows):
    return np.clip(model.predict(rows), 0, MAX_THRESHOLD)


def risk_of(model, rows):
    if hasattr(model, "predict_proba"):
        return model.predict_proba(rows)[:, 1].astype(float)
    return model.predict(rows)


def delay_thresholds(rows):
    """Each category's 80th percentile in the training data, kept between 1 and 60 days."""
    values = rows.groupby("category")["days"].quantile(DELAY_PERCENTILE)
    return values.clip(MIN_THRESHOLD, MAX_THRESHOLD).to_dict()


def is_delayed(rows, thresholds):
    """Equal counts as delayed: unresolved complaints are recorded as exactly 60."""
    return (rows["days"] >= rows["category"].map(thresholds)).to_numpy()


def estimate_scores(rows, predicted):
    error = np.abs(predicted - rows["days"].to_numpy())
    by_category = pd.Series(error).groupby(rows["category"].to_numpy()).agg(["mean", "median"])
    return {
        "mae": round(float(error.mean()), 4),
        "median_error": round(float(np.median(error)), 4),
        "by_category": {
            name: {"mae": round(row["mean"], 4), "median_error": round(row["median"], 4)}
            for name, row in by_category.iterrows()
        },
    }


def risk_scores(delayed, probability, cutoffs):
    scores = {
        "pr_auc": round(float(average_precision_score(delayed, probability)), 4),
        "delayed_share": round(float(delayed.mean()), 4),
    }
    for level, cutoff in cutoffs.items():
        flagged = probability >= cutoff
        hits = int((flagged & delayed).sum())
        scores[level] = {
            "flagged": int(flagged.sum()),
            "precision": round(hits / int(flagged.sum()), 4) if flagged.any() else None,
            "recall": round(hits / int(delayed.sum()), 4),
        }
    return scores


def calibration(delayed, probability, bins=10):
    """Average gap between predicted and real shares, weighted by rows."""
    group = np.minimum((probability * bins).astype(int), bins - 1)
    table = pd.DataFrame({"bin": group, "predicted": probability, "actual": delayed})
    table = table.groupby("bin").agg(
        rows=("actual", "size"), predicted=("predicted", "mean"), actual=("actual", "mean")
    )
    gap = (table["predicted"] - table["actual"]).abs()
    error = float((gap * table["rows"]).sum() / table["rows"].sum())
    return round(error, 4), table.round(4).reset_index(drop=True).to_dict("records")


def importance(score, rows, repeats=5):
    """How much worse the score gets when one input is shuffled."""
    random = np.random.default_rng(SEED)
    base = score(rows)
    result = {}
    for name in rows.columns:
        losses = []
        for _ in range(repeats):
            shuffled = rows.copy()
            shuffled[name] = random.permutation(shuffled[name].to_numpy())
            losses.append(base - score(shuffled))
        result[name] = round(float(np.mean(losses)), 4)
    return dict(sorted(result.items(), key=lambda item: -item[1]))
