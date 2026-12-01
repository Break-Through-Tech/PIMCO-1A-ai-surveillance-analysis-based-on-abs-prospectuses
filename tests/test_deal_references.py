"""Deals referred to the way analysts write them; real deal index, no API calls."""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)  # load_deals() reads data/ relative to the repository root.

import semantic_search
from semantic_search import by_name, deals_referred_to, detect_deals, load_deals


class DealsReferredToTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.deals = load_deals()

    def one_filing(self, question):
        found = deals_referred_to(question, self.deals)
        self.assertEqual(len(found), 1, f"{question!r} -> {found}")
        accessions = self.deals.accession[by_name(self.deals, found[0])]
        self.assertEqual(len(accessions), 1, found[0])
        return self.deals.deal_name[self.deals.accession == accessions.iloc[0]].iloc[0]

    def test_simons_example_as_written(self):
        # Toyota filed 2026-B on 2026-04-08.
        self.assertEqual(self.one_filing(
            "Given the deal from Toyota auto finance issued in April 2026, answer the question "
            "that Has legal title to the receivables been transferred via a true sale at each step?"),
            "Toyota Auto Receivables 2026-B Owner Trust")

    def test_issuer_and_month(self):
        self.assertEqual(self.one_filing("For the Honda deal from Oct 2024, who is the servicer?"),
                         "Honda Auto Receivables 2024-4 Owner Trust")
        # No Toyota filing that month, so nothing is guessed.
        self.assertEqual(deals_referred_to("For the Toyota deal from May 2026, where are "
                                           "collections deposited?", self.deals), [])
        # Verizon filed four series that day; all four are searched.
        self.assertEqual(len(deals_referred_to("For the Verizon deal from August 2025, what is "
                                               "the credit enhancement?", self.deals)), 4)

    def test_named_series_beats_a_month(self):
        # October 2026 is a date in the question, not when the deal was filed.
        self.assertEqual(self.one_filing("What was the cumulative net loss ratio of Toyota Auto "
                                         "Receivables 2025-A Owner Trust as of October 2026?"),
                         "Toyota Auto Receivables 2025-A Owner Trust")

    def test_short_names(self):
        self.assertEqual(self.one_filing("Is the collateral in Amex 2024-2 free and clear of liens?"),
                         "American Express Credit Account Master Trust")
        self.assertEqual(self.one_filing("How long can the servicer hold collections in "
                                         "Santander 2025-2?"),
                         "Santander Drive Auto Receivables Trust 2025-2")

    def test_search_named_uses_it(self):
        with patch.object(semantic_search, "search", return_value=[]) as search:
            _, named = semantic_search.search_named(
                "For the Toyota deal issued in April 2026, who is the servicer?", backend="tfidf")
        self.assertEqual(named, ["Toyota Auto Receivables 2026-B Owner Trust"])
        self.assertEqual(search.call_args.kwargs["deal"], "Toyota Auto Receivables 2026-B Owner Trust")

    def test_evaluation_questions_unchanged(self):
        # Every gold and control question resolves exactly as detect_deals does,
        # so the published retrieval and answer results still hold.
        questions = []
        for path in ("data/evaluation_questions.jsonl", "data/answer_evaluation_cases.jsonl"):
            for line in Path(path).read_text(encoding="utf-8").splitlines():
                if line.strip() and not line.lstrip().startswith("#"):
                    question = json.loads(line).get("question")
                    if question:
                        questions.append(question)
        self.assertGreaterEqual(len(questions), 24)
        for question in questions:
            self.assertEqual(deals_referred_to(question, self.deals),
                             detect_deals(question, self.deals), question)


if __name__ == "__main__":
    unittest.main()
