"""List original 10-Ks accepted in 2023 and 2024 for the pilot companies."""

import csv
import json
import os
import time
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "pilot_filings_2023_2024.csv"
EASTERN = ZoneInfo("America/New_York")
COLUMNS = ("ticker", "cik", "report_date", "filing_date", "accepted_at", "accession", "source_url")


def list_filings(ticker, cik, contact):
    url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    request = Request(url, headers={"User-Agent": contact})
    with urlopen(request, timeout=40) as response:
        filings = json.load(response)["filings"]

    # The recent list rolls forward. Report incomplete coverage if it ages out.
    if any(part["filingTo"] >= "2023-01-01" for part in filings["files"]):
        raise ValueError("archived submissions are needed to verify the full pilot period")

    recent = filings["recent"]
    rows = []
    for i, form in enumerate(recent["form"]):
        if form != "10-K":
            continue
        timestamp = recent["acceptanceDateTime"][i]
        accepted = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if accepted.tzinfo is None:
            raise ValueError(f"SEC acceptance time has no offset: {timestamp}")
        accepted = accepted.astimezone(EASTERN)
        if accepted.year not in (2023, 2024):
            continue
        accession = recent["accessionNumber"][i]
        directory = accession.replace("-", "")
        document = recent["primaryDocument"][i]
        rows.append({
            "ticker": ticker,
            "cik": cik,
            "report_date": recent["reportDate"][i],
            "filing_date": recent["filingDate"][i],
            "accepted_at": accepted.isoformat(),
            "accession": accession,
            "source_url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{directory}/{document}",
        })
    return rows


def main():
    contact = os.environ.get("SEC_USER_AGENT") or input("Enter your name and email for the SEC request: ")
    if "@" not in contact:
        raise SystemExit("Please include a contact email for SEC requests.")

    rows = []
    with (ROOT / "pilot_companies.csv").open(encoding="utf-8", newline="") as source:
        for company in csv.DictReader(source):
            ticker = company["ticker"]
            time.sleep(0.5)
            try:
                found = list_filings(ticker, int(company["cik"]), contact.strip())
            except (URLError, TimeoutError, ValueError, KeyError, IndexError) as error:
                raise SystemExit(f"Could not list filings for {ticker}: {error}") from error
            print(f"{ticker}: {len(found)} original 10-Ks")
            rows.extend(found)

    rows.sort(key=lambda row: (row["ticker"], row["report_date"], row["accession"]))
    with TemporaryDirectory(dir=ROOT) as temp:
        path = Path(temp) / OUTPUT.name
        with path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        path.replace(OUTPUT)
    print(f"Saved {len(rows)} filings to {OUTPUT.name}")


if __name__ == "__main__":
    main()
