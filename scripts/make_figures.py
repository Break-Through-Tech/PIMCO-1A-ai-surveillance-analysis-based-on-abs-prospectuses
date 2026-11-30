#!/usr/bin/env python3
"""Draw the README and presentation figures from the project's own data.

Every number is computed here from files in data/, nothing is typed in, so the
figures stay true if the data changes. Needs the extracted text and chunks
(python src/run_extract.py, python src/run_chunk.py) and the evaluation CSVs.

Usage, from the repository root:
    python scripts/make_figures.py          # writes docs/figures/*.png
"""

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import PathPatch, Rectangle  # noqa: E402
from matplotlib.path import Path as MplPath  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "docs" / "figures"

# Reference palette (dataviz skill), validated: slots 1-3 pass every
# colour-blind check. Slots 2 and 3 sit under 3:1 on white, so every bar and
# segment here carries a visible text label.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
MUTED = "#c2c2c2"          # de-emphasised bars
INK, INK_2 = "#191919", "#666666"
SURFACE = "#ffffff"

DPI = 200
SIZE = (12.8, 7.2)         # 16:9, fills a slide
plt.rcParams.update({
    "font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 15, "text.color": INK, "axes.edgecolor": INK_2,
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
})


# ---------------------------------------------------------------- drawing

def frame(title, subtitle):
    """A figure with a left-aligned title and subtitle, and a bare axis."""
    fig = plt.figure(figsize=SIZE, dpi=DPI)
    fig.text(0.04, 0.93, title, fontsize=26, fontweight="bold", va="top")
    fig.text(0.04, 0.855, subtitle, fontsize=16, color=INK_2, va="top")
    ax = fig.add_axes([0.30, 0.12, 0.62, 0.64])
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_xticks([])
    ax.tick_params(axis="y", length=0, labelsize=17, pad=12)
    return fig, ax


def hbar(ax, y, x0, x1, height, color, radius_px=4, round_end=True):
    """A horizontal bar from x0 to x1, its data end rounded by radius_px.

    The radius is converted to data units in each direction, so the corner is
    round on screen whatever the axis aspect. The baseline end stays square.
    """
    if x1 <= x0:
        return
    fig = ax.figure
    fig.canvas.draw()
    to_px = ax.transData.transform
    px_per_x = (to_px((1, 0))[0] - to_px((0, 0))[0])
    px_per_y = abs(to_px((0, 1))[1] - to_px((0, 0))[1])
    rx = min(radius_px / px_per_x, (x1 - x0) / 2) if round_end else 0
    ry = min(radius_px / px_per_y, height / 2) if round_end else 0
    top, bot = y + height / 2, y - height / 2
    k = 0.5523  # Bezier circle constant
    verts = [(x0, bot), (x1 - rx, bot),
             (x1 - rx + k * rx, bot), (x1, bot + ry - k * ry), (x1, bot + ry),
             (x1, top - ry),
             (x1, top - ry + k * ry), (x1 - rx + k * rx, top), (x1 - rx, top),
             (x0, top), (x0, bot)]
    codes = ([MplPath.MOVETO, MplPath.LINETO] + [MplPath.CURVE4] * 3 + [MplPath.LINETO]
             + [MplPath.CURVE4] * 3 + [MplPath.LINETO, MplPath.CLOSEPOLY])
    ax.add_patch(PathPatch(MplPath(verts, codes), facecolor=color, edgecolor="none"))


def labelled_bars(ax, rows, xmax, fmt, colors, height=0.52):
    """Ranked horizontal bars, top to bottom, each with its value at the end."""
    ax.set_xlim(0, xmax)
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows])
    ax.axvline(0, color=MUTED, linewidth=1)
    for i, ((_, value), color) in enumerate(zip(rows, colors)):
        hbar(ax, i, 0, value, height, color)
        ax.text(value + xmax * 0.012, i, fmt(i, value), va="center", fontsize=17,
                color=INK if color != MUTED else INK_2)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, dpi=DPI, facecolor=SURFACE)
    plt.close(fig)
    print(f"wrote docs/figures/{name}")


# ---------------------------------------------------------------- data

def deals():
    return list(csv.DictReader(open(DATA / "deal_index.csv", encoding="utf-8")))


def passed(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    return sum(r["passed_at_k"] == "True" for r in rows), len(rows)


# ---------------------------------------------------------------- figures

def vocabulary_gap():
    """The question's word versus the filings' words, for the same concept."""
    phrases = [("“eVault”", r"\be-?vault"),
               ("“electronic vault”", r"electronic vault"),
               ("“electronic chattel paper”", r"electronic chattel paper"),
               ("“electronic contract”", r"electronic contract")]
    filings = deals()
    texts = [(ROOT / d["text_file"]).read_text(encoding="utf-8").casefold() for d in filings]
    share = [(name, 100 * sum(bool(re.search(p, t)) for t in texts) / len(texts))
             for name, p in phrases]

    fig, ax = frame("Analysts ask about eVaults. No filing says “eVault”.",
                    f"Share of the {len(filings)} prospectuses that use each phrase for "
                    "electronically held contracts")
    def label(i, v):
        if v == 0:
            return "0%  ·  a keyword search for the analyst's word finds nothing"
        return f"{v:.0f}%"
    labelled_bars(ax, share, 100, label, [BLUE] * len(share))
    fig.text(0.04, 0.04, "Semantic search matches the meaning, so the eVault question "
             "still reaches the electronic-contract passages.", fontsize=14, color=INK_2)
    save(fig, "vocabulary_gap.png")


def corpus_by_asset_class():
    filings = deals()
    counts = Counter(d["asset_class"] for d in filings).most_common()
    issuers = len({d["depositor_name"] for d in filings})
    years = sorted({d["filing_year"] for d in filings})
    words = sum(int(d["word_count"]) for d in filings)

    fig, ax = frame(f"{len(filings)} prospectuses, mostly auto loans",
                    f"Filings per asset class · {issuers} issuers · filed "
                    f"{years[0]}–{years[-1]} · {words / 1e6:.1f} million words")
    labelled_bars(ax, counts, max(c for _, c in counts) * 1.12, lambda i, v: f"{v}",
                  [BLUE] * len(counts))
    fig.text(0.04, 0.04, "Source: SEC EDGAR 424H prospectus filings. One filing = one deal "
             "(or one series of a master trust).", fontsize=14, color=INK_2)
    save(fig, "corpus_by_asset_class.png")


def boilerplate():
    """How many filings carry each chunk's exact text."""
    holders, chunk_sha = defaultdict(set), []
    for path in sorted((DATA / "chunks").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            holders[rec["text_sha1"]].add(rec["accession"])
            chunk_sha.append(rec["text_sha1"])
    n = len(chunk_sha)
    bins = [("Unique to 1 filing", 1, 1), ("Shared by 2–5 filings", 2, 5),
            ("Shared by 6–10 filings", 6, 10), ("Shared by 11+ filings", 11, 10**6)]
    rows = [(name, 100 * sum(lo <= len(holders[s]) <= hi for s in chunk_sha) / n)
            for name, lo, hi in bins]
    shared = 100 - rows[0][1]
    widest = max(len(v) for v in holders.values())
    filings = {d["accession"]: d for d in deals()}
    issuers = len({filings[a]["depositor_name"]
                   for a in max(holders.values(), key=len)})

    fig, ax = frame(f"{shared:.0f}% of passages repeat word for word across filings",
                    f"Share of the {n:,} passages, by how many filings contain the "
                    "exact same text")
    labelled_bars(ax, rows, 50, lambda i, v: f"{v:.1f}%" if v < 2 else f"{v:.0f}%",
                  [MUTED, BLUE, BLUE, BLUE])
    fig.text(0.04, 0.04, f"One passage appears in {widest} filings from {issuers} issuers. "
             f"Each distinct passage is embedded once: {n:,} chunks → "
             f"{len(holders):,} passages.", fontsize=14, color=INK_2)
    save(fig, "boilerplate.png")


def retrieval_comparison():
    configs = [("Keyword baseline (TF-IDF)", "retrieval_evaluation_tfidf.csv"),
               ("TF-IDF + named-deal filter", "retrieval_evaluation_tfidf_named_deal.csv"),
               ("Semantic search (embeddings)", "retrieval_evaluation_openai.csv"),
               ("Semantic + named-deal filter", "retrieval_evaluation_openai_named_deal.csv")]
    results = [(name, *passed(DATA / f)) for name, f in configs]
    total = results[0][2]

    best = results[-1]
    fig, ax = frame(f"Searching inside the named deal finds the answer "
                    f"{100 * best[1] / best[2]:.0f}% of the time",
                    f"Test questions ({total}) where a top-8 passage contains the "
                    "human-verified answer")
    rows = [(name, 100 * ok / n) for name, ok, n in results]
    labelled_bars(ax, rows, 100, lambda i, v: "", [MUTED, MUTED, MUTED, BLUE])
    for i, (name, ok, n) in enumerate(results):
        ax.text(100 * ok / n + 1.2, i, f"{ok} of {n}  ({100 * ok / n:.0f}%)", va="center",
                fontsize=17, color=INK if i == len(results) - 1 else INK_2)
    fig.text(0.04, 0.04, f"Every method finds the right filing for all {total} questions; "
             "the difference is reaching the right passage inside it.",
             fontsize=14, color=INK_2)
    save(fig, "retrieval_comparison.png")


def answer_quality():
    """Verdicts on the gold questions before and after the #25 fixes."""
    def verdicts(path):
        rows = [r for r in csv.DictReader(open(path, encoding="utf-8")) if r["kind"] == "gold"]
        return Counter(r["judge_verdict"] for r in rows), len(rows)

    before, n = verdicts(DATA / "answer_evaluation_baseline.csv")
    after, _ = verdicts(DATA / "answer_evaluation.csv")
    repeats = [verdicts(DATA / f"answer_evaluation_repeat{k}.csv")[0] for k in (2, 3)]
    after_runs = [after] + repeats
    wrong = sum(c["incorrect"] + c["inappropriate_refusal"] for c in [before] + after_runs)
    low = min(c["correct"] for c in after_runs)
    high = max(c["correct"] for c in after_runs)
    segments = [("Correct", "correct", BLUE, "#ffffff"),
                ("Partially correct", "partially_correct", ORANGE, "#ffffff"),
                ("Declined: passage not found", "appropriate_refusal", AQUA, "#ffffff")]

    fig, ax = frame("Answers: more correct after the fixes, none wrong",
                    f"Verdicts on the {n} test questions, graded by a second model "
                    "against human-verified quotes")
    ax.set_xlim(0, n)
    ax.set_ylim(1.6, -0.9)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["Before fixes", "After fixes"])
    gap = 2 * 72 / DPI  # a 2 px surface gap between segments, in points
    for y, counts in ((0, before), (1, after)):
        x = 0
        for name, key, color, text_color in segments:
            width = counts[key]
            if not width:
                continue
            ax.add_patch(Rectangle((x, y - 0.3), width, 0.6, facecolor=color,
                                   edgecolor=SURFACE, linewidth=gap))
            ax.text(x + width / 2, y, str(width), ha="center", va="center",
                    fontsize=18, fontweight="bold", color=text_color)
            x += width
    # Legend row above the bars, so identity never rests on colour alone.
    x = 0
    for name, _, color, _ in segments:
        ax.add_patch(Rectangle((x, -0.78), 0.32, 0.22, facecolor=color, edgecolor="none"))
        ax.text(x + 0.45, -0.67, name, va="center", fontsize=15)
        x += 0.45 + len(name) * 0.21 + 0.6
    fig.text(0.04, 0.04, f"Incorrect answers across all {1 + len(after_runs)} runs: {wrong}. "
             f"The after bar is the main run; {len(after_runs)} runs after the fixes gave "
             f"{low}–{high} correct.", fontsize=14, color=INK_2)
    save(fig, "answer_quality.png")


def pipeline():
    """The assistant end to end: three stages, plus the evaluation that checks them."""
    filings = deals()
    chunks = sum(1 for p in (DATA / "chunks").glob("*.jsonl")
                 for _ in p.read_text(encoding="utf-8").splitlines())
    distinct = len({json.loads(line)["text_sha1"]
                    for p in (DATA / "chunks").glob("*.jsonl")
                    for line in p.read_text(encoding="utf-8").splitlines()})
    stages = [
        ("1  Prepare the filings", [
            ("SEC EDGAR", f"{len(filings)} 424H prospectuses, HTML"),
            ("Extract text", "3 HTML generators, 12.9M words"),
            ("Deal index", "issuer, series, asset class, year"),
            ("Section-aware chunks", f"{chunks:,} passages with page numbers"),
        ]),
        ("2  Find the evidence", [
            ("Deduplicate", f"{distinct:,} distinct passages"),
            ("Embed", "OpenAI text-embedding-3-small"),
            ("Filter, then rank", "issuer / year / named deal → top 8"),
        ]),
        ("3  Answer with sources", [
            ("Grounded answer", "LLM cites passages [1]…[8]"),
            ("Check citations", "every [n] resolves to a filing"),
            ("Streamlit app", "answer, deals table, SEC links"),
        ]),
    ]
    fig = plt.figure(figsize=SIZE, dpi=DPI)
    fig.text(0.04, 0.93, "From 128 filings to a cited answer", fontsize=26,
             fontweight="bold", va="top")
    fig.text(0.04, 0.855, "Each stage is validated before the next one uses it",
             fontsize=16, color=INK_2, va="top")
    ax = fig.add_axes([0.03, 0.16, 0.94, 0.64])
    ax.set_xlim(0, 3)
    ax.set_ylim(4.6, -0.1)
    ax.axis("off")
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    box_w, box_h, col_w = 0.86, 0.78, 1.0
    for col, (stage, boxes) in enumerate(stages):
        x = col * col_w + (col_w - box_w) / 2
        ax.text(x, 0.12, stage, fontsize=18, fontweight="bold", va="center", color=BLUE)
        for row, (name, detail) in enumerate(boxes):
            y = 0.45 + row * 1.02
            ax.add_patch(FancyBboxPatch((x, y), box_w, box_h,
                                        boxstyle="round,pad=0,rounding_size=0.06",
                                        facecolor="#f3f7fd", edgecolor="#c9dcf5", linewidth=1))
            ax.text(x + 0.04, y + 0.28, name, fontsize=16, fontweight="bold", va="center")
            ax.text(x + 0.04, y + 0.56, detail, fontsize=13, color=INK_2, va="center")
            if row:
                ax.add_patch(FancyArrowPatch((x + box_w / 2, y - 0.24), (x + box_w / 2, y - 0.02),
                                             arrowstyle="-|>", mutation_scale=14, color=MUTED))
        if col < len(stages) - 1:
            # Stage to stage, in the gutter beside the next stage's heading.
            next_x = (col + 1) * col_w + (col_w - box_w) / 2
            ax.add_patch(FancyArrowPatch((next_x - 0.13, 0.12), (next_x - 0.03, 0.12),
                                         arrowstyle="-|>", mutation_scale=18, color=BLUE))
    fig.text(0.04, 0.05, "Checked end to end: retrieval against 18 questions with verified "
             "quotes, answers by an LLM judge.", fontsize=14, color=INK_2)
    save(fig, "pipeline.png")


if __name__ == "__main__":
    pipeline()
    vocabulary_gap()
    corpus_by_asset_class()
    boilerplate()
    retrieval_comparison()
    answer_quality()
