import unittest
from datetime import date

from forecast_dataset import TEXT_COLUMNS, build_dataset, split_for
from price_coverage import filing_window, study_schedule


class ForecastDatasetTests(unittest.TestCase):
    def setUp(self):
        self.schedule = study_schedule().loc["2020-07":"2021-04"]
        self.stock = {d: (80.0, 100.0) for d in self.schedule.index.date}
        self.market = self.stock.copy()
        self.filing = dict(accession="current", prior_accession="prior", ticker="ABC", cik="1",
                           report_date="2020-09-30", accepted_at="2020-11-06T17:12:00-05:00",
                           **dict.fromkeys(TEXT_COLUMNS, "0"))
        self.companies = {"ABC": dict(cik="1", sector="Test")}
        audit = filing_window(self.filing, self.schedule, self.stock, self.market)
        self.coverage = {"current": {k: str(v) for k, v in audit.items()}}

    def build(self):
        return build_dataset({"current": self.filing}, self.coverage, self.companies,
                             {"ABC": self.stock, "SPY": self.market}, self.schedule)

    def test_forward_price_shock_only_changes_label(self):
        before, = self.build()
        self.assertEqual(before["cutoff_session"], date(2020, 11, 6))
        self.assertEqual(before["forecast_session"], date(2020, 11, 9))
        self.stock[date(2020, 11, 10)] = (80.0, 120.0)
        after, = self.build()
        self.assertGreater(after["forward_volatility_60d"], before["forward_volatility_60d"])
        self.assertEqual([k for k in before if before[k] != after[k]], ["forward_volatility_60d"])

    def test_cutoff_day_is_included_in_controls_only(self):
        self.stock[date(2020, 11, 6)] = (80.0, 125.0)
        row, = self.build()
        self.assertEqual(row["stock_return_20d"], 0.25)
        self.assertGreater(row["stock_volatility_60d"], 0)
        self.assertEqual(row["spy_volatility_60d"], 0)
        self.assertEqual(row["forward_volatility_60d"], 0)

    def test_stale_coverage_fails_and_audited_gap_is_excluded(self):
        del self.stock[date(2020, 11, 10)]
        with self.assertRaisesRegex(ValueError, "differs from audit"):
            self.build()
        updated = filing_window(self.filing, self.schedule, self.stock, self.market)
        self.coverage["current"] = {k: str(v) for k, v in updated.items()}
        self.assertEqual(self.build(), [])

    def test_purge_at_next_split_and_keep_last_test_labels(self):
        self.assertEqual(split_for("2020-12-01T12:00:00-05:00", date(2021, 1, 4)), ("train", True))
        self.assertEqual(split_for("2022-09-01T12:00:00-04:00", date(2022, 12, 30)), ("validation", False))
        self.assertEqual(split_for("2022-12-01T12:00:00-05:00", date(2023, 1, 3)), ("validation", True))
        self.assertEqual(split_for("2024-12-01T12:00:00-05:00", date(2025, 3, 3)), ("test", False))
