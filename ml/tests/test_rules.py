import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import download
import models as m
import prepare
import train
from download import FIELDS, months
from rules import APP_INPUTS, SPLITS, SUB_TYPES, check_windows
from train import choose_cutoffs, choose_estimate


def raw(**changes):
    row = {
        "unique_key": "1",
        "created_date": "2024-06-03T14:30:00.000",
        "closed_date": "2024-06-05T14:30:00.000",
        "status": "Closed",
        "complaint_type": "Damaged Tree",
        "descriptor": "Tree Trunk Split",
        "borough": "QUEENS",
        "open_data_channel_type": "PHONE",
    }
    return {**row, **changes}


def cleaned(*rows):
    rows = [{**row, "unique_key": str(number)} for number, row in enumerate(rows)]
    return prepare.clean(pd.DataFrame(rows, columns=FIELDS), "train")


def test_unresolved_complaints_are_kept_as_60_days():
    rows = cleaned(
        raw(),
        raw(closed_date=None, status="Open"),
        raw(closed_date="2024-09-30T00:00:00.000"),
        raw(closed_date="2024-06-01T00:00:00.000", status="Pending"),
        raw(closed_date="2024-06-03T14:30:00.000"),
    )
    assert rows["days"].tolist() == [2, 60, 60, 60, 0]
    assert rows["outcome"].tolist() == [
        "within window",
        "no closing date",
        "closed later",
        "impossible date",
        "within window",
    ]
    assert rows["same_instant"].tolist() == [False, False, False, False, True]


def test_only_unmatched_sub_types_are_left_out():
    assert len(cleaned(raw(), raw(descriptor="Something new"))) == 1


def test_complaints_outside_the_set_are_refused():
    with pytest.raises(ValueError, match="outside its dates"):
        cleaned(raw(created_date="2024-12-31T00:00:00.000", closed_date=None))


def test_weekday_and_hour_are_new_york_local_time():
    row = cleaned(raw()).iloc[0]
    assert (row["weekday"], row["hour"]) == (0, 14)


def test_no_outcome_reaches_into_the_next_set():
    check_windows()
    late = {**SPLITS, "train": (date(2024, 1, 1), date(2024, 12, 31))}
    with pytest.raises(ValueError, match="reach into"):
        check_windows(late)


def test_downloads_cover_exactly_the_three_sets():
    parts = list(months())
    assert len(parts) == 12 + 4 + 4
    assert parts[0] == (date(2024, 1, 1), date(2024, 1, 31))
    assert parts[11] == (date(2024, 12, 1), date(2024, 12, 30))


@pytest.mark.parametrize("field", ["days", "outcome", "same_instant", "closed_on", "status"])
def test_only_allowed_fields_reach_a_model(field):
    rows = cleaned(raw())
    assert list(prepare.inputs(rows).columns) == APP_INPUTS
    with pytest.raises(ValueError, match="Not allowed"):
        prepare.inputs(rows, [*APP_INPUTS, field])


def test_sixty_days_is_delayed_when_the_threshold_is_sixty():
    rows = pd.DataFrame({"category": ["tree"] * 5, "days": [1, 60, 60, 60, 60.0]})
    thresholds = m.delay_thresholds(rows)
    assert thresholds == {"tree": 60}
    assert m.is_delayed(rows, thresholds).tolist() == [False, True, True, True, True]


def test_a_threshold_is_at_least_one_day():
    rows = pd.DataFrame({"category": ["traffic-signal"] * 6, "days": [0.1, 0.1, 0.2, 0.2, 0.3, 9]})
    assert m.delay_thresholds(rows) == {"traffic-signal": 1}


def test_a_complex_model_needs_a_five_percent_gain():
    simple = {"category median": 10.0, "category + sub-type median": 8.0}
    assert choose_estimate({**simple, "xgboost": 7.61}) == "category + sub-type median"
    assert choose_estimate({**simple, "xgboost": 7.6}) == "xgboost"


def test_lookup_table_uses_training_values_and_a_fallback():
    train = pd.DataFrame({"category": ["a", "a", "a", "b"]})
    model = m.GroupValue(["category"], "median").fit(train, [1, 2, 9, 5])
    assert model.predict(pd.DataFrame({"category": ["b", "a", "new"]})).tolist() == [5, 2, 3.5]


def test_cutoffs_when_high_precision_is_reachable_and_when_it_is_not():
    probability = np.repeat([0.1, 0.4, 0.8], 1000)
    delayed = np.concatenate(
        [np.zeros(1000), np.tile([1, 0, 0, 0], 250), np.tile([1, 1, 1, 0], 250)]
    )
    assert choose_cutoffs(delayed == 1, probability) == {"medium": 0.333, "high": 0.4}
    assert choose_cutoffs(delayed == 5, probability) == {"medium": 0.0}


def test_codes_are_unique():
    assert len({sub_type for _, sub_type in SUB_TYPES.values()}) == len(SUB_TYPES) == 29


def test_the_recorded_checksums_cover_every_month():
    files = json.loads(download.MANIFEST.read_text())["files"]
    assert set(files) == {f"{first:%Y-%m}.csv" for first, _ in months()}
    assert all(len(item["sha256"]) == 64 for item in files.values())


@pytest.fixture
def small_download(tmp_path, monkeypatch):
    """Two short files in place of the real ones, already recorded."""
    monkeypatch.setattr(download, "DATA", tmp_path / "data")
    monkeypatch.setattr(prepare, "DATA", tmp_path / "data")
    monkeypatch.setattr(download, "MANIFEST", tmp_path / "manifest.json")
    monkeypatch.setattr(prepare, "MANIFEST", tmp_path / "manifest.json")
    dates = [(date(2024, 1, 1), date(2024, 1, 31)), (date(2024, 2, 1), date(2024, 2, 29))]
    monkeypatch.setattr(download, "months", lambda: iter(dates))

    def fake_month(first, last, path):
        path.write_text(",".join(FIELDS) + "\n" + ",".join(["x"] * len(FIELDS)) + "\n")
        return 1

    monkeypatch.setattr(download, "download_month", fake_month)
    download.main()
    return tmp_path


def test_changed_data_is_refused_and_the_record_is_kept(small_download):
    changed = small_download / "data" / "2024-02.csv"
    record = (small_download / "manifest.json").read_text()
    download.main()  # Unchanged files pass.
    assert len(prepare.read_raw("train")) == 2

    changed.write_text(changed.read_text().replace("x", "y", 1))
    with pytest.raises(SystemExit, match=r"2024-02\.csv"):
        download.main()
    with pytest.raises(ValueError, match="has changed"):
        prepare.read_raw("train")
    assert (small_download / "manifest.json").read_text() == record

    download.main(new_data=True)
    assert (small_download / "manifest.json").read_text() != record
    assert len(prepare.read_raw("train")) == 2


def test_a_missing_file_is_downloaded_again_and_checked(small_download):
    record = (small_download / "manifest.json").read_text()
    (small_download / "data" / "2024-01.csv").unlink()
    download.main()
    assert (small_download / "manifest.json").read_text() == record


def test_training_never_reads_the_test_set():
    """A plain check of the source, because one careless line would undo the whole split."""
    source = Path(train.__file__).read_text(encoding="utf-8")
    assert re.findall(r"load\((.*?)\)", source) == ['"train"', '"validation"']
