# AI Surveillance Analysis of SEC ABS Prospectuses (PIMCO)

We built an assistant that answers questions about asset-backed securities (ABS) prospectuses. You ask a due diligence question in plain English, and it gives you a short answer with the passage, page and SEC filing it came from.

**Host company:** PIMCO  
**Program:** Break Through Tech AI Studio, Fall 2026  
**Challenge Advisor:** Simon Fan  
**AI Studio Coach:** Darshan Ugale

## Team Members

| Name | GitHub | Contributions |
|---|---|---|
| Blessing Ogunsola | [@star1blessing](https://github.com/star1blessing) | Filing collection and manifest validation, first evaluation questions and the retrieval evaluator, Streamlit interface |
| Jose Ortega | [@Jose-M-O](https://github.com/Jose-M-O) | Text extraction and deal index, section-aware chunking, embeddings and semantic search, answer-quality evaluation and fixes |
| Nikhita Bhatt | [@nibhatt-png](https://github.com/nibhatt-png) | LLM answers with citations, source display in the app, 18-question retrieval evaluation and the named-deal filter |
| Prisha Ganatra | [@prishaganatra](https://github.com/prishaganatra) | Keyword and regex search with metadata filters, end-to-end RAG pipeline and citation validation, project documentation and demo guide |

## Project Highlights

- We built the whole pipeline, from raw SEC filings to a Streamlit app that cites its sources. It covers 128 deals from 15 issuers, about 12.9 million words.
- On 18 test questions, search finds the passage with the answer 14 times. Our TF-IDF baseline finds it 3 times.
- 11–13 of the 18 answers were graded correct across three evaluation runs, and none were graded incorrect. The assistant declined the three questions where search missed the evidence.
- Each citation links to the passage, its page in the prospectus and the original filing on SEC EDGAR.

## Setup and Installation

You'll need Python 3.13 and an OpenAI API key. Python 3.14 can't install the version of `scipy` we use. The filings are in the repo, so expect a clone of about 700 MB. See [SETUP.md](SETUP.md) for more detail.

**1. Clone the repository**

```bash
git clone https://github.com/Break-Through-Tech/PIMCO-1A-ai-surveillance-analysis-based-on-abs-prospectuses.git
cd PIMCO-1A-ai-surveillance-analysis-based-on-abs-prospectuses
```

**2. Create an environment and install the dependencies**

macOS or Linux:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks the activation script, [SETUP.md](SETUP.md) shows the same steps without it.

**3. Add your API key**

Create a file named `.env` in the repository root. Git ignores it.

```
OPENAI_API_KEY=your-key
```

**4. Prepare the data**

```bash
python src/run_extract.py       # filings to text, about 6 minutes
python src/run_chunk.py         # text to passages, about 1 minute
python src/validate_chunks.py   # 8 checks, all should pass
python src/embed.py openai      # embeds the passages, about $0.32 in API usage
```

**5. Run the app**

```bash
python -m streamlit run app.py
```

You can also ask from the command line:

```bash
python src/rag_pipeline.py "Where are collections initially deposited?" --issuer Toyota
```

If you don't have an API key, you can still search the passages with the TF-IDF baseline:

```bash
python src/embed.py tfidf
python src/ask.py "Where are collections initially deposited?" --issuer Toyota --backend tfidf
```

To run the tests, use `python -m unittest discover -s tests`. The app tests only pass after steps 3 and 4.

### Repository structure

```
├── app.py                 Streamlit interface
├── src/                   Extraction, chunking, search, answering and evaluation
├── scripts/               Manifest validation and figure generation
├── tests/                 Unit tests
├── data/                  Filings, deal index, test questions and evaluation results
├── docs/                  Technical reference, presentation outline and figures
├── SETUP.md               Detailed setup
├── demo_guide.md          Demo questions
└── requirements.txt       Pinned dependencies
```

## Project Overview

An ABS prospectus explains how a deal works: who owns the collateral, who holds the documents, where the cash goes and what happens after a default. They're long. The median filing in our collection has about 78,000 words, which is roughly five hours of reading, and the answer to a question may be a single sentence.

For our AI Studio project, PIMCO asked us to build an assistant that answers plain-English questions about a library of these prospectuses and shows where each answer came from. We split the work into three milestones:

1. Collect the filings, extract their text and index each deal, with keyword search and metadata filters.
2. Add semantic search, and have an LLM write answers with citations.
3. Build a user interface, then evaluate the search and the answers.

### Why this matters to PIMCO

Analysts ask the same due diligence questions about many deals, such as "Is the collateral free and clear of liens?" or "Are the files custodied in paper form?" The assistant takes a few seconds to answer and points to the page, so analysts can spend their time judging the provision instead of hunting for it. A wrong answer could be costly here, so we had the assistant cite its sources and say so when the passages don't answer the question.

## Data Exploration

### Dataset

We used Form 424H prospectuses from [SEC EDGAR](https://www.sec.gov/edgar/search/). They're public and come as HTML files.

| Characteristic | Value |
|---|---:|
| Deals (unique SEC accession numbers) | 128 |
| Issuers | 15 |
| Filing dates | February 2024 to August 2026 |
| Total words | 12.9 million |
| Median words per filing | 78,000 |
| Passages after chunking | 86,219 |
| Distinct passages | 43,027 |

`data/deal_index.csv` has one row per deal, with its name, series, issuer, asset class, filing date and SEC link.

### Preprocessing and assumptions

The manifest listed 129 filings, but we only had 122 files. Filings from the same issuer on the same day had been saved under the same name, so seven were overwritten (three American Express, four Verizon). We downloaded those again from the SEC. Bridgecrest had also filed one document under two company IDs. We kept one copy, which left 128 deals.

Our first parser, `lxml`, turned apostrophes and dashes into invisible control characters in some issuers' filings. That broke searches for words like "sponsor's", so we switched to Python's `html.parser`.

We split each filing along its own sections. For 99.9% of headings, the table of contents and the page footers agree on the page number, so we can cite real pages.

We made two assumptions: each accession number is one deal, and we can skip diagrams, which are images in these filings.

### What we learned from the data

Most of the collection is auto loans, at 92 of 128 deals. Our results say more about auto ABS than about credit cards or commercial mortgages.

![Bar chart of the 128 prospectuses by asset class. Auto loans lead with 92, followed by device payment plans and CMBS with 10 each, credit cards with 8, auto leases with 5 and motorcycle loans with 3.](docs/figures/corpus_by_asset_class.png)

Filings also reuse a lot of text: 63% of passages appear word for word in more than one filing. We embed each distinct passage once, which cuts the embedding cost in half, and keep a list of every deal that contains it.

![Bar chart of passages by how many filings share the exact text. 37% are unique to one filing, 25% are shared by 2 to 5, 36% by 6 to 10 and 1.5% by 11 or more.](docs/figures/boilerplate.png)

Analysts and filings often use different words for the same thing. PIMCO's questions ask about an "eVault", a word that appears in none of the filings, while 78% of them say "electronic contract". A keyword search for "eVault" finds nothing, which is why we added semantic search.

![Bar chart of the share of prospectuses using each phrase: eVault 0%, electronic vault 27%, electronic chattel paper 66% and electronic contract 78%.](docs/figures/vocabulary_gap.png)

## Model Development

### Architecture

The assistant uses retrieval-augmented generation (RAG). It finds the most relevant passages, then asks a language model to answer using only those passages.

![Pipeline diagram in three stages. Prepare the filings: download, extract text, index deals and chunk by section. Find the evidence: deduplicate, embed, then filter and rank. Answer with sources: write a grounded answer, check its citations and show it in the Streamlit app.](docs/figures/pipeline.png)

1. To prepare the filings, we extract the text, build an index of deals and split each filing into passages of about 1,800 characters.
2. When someone asks a question, we filter by issuer, year, asset class or the deal they named. Then we rank the passages by cosine similarity and keep the top 8.
3. The model answers from those 8 passages and cites them by number. Our code checks that each citation points to a real passage and filing.

### Why we chose these methods

| Choice | Reason |
|---|---|
| RAG | We can't send 12.9 million words with every question, and passages give us something to cite |
| OpenAI `text-embedding-3-small` | It matches on meaning, and embedding the whole collection costs about $0.32 |
| TF-IDF baseline | It's free and runs locally, so we could see how much the embeddings added |
| Filtering before ranking | Deals from the same issuer share nearly identical text, which crowds out the right passage |
| `gpt-5.6-luna` to answer, `gpt-6-luna` to grade | A model may go easy on its own answers, so a different one does the grading |
| Streamlit | We could build the interface in Python |

### Training and tuning

We used pretrained models and didn't train or fine-tune any of them. Most of our work went into chunking, search and the prompt. We tested changes on 18 questions whose supporting quotes were verified in the filings.

## Code Highlights

| File | What it does |
|---|---|
| [`src/extract.py`](src/extract.py) | `extract_text()` turns SEC filings from three HTML generators into clean text |
| [`src/build_index.py`](src/build_index.py) | Builds the deal index, finding each deal's name, series and asset class |
| [`src/chunk.py`](src/chunk.py) | `chunk_text()` splits a filing along its own sections and keeps page numbers |
| [`src/search.py`](src/search.py) | `search_prospectuses()` runs keyword and regex search with metadata filters |
| [`src/embed.py`](src/embed.py) | Embeds each distinct passage once, with OpenAI or TF-IDF |
| [`src/semantic_search.py`](src/semantic_search.py) | `search()` filters and ranks passages; `search_named()` limits the search to the deals a question names |
| [`src/answer.py`](src/answer.py) | `answer()` prompts the model to use only the retrieved passages and cite them |
| [`src/validate_citations.py`](src/validate_citations.py) | Checks that each citation points to a real passage and filing |
| [`src/rag_pipeline.py`](src/rag_pipeline.py) | `run_pipeline()` connects search, answering and citation checks; the app calls this |
| [`src/evaluate_retrieval.py`](src/evaluate_retrieval.py), [`src/evaluate_answers.py`](src/evaluate_answers.py) | Score the search and the answers |
| [`app.py`](app.py) | Streamlit app with filters, chats, a table of relevant deals and source passages |

There's more on each module in the [technical reference](docs/technical_reference.md).

## Results & Key Findings

### Does search find the answer?

For each of the 18 test questions, we checked the top 8 results:

| Search method | Right deal found | Answering passage found |
|---|---:|---:|
| TF-IDF (baseline) | 18/18 | 3/18 (17%) |
| TF-IDF + named-deal filter | 18/18 | 6/18 (33%) |
| Semantic search | 18/18 | 6/18 (33%) |
| **Semantic search + named-deal filter** | **18/18** | **14/18 (78%)** |

![Bar chart of test questions where the answering passage was in the top 8: TF-IDF 3 of 18, TF-IDF with the deal filter 6, semantic search 6, and semantic search with the deal filter 14.](docs/figures/retrieval_comparison.png)

Every method found the right deal, but getting to the right passage inside it was harder. Neither semantic search nor the named-deal filter got past 6 of 18 without the other.

### Are the answers right?

We had a second model grade each answer against the verified quotes. Answers change a little from run to run, so we ran the final version three times.

| 18 test questions | Before fixes (1 run) | After fixes (3 runs) |
|---|---:|---:|
| Correct | 10 | **11–13** |
| Partially correct | 5 | 2–4 |
| Declined because search missed the passage | 3 | 3 |
| **Incorrect** | **0** | **0** |

![Stacked bars of answer verdicts. Before the fixes: 10 correct, 5 partially correct, 3 declined. In the main run after them: 13 correct, 2 partially correct, 3 declined.](docs/figures/answer_quality.png)

We also ran six control questions. Three can't be answered from our filings: one about later losses, one about market prices and one about a deal we don't have. The assistant declined all three.

### Example

> **Question:** Are the receivables in Ally Auto Receivables Trust 2024-2 free and clear of liens?
>
> **Answer (excerpt):** Not unconditionally. Ally Bank represents that, "as of the sale date, to the best of its knowledge," the receivables are free and clear of filed security interests, liens, charges and encumbrances on account of work, labor or materials, "other than tax liens and other liens that arise by operation of law." [4]

The full write-ups are in the [retrieval evaluation](data/retrieval_evaluation_summary.md) and [answer evaluation](data/answer_evaluation_summary.md).

## Discussion and Reflection

### What worked

Searching inside the deal a question names made the biggest difference, taking semantic search from 6 to 14 of 18. Before that, the top results filled up with the same paragraph from other deals by the same issuer.

It also helped to check the data first. We found the overwritten filings and broken punctuation before building search on top of them.

Telling the model to decline worked too. In all four evaluation runs, it declined the three questions where search hadn't found the evidence.

### What didn't

Naming a deal in the question also pulls up that filing's cover page and introduction. That caused three of the four questions where search still misses the answer.

Our first version dropped conditions like "to the best of its knowledge", which changes the legal meaning. We added a rule to the prompt that fixed the Ally answer above, but one other answer still leaves out a limit.

Comparing deals needs more work. The assistant searches both deals, but in the one comparison we tested it didn't find enough to answer.

### Limitations

- Our test set is small and we tuned against it, so results on new questions may be lower.
- A model did the grading. We haven't compared its verdicts with grades from people yet.
- Our citation check confirms that a source exists, but it can't tell whether the source supports the claim. The grading model found every claim supported in 20–22 of 24 answers.
- The assistant treats each question separately, so it can't use earlier messages to understand a follow-up.
- This is a research aid. Don't treat its answers as financial or legal advice.

## Next Steps

- Rank passages better, either by giving cover pages less weight or by also searching with the deal name left out.
- Test on new questions, with more comparisons and more that don't name a deal, and have people grade the answers.
- Check each claim against its citation and flag the ones the source doesn't support.
- Use the conversation history in search so follow-up questions work.
- Try an agent that can work through a whole due diligence checklist and compare deals.

## License

We haven't chosen an open-source license yet. The prospectuses are public filings from SEC EDGAR.

## Acknowledgements

Thank you to Simon Fan and PIMCO for the project and the due diligence questions, to our coach Darshan Ugale, and to Break Through Tech AI Studio.
