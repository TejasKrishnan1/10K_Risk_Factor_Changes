"""Download the annual reports listed in pilot_filings.csv using Python 3."""

import csv
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"


def collect(contact):
    RAW.mkdir(parents=True, exist_ok=True)

    with (ROOT / "pilot_filings.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            path = RAW / f"{row['accession']}.html"
            label = f"{row['ticker']} {row['report_date']}"

            if path.is_file() and path.stat().st_size > 0:
                print(f"Already saved: {label}")
                continue

            request = Request(row["source_url"], headers={"User-Agent": contact})
            time.sleep(0.5)

            try:
                with urlopen(request, timeout=40) as response:
                    html = response.read()

                # Each pilot report contains this inline XBRL reporting-period field.
                if b"dei:documentperiodenddate" not in html.lower():
                    raise ValueError("Response is missing the expected filing metadata")
            except (URLError, TimeoutError, ValueError) as error:
                raise SystemExit(f"Could not download {label}: {error}") from error

            # Give the file its final name only after the download succeeds.
            with NamedTemporaryFile(dir=RAW, delete=False) as temp:
                temp.write(html)
            Path(temp.name).replace(path)

            print(f"Saved {label} to data/raw/{path.name}")


if __name__ == "__main__":
    contact = input("Enter your name and email for the SEC request: ").strip()
    if not contact or "@" not in contact:
        sys.exit("Please include your name and email.")
    collect(contact)