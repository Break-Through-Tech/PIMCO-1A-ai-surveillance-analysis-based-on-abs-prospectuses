# Backend setup (Windows, macOS and Linux)

Run commands from the repository root. Commands are shown for PowerShell; the macOS and Linux equivalents are under "Create or restore the environment". The project's Python
environment lives in `.venv` and is ignored by Git.

Setup verified on November 10, 2026: Python 3.13.14, dependencies installed,
`pip check` clean, chunk checks 8/8, and TF-IDF retrieval checks 6/6.
One end-to-end answer using TF-IDF retrieval and API answer generation completed
with 8 valid citations and no citation-metadata issues. This is a connectivity
and pipeline smoke test, not a measure of answer quality.

The full semantic index was also built: 43,027 distinct passages, with
`openai.pkl` and `openai.npy` saved under `data/vectors/`. Semantic retrieval
checks passed 6/6, including coverage of 25 test questions. The default pipeline
answered the Toyota collections question with 3 valid citations and no
citation-metadata issues. These checks establish pipeline readiness, not a
held-out accuracy score.

## Create or restore the environment

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Use the environment's executable directly; activation and changes to PowerShell
execution policy are unnecessary. In VS Code, select
`.venv\Scripts\python.exe` with **Python: Select Interpreter**.

### macOS or Linux

Use Python 3.13. Python 3.14 cannot install the pinned `scipy` 1.15.3, which
has no 3.14 build.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

With [uv](https://docs.astral.sh/uv/), `uv venv --python 3.13` followed by
`uv pip install -r requirements.txt` does the same. In every command below,
replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`. Verified on macOS
with Python 3.13.15 (installed with uv) on November 29, 2026. Rebuilding the
chunks reproduced `data/chunk_index.csv` byte for byte.

## Configure credentials

Create `.env` in the repository root with `OPENAI_API_KEY=your-key`.
This file is ignored by Git. Do not commit or share its contents.
`ANSWER_MODEL` can override the answer model in `src/answer.py`; use a model
available to your team's API account. The OpenAI library uses `OPENAI_BASE_URL`
if it is set in `.env` or the environment; leave it unset for the default
OpenAI endpoint.

## Check the local corpus and retrieval

```powershell
.\.venv\Scripts\python.exe src/validate_chunks.py
.\.venv\Scripts\python.exe src/validate_retrieval.py tfidf
```

If chunks or text are missing, regenerate them in this order:

```powershell
.\.venv\Scripts\python.exe src/run_extract.py
.\.venv\Scripts\python.exe src/run_chunk.py
```

If vectors are missing or stale, rebuild them for the chosen backend:

```powershell
.\.venv\Scripts\python.exe src/embed.py tfidf
```

TF-IDF is a local lexical baseline. It does not establish semantic-search quality.

## Enable semantic retrieval

Obtain matching `data/vectors/openai.pkl` and `openai.npy` files from the team,
or build them from the local chunks. Vector files are ignored by Git.

```powershell
# Local estimate only; makes no API calls. Pricing is hard-coded in the script.
.\.venv\Scripts\python.exe src/embed.py openai --dry-run
# Uses the API and incurs embedding charges.
.\.venv\Scripts\python.exe src/embed.py openai
.\.venv\Scripts\python.exe src/validate_retrieval.py openai
```

## Test the complete assistant

```powershell
.\.venv\Scripts\python.exe src/rag_pipeline.py "Where are collections initially deposited?" --issuer Toyota
```

The question uses the API for retrieval and answer generation. For an answer
using local lexical retrieval, append `--backend tfidf`; answer generation still
uses the API. Citation validation checks references and source metadata, not
whether every generated claim is supported. Review the answer against its sources.

## Interface handoff

Launch the Streamlit interface from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed in the terminal, usually `http://localhost:8501`.
Stop the server with Ctrl+C. The sidebar's collapsed **Search filters** panel applies to the next question;
each previous answer keeps its original search scope. **+ New chat** starts a
separate conversation; **Recent chats** reopens other conversations in this
Streamlit session. **Clear conversation** clears only the active chat. History
is held in session state, not a database, and resets on refresh/session end.
Each chat remembers its filter selections, and new chats start with default
filters. The sidebar controls determine the next question's settings; completed
answers display the settings used for that answer. Empty chats are hidden from
Recents until a first question is submitted.
The conversation uses normal page scrolling, with a native bottom-pinned input
and extra bottom clearance. There is no inner scroll area, custom page-scroll
tracking, or jump-to-latest script. Streamlit
1.65 or later is required. The theme in `.streamlit/config.toml` is a
provisional neutral palette pending approved company branding.

Call `run_pipeline()` in `src/rag_pipeline.py` from the UI. Its result includes
`answer`, `passages`, `cited`, `invalid_citations`, and `citation_validation`.
Keep the API key in the backend environment.

Before selecting a UI framework, confirm the intended users, hosting, branding,
source display, and whether follow-up questions need conversational context.
The current pipeline accepts one question at a time and does not receive chat
history. Displaying previous messages alone will not add conversational retrieval.
