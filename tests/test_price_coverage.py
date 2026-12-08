import json
import unittest
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

from price_coverage import check_snapshot, filing_window, read_chart, series_digest, write_csv


class FilingWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = xcals.get_calendar("XNYS", start="2019-01-01", end="2020-12-31").schedule
        cls.sessions = set(cls.schedule.index.date)

    def window(self, when, stock=None, market=None):
        row = dict(accepted_at=when, accession="current", prior_accession="prior", ticker="A", cik="1")
        return filing_window(row, self.schedule, self.sessions if stock is None else stock,
                             self.sessions if market is None else market)

    def test_early_close_independence_day_and_exact_boundary(self):
        at_close = self.window("2019-07-03T13:00:00-04:00")
        after_close = self.window("2019-07-03T13:00:01-04:00")
        self.assertEqual(at_close["cutoff_session"], date(2019, 7, 2))
        self.assertEqual(after_close["cutoff_session"], date(2019, 7, 3))
        self.assertEqual(after_close["forecast_session"], date(2019, 7, 5))
        self.assertEqual(after_close["forward_spy_closes"], 61)

    def test_before_open_and_exact_open_after_dst_change(self):
        early = self.window("2020-03-09T13:29:59+00:00")
        at_open = self.window("2020-03-09T13:30:00+00:00")
        self.assertEqual(early["cutoff_session"], date(2020, 3, 6))
        self.assertEqual(early["forecast_session"], date(2020, 3, 9))
        self.assertEqual(at_open["forecast_session"], date(2020, 3, 10))

    def test_gaps_are_counted_separately_and_calendar_edges_excluded(self):
        result = self.window("2020-03-08T12:00:00-04:00", self.sessions - {date(2020, 3, 6)},
                             self.sessions - {date(2020, 3, 10)})
        self.assertEqual(result["trailing_stock_closes"], 60)
        self.assertEqual(result["forward_spy_closes"], 60)
        self.assertEqual(result["exclusion"], "trailing_stock_missing|forward_spy_missing")
        self.assertEqual(result["eligible"], 0)
        self.assertIn("forward_calendar_short", self.window("2020-12-15T12:00:00-05:00")["exclusion"])


class ChartTests(unittest.TestCase):
    def setUp(self):
        self.days = [date(2020, 8, 28), date(2020, 8, 31)]
        stamps = [int(datetime(d.year, d.month, d.day, 9, 30,
                               tzinfo=ZoneInfo("America/New_York")).timestamp()) for d in self.days]
        self.result = dict(meta=dict(symbol="AAPL", currency="USD", instrumentType="EQUITY",
                                     dataGranularity="1d", exchangeTimezoneName="America/New_York"),
                           timestamp=stamps, indicators={"quote": [{"close": [125, 129]}],
                                                         "adjclose": [{"adjclose": [121, None]}]})

    def parse(self):
        return read_chart(json.dumps({"chart": {"error": None, "result": [self.result]}}),
                          "AAPL", self.days)[0]

    def test_preserves_adjusted_series_and_skips_null(self):
        self.assertEqual(self.parse(), {self.days[0]: (125, 121)})

    def test_rejects_duplicate_dates_bad_identity_and_mismatched_arrays(self):
        self.result["meta"]["symbol"] = "MSFT"
        with self.assertRaisesRegex(ValueError, "symbol"):
            self.parse()
        self.result["meta"]["symbol"] = "AAPL"
        self.result["timestamp"][1] = self.result["timestamp"][0]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.parse()
        self.result["timestamp"].pop()
        with self.assertRaises(ValueError):
            self.parse()


class SnapshotTests(unittest.TestCase):
    def test_verification_distinguishes_metadata_changes_from_revised_prices(self):
        day = date(2020, 8, 28)
        record = dict(ticker="AAPL", response_sha256="first",
                      series_sha256=series_digest({day: (125, 121)}))
        coverage = [{"accession": "a", "eligible": 1}]
        with TemporaryDirectory() as tmp:
            sources, windows = Path(tmp) / "sources.csv", Path(tmp) / "windows.csv"
            write_csv(sources, [record])
            write_csv(windows, coverage)
            with patch("price_coverage.SOURCES", sources), patch("price_coverage.COVERAGE", windows):
                check_snapshot([dict(record, response_sha256="updated")], coverage)
                changed = dict(record, series_sha256=series_digest({day: (125, 120)}))
                with self.assertRaisesRegex(ValueError, "AAPL"):
                    check_snapshot([changed], coverage)
                with self.assertRaisesRegex(ValueError, "windows"):
                    check_snapshot([record], [{"accession": "a", "eligible": 0}])


if __name__ == "__main__":
    unittest.main()
