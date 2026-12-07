from __future__ import annotations

import unittest

from aidc_review.symbol_report import agreement_sample


class SymbolReportTests(unittest.TestCase):
    def test_agreement_sample_is_five(self):
        candidates = [{"bbox": [i, 0, i + 1, 1]} for i in range(7)]
        self.assertEqual(len(agreement_sample(candidates)), 5)


if __name__ == "__main__":
    unittest.main()
