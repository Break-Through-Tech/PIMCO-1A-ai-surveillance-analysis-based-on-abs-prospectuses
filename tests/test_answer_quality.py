"""Refusal handling and the answer evaluator's deterministic checks. No API calls."""

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)  # load_deals() reads data/ relative to the repository root.

from answer import is_refusal
from evaluate_answers import deterministic, load_cases, passed
from semantic_search import load_deals
from validate_citations import validate_result

DEAL = {"accession": "0001104659-24-058047", "doc_url": "https://www.sec.gov/x.htm",
        "deal_name": "Honda Auto Receivables 2024-2 Owner Trust", "series": ""}


def result(answer, cited, texts=("Other text.",)):
    passages = [{"text": t, "deals": [DEAL], "n_deals": 1, "section_title": "s"} for t in texts]
    out = {"answer": answer, "cited": cited, "invalid_citations": [], "passages": passages,
           "named_deal": DEAL["deal_name"], "named_deals": [DEAL["deal_name"]]}
    out["citation_validation"] = validate_result(out)
    return out


class RefusalTests(unittest.TestCase):
    def test_refusal_without_citations_is_valid(self):
        check = result("The retrieved passages do not answer this.", cited=[])["citation_validation"]
        self.assertTrue(check["valid"], check["issues"])

    def test_answer_without_citations_is_flagged(self):
        check = result("Collections go to the collection account.", cited=[])["citation_validation"]
        self.assertFalse(check["valid"])

    def test_refusal_detection(self):
        self.assertTrue(is_refusal("**The retrieved passages do not answer this.** They cover..."))
        self.assertFalse(is_refusal("The retrieved passages answer this in part [1]."))
        # A hedge before a deal-by-deal answer is not a refusal.
        self.assertFalse(is_refusal("The retrieved passages do not answer this conclusively. "
                                    "For World Omni [2]..."))
        self.assertFalse(is_refusal(""))


class EvaluatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.deals = load_deals()
        cls.cases = {c["question_id"]: c for c in load_cases()}

    def test_cases_load_with_annotations_and_controls(self):
        self.assertEqual(sum(c["kind"] == "gold" for c in self.cases.values()), 18)
        self.assertEqual(self.cases["ally-2024-2-liens"]["key_qualifiers"],
                         ["best of its knowledge"])
        self.assertEqual(self.cases["control-two-deals"]["expect"], "both_deals")

    def test_gold_quote_cited_versus_only_retrieved(self):
        case = self.cases["honda-servicing-roles"]
        quote = case["supporting_passages"][0]["quote"]
        texts = ("Unrelated passage.", f"Cover page. {quote}.")
        only_retrieved = deterministic(case, result("Answer [1].", [1], texts), self.deals)
        self.assertTrue(only_retrieved["evidence_retrieved"])
        self.assertFalse(only_retrieved["evidence_cited"])
        cited = deterministic(case, result("Answer [2].", [2], texts), self.deals)
        self.assertTrue(cited["evidence_cited"])
        self.assertTrue(cited["named_deal_ok"])

    def test_qualifier_matching_ignores_punctuation(self):
        case = self.cases["world-omni-2025-a-electronic-contracts"]
        kept = deterministic(case, result("Only Five-State Area contracts are electronic [1].", [1]),
                             self.deals)
        self.assertEqual(kept["qualifiers_kept"], "1/1")
        dropped = deterministic(case, result("Contracts are electronic [1].", [1]), self.deals)
        self.assertEqual(dropped["qualifiers_kept"], "0/1")

    def test_pass_rules_follow_the_expectation(self):
        self.assertTrue(passed({"expect": "answer"}, {"judge_verdict": "correct"}))
        self.assertFalse(passed({"expect": "answer"}, {"judge_verdict": "partially_correct"}))
        self.assertTrue(passed({"expect": "refuse"}, {"judge_verdict": "appropriate_refusal"}))
        self.assertFalse(passed({"expect": "not_in_corpus"}, {"judge_verdict": "incorrect"}))
        self.assertTrue(passed({"expect": "grounded"},
                               {"judge_verdict": "correct", "judge_supported": "yes"}))
        self.assertFalse(passed({"expect": "grounded"},
                                {"judge_verdict": "correct", "judge_supported": "partly"}))


if __name__ == "__main__":
    unittest.main()
