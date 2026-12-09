"""Build the offline explorer bundle from the study's published paragraph matches."""

import csv
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
CHANGE_TYPES = ("edited", "added", "removed", "partial_current", "partial_prior")
FIELDS = ("status", "overlap_in_opposite_paragraphs", "prior_paragraph",
          "prior_first_line", "prior_last_line", "prior_text", "current_paragraph",
          "current_first_line", "current_last_line", "current_text")


def build(root):
    evidence = root / "evidence"
    with (evidence / "filing_forecasts.csv").open(newline="", encoding="utf-8") as source:
        accessions = {r["accession"] for r in csv.DictReader(source)}
    with (evidence / "filing_text_features.csv").open(newline="", encoding="utf-8") as source:
        features = {r["accession"]: r for r in csv.DictReader(source) if r["accession"] in accessions}
    pairs = {(features[a]["prior_accession"], a): [] for a in accessions}
    with (root / "data/paragraph_matches.csv").open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            pair = row["prior_accession"], row["accession"]
            if pair in pairs and row["status"] in CHANGE_TYPES:
                pairs[pair].append({key: row[key] for key in FIELDS})
    with TemporaryDirectory(dir=evidence) as temp:
        bundle = Path(temp) / "explorer_passages.zip"
        with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as output:
            for (prior, current), rows in sorted(pairs.items()):
                counts = Counter(r["status"] for r in rows)
                if any(counts[s] != int(features[current][s + "_count"]) for s in CHANGE_TYPES):
                    raise ValueError(f"{current}: saved change counts differ from the study")
                output.writestr(f"{prior}_{current}.json", json.dumps(rows, ensure_ascii=False))
        bundle.replace(evidence / bundle.name)
    print(f"Packaged {sum(map(len, pairs.values())):,} changed passages for {len(pairs)} filing pairs.")


if __name__ == "__main__":
    build(ROOT)
