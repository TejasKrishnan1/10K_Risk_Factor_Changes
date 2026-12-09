"""Recalculate the six model-result tables and compare them with the saved CSVs."""

import csv
import math
from pathlib import Path

from compare_forecasts import compare
from explain_forecasts import analyze
from forecast_dataset import keyed_rows

EVIDENCE = Path(__file__).resolve().parent / "evidence"


def check_table(path, rows):
    with path.open(encoding="utf-8", newline="") as src:
        reader = csv.DictReader(src)
        if not rows or reader.fieldnames != list(rows[0]):
            raise ValueError(f"{path.name}: unexpected columns or empty result")
        for number, (saved, computed) in enumerate(zip(reader, rows, strict=True), start=2):
            for field, value in computed.items():
                expected = saved[field]
                if isinstance(value, float):
                    matches = math.isclose(value, float(expected), rel_tol=0, abs_tol=1e-10)
                else:
                    matches = str(value) == expected
                if not matches:
                    raise ValueError(f"{path.name} row {number}, {field}: saved {expected!r}, computed {value!r}")
    print(f"Matched {path.name} ({len(rows)} rows)")


def main():
    data = keyed_rows(EVIDENCE / "forecast_dataset.csv", "accession")
    metrics, forecasts, tuning = compare(data.values())
    ablations, groups, cases = analyze(data)
    for name, rows in (("forecast_metrics", metrics), ("filing_forecasts", forecasts),
                       ("ridge_validation", tuning), ("disclosure_ablations", ablations),
                       ("disclosure_group_errors", groups), ("disclosure_filing_errors", cases)):
        check_table(EVIDENCE / f"{name}.csv", rows)


if __name__ == "__main__":
    main()
