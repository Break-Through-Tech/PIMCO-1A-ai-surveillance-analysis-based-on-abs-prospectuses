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
from semantic_search import by_name, detect_deal, detect_deals, load_deals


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

    def test_series_alone_is_not_a_deal(self):
        # Amex's name is otherwise generic; "2024-2" alone used to select it.
        self.assertIsNone(detect_deal(
            "Who services the receivables in Nissan Auto Receivables 2024-2 Owner Trust?",
            self.deals))
        self.assertIsNone(detect_deal("When is the first payment date for the 2024-2 notes?",
                                      self.deals))

    def test_amex_found_by_its_full_name(self):
        label, accessions = self.detected(
            "For American Express Credit Account Master Trust Series 2024-2, "
            "who services the receivables?")
        self.assertEqual(label, "American Express Credit Account Master Trust 2024-2")
        self.assertEqual(len(accessions), 1)

    def test_two_named_deals_are_both_kept(self):
        question = ("Compare the credit enhancement for Toyota Auto Receivables 2025-A "
                    "Owner Trust and Hyundai Auto Receivables Trust 2025-A.")
        self.assertEqual(detect_deals(question, self.deals),
                         ["Hyundai Auto Receivables Trust 2025-A",
                          "Toyota Auto Receivables 2025-A Owner Trust"])
        # One deal is no longer chosen arbitrarily from the two.
        self.assertIsNone(detect_deal(question, self.deals))

    def test_two_named_deals_share_the_results(self):
        def fake_search(question, deal=None, **kwargs):
            return [{"text": f"{deal} {n}", "deals": [{"accession": deal}], "n_deals": 1}
                    for n in range(5)]
        hits, named = semantic_search.search_named(
            "Compare Toyota Auto Receivables 2025-A Owner Trust and "
            "Hyundai Auto Receivables Trust 2025-A", top_k=4, search_fn=fake_search)
        self.assertEqual(len(named), 2)
        self.assertEqual([h["deals"][0]["accession"] for h in hits],
                         [named[0], named[1], named[0], named[1]])

    def test_shared_passage_carries_both_deals(self):
        a = [{"text": "same", "deals": [{"accession": "a"}], "n_deals": 1}]
        b = [{"text": "same", "deals": [{"accession": "b"}], "n_deals": 1}]
        merged = semantic_search.interleave([a, b], top_k=8)
        self.assertEqual(len(merged), 1)
        self.assertEqual([d["accession"] for d in merged[0]["deals"]], ["a", "b"])
        self.assertEqual(merged[0]["n_deals"], 2)
        # The inputs are left as they were.
        self.assertEqual(len(a[0]["deals"]), 1)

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

    def test_two_named_deals_are_recorded(self):
        result, _ = self.run_answer("Compare Toyota Auto Receivables 2025-A Owner Trust "
                                    "and Hyundai Auto Receivables Trust 2025-A")
        self.assertEqual(result["named_deals"], ["Hyundai Auto Receivables Trust 2025-A",
                                                 "Toyota Auto Receivables 2025-A Owner Trust"])
        self.assertEqual(result["named_deal"], "Hyundai Auto Receivables Trust 2025-A and "
                                               "Toyota Auto Receivables 2025-A Owner Trust")

    def test_explicit_deal_wins(self):
        result, kwargs = self.run_answer("Is Ally Auto Receivables Trust 2024-2 free of liens?",
                                         deal="Ally 2026-1")
        self.assertEqual(kwargs["deal"], "Ally 2026-1")
        self.assertIsNone(result["named_deal"])


if __name__ == "__main__":
    unittest.main()
