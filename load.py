"""Load the pilot filing metadata and extracted Item 1A text into PostgreSQL."""
import csv
import io
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent


def make_csv():
    """Build one database import row per accession before starting the transaction."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)

    with (ROOT / "pilot_filings.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            accession = row["accession"]
            raw_path = Path("data/raw") / f"{accession}.html"
            if not (ROOT / raw_path).is_file():
                raise ValueError(f"Missing {raw_path}. Run collect.py first.")

            section_path = ROOT / "data/sections" / f"{accession}.txt"
            section = section_path.read_text(encoding="utf-8").strip()
            words = len(section.split())
            if words == 0:
                raise ValueError(f"Empty Item 1A section in {section_path.name}.")

            writer.writerow([
                accession, row["cik"], row["ticker"], row["report_date"],
                row["filing_date"], row["accepted_at"], row["source_url"],
                raw_path.as_posix(), section, words,
                "review_short" if words < 1500 else "ok",
            ])

    if output.tell() == 0:
        raise ValueError("pilot_filings.csv contains no filings.")
    return output.getvalue()


def main():
    try:
        rows = make_csv()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Could not read the pilot inputs: {error}")

    try:
        result = subprocess.run(
            ["psql", "-X", "--dbname=risk_pilot", "--set=ON_ERROR_STOP=1",
             "--single-transaction", "--file", str(ROOT / "sql/load_pilot.sql")],
            input=rows, encoding="utf-8",
        )
    except FileNotFoundError:
        raise SystemExit("This terminal cannot find psql. Check psql --version.")
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()