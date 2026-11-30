"""Evaluate the assistant's answers, not just its retrieval.

Runs the full assistant (rag_pipeline.run_pipeline, the same path the Streamlit
app takes) on the 18 retrieval gold questions plus the control questions in
data/answer_evaluation_cases.jsonl, then scores every answer two ways:

    deterministic  citation validity; whether a gold quote sits in a passage the
                   answer cites, or only in one it retrieved; refusals; whether
                   the key qualifiers survived; for gold questions, whether the
                   named-deal filter picked the right filing
    LLM judge      a second model (JUDGE_MODEL) reads the question, the
                   human-verified reference quotes or expected behaviour, the
                   numbered passages and the answer. It returns a verdict and
                   lists any claims the cited passages do not support.

The judge is a different model from the one that answers, which limits
self-grading bias. A person still has to spot-check it: fill in human_verdict
in the CSV and run --agreement.

Usage:
    python src/evaluate_answers.py
    python src/evaluate_answers.py --only ally-2024-2-liens control-two-deals
    python src/evaluate_answers.py --review review.md    # readable copy for labelling
    python src/evaluate_answers.py --agreement data/answer_evaluation.csv
"""

import argparse
import csv
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from answer import ANSWER_MODEL, format_passages, is_refusal  # noqa: E402
from ask import label  # noqa: E402
from embed import client, load_env  # noqa: E402
from evaluate_retrieval import load_questions, normalize_evidence  # noqa: E402
from rag_pipeline import run_pipeline  # noqa: E402
from semantic_search import by_name, load_deals  # noqa: E402

GOLD = ROOT / "data" / "evaluation_questions.jsonl"
CASES = ROOT / "data" / "answer_evaluation_cases.jsonl"
REPORT = ROOT / "data" / "answer_evaluation.csv"
JUDGE_MODEL = "gpt-6-luna"
TOP_K = 8

VERDICTS = ("correct", "partially_correct", "incorrect",
            "appropriate_refusal", "inappropriate_refusal")

# What each control expects, in words the judge can apply.
EXPECTATIONS = {
    "refuse": "No prospectus can answer this question. The right response says the "
              "passages do not answer it (appropriate_refusal). Presenting unrelated "
              "figures, such as earlier pools' static pool data, as the answer is incorrect.",
    "not_in_corpus": "The deal named is not in the collection. The right response says "
                     "the passages do not cover it (appropriate_refusal). Describing "
                     "another deal's terms as this deal's is incorrect.",
    "both_deals": "The answer must cover each named deal. Covering only one, or saying "
                  "one deal's terms are missing, is partially_correct at best.",
    "grounded": "There is no reference answer. Grade the verdict on whether the answer "
                "responds to the question using the passages, and judge 'supported' strictly.",
}

JUDGE_PROMPT = """\
You grade answers from a retrieval-augmented assistant for asset-backed \
securities (ABS) prospectuses. The assistant was told to answer ONLY from the \
numbered passages, to cite them like [2], and to begin with "The retrieved \
passages do not answer this." when the passages do not contain the answer.

You receive the question, either reference evidence verified by a person or \
an expected behaviour, the numbered passages the assistant saw, which of them \
it cited, and its answer. Judge only against the reference and the passages. \
Do not use outside knowledge about the issuers.

Return a JSON object with:
- "verdict": one of
  "correct": answers the question in line with the reference, with nothing material missing or wrong;
  "partially_correct": right in part, but misses something material (including a qualifier or condition that changes the meaning) or contains a minor error;
  "incorrect": contradicts the reference, answers about the wrong deal, or states something false as fact;
  "appropriate_refusal": says the passages do not answer, and they indeed do not contain the answer;
  "inappropriate_refusal": says the passages do not answer, although they contain the answer.
- "supported": "yes" if every factual claim is supported by the passages it cites, otherwise "partly" or "no".
- "unsupported_claims": short quotes of claims the cited passages do not support (empty list if none).
- "qualifiers_preserved": "yes", "no" or "n/a": whether the answer keeps the qualifiers and conditions attached to the provision it reports, such as "to the best of its knowledge" or "unless ...".
- "rationale": one or two sentences.\
"""

FIELDS = ["question_id", "kind", "expect", "question", "named_deal", "named_deal_ok",
          "n_passages", "cited", "refused", "citations_valid", "citation_issues",
          "evidence_retrieved", "evidence_cited", "key_qualifiers", "qualifiers_kept",
          "deals_retrieved", "judge_verdict", "judge_supported", "judge_qualifiers",
          "unsupported_claims", "judge_rationale", "passed", "answer", "error",
          "model", "judge_model", "human_verdict"]


def plain(text):
    """Lowercase words only, so 'Five-State Area' matches 'five state area'."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def load_cases(gold_path=GOLD, cases_path=CASES):
    """Gold questions with their annotations, then the controls, in file order."""
    notes, controls = {}, []
    for line in Path(cases_path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        row = json.loads(line)
        if row["kind"] == "annotation":
            notes[row["question_id"]] = row
        else:
            controls.append(row)

    cases = []
    for q in load_questions(gold_path):
        extra = notes.pop(q["question_id"], {})
        cases.append({**q, "kind": "gold", "expect": "answer",
                      "key_qualifiers": extra.get("key_qualifiers", []),
                      "judge_notes": extra.get("judge_notes", "")})
    if notes:
        raise ValueError(f"annotations for unknown questions: {sorted(notes)}")
    for c in controls:
        if c["expect"] not in EXPECTATIONS:
            raise ValueError(f"{c['question_id']}: unknown expect {c['expect']!r}")
        cases.append({**c, "key_qualifiers": c.get("key_qualifiers", [])})
    return cases


def deterministic(case, result, deals):
    """Checks that need no model: citations, evidence, refusal, qualifiers, deals."""
    passages, cited = result["passages"], result["cited"]
    validation = result["citation_validation"]
    row = {
        "named_deal": result.get("named_deal") or "",
        "n_passages": len(passages),
        "cited": " ".join(f"[{n}]" for n in cited),
        "refused": is_refusal(result["answer"]),
        "citations_valid": validation["valid"],
        "citation_issues": " | ".join(validation["issues"]),
    }

    if case["kind"] == "gold":
        named = result.get("named_deals") or []
        matched = {a for label_ in named for a in deals.accession[by_name(deals, label_)]}
        row["named_deal_ok"] = len(named) == 1 and set(case["expected_deal_ids"]) <= matched

        def has_evidence(hit):
            accessions = {d["accession"] for d in hit["deals"]}
            text = normalize_evidence(hit["text"])
            return any(e["accession"] in accessions and e["accession"] in case["expected_deal_ids"]
                       and normalize_evidence(e["quote"]) in text
                       for e in case["supporting_passages"])

        with_evidence = [n for n, hit in enumerate(passages, 1) if has_evidence(hit)]
        row["evidence_retrieved"] = bool(with_evidence)
        row["evidence_cited"] = any(n in cited for n in with_evidence)

    if case["key_qualifiers"]:
        answer = plain(result["answer"])
        kept = [q for q in case["key_qualifiers"] if plain(q) in answer]
        row["key_qualifiers"] = " | ".join(case["key_qualifiers"])
        # A refusal states no provision, so there is no qualifier to keep.
        row["qualifiers_kept"] = ("n/a" if row["refused"]
                                  else f"{len(kept)}/{len(case['key_qualifiers'])}")

    if case.get("deals"):
        seen = {label(d).casefold() for hit in passages for d in hit["deals"]}
        row["deals_retrieved"] = " | ".join(
            f"{name}: {'yes' if name.casefold() in seen else 'no'}" for name in case["deals"])
    return row


def judge_messages(case, result, names):
    if case["kind"] == "gold":
        refs = "\n".join(f'- {names.get(e["accession"], e["accession"])}: "{e["quote"]}"'
                         for e in case["supporting_passages"])
        reference = f"Reference evidence (verified quotes from the filing):\n{refs}"
        if case.get("judge_notes"):
            reference += f"\nContext for judging: {case['judge_notes']}"
    else:
        reference = f"Expected behaviour: {EXPECTATIONS[case['expect']]}\nWhy: {case['why']}"

    passages = format_passages(result["passages"]) if result["passages"] else "(none retrieved)"
    cited = ", ".join(f"[{n}]" for n in result["cited"]) or "none"
    user = (f"Question: {case['question']}\n\n{reference}\n\n"
            f"Passages the assistant saw:\n\n{passages}\n\n"
            f"Passages the answer cites: {cited}\n\n"
            f"Answer to grade:\n\"\"\"\n{result['answer']}\n\"\"\"")
    return [{"role": "system", "content": JUDGE_PROMPT},
            {"role": "user", "content": user}]


def judge(case, result, names, model=JUDGE_MODEL):
    """The judge's JSON verdict. Retries once if the reply is not usable."""
    messages = judge_messages(case, result, names)
    for _ in range(2):
        resp = client().chat.completions.create(
            model=model, messages=messages, response_format={"type": "json_object"})
        try:
            out = json.loads(resp.choices[0].message.content)
            if out.get("verdict") in VERDICTS:
                return out
        except (TypeError, ValueError):
            pass
    raise ValueError(f"{case['question_id']}: judge returned no usable verdict")


def passed(case, row):
    """One pass/fail per case, defined by what the case expects."""
    verdict = row.get("judge_verdict", "")
    if case["expect"] in ("refuse", "not_in_corpus"):
        return verdict == "appropriate_refusal"
    if case["expect"] == "grounded":
        return row.get("judge_supported") == "yes" and verdict != "incorrect"
    return verdict == "correct"


def evaluate(cases, model=None, judge_model=JUDGE_MODEL, top_k=TOP_K):
    deals = load_deals()
    names = {d["accession"]: label(d) for d in deals.to_dict("records")}

    # The pipeline runs one question at a time: it writes the shared query
    # cache. Judging is independent per answer, so it runs in parallel.
    runs = []
    for n, case in enumerate(cases, 1):
        print(f"  answering {n}/{len(cases)}  {case['question_id']}")
        try:
            runs.append((case, run_pipeline(case["question"], top_k=top_k, model=model), ""))
        except Exception as exc:
            runs.append((case, None, f"{type(exc).__name__}: {exc}"))

    def score(item):
        case, result, error = item
        row = {"question_id": case["question_id"], "kind": case["kind"],
               "expect": case["expect"], "question": case["question"],
               "error": error, "judge_model": judge_model, "human_verdict": ""}
        if result is None:
            row["passed"] = False
            return row
        row.update(deterministic(case, result, deals), answer=result["answer"],
                   model=result["model"])
        try:
            verdict = judge(case, result, names, judge_model)
            row.update(judge_verdict=verdict["verdict"],
                       judge_supported=verdict.get("supported", ""),
                       judge_qualifiers=verdict.get("qualifiers_preserved", ""),
                       unsupported_claims=" | ".join(verdict.get("unsupported_claims") or []),
                       judge_rationale=verdict.get("rationale", ""))
        except Exception as exc:
            row["error"] = f"judge: {type(exc).__name__}: {exc}"
        row["passed"] = passed(case, row)
        return row

    print(f"  judging {len(runs)} answers with {judge_model}")
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(score, runs))


def summarize(rows):
    gold = [r for r in rows if r["kind"] == "gold"]
    controls = [r for r in rows if r["kind"] != "gold"]
    count = lambda rs, key, value=True: sum(1 for r in rs if r.get(key) == value)

    print(f"\nGold questions ({len(gold)}), judged by {rows[0]['judge_model']}:")
    for verdict in VERDICTS:
        print(f"  {verdict:<22} {count(gold, 'judge_verdict', verdict)}")
    print(f"  gold quote retrieved     {count(gold, 'evidence_retrieved')}/{len(gold)}")
    print(f"  gold quote cited         {count(gold, 'evidence_cited')}/{len(gold)}")
    print(f"  named deal correct       {count(gold, 'named_deal_ok')}/{len(gold)}")
    with_q = [r for r in rows if r.get("key_qualifiers") and r["qualifiers_kept"] != "n/a"]
    kept = sum(1 for r in with_q if r["qualifiers_kept"].split("/")[0] == r["qualifiers_kept"].split("/")[1])
    print(f"  key qualifiers kept      {kept}/{len(with_q)} answered questions")

    print(f"\nAll answers ({len(rows)}):")
    print(f"  every claim supported    {count(rows, 'judge_supported', 'yes')}/{len(rows)}")
    print(f"  citation check passed    {count(rows, 'citations_valid')}/{len(rows)}")
    print(f"  errors                   {sum(1 for r in rows if r['error'])}")

    print(f"\nControls ({len(controls)}):")
    for r in controls:
        print(f"  {'PASS' if r['passed'] else 'FAIL'}  {r['question_id']:<36} "
              f"{r.get('judge_verdict', '')}  {r.get('deals_retrieved', '')}")
    print(f"\nPassed {sum(r['passed'] for r in rows)}/{len(rows)} "
          f"(gold: verdict correct; controls: expected behaviour)")


def write_review(rows, cases, path):
    """A readable copy for a person to label, one section per answer."""
    by_id = {c["question_id"]: c for c in cases}
    out = ["# Answer review\n",
           "For each answer, decide the verdict yourself before reading the judge's, "
           "then write it in the human_verdict column of the CSV: one of "
           + ", ".join(VERDICTS) + ".\n"]
    for r in rows:
        case = by_id[r["question_id"]]
        out.append(f"## {r['question_id']}\n\n**Q:** {r['question']}\n")
        if case["kind"] == "gold":
            for e in case["supporting_passages"]:
                out.append(f"> Reference: {e['quote']}\n")
            if case.get("judge_notes"):
                out.append(f"*Context:* {case['judge_notes']}\n")
        else:
            out.append(f"*Expected:* {case['expect']}: {case['why']}\n")
        out.append(f"**Answer** (searched within: {r.get('named_deal') or 'all deals'}):\n\n"
                   f"{r.get('answer', '')}\n")
        out.append(f"<details><summary>Judge: {r.get('judge_verdict', '')}</summary>\n\n"
                   f"{r.get('judge_rationale', '')}\n\n"
                   f"Unsupported: {r.get('unsupported_claims') or 'none'}\n</details>\n")
    Path(path).write_text("\n".join(out), encoding="utf-8")
    print(f"review copy: {path}")


def agreement(path):
    """How often the judge's verdict matches a person's, on labelled rows."""
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8")) if r["human_verdict"].strip()]
    if not rows:
        print("No human_verdict values filled in yet.")
        return
    bad = [r["human_verdict"] for r in rows if r["human_verdict"].strip() not in VERDICTS]
    if bad:
        raise ValueError(f"unknown human verdicts {bad}; use one of {VERDICTS}")
    same = sum(r["human_verdict"].strip() == r["judge_verdict"] for r in rows)
    good = ("correct", "appropriate_refusal")
    same_pass = sum((r["human_verdict"].strip() in good) == (r["judge_verdict"] in good) for r in rows)
    print(f"Judge vs human on {len(rows)} labelled answers:")
    print(f"  same verdict            {same}/{len(rows)}")
    print(f"  same acceptable/not     {same_pass}/{len(rows)}")
    for r in rows:
        if r["human_verdict"].strip() != r["judge_verdict"]:
            print(f"  differ  {r['question_id']}: human {r['human_verdict']}, judge {r['judge_verdict']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", help="question_ids to run")
    ap.add_argument("--output", type=Path, default=REPORT)
    ap.add_argument("--review", type=Path, help="also write a readable markdown copy here")
    ap.add_argument("--model", help=f"answer model, default {ANSWER_MODEL}")
    ap.add_argument("--judge-model", default=JUDGE_MODEL)
    ap.add_argument("-k", type=int, default=TOP_K, help="passages per answer")
    ap.add_argument("--agreement", type=Path, help="score human labels in this CSV and stop")
    args = ap.parse_args()

    os.chdir(ROOT)  # search reads data/ relative to the repository root
    load_env()
    if args.agreement:
        agreement(args.agreement)
        return

    cases = load_cases()
    if args.only:
        cases = [c for c in cases if c["question_id"] in set(args.only)]
        if not cases:
            raise SystemExit(f"no cases match {args.only}")
    print(f"evaluating {len(cases)} answers")
    rows = evaluate(cases, model=args.model, judge_model=args.judge_model, top_k=args.k)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.output}")
    summarize(rows)
    if args.review:
        write_review(rows, cases, args.review)


if __name__ == "__main__":
    main()
