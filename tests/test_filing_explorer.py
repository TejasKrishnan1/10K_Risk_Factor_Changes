import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from filing_explorer import catalog, changed_passages, find_passages, markup_pair

APP = Path(__file__).resolve().parents[1] / "filing_explorer.py"


class ExplorerTests(unittest.TestCase):
    def test_forecast_links_to_correct_filings_and_time_window(self):
        _, entries, _ = catalog()
        for acc, (forecast, features, window, prior, current) in entries.items():
            self.assertEqual((prior["accession"], current["accession"]), (features["prior_accession"], acc))
            self.assertEqual(forecast["ticker"], current["ticker"])
            self.assertEqual(forecast["forecast_session"], window["forecast_session"])
            self.assertEqual(forecast["forward_volatility_60d"], window["forward_volatility_60d"])
            self.assertIn(forecast["split"], ("test", "validation"))
            self.assertEqual(window["purged"], "0")

    def test_diff_preserves_and_escapes_source_text(self):
        self.assertEqual(markup_pair("A <tag>", "A & cost"),
                         ["A <del>&lt;tag&gt;</del>", "A <ins>&amp; cost</ins>"])

    def test_offline_example_changes_passage_and_displays_realized_value(self):
        app = AppTest.from_file(str(APP)).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[1].value, "0000320193-24-000123")
        self.assertEqual(app.metric[-1].value, "21.8%")
        self.assertEqual(app.selectbox[2].value, "added")
        self.assertIn("EU app distribution", app.subheader[0].value)
        self.assertEqual(app.subheader[1].value, "60-session volatility")
        self.assertTrue(any("000032019324000123" in m.value for m in app.markdown))
        self.assertTrue(any("Paragraph 88" in c.value for c in app.caption))

    def test_switching_filing_replaces_featured_disclosure(self):
        app = AppTest.from_file(str(APP)).run()
        app.selectbox[2].set_value("edited").run()
        self.assertEqual(app.subheader[0].value, "Edited passage")
        app.selectbox[0].set_value("COST").run()
        self.assertFalse(app.exception)
        self.assertIn("COST", app.title[0].value)
        self.assertFalse(any("Apple" in h.value for h in app.subheader))
        self.assertEqual(len(app.metric), 4)

    def test_full_comparison_works_with_downloads_blocked(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected download")):
            app = AppTest.from_file(str(APP)).run()
            app.checkbox[0].check().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.warning)
            self.assertEqual(sum(int(o.rsplit("(", 1)[1][:-1]) for o in app.selectbox[2].options), 40)
            app.selectbox[2].set_value("added").run()
            self.assertTrue(any("Paragraph 88" in c.value for c in app.caption))

    def test_alphabet_note_links_both_filings_and_returns_to_study(self):
        app = AppTest.from_file(str(APP)).run()
        app.radio[0].set_value("Alphabet analyst note").run()
        self.assertFalse(app.exception)
        body = "\n".join(item.value for item in app.markdown)
        self.assertIn("000165204425000014/goog-20241231.htm", body)
        self.assertIn("000165204426000018/goog-20251231.htm", body)
        self.assertIn("excess capacity", body)
        self.assertEqual(len(app.metric), 0)
        app.radio[0].set_value("Study filings").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[1].value, "0000320193-24-000123")
        self.assertEqual(len(app.metric), 4)

    def test_search_checks_both_versions_once_per_passage(self):
        _, entries, _ = catalog()
        prior, current = entries["0000320193-24-000123"][3:]
        pair = (prior["accession"], current["accession"])
        rows = changed_passages(prior, current)
        hits = find_passages("DIGITAL MARKETS ACT", [pair])[pair[1]]
        expected = [i for i, row in enumerate(rows) if any(
            "digital markets act" in row[field].lower() for field in ("current_text", "prior_text"))]
        self.assertEqual(list(hits), expected)
        self.assertTrue(any(not rows[i]["current_text"] for i in hits))
        self.assertEqual(find_passages(".*", [pair]), {})

    def test_search_filters_companies_and_opens_matching_filing_offline(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected download")):
            app = AppTest.from_file(str(APP)).run()
            app.radio[0].set_value("Search changed passages").run()
            app.selectbox[0].set_value("AAPL").run()
            self.assertGreater(len(app.selectbox[1].options), 1)
            app.text_input[0].set_value(" alternative payment processing ").run()
            app.selectbox[1].set_value("0000320193-24-000123").run()
            _, entries, _ = catalog()
            prior, current = entries[app.selectbox[1].value][3:]
            index = next(i for i, row in enumerate(changed_passages(prior, current))
                         if row["status"] == "added" and str(row["current_paragraph"]) == "88")
            self.assertTrue(any("current ¶88" in option for option in app.selectbox[2].options))
            app.selectbox[2].set_value(index).run()
            self.assertFalse(app.exception)
            self.assertTrue(any("Paragraph 88" in c.value for c in app.caption))
            self.assertTrue(any("000032019324000123" in m.value for m in app.markdown))
            app.selectbox[0].set_value("COST").run()
            self.assertTrue(any("No changed passages match" in m.value for m in app.info))
            self.assertFalse(app.exception)
