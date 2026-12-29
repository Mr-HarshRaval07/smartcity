"""Reads the model file made by ml/evaluate.py.

This module knows nothing about complaints. It takes a sub-type and a time and returns
numbers, so it has no way to change a priority or a deadline.
"""

import hashlib
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from django.utils import timezone

FOLDER = Path(__file__).parent / "model"
log = logging.getLogger(__name__)


class Estimate(NamedTuple):
    estimated_days: float
    risk_probability: float
    risk_level: str
    inputs: dict
    model_version: str


@lru_cache(maxsize=1)
def load():
    """Return (table, metadata), or None if the files are missing or have been altered."""
    try:
        content = (FOLDER / "model.json").read_bytes()
        metadata = json.loads((FOLDER / "metadata.json").read_text(encoding="utf-8"))
        if hashlib.sha256(content).hexdigest() != metadata["sha256"]:
            raise ValueError("The model file does not match its checksum.")
        return json.loads(content), metadata
    except (OSError, ValueError, KeyError):
        log.exception("The prediction model could not be loaded.")
        return None


def estimate(sub_type, reported_at):
    """Return an Estimate, or None if there is no model or no matching data."""
    loaded = load()
    if loaded is None or sub_type not in loaded[0]:
        return None
    table, metadata = loaded
    row = table[sub_type]
    local = timezone.localtime(reported_at)  # India time, as the ML plan requires.
    position = local.weekday() * 24 + local.hour
    probability = row["risk"][position]
    cutoffs = metadata["cutoffs"]
    level = "LOW"
    if probability >= cutoffs["medium"]:
        level = "MEDIUM"
    if "high" in cutoffs and probability >= cutoffs["high"]:
        level = "HIGH"
    return Estimate(
        estimated_days=row["days"][position],
        risk_probability=probability,
        risk_level=level,
        inputs={
            "category": row["category"],
            "sub_type": sub_type,
            "weekday": local.weekday(),
            "hour": local.hour,
        },
        model_version=metadata["version"],
    )
