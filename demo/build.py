"""Build the public filing demo from the same evidence as the Streamlit explorer."""
import argparse
import csv
import gzip
import json
import shutil
from pathlib import Path
from zipfile import ZipFile

DEMO = Path(__file__).resolve().parent
ROOT = DEMO.parent


def records(path):
    with (ROOT / path).open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for asset in ("index.html", "explorer.js", "style.css"):
        shutil.copyfile(DEMO / asset, destination / asset)
    filings = {r["accession"]: r for r in records("study_filings_2016_2024.csv")}
    forecasts = {r["accession"]: r for r in records("evidence/filing_forecasts.csv")}
    companies = {r["ticker"]: r["name"] for r in records("study_companies.csv")}
    index = []
    passages = {}
    with ZipFile(ROOT / "evidence/explorer_passages.zip") as archive:
        for member in sorted(archive.namelist()):
            prior, current = Path(member).stem.split("_")
            old, new = filings[prior], filings[current]
            forecast = forecasts[current]
            index.append(dict(accession=current, ticker=new["ticker"], company=companies[new["ticker"]],
                              date=new["filing_date"], priorEnd=old["report_date"],
                              end=new["report_date"], priorUrl=old["source_url"],
                              url=new["source_url"], forecast=forecast))
            passages[current] = json.loads(archive.read(member))
    (destination / "filings.json").write_text(json.dumps(index), encoding="utf-8")
    payload = json.dumps(passages, ensure_ascii=False, separators=(",", ":")).encode()
    (destination / "passages.bin").write_bytes(gzip.compress(payload, mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
