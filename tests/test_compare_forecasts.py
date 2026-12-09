import unittest

import numpy as np

from compare_forecasts import PRICE_COLUMNS, TARGET, compare, errors
from forecast_dataset import TEXT_COLUMNS


def filing(year, index, split, end_year=None):
    value = 0.1 + index * 0.02
    end_year = end_year or year
    return dict(accession=f"{year}-{index}", ticker="ABC", split=split,
                purged=str(int(end_year != year)), forecast_session=f"{year}-05-04",
                accepted_at=f"{year}-05-03T16:30:00-04:00", outcome_end=f"{end_year}-08-01",
                **dict(zip(PRICE_COLUMNS, (value, value / 4, 0.2))),
                **dict.fromkeys(TEXT_COLUMNS, 0.05), **{TARGET: str(value + 0.03)})


class ForecastComparisonTests(unittest.TestCase):
    def setUp(self):
        self.rows = [filing(y, i, s) for y, s in ((2020, "train"), (2022, "validation"), (2023, "test"))
                     for i in range(4)]

    def test_test_labels_and_purged_rows_cannot_change_predictions(self):
        metrics, original, tuning = compare(self.rows)
        self.rows[-1][TARGET] = "12"
        excluded = filing(2020, 4, "train", end_year=2021)
        excluded[TARGET] = "bad"
        new_metrics, forecasts, new_tuning = compare([*self.rows, excluded])
        self.assertEqual(tuning, new_tuning)
        self.assertNotEqual(metrics[-1]["mae"], new_metrics[-1]["mae"])
        for old, new in zip(original, forecasts, strict=True):
            self.assertEqual({k: v for k, v in old.items() if k != TARGET},
                             {k: v for k, v in new.items() if k != TARGET})

    def test_common_cohort_baseline_and_validation_selection(self):
        metrics, forecasts, tuning = compare(self.rows)
        self.assertEqual([r["accession"] for r in forecasts], [r["accession"] for r in self.rows[4:]])
        for row, source in zip(forecasts, self.rows[4:], strict=True):
            self.assertEqual(row["trailing_volatility"], source["stock_volatility_60d"])
        for row in metrics:
            self.assertEqual(row["filings"], 4)
            if row["model"] != "trailing_volatility":
                grid = [candidate for candidate in tuning if candidate["model"] == row["model"]]
                self.assertEqual(row["alpha"], min(grid, key=lambda c: c["mae"])["alpha"])

    def test_bad_purge_flag_and_original_scale_errors(self):
        self.rows[0]["purged"] = "1"
        with self.assertRaisesRegex(ValueError, "purge"):
            compare(self.rows)
        result = errors(np.array([0.25, 0.5]), np.array([0.25, 0.25]))
        self.assertEqual(result["mae"], 0.125)
        self.assertAlmostEqual(result["rmse"], 0.25 / np.sqrt(2))
