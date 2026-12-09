"""Build one volatility forecasting observation per price-eligible filing pair."""

import csv
import math
from collections import Counter, defaultdict
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path
from statistics import stdev

from collect_prices import BENCHMARK, COMPANIES
from price_coverage import (
    COVERAGE, FEATURES, NEW_YORK, PERIODS, SOURCES, filing_window, series_digest,
    study_schedule, write_csv,
)

PRICES = Path("data/daily_prices.csv")
OUTPUT = Path("evidence/forecast_dataset.csv")
TEXT_COLUMNS = (
    "added_share", "removed_share", "partial_current_share", "partial_prior_share",
    "relative_length_change", "tfidf_cosine_distance", "negative_share_change",
    "uncertainty_share_change",
)


def keyed_rows(path, key):
    rows = {}
    with path.open() as src:
        for row in csv.DictReader(src):
            value = row[key]
            if value in rows:
                raise ValueError(f"{path}: duplicate {key} {value}")
            rows[value] = row
    return rows


def load_prices():
    series = defaultdict(dict)
    with PRICES.open() as src:
        for row in csv.DictReader(src):
            bars = series[row["ticker"]]
            day = date.fromisoformat(row["session"])
            if day in bars:
                raise ValueError(f"Duplicate daily price for {row['ticker']} on {day}")
            bars[day] = float(row["close"]), float(row["adjusted_close"])
    sources = keyed_rows(SOURCES, "ticker")
    if sources.keys() != series.keys():
        raise ValueError("Price panel symbols differ from the source manifest")
    for ticker, bars in series.items():
        if series_digest(dict(sorted(bars.items()))) != sources[ticker]["series_sha256"]:
            raise ValueError(f"{ticker}: price series differs from the audited snapshot")
    return series


def annualized_volatility(closes):
    if len(closes) != PERIODS + 1:
        raise ValueError(f"Expected {PERIODS + 1} closes, received {len(closes)}")
    returns = [math.log(end / start) for start, end in pairwise(closes)]
    return math.sqrt(252) * stdev(returns)


def split_for(accepted_at, outcome_end):
    year = datetime.fromisoformat(accepted_at).astimezone(NEW_YORK).year
    # Drop a filing if its 60-day outcome runs into the next split.
    if 2016 <= year <= 2020:
        return "train", outcome_end >= date(2021, 1, 1)
    if 2021 <= year <= 2022:
        return "validation", outcome_end >= date(2023, 1, 1)
    if 2023 <= year <= 2024:
        return "test", False
    raise ValueError(f"SEC acceptance outside the study years: {accepted_at}")


def build_dataset(features, coverage, companies, prices, schedule):
    if features.keys() != coverage.keys():
        raise ValueError("Text and coverage accession sets differ")
    market = prices[BENCHMARK]
    rows = []
    for accession, filing in features.items():
        ticker = filing["ticker"]
        stock = prices[ticker]
        company = companies[ticker]
        if company["cik"] != filing["cik"]:
            raise ValueError(f"{accession}: company CIK differs from filing")
        window = filing_window(filing, schedule, stock, market)
        if {k: str(v) for k, v in window.items()} != coverage[accession]:
            raise ValueError(f"{accession}: filing identity or price window differs from audit")
        if not window["eligible"]:
            continue
        trailing = schedule.loc[window["trailing_start"].isoformat():window["cutoff_session"].isoformat()].index.date
        forward = schedule.loc[window["forecast_session"].isoformat():window["outcome_end"].isoformat()].index.date
        history = [stock[day][1] for day in trailing]
        market_history = [market[day][1] for day in trailing]
        future = [stock[day][1] for day in forward]
        split, purge = split_for(filing["accepted_at"], window["outcome_end"])
        rows.append({
            **{k: filing[k] for k in ("accession", "prior_accession", "ticker", "cik", "report_date", "accepted_at")},
            "sector": company["sector"],
            **{k: window[k] for k in ("trailing_start", "cutoff_session", "forecast_session", "outcome_end")},
            "split": split, "purged": int(purge),
            "stock_volatility_60d": annualized_volatility(history),
            "stock_return_20d": history[-1] / history[-21] - 1,
            "spy_volatility_60d": annualized_volatility(market_history),
            **{k: filing[k] for k in TEXT_COLUMNS},
            "forward_volatility_60d": annualized_volatility(future),
        })
    return rows


def main():
    rows = build_dataset(keyed_rows(FEATURES, "accession"), keyed_rows(COVERAGE, "accession"),
                         keyed_rows(COMPANIES, "ticker"), load_prices(), study_schedule())
    if not rows:
        raise ValueError("No price-eligible filing pairs")
    write_csv(OUTPUT, rows)
    retained = Counter(row["split"] for row in rows if not row["purged"])
    print(f"{len(rows)} filing pairs, {sum(retained.values())} retained: {dict(retained)}")


if __name__ == "__main__":
    main()
