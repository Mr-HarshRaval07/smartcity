"""Every rule from docs/ML_PLAN.md that must be fixed before results are seen."""

from datetime import date, timedelta

WINDOW_DAYS = 60

# First and last filing day of each set, inclusive.
SPLITS = {
    "train": (date(2024, 1, 1), date(2024, 12, 30)),
    "validation": (date(2025, 3, 1), date(2025, 6, 30)),
    "test": (date(2025, 9, 1), date(2025, 12, 31)),
}

# NYC "complaint type: descriptor" -> (SmartCity category, sub-type).
# A backend test checks that the app uses the same codes.
SUB_TYPES = {
    "Street Condition: Pothole": ("road", "pothole"),
    "Street Condition: Cave-in": ("road", "cave-in"),
    "Street Condition: Failed Street Repair": ("road", "failed-repair"),
    "Street Condition: Rough, Pitted or Cracked Roads": ("road", "cracked-road"),
    "Dirty Condition: Trash": ("garbage", "dirty-street"),
    "Missed Collection: Trash": ("garbage", "missed-collection"),
    "Illegal Dumping: Removal Request": ("garbage", "dumped-waste"),
    "Illegal Dumping: Chronic Dumping": ("garbage", "repeat-dumping"),
    "Street Light Condition: Street Light Out": ("streetlight", "light-out"),
    "Street Light Condition: Multiple Street Lights Out": ("streetlight", "lights-out"),
    "Street Light Condition: Lamppost Damaged": ("streetlight", "lamppost-damaged"),
    "Water System: Leak (Use Comments) (WA2)": ("water-leakage", "leak"),
    "Water System: Possible Water Main Break (Use Comments) (WA1)": (
        "water-leakage",
        "main-break",
    ),
    "Water System: Hydrant Running (WC3)": ("water-leakage", "hydrant-running"),
    "Water System: Hydrant Running Full (WA4)": ("water-leakage", "hydrant-running-full"),
    "Water System: Hydrant Leaking (WC1)": ("water-leakage", "hydrant-leaking"),
    "Sewer: Sewer Backup (Use Comments) (SA)": ("drainage", "sewer-backup"),
    "Sewer: Catch Basin Clogged/Flooding (Use Comments) (SC)": ("drainage", "drain-blocked"),
    "Sewer: Street Flooding (SJ)": ("drainage", "street-flooding"),
    "Sewer: Manhole Overflow (Use Comments) (SA1)": ("drainage", "manhole-overflow"),
    "Traffic Signal Condition: Controller": ("traffic-signal", "signal-controller"),
    "Traffic Signal Condition: Veh Signal Lamp": ("traffic-signal", "signal-lamp"),
    "Traffic Signal Condition: Pedestrian Signal": ("traffic-signal", "pedestrian-signal"),
    "Damaged Tree: Branch Cracked and Will Fall": ("tree", "branch-cracked"),
    "Damaged Tree: Branch or Limb Has Fallen Down": ("tree", "branch-fallen"),
    "Damaged Tree: Entire Tree Has Fallen Down": ("tree", "tree-fallen"),
    "Damaged Tree: Tree Alive - in Poor Condition": ("tree", "tree-poor-condition"),
    "Damaged Tree: Tree Leaning/Uprooted": ("tree", "tree-leaning"),
    "Damaged Tree: Tree Trunk Split": ("tree", "trunk-split"),
}
NYC_TYPES = sorted({name.split(": ")[0] for name in SUB_TYPES})

# The only fields the app's model may use.
APP_INPUTS = ["category", "sub_type", "weekday", "hour"]
# Compared offline to see what the app gives up. Never deployed.
OFFLINE_INPUTS = [*APP_INPUTS, "month", "borough", "channel"]

# A complex model must cut validation MAE by this share to replace the best median.
MIN_IMPROVEMENT = 0.05

DELAY_PERCENTILE = 0.80
MIN_THRESHOLD, MAX_THRESHOLD = 1, WINDOW_DAYS

# High risk: the lowest cut-off with this precision on at least this many validation rows.
HIGH_PRECISION = 0.50
HIGH_MIN_ROWS = 500
# Probabilities are shown only if the average gap between predicted and real is this small.
MAX_CALIBRATION_ERROR = 0.05

SEED = 311
TUNING_ROWS = 60_000


def check_windows(splits=SPLITS, window=WINDOW_DAYS):
    """No outcome window may reach the first day of the next set."""
    ordered = list(splits.values())
    for (_, last), (next_first, _) in zip(ordered, ordered[1:], strict=False):
        # A complaint filed late on the last day is followed into day last + window.
        if last + timedelta(days=window) >= next_first:
            raise ValueError(f"Outcomes from {last} reach into the set starting {next_first}.")
