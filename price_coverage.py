"""Check stock and benchmark price windows against SEC acceptance timestamps."""

import argparse
import csv
import gzip
import hashlib
import json
import math
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

from collect_prices import BENCHMARK, CACHE, chart_url, symbols

NEW_YORK = ZoneInfo("America/New_York")
PERIODS = 60
FEATURES = Path("evidence/filing_text_features.csv")
SOURCES = Path("evidence/price_sources.csv")
COVERAGE = Path("evidence/filing_price_coverage.csv")


def read_chart(raw, symbol, valid_days):
    chart = json.loads(raw)["chart"]
    if chart["error"] or not chart["result"] or len(chart["result"]) != 1:
        raise ValueError(f"{symbol}: invalid response")
    result = chart["result"][0]
    meta = result["meta"]
    expected = {"symbol": symbol, "currency": "USD", "exchangeTimezoneName": NEW_YORK.key,
                "instrumentType": "ETF" if symbol == BENCHMARK else "EQUITY",
                "dataGranularity": "1d"}
    for key, value in expected.items():
        if meta.get(key) != value:
            raise ValueError(f"{symbol}: expected {key}={value}, received {meta.get(key)}")
    indicators = result["indicators"]
    bars = {}
    last_day = None
    for stamp, close, adjusted in zip(result["timestamp"], indicators["quote"][0]["close"],
                                      indicators["adjclose"][0]["adjclose"], strict=True):
        day = datetime.fromtimestamp(stamp, NEW_YORK).date()
        if day not in valid_days or (last_day is not None and day <= last_day):
            raise ValueError(f"{symbol}: off-calendar, duplicate or unordered session {day}")
        last_day = day
        if close is None or adjusted is None:
            continue
        if not all(math.isfinite(price) and price > 0 for price in (close, adjusted)):
            raise ValueError(f"{symbol}: invalid price on {day}")
        bars[day] = (close, adjusted)
    if not bars:
        raise ValueError(f"{symbol}: no usable prices")
    return bars, meta


def filing_window(row, schedule, stock, market):
    accepted = datetime.fromisoformat(row["accepted_at"])
    if accepted.utcoffset() is None:
        raise ValueError(f"Missing timezone for {row['accession']}")
    # At an exact close/open the strict inequality moves the boundary one session.
    end = schedule["close"].searchsorted(accepted, side="left")
    start = schedule["open"].searchsorted(accepted, side="right")
    history = schedule.index[max(0, end - PERIODS - 1):end].date
    forward = schedule.index[start:start + PERIODS + 1].date
    result = {key: row[key] for key in ("ticker", "cik", "prior_accession", "accession", "accepted_at")}
    result.update(trailing_start=history[0] if len(history) else "",
                  cutoff_session=history[-1] if len(history) else "",
                  forecast_session=forward[0] if len(forward) else "",
                  outcome_end=forward[-1] if len(forward) == PERIODS + 1 else "")
    reasons = []
    for label, days in (("trailing", history), ("forward", forward)):
        if len(days) != PERIODS + 1:
            reasons.append(f"{label}_calendar_short")
        for asset, bars in (("stock", stock), ("spy", market)):
            count = sum(day in bars for day in days)
            result[f"{label}_{asset}_closes"] = count
            if count < len(days):
                reasons.append(f"{label}_{asset}_missing")
    result.update(eligible=int(not reasons), exclusion="|".join(reasons))
    return result


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, newline="", delete=False) as out:
        try:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            out.close()
            Path(out.name).replace(path)
        finally:
            Path(out.name).unlink(missing_ok=True)


def series_digest(bars):
    digest = hashlib.sha256()
    for day, (close, adjusted) in bars.items():
        digest.update(f"{day},{close},{adjusted}\n".encode("ascii"))
    return digest.hexdigest()


def check_snapshot(sources, coverage):
    with SOURCES.open() as src:
        expected = {r["ticker"]: r["series_sha256"] for r in csv.DictReader(src)}
    actual = {r["ticker"]: r["series_sha256"] for r in sources}
    differences = sorted(key for key in expected.keys() | actual.keys()
                         if expected.get(key) != actual.get(key))
    if differences:
        raise ValueError(f"Price series differ from saved snapshot: {', '.join(differences)}")
    with COVERAGE.open() as src:
        if list(csv.DictReader(src)) != [{k: str(v) for k, v in row.items()} for row in coverage]:
            raise ValueError("Filing windows differ from saved coverage")


def study_schedule():
    return xcals.get_calendar("XNYS", start="2014-01-01", end="2025-04-30").schedule


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--check", action="store_true",
                        help="verify price series and windows against committed evidence before writing prices")
    args = parser.parse_args()
    schedule = study_schedule()
    valid_days = set(schedule.index.date)
    universe = symbols()
    prices, sources, observations = {}, [], []
    for ticker in [BENCHMARK, *universe]:
        symbol = ticker.replace(".", "-")
        with gzip.open(args.cache / f"{symbol}.json.gz", "rb") as src:
            raw = src.read()
        bars, meta = read_chart(raw, symbol, valid_days)
        prices[ticker] = bars
        first, last = min(bars), max(bars)
        sources.append(dict(ticker=ticker, cik=universe.get(ticker, ""), vendor_symbol=symbol,
                            vendor_name=meta.get("longName", ""), exchange=meta["exchangeName"],
                            currency=meta["currency"], instrument=meta["instrumentType"],
                            first_session=first, last_session=last, usable_closes=len(bars),
                            missing_between_first_last=sum(first <= d <= last for d in valid_days) - len(bars),
                            chart_url=chart_url(symbol), response_sha256=hashlib.sha256(raw).hexdigest(),
                            series_sha256=series_digest(bars)))
        for day, (close, adjusted) in bars.items():
            observations.append(dict(ticker=ticker, session=day, close=close, adjusted_close=adjusted))
    with FEATURES.open() as src:
        filings = list(csv.DictReader(src))
    coverage = []
    seen = set()
    for row in filings:
        if row["accession"] in seen or universe[row["ticker"]] != row["cik"]:
            raise ValueError(f"Duplicate accession or inconsistent issuer for {row['accession']}")
        seen.add(row["accession"])
        coverage.append(filing_window(row, schedule, prices[row["ticker"]], prices[BENCHMARK]))
    if args.check:
        check_snapshot(sources, coverage)
    else:
        write_csv(SOURCES, sources)
        write_csv(COVERAGE, coverage)
    write_csv(Path("data/daily_prices.csv"), observations)
    print(f"{sum(row['eligible'] for row in coverage)}/{len(coverage)} complete filing windows")


if __name__ == "__main__":
    main()
