"""Cache the Yahoo daily chart responses used by the filing price audit."""

import argparse
import csv
import gzip
import json
import os
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CACHE = Path("data/quotes")
COMPANIES = Path("study_companies.csv")
BENCHMARK = "SPY"


def chart_url(symbol, host="query1"):
    # 2014-01-01 inclusive through 2025-05-01 exclusive, in UTC.
    return (f"https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}"
            "?period1=1388534400&period2=1746057600&interval=1d")


def symbols(companies=COMPANIES):
    with companies.open() as src:
        return {row["ticker"]: row["cik"] for row in csv.DictReader(src)}


def collect(symbol, cache):
    target = cache / f"{symbol}.json.gz"
    if target.exists():
        return
    for attempt in range(4):
        url = chart_url(symbol, ("query1", "query2")[attempt % 2])
        try:
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as response:
                raw = response.read()
            chart = json.loads(raw)["chart"]
            if chart["error"] or chart["result"][0]["meta"]["symbol"] != symbol:
                raise ValueError(f"Unexpected chart for {symbol}")
            break
        except (HTTPError, URLError, TimeoutError) as error:
            if attempt == 3:
                raise RuntimeError(f"Could not download {symbol}") from error
            time.sleep(2 ** attempt)
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
        try:
            tmp.write(gzip.compress(raw, mtime=0))
            tmp.close()
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    for ticker in [BENCHMARK, *symbols()]:
        symbol = ticker.replace(".", "-")
        collect(symbol, args.cache)
        print(symbol, flush=True)


if __name__ == "__main__":
    main()
