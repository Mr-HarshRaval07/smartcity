"""Turn the downloaded files into clean rows, one set at a time."""

import json
from datetime import timedelta

import pandas as pd

from download import DATA, FIELDS, MANIFEST, checksum
from rules import APP_INPUTS, OFFLINE_INPUTS, SPLITS, SUB_TYPES, WINDOW_DAYS

OUTCOMES = ["within window", "closed later", "no closing date", "impossible date"]


def read_raw(split):
    """Read one set, refusing files that differ from the recorded checksums."""
    first, last = SPLITS[split]
    files = json.loads(MANIFEST.read_text())["files"]
    names = [name for name in sorted(files) if f"{first:%Y-%m}" <= name[:7] <= f"{last:%Y-%m}"]
    parts = []
    for name in names:
        if checksum(DATA / name) != files[name]["sha256"]:
            raise ValueError(f"{name} has changed since it was downloaded.")
        parts.append(pd.read_csv(DATA / name, dtype=str, usecols=FIELDS))
    return pd.concat(parts, ignore_index=True)


def clean(raw, split):
    """Keep every matched complaint. Nothing is dropped for being unresolved or slow."""
    if raw["unique_key"].duplicated().any():
        raise ValueError("The same complaint appears twice.")
    codes = (raw["complaint_type"] + ": " + raw["descriptor"]).map(SUB_TYPES)
    rows = raw[codes.notna()].copy()
    codes = codes.dropna()
    created = pd.to_datetime(rows["created_date"])
    closed = pd.to_datetime(rows["closed_date"])

    first, last = SPLITS[split]
    if created.min().date() < first or created.max().date() > last:
        raise ValueError(f"The {split} set has complaints from outside its dates.")

    # A closing date before the opening date is not a real closure, so it counts as unresolved.
    impossible = closed < created
    days = (closed - created) / timedelta(days=1)
    outcome = pd.Series("within window", index=rows.index)
    outcome[days > WINDOW_DAYS] = "closed later"
    outcome[closed.isna()] = "no closing date"
    outcome[impossible] = "impossible date"

    return pd.DataFrame(
        {
            "category": [category for category, _ in codes],
            "sub_type": [sub_type for _, sub_type in codes],
            "weekday": created.dt.day_of_week.to_numpy(),
            "hour": created.dt.hour.to_numpy(),
            "month": created.dt.month.to_numpy(),
            "borough": rows["borough"].fillna("Unspecified").to_numpy(),
            "channel": rows["open_data_channel_type"].fillna("UNKNOWN").to_numpy(),
            "days": days.mask(impossible).fillna(WINDOW_DAYS).clip(upper=WINDOW_DAYS).to_numpy(),
            "outcome": outcome.to_numpy(),
            "same_instant": (days == 0).to_numpy(),
            "closed_on": closed.dt.date.to_numpy(),
        }
    )


def load(split):
    return clean(read_raw(split), split)


def inputs(rows, names=APP_INPUTS):
    """The only way rows reach a model. Refuses anything the ML plan does not allow."""
    forbidden = set(names) - set(OFFLINE_INPUTS)
    if forbidden:
        raise ValueError(f"Not allowed as model inputs: {sorted(forbidden)}")
    return rows[list(names)]
