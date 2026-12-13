# AI Surveillance Analysis of SEC ABS Prospectuses (PIMCO)

**Organization:** PIMCO
**Program:** Break Through Tech AI Studio – Fall 2026
**Challenge Advisor:** Simon Fan
**AI Studio Coach:** Darshan Ugale
**Team Members:** Blessing Ogunsola, Jose Ortega, Nikita Bhatt, Prisha Ganatra 

## Overview
This project develops an AI-powered question-answering assistant for analyzing Asset-Backed Securities (ABS) prospectuses filed with the U.S. Securities and Exchange Commission (SEC).

ABS prospectuses are lengthy financial documents containing important information about deal structures, collateral, servicing arrangements, custody procedures, and legal terms. Manually locating specific information across multiple prospectuses can be time-consuming.

Our system allows users to ask questions in plain English and retrieve relevant information across a collection of SEC filings. It uses document processing, keyword search, semantic retrieval, and large language models to identify relevant deals and provide answers supported by source passages and citations.

Our team worked together to build this project and deliver our final presentation. 

## Project Highlights
- Built an end-to-end ABS prospectus analysis pipeline: Collected, validated, extracted, and organized SEC 424H filings into a searchable dataset of 128 unique deals.
- Processed 86,219 document chunks: Developed section-aware chunking that preserves prospectus page numbers and source references for more reliable citations.
- Implemented hybrid retrieval capabilities: Combined keyword-based and semantic search to identify relevant passages across prospectuses, including questions that use terminology different from the original filings.
- Developed a retrieval-augmented question-answering assistant: Built an LLM-powered system that answers natural-language questions and provides supporting passages, deal information, and SEC source links.
- Evaluated retrieval and answer quality: Achieved 1.00 deal recall at top 8, improved supporting-passage recall from 0.33 to 0.78 using named-deal filtering, and obtained 11–13 correct answers out of 18 gold questions across three evaluation runs.

## Objectives
- Collect and process publicly available ABS prospectuses from SEC EDGAR.
- Extract and organize document text and filing metadata.
- Divide prospectuses into searchable passages.
- Support keyword-based and semantic search.
- Generate natural-language answers using retrieval-augmented generation (RAG).
- Display relevant deals, supporting passages, and source citations.
- Evaluate retrieval performance and answer reliability.

## How It Works
1. Document Processing: Extract text, validate filing metadata, and organize documents.
2. Chunking: Divide documents into meaningful passages based on prospectus sections.
3. Embedding and Retrieval: Convert passages into vector representations and retrieve relevant information based on user questions.
4. Answer Generation: Use an LLM to generate answers grounded in retrieved passages.
5. Source Verification: Display supporting passages and citations so users can check the original prospectuses.

## Data Exploration

The project uses publicly available Asset-Backed Securities (ABS) prospectuses collected from the SEC EDGAR database. The dataset consists of SEC 424H filings representing 128 unique deals across 15 distinct issuers.

### Dataset Overview

| Dataset Characteristic | Value |
|---|---:|
| Filing records in original manifest | 129 |
| Unique SEC accessions / deals | 128 |
| Distinct issuers | 15 |
| Prospectus documents after re-downloading | 129 |
| Total extracted chunks | 86,219 |
| Distinct chunk texts | 43,027 |
| Median heading recall | 0.992 |
| Minimum heading recall | 0.929 |

### Key Observations from Data Exploration

- **Repeated content across prospectuses:** Approximately half of the extracted chunks contain text that is repeated across multiple filings. This highlights the importance of deduplicating passages during embedding to reduce redundant processing and API costs.

- **Differences in filing metadata:** The original manifest contained 129 filing records but only 128 unique accessions. This discrepancy was traced to a Bridgecrest filing associated with two CIKs.

- **Document structure consistency:** Prospectus table-of-contents headings and page-footer headings agreed for 99.9% of headings, allowing the project to use document-specific sections and preserve page numbers during chunking.

- **Differences in terminology:** Financial concepts may be described differently across prospectuses. For example, the term "eVault" does not appear in the collection, while the related concept of an "electronic contract" appears in 78% of the filings. This motivated the use of semantic retrieval rather than relying exclusively on keyword matching.


## Application Interface
The project has implemented document validation, extraction, chunking, keyword retrieval, semantic retrieval, and an answer-generation pipeline. A Streamlit interface is available for interacting with the assistant.

Retrieval and answer quality have both been evaluated; see [Retrieval Evaluation](#retrieval-evaluation) and [Answer Evaluation](#answer-evaluation). The documentation below also covers technical details and known limitations.

From the repo root, run `python -m streamlit run app.py` to use the application. Full setup instructions are in [SETUP.md](SETUP.md).

## Results & Key Findings

The project was evaluated across retrieval performance and answer-generation reliability using a gold set of 18 questions and six additional control questions.

### Retrieval Performance

Retrieval evaluation measured two separate outcomes:

- **Deal Recall:** Whether the correct deal appeared among the retrieved passages.
- **Supporting-Passage Recall:** Whether at least one retrieved passage contained the annotated supporting evidence for each expected deal.

At **top-k = 8**, the results were:

| Retrieval Method | Deal Recall | Supporting-Passage Recall |
|---|---:|---:|
| Standard Semantic Search | 1.00 | 0.33 |
| Semantic Search with Named-Deal Filtering | 1.00 | 0.78 |

Named-deal filtering improved supporting-passage recall from 0.33 to 0.78 while maintaining perfect deal recall. This demonstrates that identifying the correct deal alone is not sufficient; the system must also retrieve the specific passage that supports the answer.

## Manifest Validation

This component validates the relationship between:

- The expected SEC filing records listed in `data/_manifest.csv`.
- The actual prospectus documents stored in `data/`.

This validation is an important first step toward building a question-answering and surveillance tool over SEC asset-backed securities (ABS) prospectuses. Before the documents can be searched or used in a retrieval-augmented generation (RAG) system, each filing record must be reliably connected to the correct local document.

## Validation Process

The Python validator:

- Confirms that all required manifest columns exist.
- Scans `data/` for HTML and PDF prospectuses.
- Checks whether every manifest record points to an existing local file.
- Checks whether every local prospectus is referenced by the manifest.
- Validates the formats and relationships of the metadata in each column, including filing dates, CIKs, accession numbers, SEC URLs, document names, local paths, and download statuses.
- Detects duplicate accessions and records that point to the same local filename.
- Automatically fixes safe, deterministic problems that do not require human judgment.
- Leaves ambiguous findings unchanged and marks them for human review.
- Produces a cleaned manifest, a detailed CSV validation report, and a readable Markdown summary.

The validator does not automatically delete or merge duplicate records. A repeated accession or shared filename may represent incorrect metadata, a legitimate filing relationship, or a document that was overwritten during downloading. These cases must be verified using authoritative SEC filing pages before they can be safely changed.

## Main Results

Each **filing record** is one row in the manifest describing an expected SEC submission. An **accession number** is the SEC identifier for a submission, so the number of unique accessions shows how many distinct submission identifiers appear in the manifest. A **local prospectus file** is an HTML or PDF document currently stored in `data/`, while an **issuer** is the company or entity associated with a filing. These totals measure different parts of the collection, so they are not expected to be identical.

- **129 filing records:** The manifest contains 129 rows representing expected filings.
- **128 unique accessions:** One accession number appears in two rows: Bridgecrest filed one document under two CIKs (see [Resolution](#resolution)).
- **122 local prospectus files at validation time:** Seven filings had been overwritten during download. They were re-downloaded (see [Resolution](#resolution)), so `data/` now holds 129.
- **16 entity names:** These are 15 distinct issuers, because the Bridgecrest document is listed under two names.
- **No missing files:** Every filename referenced by the manifest exists locally.
- **No unreferenced files:** Every local prospectus is referenced by at least one manifest row.
- **129 paths safely normalized:** Every original path used the old Windows-style `./data_v1/filename` location and notation. The cleaned manifest now uses portable paths in the form `data/filename`.
- **14 row-level duplicate findings require review:** These consist of 12 duplicate-path flags and two duplicate-accession flags.

The difference between 129 filing records and 122 local files is primarily caused by multiple records pointing to the same stored filename. The 14 findings are row-level flags, not necessarily 14 separate underlying problems. For example, both rows in a duplicated pair are reported so that every affected record is visible.

## Resolution

These findings were resolved when the deal index (`data/deal_index.csv`) was built by `src/build_index.py`:

- **Overwritten downloads (the twelve duplicate-path flags).** The download script named files by entity and date, so same-day filings from one entity overwrote each other: three American Express and four Verizon filings. All seven were re-downloaded from their SEC URLs and saved with the accession in the filename, for example `Verizon_ABS_II_LLC_2025-08-04_424H_0000929638-25-002866.htm`.
- **Shared accession (the two duplicate-accession flags).** Bridgecrest filed one document under two CIKs. The deal index keeps it once, so the collection has 128 deals.
- **Filing type.** The project overview mentions `424B` filings; this collection is `424H` filings, and every result in this README is on it.

If you rerun the validator now, it reports 129 files and flags the seven re-downloaded files as unreferenced, because `data/_manifest.csv` still lists their original paths. `build_index.py` looks for the accession-named file first.

## Known Limitations
- Document quality: Some SEC filings contain scanned pages, complex tables, or formatting issues that may affect text extraction.
- Metadata inconsistencies: `data/_manifest.csv` still lists the original download paths and one filing under two names. `src/build_index.py` corrects both when it builds `data/deal_index.csv` (see [Resolution](#resolution)).
- Retrieval limitations: Semantic search may return passages that are related to a question but do not answer it. On the 18 test questions, the answering passage is among the top 8 results for 14.
- Citation reliability: Citation validation checks source references and metadata, but does not guarantee that every generated claim is supported by its cited passage. In the answer evaluation, 20–22 of 24 answers had every claim supported.
- API dependency: OpenAI-based embedding and answer-generation features require API access and may incur usage costs.
- Conversational limitations: Previous messages are displayed in the interface, but the current retrieval pipeline does not use conversation history to interpret follow-up questions.
- Financial interpretation: The assistant is a document-research tool and should not be treated as a substitute for professional financial or legal judgment.

## Next Steps
Although the current system establishes an end-to-end pipeline for searching and analyzing ABS prospectuses, several improvements could make it more reliable, scalable, and useful for financial due diligence.
- Improve Retrieval Accuracy: Experiment with alternative embedding models and retrieval strategies to improve supporting-passage recall.
- Strengthen Citation and Answer Reliability: Implement more rigorous claim-level citation verification to ensure every generated statement is directly supported by its cited passage.
-  Expand Conversational Capabilities: Incorporate conversation history into the retrieval pipeline to support follow-up questions.

## Usage

From the repository root, run:

```bash
python scripts/validate_manifest.py
```

The validator uses only the Python standard library. It regenerates the cleaned manifest, detailed validation report, and Markdown summary listed below.

## Generated Files

- `scripts/validate_manifest.py` - reproducible validation script.
- `data/_manifest_clean.csv` - cleaned manifest containing deterministic corrections.
- `data/manifest_validation_report.csv` - detailed audit trail of every finding and action.
- `data/manifest_validation_summary.md` - readable summary of the inventory and validation results.


---

## Chunking Passages for Semantic Retrieval

Milestone 2 Task 1. Splits each prospectus into passages so they can be
embedded, since a due diligence question is answered by one provision rather
than a whole filing.

Chunks follow the document's own sections rather than fixed windows. Each
filing states its structure twice, in the table of contents and in the page
footers, and the two agree for 99.9% of headings. That gives every chunk a real
prospectus page number for citation. Passages are packed to an 1800 character
budget.

### Usage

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
`passed_at_k` now means supporting evidence was found for every expected deal;
`deal_passed_at_k` is the separate deal-only check. Missing result text is
an interface error rather than an ordinary retrieval miss. `--candidate-k` was
removed because scoring no longer collects distinct deals from 100 passages.
`src/validate_search.py` remains a separate keyword-search smoke test.

Latest results (18 questions, top-k 8: deal recall 1.00; passage recall 0.33 for
semantic search, 0.78 with the named-deal filter, which the assistant now uses in `semantic_search.search_named_deal`),
the gold-set review and a breakdown of every failure are in
[data/retrieval_evaluation_summary.md](data/retrieval_evaluation_summary.md).

Run evaluator tests with `python -m unittest discover -s tests -v`.

Local baseline (no API key; not an embedding-model quality result):

```powershell
python src/embed.py tfidf
python src/evaluate_retrieval.py --backend tfidf --output data/retrieval_evaluation_tfidf.csv
```

For OpenAI semantic search, build or obtain matching OpenAI vectors, configure
`OPENAI_API_KEY` locally, and run `python src/evaluate_retrieval.py`.
Embedding and uncached queries use the API. Never commit API keys.
The teammate's `validate_retrieval.py` checks search mechanics and citations;
this evaluator complements it with annotated expected-deal and evidence scores.


### Results

86,219 chunks across 128 deals, 43,027 distinct. Heading recall median 0.992,
minimum 0.929. All 8 validation checks pass, including a replay of Milestone 1
keyword search confirming nothing findable before chunking became unfindable
after.

---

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

### Usage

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

---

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
[data/answer_evaluation_summary.md](data/answer_evaluation_summary.md).

```
python src/evaluate_answers.py --review data/answer_evaluation_review.md
```
