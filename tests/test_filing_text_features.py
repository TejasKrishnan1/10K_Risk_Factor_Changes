import math
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from filing_text_features import TrainingIDF, build, passage_counts, read_dictionary
from list_pilot_filings import COLUMNS
from study_coverage import write_rows


class FeatureTests(unittest.TestCase):
    def test_smoothed_idf_cosine_and_unseen_terms(self):
        model = TrainingIDF()
        model.add(Counter("a a b".split()))
        model.add(Counter("a c".split()))
        weight_b = 1 + math.log(3 / 2)
        expected = 1 - 1 / math.sqrt(1 + weight_b ** 2)
        self.assertEqual(model.df["a"], 2)
        self.assertAlmostEqual(model.distance(Counter(a=1, unseen=8), Counter(a=1, b=1)), expected)
        with self.assertRaisesRegex(ValueError, "zero training-vocabulary"):
            model.distance(Counter(z=1), Counter(a=1))

    def test_duplicate_paragraph_rejected(self):
        row = {"status": "partial_current", "prior_paragraph": "", "prior_text": "",
               "current_paragraph": "1", "current_text": "Text reused across two paragraphs."}
        with self.assertRaisesRegex(ValueError, "Repeated current paragraph"):
            passage_counts([row, row])

    def test_dictionary_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "changed.cat"
            path.write_bytes(b"NEGATIVE\n  EXAMPLE (1)")
            with self.assertRaisesRegex(ValueError, "checksum"):
                read_dictionary(path)

    def test_full_pipeline_uses_only_available_training_filings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data/sections").mkdir(parents=True)
            (root / "evidence").mkdir()
            filings, matches = [], []
            words = ["risk loss", "risk loss loss", "risk uncertain", "risk claim", "risk delay"]
            for i, text in enumerate(words):
                year = 2018 + i
                acc = f"0000000001-{year % 100:02d}-000001"
                filings.append(dict(ticker="T", cik="1", accession=acc, report_date=f"{year}-01-01",
                                    accepted_at=f"{year}-03-01T12:00:00-05:00",
                                    filing_date=f"{year}-03-01", source_url="example"))
                (root / "data/sections" / (acc + ".txt")).write_text(text + "\n12\n")
                if i:
                    matches.append(dict(prior_accession=filings[-2]["accession"], accession=acc,
                                        status="edited", prior_paragraph="1", current_paragraph="1",
                                        prior_text=words[i - 1], current_text=text))
            write_rows(root / "study_filings_2016_2024.csv", COLUMNS, filings)
            write_rows(root / "evidence/study_exclusions.csv", ["accession"], [])
            output = root / "data/paragraph_matches.csv"
            lexicon = {"negative": {"loss"}, "uncertainty": {"uncertain"}}
            write_rows(output, matches[0].keys(), matches)
            rows = build(root, lexicon)
            self.assertEqual([r["idf_documents"] for r in rows], [1, 2, 2, 2])
            self.assertAlmostEqual(rows[0]["negative_share_change"], 2 / 3 - 1 / 2)
            self.assertEqual(rows[0]["current_section_words"], 4)
            self.assertEqual(rows[0]["current_tone_tokens"], 3)
            self.assertEqual(rows[0]["word_count_change"], 1)
            matches[-1]["current_text"] = "new heldout term"
            write_rows(output, matches[0].keys(), matches)
            with self.assertRaisesRegex(ValueError, "zero training-vocabulary"):
                build(root, lexicon)
            matches[-1]["current_text"] = "risk new heldout term"
            write_rows(output, matches[0].keys(), matches)
            self.assertEqual(build(root, lexicon)[:3], rows[:3])
