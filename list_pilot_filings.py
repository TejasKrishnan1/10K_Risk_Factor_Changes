"""List original 10-Ks for the pilot or expanded study using SEC submissions metadata."""

import argparse
import csv
import json
import os
import time
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "pilot_filings_2023_2024.csv"
HISTORY = ROOT / "pilot_filings_2016_2024.csv"
COVERAGE = ROOT / "evidence" / "pilot_history_coverage.csv"
EASTERN = ZoneInfo("America/New_York")
COLUMNS = ("ticker", "cik", "report_date", "filing_date", "accepted_at", "accession", "source_url")
COVERAGE_COLUMNS = ("ticker", "cik", "in_range_count", "first_accession", "prior_accession", "prior_status")


def fetch_submissions(filename, contact):
    time.sleep(0.5)
    url = f"https://data.sec.gov/submissions/{filename}"
    request = Request(url, headers={"User-Agent": contact})
    with urlopen(request, timeout=40) as response:
        return json.load(response)


def original_filings(block, ticker, cik):
    for i, form in enumerate(block["form"]):
        if form != "10-K":
            continue
        timestamp = block["acceptanceDateTime"][i]
        accepted = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if accepted.tzinfo is None:
            raise ValueError(f"SEC acceptance time has no offset: {timestamp}")
        accession = block["accessionNumber"][i]
        directory = accession.replace("-", "")
        document = block["primaryDocument"][i]
        yield {
            "ticker": ticker,
            "cik": cik,
            "report_date": block["reportDate"][i],
            "filing_date": block["filingDate"][i],
            "accepted_at": accepted.astimezone(EASTERN).isoformat(),
            "accession": accession,
            "source_url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{directory}/{document}",
        }


def list_filings(ticker, cik, contact, historical=False):
    filings = fetch_submissions(f"CIK{cik:010d}.json", contact)["filings"]
    by_accession = {row["accession"]: row for row in original_filings(filings["recent"], ticker, cik)}
    for part in filings["files"]:
        # Historical mode searches all partitions so it can find a prior report across gaps.
        if historical or part["filingTo"][:4] >= "2023":
            archive = fetch_submissions(part["name"], contact)
            for row in original_filings(archive, ticker, cik):
                by_accession.setdefault(row["accession"], row)

    return [row for row in by_accession.values()
            if row["accepted_at"][:4] <= "2024" and (historical or row["accepted_at"][:4] >= "2023")]


def select_history(ticker, cik, filings):
    selected = [row for row in filings if row["accepted_at"][:4] >= "2016"]
    first = min(selected, key=lambda r: (datetime.fromisoformat(r["accepted_at"]), r["accession"]), default=None)
    prior = None
    status = "no_in_range_filings"
    if first:
        earlier = (r for r in filings
                   if r["accepted_at"][:4] < "2016" and r["report_date"] < first["report_date"])
        prior = max(earlier, key=lambda r: (r["report_date"], r["accepted_at"], r["accession"]), default=None)
        status = "missing_predecessor"
        if prior:
            gap = date.fromisoformat(first["report_date"]) - date.fromisoformat(prior["report_date"])
            status = "found" if 350 <= gap.days <= 380 else "nonannual_gap"

    coverage = (ticker, cik, len(selected), first["accession"] if first else "",
                prior["accession"] if prior else "", status)
    if prior:
        selected.append(prior)
    return selected, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", action="store_true",
                        help="list 2016–2024 filings and each company's preceding original 10-K")
    parser.add_argument("--study", action="store_true",
                        help="run the historical lookup for study_companies.csv")
    args = parser.parse_args()
    historical = args.historical or args.study
    companies = ROOT / ("study_companies.csv" if args.study else "pilot_companies.csv")
    coverage_path = ROOT / "evidence/study_history_coverage.csv" if args.study else COVERAGE
    contact = os.environ.get("SEC_USER_AGENT") or input("Enter your name and email for the SEC request: ")
    if "@" not in contact:
        raise SystemExit("Please include a contact email for SEC requests.")

    rows = []
    coverage = []
    with companies.open(encoding="utf-8", newline="") as source:
        for company in csv.DictReader(source):
            ticker = company["ticker"]
            try:
                cik = int(company["cik"])
                found = list_filings(ticker, cik, contact.strip(), historical)
                if historical:
                    found, summary = select_history(ticker, cik, found)
                    coverage.append(summary)
                if any(r["source_url"].endswith("/") for r in found):
                    raise ValueError("a selected filing has no primary document")
            except (URLError, TimeoutError, ValueError, KeyError, IndexError) as error:
                raise SystemExit(f"Could not list filings for {ticker}: {error}") from error
            print(f"{ticker}: {len(found)} original 10-Ks")
            rows.extend(found)

    rows.sort(key=lambda row: (row["ticker"], row["report_date"], row["accession"]))
    target = HISTORY if historical else OUTPUT
    if args.study:
        target = ROOT / "study_filings_2016_2024.csv"
    with TemporaryDirectory(dir=ROOT) as temp:
        path = Path(temp) / target.name
        with path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        if historical:
            audit = Path(temp) / coverage_path.name
            with audit.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output, lineterminator="\n")
                writer.writerow(COVERAGE_COLUMNS)
                writer.writerows(sorted(coverage))
            coverage_path.parent.mkdir(exist_ok=True)
            audit.replace(coverage_path)
        path.replace(target)
    print(f"Saved {len(rows)} filings to {target.name}")


if __name__ == "__main__":
    main()
