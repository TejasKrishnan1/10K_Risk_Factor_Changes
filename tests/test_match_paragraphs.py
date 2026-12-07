import unittest

from match_paragraphs import Passage, comparison, match, passages


def blocks(*texts):
    return [Passage(i, i, text) for i, text in enumerate(texts, 1)]


class ParagraphTests(unittest.TestCase):
    def test_reordering_duplicates_edits_and_unmatched_text(self):
        a = "Demand for services fluctuates with seasonal customer spending."
        b = "The company holds 15 contracts with domestic suppliers."
        changed = b.replace("15", "12")
        old = blocks(a, b, a, "Our legacy product will be discontinued.")
        new = blocks(changed, a, "Flooding could damage the distribution center.")
        result = [(i, j, status) for i, j, status, _ in match(old, new)]
        self.assertEqual(result, [(1, 0, "edited"), (0, 1, "unchanged"),
                                  (None, 2, "added"), (2, None, "removed"),
                                  (3, None, "removed")])

    def test_exact_move_and_typography(self):
        old = blocks("Borrowers’ credit ratings", "Business Risks")
        new = blocks("Business Risks", "Borrowers' credit ratings")
        self.assertEqual(list(match(old, new)),
                         [(1, 0, "unchanged", 1.0), (0, 1, "unchanged", 1.0)])

    def test_keep_negation_and_amounts_in_text(self):
        a = "We expect costs to exceed $10 million during the next fiscal year."
        b = a.replace("expect", "do not expect").replace("$10", "$20")
        result = list(match(blocks(a), blocks(b)))
        self.assertEqual(result[0][:3], (0, 0, "edited"))
        self.assertLess(result[0][3], 1)

    def test_html_wraps_footers_and_references(self):
        raw = ("<p>Item 1A. Risk Factors</p><p>Operating\ncosts may</p>"
               "<p>Apple Inc. | 2024 Form 10-K | 17</p><p>Table of Contents</p>"
               "<p>rise further.</p><p>See our Annual Report on Form 10-K.</p>"
               "<p>Item 1B. Unresolved Staff Comments</p>")
        section = ("Operating\ncosts may\nApple Inc. | 2024 Form 10-K | 17\n"
                   "Table of Contents\nrise further.\nSee our Annual Report on Form 10-K.")
        self.assertEqual(passages(raw, section), [
            Passage(1, 5, "Operating costs may rise further."),
            Passage(6, 6, "See our Annual Report on Form 10-K.")])

    def test_positioned_runs_and_paragraph_gap(self):
        raw = ('<div style="position:absolute;top:16px">First'
               '<div style="display:inline-block"> </div>line</div>'
               '<div style="position:absolute;top:32px">continues here.</div>'
               '<div style="position:absolute;top:64px">Another paragraph.</div>')
        section = "First\nline\ncontinues here.\nAnother paragraph."
        self.assertEqual(passages(raw, section), [
            Passage(1, 3, "First line continues here."),
            Passage(4, 4, "Another paragraph.")])

    def test_split_and_merge_keep_secondary_evidence(self):
        a = "Our production sites depend on the availability of skilled labor and equipment."
        b = "Floods may interrupt the work of suppliers and cause higher transportation costs."
        one, two = blocks(a + " " + b), blocks(a, b)
        for source, target, status in ((one, two, "partial_current"), (two, one, "partial_prior")):
            results = list(comparison(source, target))
            self.assertTrue(any(row[2] == status and row[4] == "1" for row in results))
            self.assertFalse(any(row[2] in ("added", "removed") for row in results))

    def test_reject_unaligned_or_ambiguous_section(self):
        for body in ("", "missing", "A risk"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                passages("<p>A risk</p><p>A risk</p>", body)


if __name__ == "__main__":
    unittest.main()
