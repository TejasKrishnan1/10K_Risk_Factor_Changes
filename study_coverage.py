"""Screen the expanded manifest before loading original 10-K risk sections."""

import csv
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from extract import extract_item_1a, save_section
from list_pilot_filings import COLUMNS
from manifest import read_manifest

ROOT = Path(__file__).resolve().parent


def write_rows(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    filings = read_manifest(ROOT / "study_filings_2016_2024.csv")
    with (ROOT / "study_companies.csv").open(newline="", encoding="utf-8") as source:
        coverage = {
            row["cik"]: dict(ticker=row["ticker"], cik=row["cik"], filings=0,
                             usable_sections=0, excluded=0, annual_pairs=0)
            for row in csv.DictReader(source)
        }

    sections = ROOT / "data/sections"
    sections.mkdir(parents=True, exist_ok=True)
    eligible = []
    exclusions = []
    previous = {}
    for row in sorted(filings, key=lambda r: (r["cik"], r["report_date"], r["accepted_at"], r["accession"])):
        cik = row["cik"]
        counts = coverage[cik]
        counts["filings"] += 1
        raw = ROOT / "data/raw" / (row["accession"] + ".html")
        section = extract_item_1a(raw.read_text(encoding="utf-8"))
        words = len(section.split())
        if words < 1500:
            reason = "missing_item_1a" if not words else "review_short"
            exclusions.append(dict(ticker=row["ticker"], accession=row["accession"],
                                   report_date=row["report_date"], words=words, reason=reason))
            counts["excluded"] += 1
            previous.pop(cik, None)
            continue

        save_section(sections / (row["accession"] + ".txt"), section)
        eligible.append(row)
        counts["usable_sections"] += 1
        period = date.fromisoformat(row["report_date"])
        if cik in previous and 350 <= (period - previous[cik]).days <= 380:
            counts["annual_pairs"] += 1
        previous[cik] = period

    # Finish the entire screen before replacing any published results.
    with TemporaryDirectory(dir=ROOT) as directory:
        temp = Path(directory)
        usable = temp / "study_usable_filings.csv"
        issues = temp / "study_exclusions.csv"
        summary = temp / "study_coverage.csv"
        write_rows(usable, COLUMNS, eligible)
        write_rows(issues, ("ticker", "accession", "report_date", "words", "reason"), exclusions)
        write_rows(summary, ("ticker", "cik", "filings", "usable_sections", "excluded", "annual_pairs"),
                   sorted(coverage.values(), key=lambda r: r["ticker"]))
        usable.replace(ROOT / "data" / usable.name)
        issues.replace(ROOT / "evidence" / issues.name)
        summary.replace(ROOT / "evidence" / summary.name)
    print(f"{len(eligible)} usable sections, {len(exclusions)} exclusions")


if __name__ == "__main__":
    main()
