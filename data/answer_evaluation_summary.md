# Answer evaluation summary

Milestone 3, Task 4 (issue #25). We checked whether the assistant's answers are correct, whether the passages they cite support them, and whether the assistant says so when the filings don't answer the question. The [retrieval evaluation](retrieval_evaluation_summary.md) covers whether search finds the right passage.

## How it works

`src/evaluate_answers.py` runs the full assistant (`rag_pipeline.run_pipeline`, the same path the Streamlit app takes) on 24 questions:

- **18 gold questions** from `data/evaluation_questions.jsonl`, each with human-verified supporting quotes.
- **6 controls** from `data/answer_evaluation_cases.jsonl`:
  - two questions no prospectus can answer (later loss performance, market prices);
  - a deal that isn't in the collection;
  - a comparison of two named deals;
  - two PIMCO SME questions that name no deal.

Each answer is scored two ways. The first is a set of checks in code:

- whether the citations are valid;
- whether a gold quote is in a passage the answer *cites*, or only in one it retrieved;
- whether the answer is a refusal;
- whether it keeps key qualifiers, for example "to the best of its knowledge";
- whether the right deal was searched.

The second is an LLM judge. The assistant answers with `gpt-5.6-luna`, and `gpt-6-luna` grades the answers, because a model may go easy on its own work. The judge sees the question, the reference quotes or expected behavior, the numbered passages and the answer. It returns a verdict (correct, partially correct, incorrect, appropriate refusal or inappropriate refusal) and lists any claim the cited passages don't support.

Answers vary from run to run, so we ran the evaluation three times after the fixes. The tables give the range.

## Results

| Gold questions (18) | Before fixes (1 run) | After fixes (3 runs) |
|---|---:|---:|
| Correct | 10 | **11–13** |
| Partially correct | 5 | 2–4 |
| **Incorrect** | **0** | **0** |
| Appropriate refusal (retrieval missed the answer) | 3 | 3 |
| Inappropriate refusal | 0 | 0 |
| Key qualifiers kept (answered questions that carry one) | 1/3 | 2/3 |

The fourth annotated question, Wells Fargo 2025-C65, is one of the refusals, so it has no qualifier to keep.

| All 24 answers | Before | After |
|---|---:|---:|
| Every claim supported by the cited passages | 20 | 20–22 |
| Citation check passed | 24 | 24 |
| Passed (gold: correct; controls: expected behaviour) | 14 | 15–17 |

## What the results show

1. No answer was judged incorrect in any of the four runs. When retrieval misses the passage (Ford, Toyota and Wells Fargo 2025-C65), the model says the passages don't answer the question. It refused all three controls with no answer in the filings, including the deal that isn't in the collection.
2. Most of the remaining failures come from search. In the main run, five of the seven failing cases trace back to search: those three refusals, the Verizon answer (which only had part of the evidence), and the two-deal comparison.
3. On the answer side, the main weakness is dropping qualifiers. Before the fix, only 1 of the 3 answered questions with a key qualifier kept it. Ally's "to the best of its knowledge" was left out, which made its representation sound absolute, and so was World Omni's "Five-State Area" limit.
4. "What happens to collections in a servicer bankruptcy?", which names no deal, failed in every run. The answer generalizes beyond the passages it cites, for example claiming that collections themselves are delayed.

## Fixes made

| Fix | File | Effect |
|---|---|---|
| A prompt rule to never drop a qualifier or condition ("to the best of its knowledge", "unless…", "subject to…") | `src/answer.py` | Ally's qualifier kept in 3/3 runs, where it was dropped before (also seen in PR #30). World Omni's is still dropped. |
| `detect_deal()` no longer treats a series alone as a deal name. "American" and "Express" became identifying words. | `src/semantic_search.py` | "Nissan Auto Receivables 2024-2" (not in the collection) used to be searched as Amex 2024-2. Now it searches all deals. Amex is still found by its full name. |
| A question naming several deals searches each one and interleaves the results. Before, it picked one of them arbitrarily. | `src/semantic_search.py`, `src/answer.py`, `app.py` | The two-deal comparison now retrieves passages from both deals, every run. The app caption lists both deals. |
| A refusal that cites nothing is no longer flagged as a citation problem | `src/validate_citations.py` | The app no longer shows "Some citations need review" on a correct refusal. |

Retrieval recall is unchanged by these fixes: 14/18 with the named-deal filter, as reported in PR #30. The changes are covered by 13 new unit tests (52 in total).

## Remaining failures (after fixes)

These are the failures in the main run, `data/answer_evaluation.csv`. In the two repeat runs, Ally, Bridgecrest and BMW each dropped to partially correct once. None of them got a fact wrong. The judge marked them down for small overreaches, such as stating a future role in the present tense.

| Case | Verdict | Cause |
|---|---|---|
| `ford-2024-a-credit-enhancement`, `toyota-2025-a-collections-deposit`, `wells-fargo-2025-c65-controlling-class` | appropriate refusal | Within the right filing, the deal name in the question pulls cover pages to the top |
| `verizon-credit-enhancement` | partially correct | Only part of the evidence was retrieved: overcollateralization and excess spread are missing |
| `control-two-deals` | appropriate refusal | Both deals are now retrieved, but cover pages again instead of the credit-enhancement sections |
| `world-omni-2025-a-electronic-contracts` | partially correct | The "Five-State Area" qualifier is still dropped, despite the new rule |
| `control-sme-servicer-bankruptcy` | partially correct | It generalizes beyond the cited passages |

## Next steps

- Stop deal names from pulling cover pages to the top, which causes most of the remaining misses. We could give cover-page and "Issuing Entity" chunks less weight, or combine scores from the full question and a version without the deal name. This needs fresh questions, because we've now seen these 18.
- Add more comparison and no-deal questions to the gold set, since the assistant is weakest on those.
- Compare the judge with a person. Fill in `human_verdict` in `data/answer_evaluation.csv` using `data/answer_evaluation_review.md`, then run `--agreement`.

## Caveats

- 24 questions is a small sample, and part of the before/after difference is run-to-run variation. The changes that held in every run were the qualifier rule on Ally, the deal-detection fixes and the refusal warning.
- The judge is a model. Five of its "correct" verdicts (Santander, GM, Harley-Davidson, Hyundai and Ally) were re-checked against the reference quotes with Claude Code, and all held. The judge has not yet been compared with a person's labels on all answers (see Next steps).
- The `refused` column records only the prompt's exact refusal sentence, which is also the only case where a missing citation goes unflagged. An answer that hedges ("...do not answer this fully") and then reports what the passages do say is graded by the judge. For example, the baseline Ford answer has `refused` False but is judged an appropriate refusal.
- The 18 gold questions are no longer held out, because we wrote the prompt rule from failures on this set.

## Reproduce

```bash
python src/evaluate_answers.py --output data/answer_evaluation.csv --review data/answer_evaluation_review.md
python src/evaluate_answers.py --agreement data/answer_evaluation.csv   # after filling human_verdict
python -m unittest discover -s tests
```

`data/answer_evaluation_baseline.csv` is the run before the fixes, and `data/answer_evaluation_repeat2.csv` and `repeat3.csv` are the two repeat runs behind the 11–13 range. Each CSV row includes the full answer, the judge's rationale and any unsupported claims.
