# Retrieval evaluation summary

Milestone 3, Task 3 (issue #24). Semantic search over the 128-filing corpus, scored
against the 18-question gold set in `data/evaluation_questions.jsonl`.

## Headline

At **top-k = 8**, the number of passages the assistant gives the model for each answer:

| Search | Deal recall | Passage recall | Passage MRR |
|---|---:|---:|---:|
| Semantic search (current) | 1.00 | 0.33 (6/18) | 0.26 |
| **Semantic search + named-deal filter** (`search_named_deal`, new) | **1.00** | **0.78 (14/18)** | **0.42** |
| TF-IDF baseline | 1.00 | 0.17 (3/18) | 0.06 |
| TF-IDF + named-deal filter | 1.00 | 0.33 (6/18) | 0.22 |

- **Deal recall**: share of questions where a passage from the expected filing appears in the top k.
- **Passage recall**: share of questions where a top-k passage *from the expected filing*
  contains an annotated supporting quote. The model can only cite what it is given, so
  this is the number that limits answer quality.
- **MRR**: mean reciprocal rank of the first hit (1.0 = always rank 1; 0 when there's no hit).

Current search finds the right *filing* every time, but a passage that answers the
question only 1 time in 3. **Filtering to the deal the question names raises that to
14 in 18.** It fixes 8 questions and breaks none. The assistant now uses this filter.

Semantic search beats TF-IDF both with and without the filter, so the embeddings and the
filter each contribute.

### By question group (semantic, k = 8)

| Group | Questions | Current | + named-deal filter |
|---|---:|---:|---:|
| Original set | 10 | 0.40 | 0.80 |
| New held-out set (SME topics) | 8 | 0.25 | 0.75 |
| **All** | **18** | **0.33** | **0.78** |

### Effect of top-k (semantic)

| k | Current | + named-deal filter |
|---:|---:|---:|
| 5 | 0.28 | 0.56 |
| 8 | 0.33 | 0.78 |

k = 8 is the value the assistant uses, and it helps noticeably once the filter is on:
passages ranked 6–8 within the right filing often contain the answer.

## The named-deal filter

**Problem.** When a question names a deal, current search returns passages from the
whole issuer shelf (all twelve Toyota filings, say), and it favours passages whose
content is mainly the deal name: cover pages, "The Issuing Entity", "The Trust". Shelf
filings share near-identical text, so the right answer often comes back from a sibling
deal instead.

**Change.** `semantic_search.search_named_deal()` detects the deal named in the question
and passes it to the existing `deal` filter, so search runs inside that one filing. The
question itself is not changed. Detection uses only the question text: every
identifying word of a deal's name and series (such as "toyota" and "2025-a") must appear
in it, while generic words like "Owner Trust" may be left out. The most specific match
wins. A question that names no deal searches exactly as before. Tests are in
`tests/test_detect_deal.py`.

Detection found exactly the right filing for all 18 questions.

**Example, `ally-2024-2-liens`.** Without the filter, the assistant answered "The
retrieved passages do not answer this." With it, the assistant quoted the seller's
representation that the receivables are "free and clear of all filed security
interests, liens, charges and encumbrances…" with its exceptions, citing pages 82, 83
and 92. All three claims were checked against the filing. The answer did drop the
qualifier "to the best of its knowledge", which is an answer-quality issue for #25.

**In the assistant.** `answer.answer()`, which the Streamlit app and the command-line
tools call, now applies the filter whenever no deal filter was given and the question
names one. It records the deal as `named_deal`, and the app shows "Searched within
<deal>, the deal named in your question." above the answer, so a wrong detection is
visible rather than silently hiding the answer. Questions that name no deal search as
before. The sidebar's issuer filter alone would not have helped: it scored the same as
no filter (6/18), because search already stays within the right issuer.

**Caveat.** The detector was adjusted once using these 18 questions (to allow generic
words to be left out, after the three Honda questions were missed). The improvement
should be confirmed on a few new questions.

## Gold set

**Size: 18 questions, within the 15–20 target.**

### The 8 new held-out questions

Each one pairs a question from the PIMCO SME list (`data/test_questions.txt`) with an
issuer that had no questions before:

| Question ID | Deal | SME topic |
|---|---|---|
| `toyota-2025-a-collections-deposit` | Toyota Auto Receivables 2025-A | Commingling & cash control |
| `ally-2024-2-liens` | Ally Auto Receivables Trust 2024-2 | Double-pledging |
| `santander-2025-2-remittance` | Santander Drive Auto Receivables Trust 2025-2 | Commingling & cash control |
| `hyundai-2025-a-true-sale` | Hyundai Auto Receivables Trust 2025-A | True sale |
| `bridgecrest-2025-1-custodian` | Bridgecrest Lending Auto Securitization Trust 2025-1 | Custody |
| `world-omni-2025-a-electronic-contracts` | World Omni Auto Receivables Trust 2025-A | Custody (eVault) |
| `gm-2025-1-title-perfection` | GM Financial Consumer Automobile Receivables Trust 2025-1 | Perfection |
| `wells-fargo-2025-c65-controlling-class` | Wells Fargo Commercial Mortgage Trust 2025-C65 | Control rights |

**How they were made:** all 8 questions were fixed before any answers were read. Each
answer was then found by searching the filing's text directly, never through the
search system, and the exact sentence was recorded as the supporting quote. The
evaluator confirmed every quote exists in its filing's stored chunks. Each question
was then run, and no question or quote was changed after seeing results. One wording
change was made *before* the run: the GM question uses the SME's exact phrasing ("Are
vehicle titles perfected in the trust's name?") because the filing answers that question
directly.

The questions and answer keys were drafted with Claude Code, and every quote was then
checked in its filing context (see the quote review below).

### Coverage now

- **Issuers**: 15 of 15 are covered (previously 8).
- **SME topics**: true sale, custody, perfection, double-pledging, commingling and control
  rights each have at least one question. Enforcement after default has none yet.
- **Still missing**:
  - Questions that compare deals or don't name a deal. All 18 name a deal, so this set
    cannot show how the named-deal filter behaves on other questions (by design it
    changes nothing for them).
  - Questions with no answer in the corpus, which would test that the assistant says
    so. The evaluator requires an expected deal and quote for every question, so these
    need an evaluator change first.
- **Held-out status**: the original 10 were available while search was being built. The
  new 8 were not, so they are the fairer measure, and they score lower.

### Answer-key changes

All changes add or lengthen quotes. Every quote was checked in its filing (see below).

- **`honda-servicing-roles`:** added the 2024-2 "Servicing Experience" sentence "AHFC
  has been the servicer for its public retail securitization program…". The original
  quote came only from the cover page.
- **`gm-2025-1-title-perfection`** and **`hyundai-2025-a-true-sale`:** with the
  named-deal filter, each retrieved a passage that answers the question in different
  words from the original quote (GM p. 119: none of the parties "will amend any physical or electronic certificate of
  title to identify the trust collateral agent as the new secured party"; Hyundai p. 162: "HCA
  will warrant… that the sale of the Receivables by it to the depositor is a valid
  sale"). They were proposed for review rather than added automatically, because
  changing the key after seeing results can inflate scores. The team approved both, and
  they account for the rise from 12/18 to 14/18.
- **`ally-2024-2-liens`** and **`santander-2025-2-remittance`:** lengthened to include a
  qualifier that sits next to the original quote (see the quote review). A longer quote
  can only make a match harder, and neither result changed.

### Quote review

All 22 quotes were read in their filing context to check that each one answers its
question and that no nearby condition changes its meaning. All 22 are accurate and come
from the right filing. Two left out a qualifier and were lengthened:

| Question | Qualifier added | Why it matters |
|---|---|---|
| `santander-2025-2-remittance` | "Unless the monthly remittance condition described below is satisfied, …" | The two-Business-Day rule is the fallback. When the condition is met, the servicer may hold collections until the Business Day before the payment date, roughly a month. Without the qualifier the key gives the wrong answer to "how long can the servicer hold collections?" |
| `ally-2024-2-liens` | "to the best of its knowledge, …" | The free-and-clear statement is a knowledge-qualified representation, not an absolute one. |

Context worth knowing when judging answers to these questions (no change needed):

- **Toyota 2025-A:** deposit timing depends on TMCC remaining servicer, no default, and
  its debt ratings. Otherwise collections must be deposited sooner.
- **GM 2025-1:** titles are not amended, but UCC financing statements are filed to
  perfect each transfer to the trust.
- **Wells Fargo 2025-C65:** Class G-RR is the controlling class "as of the closing date".
  It can shift to another class as balances are reduced.
- **World Omni 2025-A:** only contracts in the "Five-State Area" are electronic. The rest
  are paper.
- **Wells Fargo 2025-5C6:** Midland lacks *primary* custody responsibility but "may from
  time to time have custody" of documents for enforcement.

## Remaining failures (semantic + named-deal filter, k = 8)

| Question | What was retrieved | Cause |
|---|---|---|
| `ford-2024-a-credit-enhancement` | "Reading this Prospectus", "Issuing Entity", cover page, summary intro | Deal-name match within the filing |
| `toyota-2025-a-collections-deposit` | Cover pages, "The Issuing Entity", pool statistics | Deal-name match within the filing |
| `wells-fargo-2025-c65-controlling-class` | Cover pages, "The Issuing Entity", summary intro | Deal-name match within the filing |
| `verizon-credit-enhancement` | General credit-enhancement introduction, and the start of the reserve-account section (rank 3) | Partial answer: the forms are listed across several passages |

### Failures fixed by the filter

`wells-fargo-document-custody`, `amex-2024-2-servicer-duties`, `honda-backing-assets`,
`carmax-2025-a-payment-schedule`, `ally-2024-2-liens`, `bridgecrest-2025-1-custodian`,
`gm-2025-1-title-perfection` and `hyundai-2025-a-true-sale`. In each case the answering
passage existed in the right filing but had been pushed out of the top 8 by sibling deals.

### Patterns

1. **Sibling crowding** (fixed by the filter). Deals from the same shelf share
   near-identical text, so the top k filled with the same passage from different deals.
2. **Deal-name match** (partly fixed). Even inside the right filing, the deal name in the
   question still pulls cover pages and "Issuing Entity" sections to the top (Ford, Toyota,
   Wells Fargo 2025-C65).
3. **Chunk boundaries.** A heading can end one chunk while its content starts the next.
   CarMax failed this way before the filter; with the filter another passage containing the
   answer reaches the top 8.

## Suggested next steps

- **Consider a "Deal" selector in the sidebar** as well, so users can pick a deal
  without naming it in the question. The pipeline already accepts a `deal` filter.
- **Reduce the deal-name pull within a filing.** Searching on the topic alone (with the deal
  words removed) fixed Toyota, GM and Wells Fargo 2025-C65 in an exploratory run, but lost
  two questions that currently pass, so it needs a better approach than deleting words.
  Downweighting cover-page and "Issuing Entity" chunks is another option.
- **Re-measure on fresh questions.** These 18 have now been seen, so hold back a few new
  questions to confirm any further change.

## Reproduce

```bash
python src/evaluate_retrieval.py --backend openai --top-k 8 --output data/retrieval_evaluation_openai.csv
python src/evaluate_retrieval.py --retriever semantic_search:search_named_deal --backend openai --top-k 8 --output data/retrieval_evaluation_openai_named_deal.csv
python src/evaluate_retrieval.py --backend tfidf --top-k 8 --output data/retrieval_evaluation_tfidf.csv
```

Per-question results, including the full text of every retrieved passage, are in those
CSVs (`retrieved_passages` column).
