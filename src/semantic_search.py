"""Semantic retrieval over prospectus passages.

Metadata filtering runs BEFORE similarity, not after. Simon's example question
is "the Toyota deal from April 2026, and then the question", so the issuer and
date narrow the corpus to one deal and the search happens inside it. Filtering
afterwards would rank the whole corpus first and throw most of it away.

A result is a passage plus every deal it appears in, because passages repeat
across filings. One passage occurs in 38 deals. Returning it 38 times would
bury everything else, and "which deals do X" is the question being asked
anyway.

Usage:
    from semantic_search import search
    search("where are collections deposited?", issuer="Toyota")
"""

import pickle
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

sys.path.insert(0, str(Path(__file__).parent))
from embed import DEFAULT_BACKEND, client, load_cached, load_passages

DATA = Path("data")
INDEX = DATA / "deal_index.csv"


def load_deals():
    """The deal table, which owns all deal-level metadata."""
    return pd.read_csv(INDEX, dtype=str).fillna("")


def has_words(text, query):
    """Every word of the query appears in text, in any order. The word "series"
    is optional, since a series gets written both with and without it."""
    return all(w in text for w in query.casefold().split() if w != "series")


def by_name(deals, query, depositor=False):
    """Rows the query names, so "Verizon 2025-5" or "Honda 2024" work as typed.

    The series counts as part of the name. Verizon and Amex reuse one deal name
    for every series, 18 filings that only the series tells apart. An exact
    name wins outright, because every word of "Drive Auto Receivables Trust
    2025-1" is also in the Santander Drive trust of the same series.
    """
    q = " ".join(query.casefold().split())
    plain = deals.deal_name.str.casefold()
    names = (plain + " " + deals.series.str.casefold()).str.strip()
    exact = (plain == q) | (names == q)
    if exact.any():
        return exact
    # One field at a time. Pooled with the depositor, "World Omni Auto
    # Receivables Trust 2025-A" also matched the Select trust.
    hit = names.map(lambda t: has_words(t, q))
    if depositor:
        hit |= deals.depositor_name.str.casefold().map(lambda t: has_words(t, q))
    return hit


def matching_accessions(deals, issuer=None, year=None, asset_class=None, deal=None):
    """Accessions passing the metadata filter. None of these is a text search."""
    keep = pd.Series(True, index=deals.index)
    if issuer:
        keep &= by_name(deals, issuer, depositor=True)
    if deal:
        keep &= by_name(deals, deal)
    if year:
        keep &= deals.filing_year == str(year)
    if asset_class:
        keep &= deals.asset_class.str.casefold() == str(asset_class).casefold()
    return set(deals.accession[keep])


# Words that describe a kind of deal rather than pick one out, so a question
# may leave them out: "Honda Auto Receivables 2024-2" names the "Honda Auto
# Receivables 2024-2 Owner Trust". "Drive" is deliberately not here, because it
# is what tells the Drive Auto shelf apart from Santander Drive.
GENERIC_NAME_WORDS = {
    "american", "account", "auto", "automobile", "commercial", "consumer",
    "credit", "express", "financial", "inc", "lease", "lending", "llc", "master",
    "mortgage", "motorcycle", "owner", "receivables", "securitization",
    "series", "the", "trust", "vehicle",
}


def name_words(text):
    return set(re.findall(r"[a-z0-9][a-z0-9\-]*", text.casefold()))


def detect_deal(question, deals=None):
    """The deal a question names, as a label search(deal=...) accepts, or None.

    Every identifying word of a deal's name and series (issuer and series,
    such as "toyota" and "2025-a") must appear in the question. The most
    specific match wins, so "Santander Drive ... 2025-2" beats the shorter
    "Drive Auto Receivables Trust 2025-2".
    """
    deals = load_deals() if deals is None else deals
    asked = name_words(question)
    best, best_size = None, 0
    for name, series in set(zip(deals.deal_name, deals.series)):
        label = f"{name} {series}".strip() if series and series not in name else name
        ident = name_words(label) - GENERIC_NAME_WORDS
        if ident and ident <= asked and len(ident) > best_size:
            best, best_size = label, len(ident)
    return best


def search_named_deal(question, backend=DEFAULT_BACKEND, top_k=10, **filters):
    """search(), narrowed to the deal the question names, if it names one.

    Shelf filings share near-identical text and the deal name pulls cover pages
    to the top, so an unfiltered search for one Toyota deal returns passages
    from twelve. On the gold set this more than doubled supporting-passage
    recall at top-k 8. A question that names no deal searches exactly as search() does.
    """
    if not filters.get("deal"):
        filters["deal"] = detect_deal(question)
    return search(question, backend=backend, top_k=top_k, **filters)


# ask.py runs one question per process and pays ~10s opening a connection each
# time, so query vectors persist and a repeated question skips the API.
QUERY_CACHE = DATA / "vectors" / "queries.pkl"
_QUERIES = None


def query_cache():
    global _QUERIES
    if _QUERIES is None:
        try:
            with open(QUERY_CACHE, "rb") as fh:
                _QUERIES = pickle.load(fh)
        except Exception:
            _QUERIES = {}
    return _QUERIES


def embed_query(text, backend, model):
    """Put the question in the same space as the passages."""
    if backend == "tfidf":
        return model.transform([text])
    if backend == "openai":
        from embed import OPENAI_MODEL

        cache = query_cache()
        if text in cache:
            return cache[text]
        resp = client().embeddings.create(model=OPENAI_MODEL, input=[text])
        vec = np.array([resp.data[0].embedding], dtype="float32")
        cache[text] = vec
        QUERY_CACHE.parent.mkdir(parents=True, exist_ok=True)
        with open(QUERY_CACHE, "wb") as fh:
            pickle.dump(cache, fh)
        return vec
    raise ValueError(f"no query path for backend {backend!r}")


def search(question, backend=DEFAULT_BACKEND, issuer=None, year=None,
           asset_class=None, deal=None, top_k=10, kinds=("body", "glossary")):
    """Rank passages against a question, filtered by deal metadata first.

    Returns dicts carrying the passage, the deals it appears in, and enough to
    cite it: section title, prospectus page and the SEC url.
    """
    cached = load_cached(backend)
    if cached is None:
        raise FileNotFoundError(
            f"no vectors for backend {backend!r}. Run: python src/embed.py {backend}")

    shas, matrix, model = cached["shas"], cached["matrix"], cached["model"]
    _, _, where = load_passages()

    # A re-chunk without a re-embed leaves new passages unsearchable while the
    # filing still looks indexed, since it shares boilerplate with older ones.
    if set(shas) != where.keys():
        raise ValueError(
            f"vectors for {backend!r} were built from different chunks than "
            f"data/chunks now holds. Rebuild with: python src/embed.py {backend}")
    deals = load_deals()
    allowed = matching_accessions(deals, issuer, year, asset_class, deal)
    by_acc = {d.accession: d for d in deals.itertuples()}

    # Filter first. Index listings and static pool tables are excluded here
    # rather than dropped at chunk time, so the choice stays reversible.
    rows, keep_recs = [], []
    for i, sha in enumerate(shas):
        recs = [r for r in where[sha]
                if r["accession"] in allowed and r["section_kind"] in kinds]
        if recs:
            rows.append(i)
            keep_recs.append(recs)
    if not rows:
        return []

    scores = cosine_similarity(embed_query(question, backend, model),
                               matrix[rows]).ravel()
    order = np.argsort(-scores)[:top_k]

    out = []
    for rank in order:
        if scores[rank] <= 0:
            continue
        # One record per filing. 65 passages recur within a single document,
        # up to 8 times, and counting records would repeat the deal.
        recs, seen = [], set()
        for r in keep_recs[rank]:
            if r["accession"] not in seen:
                seen.add(r["accession"])
                recs.append(r)
        first = recs[0]
        out.append({
            "score": round(float(scores[rank]), 4),
            "text": first["text"],
            "section_title": first["section_title"],
            "n_deals": len(recs),
            "deals": [{
                "deal_name": by_acc[r["accession"]].deal_name,
                "series": by_acc[r["accession"]].series,
                "accession": r["accession"],
                "filing_date": by_acc[r["accession"]].filing_date,
                "asset_class": by_acc[r["accession"]].asset_class,
                "page": r["page_start"],
                "doc_url": by_acc[r["accession"]].doc_url,
                "text_file": by_acc[r["accession"]].text_file,
                "char_start": r["char_start"],
                "char_end": r["char_end"],
            } for r in recs],
        })
    return out
