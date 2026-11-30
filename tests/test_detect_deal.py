"""Deal detection against the real deal index; no API calls or vectors."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)  # load_deals() reads data/ relative to the repository root.

import semantic_search
from semantic_search import by_name, detect_deal, load_deals


class DetectDealTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.deals = load_deals()

    def detected(self, question):
        label = detect_deal(question, self.deals)
        if label is None:
            return None, set()
        return label, set(self.deals.accession[by_name(self.deals, label)])

    def assert_one_filing(self, question, expected_name):
        label, accessions = self.detected(question)
        self.assertIsNotNone(label, question)
        self.assertEqual(len(accessions), 1, f"{question!r} -> {label!r}")
        name = self.deals.deal_name[self.deals.accession == accessions.pop()].iloc[0]
        self.assertEqual(name, expected_name)

    def test_generic_words_may_be_left_out(self):
        # The name ends in "Owner Trust"; people rarely type that.
        self.assert_one_filing("Who services the Honda Auto Receivables 2024-2 transaction?",
                               "Honda Auto Receivables 2024-2 Owner Trust")

    def test_series_tells_master_trust_filings_apart(self):
        label, accessions = self.detected(
            "What credit enhancement supports the Verizon Master Trust Series 2025-5 notes?")
        self.assertEqual(label, "Verizon Master Trust 2025-5")
        self.assertEqual(len(accessions), 1)

    def test_most_specific_shelf_wins(self):
        # Every word of "Drive Auto Receivables Trust 2025-2" also appears here.
        self.assert_one_filing("How long can the servicer hold collections for "
                               "Santander Drive Auto Receivables Trust 2025-2?",
                               "Santander Drive Auto Receivables Trust 2025-2")
        # "Select" is identifying, so the Select trust is not picked up.
        self.assert_one_filing("Are any contracts in World Omni Auto Receivables Trust "
                               "2025-A electronic?", "World Omni Auto Receivables Trust 2025-A")

    def test_no_deal_named(self):
        self.assertIsNone(detect_deal("Where are collections initially deposited?", self.deals))
        # An issuer without a series is not one deal; the issuer filter covers it.
        self.assertIsNone(detect_deal("How does Toyota custody its contracts?", self.deals))

    def test_search_named_deal_passes_the_filter(self):
        with patch.object(semantic_search, "search", return_value=[]) as search:
            semantic_search.search_named_deal("Is Ally Auto Receivables Trust 2024-2 "
                                              "free of liens?", backend="tfidf", top_k=8)
            self.assertEqual(search.call_args.kwargs["deal"], "ALLY AUTO RECEIVABLES TRUST 2024-2")
            semantic_search.search_named_deal("Who is the custodian?", backend="tfidf")
            self.assertIsNone(search.call_args.kwargs["deal"])
            # A deal the caller chose is never overridden.
            semantic_search.search_named_deal("Ally Auto Receivables Trust 2024-2 liens?",
                                              deal="Ally 2026-1")
            self.assertEqual(search.call_args.kwargs["deal"], "Ally 2026-1")


class AnswerUsesNamedDealTests(unittest.TestCase):
    """The pipeline the Streamlit app calls must search inside the named deal."""

    def run_answer(self, question, **filters):
        import answer
        reply = MagicMock()
        reply.choices[0].message.content = "Answer [1]"
        hit = {"text": "t", "section_title": "s", "n_deals": 1,
               "deals": [{"deal_name": "d", "page": "1", "doc_url": "u"}]}
        with patch.object(answer, "search", return_value=[hit]) as search, \
                patch.object(answer, "client") as client:
            client.return_value.chat.completions.create.return_value = reply
            result = answer.answer(question, backend="tfidf", **filters)
        return result, search.call_args.kwargs

    def test_named_deal_is_searched_and_recorded(self):
        result, kwargs = self.run_answer("Is Ally Auto Receivables Trust 2024-2 free of liens?",
                                         issuer=None)
        self.assertEqual(kwargs["deal"], "ALLY AUTO RECEIVABLES TRUST 2024-2")
        self.assertEqual(result["named_deal"], "ALLY AUTO RECEIVABLES TRUST 2024-2")

    def test_no_deal_named_searches_as_before(self):
        result, kwargs = self.run_answer("Where are collections initially deposited?")
        self.assertIsNone(kwargs["deal"])
        self.assertIsNone(result["named_deal"])

    def test_explicit_deal_wins(self):
        result, kwargs = self.run_answer("Is Ally Auto Receivables Trust 2024-2 free of liens?",
                                         deal="Ally 2026-1")
        self.assertEqual(kwargs["deal"], "Ally 2026-1")
        self.assertIsNone(result["named_deal"])


if __name__ == "__main__":
    unittest.main()
