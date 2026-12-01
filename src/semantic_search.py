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
# is what tells the Drive Auto shelf apart from Santander Drive. "American" and
# "Express" are not here either: they are the only words that identify the Amex
# master trust, whose name is otherwise all generic, so without them any
# question containing "2024-2" would be read as naming Amex 2024-2.
GENERIC_NAME_WORDS = {
    "account", "auto", "automobile", "commercial", "consumer",
    "credit", "financial", "inc", "lease", "lending", "llc", "master",
    "mortgage", "motorcycle", "owner", "receivables", "securitization",
    "series", "the", "trust", "vehicle",
}
SERIES_WORD = re.compile(r"^20\d\d-[a-z0-9]+$")


def name_words(text):
    return set(re.findall(r"[a-z0-9][a-z0-9\-]*", text.casefold()))


def detect_deals(question, deals=None):
    """Every deal a question names, as sorted labels search(deal=...) accepts.

    Every identifying word of a deal's name and series (issuer and series,
    such as "toyota" and "2025-a") must appear in the question, and one of them
    must be more than a series, since "2024-2" alone names no deal. A match
    contained in a more specific one is dropped, so "Santander Drive ... 2025-2"
    does not also return "Drive Auto Receivables Trust 2025-2".
    """
    deals = load_deals() if deals is None else deals
    asked = name_words(question)
    found = {}
    for name, series in zip(deals.deal_name, deals.series):
        label = f"{name} {series}".strip() if series and series not in name else name
        ident = name_words(label) - GENERIC_NAME_WORDS
        if ident <= asked and any(not SERIES_WORD.match(w) for w in ident):
            found[label] = ident
    return sorted(label for label, ident in found.items()
                  if not any(ident < other for other in found.values()))


def detect_deal(question, deals=None):
    """The one deal a question names, or None if it names none or several."""
    found = detect_deals(question, deals)
    return found[0] if len(found) == 1 else None


# Analysts don't type a trust's full name. They write "Amex 2024-2", or, like
# Simon's example, "the Toyota deal issued in April 2026".
SHORT_NAMES = [(re.compile(r"\bamex\b", re.I), "American Express"),
               (re.compile(r"\bsantander\b(?!\s+drive)", re.I), "Santander Drive")]
MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]
MONTH_YEAR = re.compile(r"\b(" + "|".join(MONTHS + [m[:3] for m in MONTHS] + ["sept"])
                        + r")\.?\s+(?:of\s+)?(20\d\d)\b", re.IGNORECASE)


def deals_by_month(question, deals):
    """Deals picked out by issuer and filing month, such as Toyota in April 2026.

    The month must sit next to a year, and every identifying word of the
    issuer must be in the question. A month with no filing from that issuer
    finds nothing rather than guessing.
    """
    m = MONTH_YEAR.search(question)
    if not m:
        return []
    month = next(i for i, name in enumerate(MONTHS, 1) if name.startswith(m.group(1).casefold()))
    filed_in = f"{m.group(2)}-{month:02d}"
    asked = name_words(question)
    found = {}
    for name, series, filed in zip(deals.deal_name, deals.series, deals.filing_date):
        if not filed.startswith(filed_in):
            continue
        label = f"{name} {series}".strip() if series and series not in name else name
        issuer = {w for w in name_words(label) - GENERIC_NAME_WORDS if not SERIES_WORD.match(w)}
        if issuer and issuer <= asked:
            found[label] = issuer
    return sorted(label for label, issuer in found.items()
                  if not any(issuer < other for other in found.values()))


def deals_referred_to(question, deals=None):
    """The deals a question means: by name and series, else by issuer and month.

    A named series always wins, so "Toyota 2025-A ... as of October 2026" is
    still 2025-A. Short names are expanded first.
    """
    deals = load_deals() if deals is None else deals
    for pattern, full_name in SHORT_NAMES:
        question = pattern.sub(full_name, question)
    return detect_deals(question, deals) or deals_by_month(question, deals)


def interleave(result_lists, top_k):
    """Merge per-deal results round-robin, so each deal gets an equal share.

    A passage both deals share appears once, carrying both deals.
    """
    out, by_text = [], {}
    for rank in range(max(map(len, result_lists), default=0)):
        for hits in result_lists:
            if rank >= len(hits):
                continue
            hit = hits[rank]
            if hit["text"] in by_text:
                kept = by_text[hit["text"]]
                known = {d.get("accession") for d in kept["deals"]}
                kept["deals"] += [d for d in hit["deals"] if d.get("accession") not in known]
                kept["n_deals"] = len(kept["deals"])
            else:
                by_text[hit["text"]] = dict(hit, deals=list(hit["deals"]))
                out.append(by_text[hit["text"]])
    return out[:top_k]


def search_named(question, backend=DEFAULT_BACKEND, top_k=10, search_fn=None, **filters):
    """search() inside the deals a question names. Returns (hits, named).

    `named` lists the deals searched within, empty when the question names
    none or the caller chose a deal, which is never overridden. Several named
    deals are searched one at a time and interleaved, so a comparison gets
    passages from each deal instead of whichever one ranks higher.
    """
    search_fn = search_fn or search
    if filters.get("deal"):
        return search_fn(question, backend=backend, top_k=top_k, **filters), []
    named = deals_referred_to(question)
    if len(named) <= 1:
        deal = named[0] if named else None
        return search_fn(question, backend=backend, top_k=top_k,
                         **{**filters, "deal": deal}), named
    per_deal = [search_fn(question, backend=backend, top_k=top_k, **{**filters, "deal": d})
                for d in named]
    return interleave(per_deal, top_k), named


def search_named_deal(question, backend=DEFAULT_BACKEND, top_k=10, **filters):
    """search(), narrowed to the deal or deals the question names.

    Shelf filings share near-identical text and the deal name pulls cover pages
    to the top, so an unfiltered search for one Toyota deal returns passages
    from twelve. On the gold set this more than doubled supporting-passage
    recall at top-k 8. A question that names no deal searches exactly as search() does.
    """
    return search_named(question, backend=backend, top_k=top_k, **filters)[0]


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
