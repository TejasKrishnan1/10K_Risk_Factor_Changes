"""Read the filing list shared by collection, extraction and loading."""

import argparse
import csv
import re
from pathlib import Path

DEFAULT = Path(__file__).resolve().with_name("pilot_filings.csv")
FIELDS = {"ticker", "cik", "report_date", "filing_date", "accepted_at", "accession", "source_url"}


def manifest_argument(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--manifest", type=Path, default=DEFAULT,
                        help="filing CSV to process (default: pilot_filings.csv)")
    return parser.parse_args().manifest


def read_manifest(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = FIELDS.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing columns {', '.join(sorted(missing))}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"{path}: no filings")
    for row in rows:
        if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", row["accession"] or ""):
            raise ValueError(f"{path}: invalid SEC accession {row['accession']!r}")
    return rows
