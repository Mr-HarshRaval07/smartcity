"""Download the NYC 311 complaints named in the ML plan, one file for each month.

    python download.py              download what is missing, and check every file
    python download.py --new-data   accept data that differs, and record its checksums

manifest.json is committed. It has the checksum of every file behind the reported results,
so anyone can prove that they have the same data. The data itself is not committed.
"""

import calendar
import csv
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from rules import NYC_TYPES, SPLITS, WINDOW_DAYS

URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.csv"
DATA = Path(__file__).parent / "data"
MANIFEST = Path(__file__).parent / "manifest.json"
PAGE = 50_000
FIELDS = [
    "unique_key",
    "created_date",
    "closed_date",
    "status",
    "complaint_type",
    "descriptor",
    "borough",
    "open_data_channel_type",
]


def months():
    for first, last in SPLITS.values():
        day = first
        while day <= last:
            end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
            yield day, min(end, last)
            day = end + timedelta(days=1)


def fetch(params):
    url = f"{URL}?{urllib.parse.urlencode(params)}"
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return response.read().decode()
        except (urllib.error.URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(5 * 2**attempt)


def download_month(first, last, path):
    types = ",".join(f"'{name}'" for name in NYC_TYPES)
    after = last + timedelta(days=1)
    where = (
        f"created_date >= '{first}T00:00:00' AND created_date < '{after}T00:00:00' "
        f"AND complaint_type in ({types})"
    )
    rows = []
    while True:
        text = fetch(
            {
                "$select": ",".join(FIELDS),
                "$where": where,
                "$order": "unique_key",
                "$limit": PAGE,
                "$offset": len(rows),
            }
        )
        page = list(csv.reader(io.StringIO(text)))
        if page[0] != FIELDS:
            raise ValueError(f"Unexpected columns: {page[0]}")
        rows += page[1:]
        if len(page) - 1 < PAGE:
            break
    expected = int(fetch({"$select": "count(*) as n", "$where": where}).split('"')[3])
    if len(rows) != expected:
        raise ValueError(f"{first:%Y-%m}: downloaded {len(rows)} rows, the site has {expected}.")
    temporary = path.with_suffix(".part")
    with temporary.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows(rows)
    temporary.replace(path)
    return len(rows)


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(new_data=False):
    last_day = max(last for _, last in SPLITS.values())
    if date.today() - last_day < timedelta(days=WINDOW_DAYS + 1):
        raise SystemExit("The last complaints have not had their full window yet.")
    DATA.mkdir(exist_ok=True)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"files": {}}
    different = []
    for first, last in months():
        path = DATA / f"{first:%Y-%m}.csv"
        recorded = manifest["files"].get(path.name)
        if not path.exists():
            print(path.name, download_month(first, last, path), "rows", flush=True)
        found = checksum(path)
        if recorded and recorded["sha256"] == found:
            continue
        if recorded and not new_data:
            different.append(path.name)
            continue
        with path.open(encoding="utf-8", newline="") as file:
            count = sum(1 for _ in csv.reader(file)) - 1
        manifest["files"][path.name] = {"rows": count, "sha256": found}
        manifest["downloaded"] = datetime.now(UTC).date().isoformat()
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", newline="\n")
    if different:
        raise SystemExit(
            f"Different from the data behind the reported results: {', '.join(different)}. "
            "New York may have updated its records. Use --new-data to train on them anyway."
        )
    print(f"All {len(manifest['files'])} files match manifest.json.")


if __name__ == "__main__":
    main(new_data="--new-data" in sys.argv[1:])
