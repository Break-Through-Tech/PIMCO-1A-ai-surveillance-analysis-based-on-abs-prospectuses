# Technical reference

These are notes on each module, for anyone changing or rerunning the pipeline. The [README](../README.md) has the overview and results, and [SETUP.md](../SETUP.md) covers installation. Run every command from the repository root.

1. [Manifest validation](#manifest-validation)
2. [Chunking](#chunking-passages-for-semantic-retrieval)
3. [Semantic search](#semantic-search)
4. [Retrieval evaluation](#retrieval-evaluation)
5. [Answer evaluation](#answer-evaluation)

## Manifest validation

`scripts/validate_manifest.py` checks that the filing records in `data/_manifest.csv` match the prospectuses stored in `data/`. Search can only link an answer to the right SEC filing if each record points to the right file.

### Validation process

The validator:

- Confirms that all required manifest columns exist.
- Scans `data/` for HTML and PDF prospectuses.
- Checks that every manifest record points to a local file, and that every local file has a manifest record.
- Checks the format of each column and how the columns relate, including filing dates, CIKs, accession numbers, SEC URLs, document names, local paths and download statuses.
- Detects duplicate accessions and records that point to the same file.
- Fixes problems that have only one right answer, and marks the rest for human review.
- Writes a cleaned manifest, a CSV report and a Markdown summary.

It doesn't delete or merge duplicates. A repeated accession or shared filename could be bad metadata, a legitimate shared filing or a file that was overwritten during download, so someone has to check the SEC filing page first.

### Main results

Each row in the manifest is one expected SEC filing, and an accession number is the SEC's ID for it. These are the counts from when we first ran the validator:

- 129 filing records.
- 128 unique accessions. One appears in two rows, because Bridgecrest filed one document under two CIKs.
- 122 local prospectus files. Seven filings had been overwritten during download. We've since downloaded them again, so `data/` now holds 129.
- 16 entity names, which are 15 distinct issuers. The Bridgecrest document is listed under two names.
- No missing files, and no files without a manifest record.
- 129 paths rewritten from the old Windows-style `./data_v1/filename` to `data/filename`.
- 14 rows flagged as duplicates: 12 for a shared path and two for a shared accession. Every affected row gets a flag, so there are fewer than 14 underlying problems.

### Resolution

`src/build_index.py` resolved these when it built the deal index, `data/deal_index.csv`:

- The 12 shared-path flags came from the download script, which named files by entity and date. Filings from one entity on the same day overwrote each other: three from American Express and four from Verizon. We downloaded all seven again from their SEC URLs and added the accession to the filename, for example `Verizon_ABS_II_LLC_2025-08-04_424H_0000929638-25-002866.htm`.
- The two shared-accession flags are the Bridgecrest document. The deal index keeps it once, so the collection has 128 deals.

The project overview mentions `424B` filings, but this collection is `424H` filings, and all our results are on it.

If you rerun the validator now, it reports 129 files and flags the seven new ones as unreferenced, because `data/_manifest.csv` still lists their original paths. `build_index.py` looks for the filename with the accession first.

### Running the validator

```bash
python scripts/validate_manifest.py
```

It uses only the Python standard library, and regenerates the three output files listed below.

### Files

- `data/_manifest_clean.csv`: the manifest with the automatic fixes applied.
- `data/manifest_validation_report.csv`: every finding and what was done about it.
- `data/manifest_validation_summary.md`: the counts and results in readable form.

## Chunking Passages for Semantic Retrieval

Milestone 2 Task 1. Splits each prospectus into passages so they can be
embedded, since a due diligence question is answered by one provision rather
than a whole filing.

Chunks follow the document's own sections rather than fixed windows. Each
filing states its structure twice, in the table of contents and in the page
footers, and the two agree for 99.9% of headings. That gives every chunk a real
prospectus page number for citation. Passages are packed to an 1800 character
budget.

### Running the chunker

```
python src/run_chunk.py        # writes data/chunks/ and data/chunk_index.csv
python src/validate_chunks.py  # 8 checks, must pass before embedding
```

`data/chunks/` is gitignored, 154MB. `data/chunk_index.csv` is committed and
carries per document quality metrics, so a reviewer can see the state of all
128 documents without regenerating anything.

### Chunk records

One JSON object per line in `data/chunks/<document>.jsonl`:

| field | meaning |
|---|---|
| `chunk_id`, `accession` | unique id, and the deal key that joins to `deal_index.csv` |
| `section_title`, `section_kind` | the heading this passage sits under, and a coarse content class |
| `page_start`, `page_end`, `toc_page` | prospectus page, for citation |
| `line_start`, `line_end`, `char_start`, `char_end` | offsets into `data/text/`, so a passage can be checked against the source |
| `word_share`, `toc_share` | prose versus table, and prose versus listing |
| `text_sha1` | half the corpus is boilerplate repeated across filings |
| `text` | the passage |

Deal name, asset class and SEC URL are not copied in. They live in
`data/deal_index.csv` and join on `accession`.

`section_kind` and `word_share` are hints for filtering at embed time. Nothing
is dropped during chunking, because re-chunking takes under a minute and
re-embedding costs money.

### Chunking results

86,219 chunks across 128 deals, 43,027 distinct. Heading recall median 0.992,
minimum 0.929. All 8 validation checks pass, including a replay of Milestone 1
keyword search confirming nothing findable before chunking became unfindable
after.

## Semantic Search

Milestone 2 Task 3. Finds the passages that answer a question by meaning, not
exact words. The questions and the filings use different vocabulary. "eVault"
appears in none of the 128 filings, while the same concept appears as
"electronic contract" in 78% of them.

Metadata filters run before ranking, so a question can be asked about one
issuer or one deal. Names match word by word, so `Toyota`, `Honda 2024` and
`Verizon 2025-5` all work. The series counts as part of the name, because
Verizon and Amex reuse one deal name for every series.

Each distinct passage is embedded once. Half the corpus is boilerplate repeated
across filings, so a result is a passage plus every deal that contains it, each
with its prospectus page and SEC link.

### Running a search

Needs `OPENAI_API_KEY` in `.env` and the chunks from the section above.

```
python src/embed.py openai --dry-run   # batches and cost, no API calls
python src/embed.py openai             # writes data/vectors/, about $0.32
python src/ask.py "where are collections initially deposited?" --issuer Toyota
python src/ask.py "what credit enhancement supports the notes?" --issuer "Verizon 2025-5"
python src/validate_retrieval.py openai   # 7 checks
```

`python src/embed.py` with no argument builds a free TF-IDF index instead, for
working without a key. Pass `--backend tfidf` to `ask.py` to use it.

From Python, which is how `src/answer.py` and a UI call it:

```python
from semantic_search import search
hits = search("who is the custodian?", issuer="Honda", year="2025", top_k=5)
```

Each hit has `text`, `section_title`, `score`, `n_deals` and `deals`. Each deal
has `deal_name`, `series`, `accession`, `filing_date`, `page` and `doc_url`.
Paths are relative to the repository root, so run everything from there.

## Retrieval Evaluation

Milestone 2 Task 2. `data/evaluation_questions.jsonl` contains a small gold set
of natural-language questions, expected deal accessions, and supporting quotes.
The evaluation checks the first five returned passages, before removing
repeated deals. It reports correct-deal recall separately from supporting-passage
recall. A supporting passage must contain an annotated quote from the expected
accession, ignoring capitalization and whitespace. At least one annotated quote
per expected deal must match for the question to pass. This does not judge
unannotated paraphrases; review those manually and add verified alternate quotes.

After extracting and chunking the documents, run the evaluator with the
retrieval function provided by Task 3:

```
python src/run_extract.py
python src/run_chunk.py
python src/evaluate_retrieval.py --retriever semantic_search:search
```

The retrieval function must accept `query` and `top_k` arguments and return
ranked records with non-empty `text` and either `accession` or a `deals` list
containing accessions. The team search uses grouped `deals`: a passage shared
by many deals counts as one result rank, and all its deals are checked.
Only the question is sent to retrieval. The evaluator requests five passages by
default (`--top-k` changes this). It verifies gold quotes against stored chunks
before evaluation. `data/retrieval_evaluation.csv` contains separate deal and
passage scores, missing evidence, and returned passage text, IDs and ranks.
`passed_at_k` means supporting evidence was found for every expected deal;
`deal_passed_at_k` is the separate deal-only check. Missing result text is
an interface error rather than an ordinary retrieval miss.
`src/validate_search.py` remains a separate keyword-search smoke test.

Latest results (18 questions, top-k 8: deal recall 1.00; passage recall 0.33 for
semantic search, 0.78 with the named-deal filter, which the assistant now uses in `semantic_search.search_named_deal`),
the gold-set review and a breakdown of every failure are in
[data/retrieval_evaluation_summary.md](../data/retrieval_evaluation_summary.md).

Run evaluator tests with `python -m unittest discover -s tests -v`.

Local baseline (no API key; not an embedding-model quality result):

```powershell
python src/embed.py tfidf
python src/evaluate_retrieval.py --backend tfidf --output data/retrieval_evaluation_tfidf.csv
```

For OpenAI semantic search, build or obtain matching OpenAI vectors, configure
`OPENAI_API_KEY` locally, and run `python src/evaluate_retrieval.py`.
Embedding and uncached queries use the API. Never commit API keys.
`validate_retrieval.py` checks search mechanics and citations, while this
evaluator scores results against the annotated deals and quotes.

## Answer Evaluation

Milestone 3 Task 4. `src/evaluate_answers.py` runs the full assistant on the 18
gold questions plus 6 controls (unanswerable questions, a deal not in the
collection, a two-deal comparison, and PIMCO SME questions that name no deal).
It checks citations, refusals and key qualifiers, then has `gpt-6-luna` judge
each `gpt-5.6-luna` answer against the verified quotes.

After the fixes in this task, 11–13 of 18 gold answers are judged correct
across three runs (10 before), and none is incorrect in any run. Every
remaining refusal is a question where retrieval missed the passage. Results,
fixes and remaining failures are in
[data/answer_evaluation_summary.md](../data/answer_evaluation_summary.md).

```
python src/evaluate_answers.py --review data/answer_evaluation_review.md
```
