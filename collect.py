"""Download the annual reports listed in the selected filing CSV."""

import re
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import Request, urlopen

from manifest import DEFAULT, manifest_argument, read_manifest

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"


def filing_html(content):
    lower = content.lower()
    return b"<html" in lower and (
        b"dei:documentperiodenddate" in lower
        or re.search(rb"<type>\s*10-k\s*(?:<|$)", lower) is not None
        or (b"risk factors" in lower and re.search(rb"\bform\s+10-k\b", lower) is not None)
    )


def collect(contact, manifest=DEFAULT):
    RAW.mkdir(parents=True, exist_ok=True)

    for row in read_manifest(manifest):
        path = RAW / f"{row['accession']}.html"
        label = f"{row['ticker']} {row['report_date']}"

        if path.is_file() and filing_html(path.read_bytes()):
            print(f"Already saved: {label}")
            continue

        request = Request(row["source_url"], headers={"User-Agent": contact})
        time.sleep(0.5)

        try:
            with urlopen(request, timeout=40) as response:
                html = response.read()

            if not filing_html(html):
                raise ValueError("Response is missing the expected 10-K HTML")
        except (URLError, TimeoutError, ValueError) as error:
            raise SystemExit(f"Could not download {label}: {error}") from error

        # Give the file its final name only after the download succeeds.
        with NamedTemporaryFile(dir=RAW, delete=False) as temp:
            temp.write(html)
        Path(temp.name).replace(path)

        print(f"Saved {label} to data/raw/{path.name}")


if __name__ == "__main__":
    manifest = manifest_argument(__doc__)
    contact = input("Enter your name and email for the SEC request: ").strip()
    if not contact or "@" not in contact:
        sys.exit("Please include your name and email.")
    collect(contact, manifest)
