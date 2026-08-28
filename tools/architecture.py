"""Draw the system architecture figure.

This is the one figure that is a diagram rather than a capture, because there is
nothing to photograph: the claim it makes is about how the components relate, and
the two relationships worth showing are the ones a directory listing hides --
that one analyzer serves both indexing and querying, and that the same analyzer
also serves the clustering task.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt

INK = "#1f3b63"
MUTED = "#5f6368"
ACCENT = "#1a73e8"
SHARED = "#b8860b"


def _box(ax, x, y, w, h, label, sub="", fill="#ffffff", edge=INK, lw=1.4, fontsize=9):
    ax.add_patch(patches.FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
        facecolor=fill, edgecolor=edge, linewidth=lw))
    ax.text(x + w / 2, y + h / 2 + (0.018 if sub else 0), label,
            ha="center", va="center", fontsize=fontsize, weight="bold", color=INK)
    if sub:
        ax.text(x + w / 2, y + h / 2 - 0.030, sub, ha="center", va="center",
                fontsize=fontsize - 2, color=MUTED)


def _arrow(ax, start, end, colour=MUTED, style="-|>", lw=1.3, ls="-", rad=0.0):
    ax.annotate("", xy=end, xytext=start,
                arrowprops=dict(arrowstyle=style, color=colour, linewidth=lw,
                                linestyle=ls, shrinkA=2, shrinkB=2,
                                connectionstyle=f"arc3,rad={rad}"))


def draw(path: str | Path) -> Path:
    fig, ax = plt.subplots(figsize=(12.0, 7.0))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")

    ax.text(0.5, 0.975, "Vertical search engine \u2014 component architecture",
            ha="center", fontsize=13.5, weight="bold", color=INK)

    # --- external source ---------------------------------------------------
    _box(ax, 0.04, 0.855, 0.22, 0.075, "PurePortal", "pureportal.coventry.ac.uk",
         fill="#f1f3f4", edge=MUTED)

    # --- crawler -----------------------------------------------------------
    ax.add_patch(patches.FancyBboxPatch((0.015, 0.415), 0.29, 0.375,
                 boxstyle="round,pad=0.012,rounding_size=0.02",
                 facecolor="#f8fbff", edgecolor=ACCENT, linewidth=1.0, linestyle="--"))
    ax.text(0.16, 0.760, "crawler/", ha="center", fontsize=10, style="italic", color=ACCENT)
    _box(ax, 0.035, 0.655, 0.25, 0.075, "robots.py", "directives \u00b7 Crawl-delay \u00b7 TDM \u00b7 prose")
    _box(ax, 0.035, 0.545, 0.25, 0.075, "fetcher.py", "rate limit \u00b7 backoff \u00b7 conditional GET")
    _box(ax, 0.035, 0.435, 0.25, 0.075, "discover.py + parsers", "sitemap \u2192 members \u2192 outputs")

    # --- corpus and the shared analyzer ------------------------------------
    _box(ax, 0.375, 0.655, 0.215, 0.075, "publications.json", "crawled corpus",
         fill="#fff8e1", edge=SHARED)
    _box(ax, 0.375, 0.480, 0.215, 0.082, "indexer/preprocess.py",
         "ONE shared analyzer", fill="#fff4d6", edge=SHARED, lw=2.2)
    _box(ax, 0.375, 0.300, 0.215, 0.078, "clustering/", "TF-IDF \u2192 k-means",
         fill="#fff8e1", edge=SHARED)

    # --- index -------------------------------------------------------------
    _box(ax, 0.680, 0.655, 0.285, 0.075, "inverted_index.py", "term \u2192 df, tf, positions")
    _box(ax, 0.680, 0.552, 0.285, 0.062, "index.json", "persisted postings",
         fill="#f1f3f4", edge=MUTED)

    # --- search ------------------------------------------------------------
    ax.add_patch(patches.FancyBboxPatch((0.660, 0.135), 0.325, 0.345,
                 boxstyle="round,pad=0.012,rounding_size=0.02",
                 facecolor="#f8fbff", edgecolor=ACCENT, linewidth=1.0, linestyle="--"))
    ax.text(0.822, 0.448, "search/", ha="center", fontsize=10, style="italic", color=ACCENT)
    _box(ax, 0.680, 0.340, 0.140, 0.068, "query.py", "terms + phrases", fontsize=8.5)
    _box(ax, 0.838, 0.340, 0.128, 0.068, "phrase.py", "positional", fontsize=8.5)
    _box(ax, 0.680, 0.252, 0.140, 0.068, "tfidf.py", "cosine", fontsize=8.5)
    _box(ax, 0.838, 0.252, 0.128, 0.068, "bm25.py", "BM25F", fontsize=8.5)
    _box(ax, 0.680, 0.158, 0.286, 0.068, "processor.py", "candidates \u2192 score \u2192 rank",
         fontsize=8.5)

    # --- presentation ------------------------------------------------------
    _box(ax, 0.040, 0.215, 0.215, 0.082, "web/ (Flask)", "search \u00b7 clusters",
         fill="#e8f0fe", edge=ACCENT)

    # --- flows -------------------------------------------------------------
    _arrow(ax, (0.150, 0.855), (0.150, 0.744), colour=ACCENT)
    _arrow(ax, (0.160, 0.655), (0.160, 0.633))
    _arrow(ax, (0.160, 0.545), (0.160, 0.523))
    _arrow(ax, (0.287, 0.472), (0.372, 0.665), rad=-0.22)
    _arrow(ax, (0.482, 0.655), (0.482, 0.575), colour=SHARED, lw=2.0)
    _arrow(ax, (0.482, 0.480), (0.482, 0.391), colour=SHARED, lw=2.0, ls=(0, (4, 3)))
    _arrow(ax, (0.592, 0.545), (0.677, 0.668), colour=SHARED, lw=2.0, rad=-0.18)
    _arrow(ax, (0.822, 0.655), (0.822, 0.627))
    _arrow(ax, (0.822, 0.552), (0.822, 0.482))
    _arrow(ax, (0.592, 0.505), (0.677, 0.374), colour=SHARED, lw=2.0, ls=(0, (4, 3)), rad=0.20)
    _arrow(ax, (0.677, 0.192), (0.258, 0.243), colour=ACCENT, rad=0.10)
    _arrow(ax, (0.375, 0.322), (0.258, 0.272), colour=ACCENT, rad=0.12)

    # --- legend, placed in the empty upper-middle band ---------------------
    ax.plot([], [], color=SHARED, lw=2.2, label="shared analysis pipeline")
    ax.plot([], [], color=ACCENT, lw=1.3, label="request / response")
    ax.plot([], [], color=MUTED, lw=1.3, label="data flow")
    ax.legend(loc="upper left", bbox_to_anchor=(0.345, 0.935), fontsize=8.5,
              frameon=True, framealpha=0.96, edgecolor="#d0d5dd")

    ax.text(0.5, 0.055,
            "The analyzer in indexer/preprocess.py is the only tokeniser in the system: it builds the "
            "index, parses queries and\nvectorises the clustering corpus \u2014 so documents and queries "
            "cannot diverge.",
            ha="center", fontsize=8.8, color=MUTED, style="italic")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path
