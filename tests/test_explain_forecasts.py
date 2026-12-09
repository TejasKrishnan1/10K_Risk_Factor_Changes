import unittest

import numpy as np

from compare_forecasts import TARGET
from explain_forecasts import EDITS, TONE, cluster_interval, paired_summary
from forecast_dataset import TEXT_COLUMNS


class DisclosureErrorTests(unittest.TestCase):
    def test_issuer_draws_keep_opposite_gains_for_same_issuer_together(self):
        # The first issuer's two filing-level gains always cancel.
        low, high = cluster_interval(np.array([1.0, -1.0, 0.5]), ["A", "A", "B"])
        self.assertEqual((low, high), (0.0, 0.5))

    def test_paired_losses_wins_ties_and_filing_weights(self):
        rows = [
            {TARGET: 0.5, "price": 0.125, "price_text_ridge": 0.375, "cik": "A"},
            {TARGET: 0.5, "price": 0.5, "price_text_ridge": 0.625, "cik": "A"},
            {TARGET: 0.5, "price": 0.375, "price_text_ridge": 0.625, "cik": "B"},
        ]
        result = paired_summary(rows, "price")
        self.assertEqual((result["helped"], result["hurt"], result["tied"]), (1, 1, 1))
        self.assertAlmostEqual(result["mae_gain"], (0.25 - 0.125) / 3)
        self.assertEqual(result["issuers"], 2)

    def test_feature_groups_cover_each_text_predictor_once(self):
        self.assertFalse(set(EDITS) & set(TONE))
        self.assertEqual(set(EDITS + TONE), set(TEXT_COLUMNS))
