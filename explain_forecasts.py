"""Measure how disclosure features change errors on the existing holdouts."""

from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from compare_forecasts import DATASET, PRICE_COLUMNS, TARGET, compare
from forecast_dataset import TEXT_COLUMNS, keyed_rows
from price_coverage import NEW_YORK, write_csv

TONE = ("negative_share_change", "uncertainty_share_change")
EDITS = tuple(c for c in TEXT_COLUMNS if c not in TONE)
FEATURE_SETS = {
    "price_ridge": PRICE_COLUMNS,
    "price_edits_ridge": PRICE_COLUMNS + EDITS,
    "price_tone_ridge": PRICE_COLUMNS + TONE,
    "price_text_ridge": PRICE_COLUMNS + TEXT_COLUMNS,
}
EVIDENCE = Path("evidence")


def cluster_interval(gains, issuers):
    """Percentile interval for mean paired gain, resampling whole issuers."""
    _, ids = np.unique(issuers, return_inverse=True)
    counts = np.bincount(ids)
    sums = np.bincount(ids, weights=gains)
    draws = np.random.default_rng(42).integers(len(counts), size=(10000, len(counts)))
    means = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    return np.quantile(means, (0.025, 0.975))


def paired_summary(rows, price_column):
    actual = np.array([r[TARGET] for r in rows])
    price_errors = np.abs(actual - [r[price_column] for r in rows])
    text_errors = np.abs(actual - [r["price_text_ridge"] for r in rows])
    gains = price_errors - text_errors
    wins = int(np.sum(gains > 0))
    losses = int(np.sum(gains < 0))
    issuers = [r["cik"] for r in rows]
    low, high = cluster_interval(gains, issuers)
    return dict(filings=len(rows), issuers=len(set(issuers)), helped=wins, hurt=losses,
                tied=len(rows) - wins - losses, price_mae=np.mean(price_errors),
                text_mae=np.mean(text_errors), mae_gain=np.mean(gains),
                ci_low=low, ci_high=high)


def analyze(filings):
    metrics, original, _ = compare(filings.values())
    # Use only the validation-selected full model's penalty for every ablation.
    alpha = next(r["alpha"] for r in metrics
                 if r["model"] == "price_text_ridge" and r["split"] == "validation")
    fixed_metrics, fixed, _ = compare(filings.values(), models=FEATURE_SETS, alphas=(alpha,))
    fixed_by_id = {r["accession"]: r for r in fixed}
    cases = []
    groups = defaultdict(list)
    for forecast in original:
        accession = forecast["accession"]
        row, fixed_row = filings[accession], fixed_by_id[accession]
        actual = float(forecast[TARGET])
        full = forecast["price_text_ridge"]
        if full != fixed_row["price_text_ridge"]:
            raise ValueError(f"{accession}: full-model predictions differ")
        year = datetime.fromisoformat(row["accepted_at"]).astimezone(NEW_YORK).year
        case = dict(accession=accession, ticker=row["ticker"], cik=row["cik"], split=row["split"],
                    year=year, sector=row["sector"], forward_volatility_60d=actual,
                    price_ridge=forecast["price_ridge"], fixed_price_ridge=fixed_row["price_ridge"],
                    price_edits_ridge=fixed_row["price_edits_ridge"],
                    price_tone_ridge=fixed_row["price_tone_ridge"], price_text_ridge=full,
                    abs_error_gain=abs(actual - forecast["price_ridge"]) - abs(actual - full),
                    fixed_abs_error_gain=abs(actual - fixed_row["price_ridge"]) - abs(actual - full))
        cases.append(case)
        for dimension, value in (("all", "all"), ("sector", row["sector"]), ("year", str(year))):
            groups[(row["split"], dimension, value)].append(case)
    summaries = []
    for (split, dimension, value), group in groups.items():
        for comparison, column in (("original_penalties", "price_ridge"), ("common_penalty", "fixed_price_ridge")):
            summaries.append(dict(split=split, dimension=dimension, group=value, comparison=comparison,
                                  **paired_summary(group, column)))
    return [r for r in fixed_metrics if r["model"] in FEATURE_SETS], summaries, cases


def main():
    metrics, summaries, cases = analyze(keyed_rows(DATASET, "accession"))
    write_csv(EVIDENCE / "disclosure_ablations.csv", metrics)
    write_csv(EVIDENCE / "disclosure_group_errors.csv", summaries)
    write_csv(EVIDENCE / "disclosure_filing_errors.csv", cases)


if __name__ == "__main__":
    main()
