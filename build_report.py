"""Build the assessed report as a .docx.

    python3 build_report.py                       # -> NAME_studentID.docx
    python3 build_report.py --out Avin_1234.docx

Layout only. Every word of prose lives in `report_content.py`.

Design notes
------------
* The table of contents and the list of figures are real Word field codes, not
  typed lists, so Word populates them on open or on Ctrl+A then F9. A typed list
  goes stale the moment a paragraph is added.
* Figure captions carry a `SEQ Fig` field, so numbering is maintained by Word and
  a figure inserted mid-document renumbers everything after it. The same counter
  is computed in Python for the "Fig N" references in the body prose.
* Numbers are resolved from the JSON files under `data/results/` at build time
  rather than typed into the prose, so the document cannot drift from the run
  that produced it. A missing file or key degrades into a visible
  `[INSERT: ...]` and a console warning -- never into a plausible-looking value.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.shared import Cm, Pt

import report_content as content
from docx_style import (
    HEADING_COLOUR,
    MARGIN,
    MONO_FONT,
    PLACEHOLDER_FILL,
    add_field,
    add_page_number_footer,
    add_seq_field,
    build_styles,
    exclude_from_toc,
    header_row,
    restart_page_numbering,
    shade,
    style_table,
)

WORD_BUDGET = 2000

FIGURE_DIRS = (Path("figures"), Path("data/figures"))

RESULT_FILES = {
    "eval": Path("data/results/evaluation.json"),
    "ksel": Path("data/results/k_selection.json"),
    "corpus": Path("data/results/corpus_summary.json"),
    "cmp_weighting": Path("data/results/comparison_weighting.json"),
    "cmp_stemming": Path("data/results/comparison_stemming.json"),
    "cmp_lsa": Path("data/results/comparison_lsa.json"),
    "cmp_algorithm": Path("data/results/comparison_algorithm.json"),
    "index": Path("data/results/index_stats.json"),
    "crawl": Path("data/results/crawl_summary.json"),
    "reteval": Path("data/results/retrieval_eval.json"),
    "recall": Path("data/results/corpus_recall.json"),
    "known": Path("data/results/known_item.json"),
    "target": Path("data/results/target_probe.json"),
}

TOKEN = re.compile(r"\{\{([a-z_]+):([A-Za-z0-9_.]+)(?:\|([^}]+))?\}\}")

section_words: list[list] = []   # [heading, words] in document order
missing_figures: list[str] = []
inserts: list[str] = []
unresolved: list[str] = []
body_words = 0
draft_words = 0
draft_sections = 0


# --- token and prose rendering ----------------------------------------------


def load_results() -> dict[str, dict]:
    loaded: dict[str, dict] = {}
    for alias, path in RESULT_FILES.items():
        if path.exists():
            try:
                loaded[alias] = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as error:
                print(f"  ! {path} is not valid JSON ({error})")
    return loaded


def dig(data, dotted: str):
    """Walk a dotted path, treating integer components as list indices."""
    current = data
    for part in dotted.split("."):
        if isinstance(current, list):
            current = current[int(part)]
        else:
            current = current[part]
    return current


def resolve_tokens(text: str, results: dict[str, dict]) -> str:
    """Replace {{alias:path|fmt}} with real values, or with a loud placeholder."""

    def replace(match: re.Match) -> str:
        alias, path, fmt = match.group(1), match.group(2), match.group(3)
        try:
            value = dig(results[alias], path)
        except (KeyError, IndexError, TypeError):
            note = f"[INSERT: {alias}.{path} — no value found in {RESULT_FILES.get(alias, alias)}]"
            unresolved.append(f"{alias}.{path}")
            return note
        return format(value, fmt) if fmt else str(value)

    return TOKEN.sub(replace, text)


def add_prose(document: Document, text: str, results: dict[str, dict], style: str | None = None):
    """Emit one paragraph, styling `backticked` spans as inline code."""
    global body_words
    text = resolve_tokens(text, results)
    inserts.extend(re.findall(r"\[INSERT: [^\]]+\]", text))

    paragraph = document.add_paragraph(style=style)
    # `code` -> monospace character style; *title* -> italic, which Harvard
    # requires for journal and book titles in the reference list.
    for token in re.split(r"(`[^`]+`|\*[^*]+\*)", text):
        if not token:
            continue
        if token.startswith("`") and token.endswith("`") and len(token) > 1:
            run = paragraph.add_run(token[1:-1])
            run.style = document.styles["InlineCode"]
        elif token.startswith("*") and token.endswith("*") and len(token) > 1:
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        else:
            paragraph.add_run(token)

    if style is None:
        # Count prose only: placeholders are not words the marker will read, and
        # DRAFT scaffolds are instructions to the author rather than report text,
        # so they are tracked separately instead of inflating the budget.
        countable = re.sub(r"\[INSERT: [^\]]+\]", "", text)
        global draft_words, draft_sections
        count = len(countable.split())
        if text.lstrip().startswith("DRAFT"):
            draft_words += count
            draft_sections += 1
        else:
            body_words += count
            if section_words:
                section_words[-1][1] += count
    return paragraph


def find_figure(filename: str) -> Path | None:
    for directory in FIGURE_DIRS:
        candidate = directory / filename
        if candidate.exists():
            return candidate
    return None


def add_figure(document: Document, filename: str, caption: str, number: int) -> None:
    path = find_figure(filename)
    if path is None:
        missing_figures.append(filename)
        placeholder = document.add_paragraph()
        placeholder.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = placeholder.add_run(f"[MISSING FIGURE: figures/{filename}]")
        run.font.name = MONO_FONT
        run.font.size = Pt(11)
        run.bold = True
        placeholder.paragraph_format.space_before = Pt(24)
        placeholder.paragraph_format.space_after = Pt(24)
        shade(placeholder, PLACEHOLDER_FILL)
    else:
        holder = document.add_paragraph()
        holder.alignment = WD_ALIGN_PARAGRAPH.CENTER
        holder.paragraph_format.space_after = Pt(4)
        usable = document.sections[-1].page_width - MARGIN * 2
        holder.add_run().add_picture(str(path), width=usable)

    figure_caption = document.add_paragraph(style="Caption")
    figure_caption.add_run("Fig ")
    add_seq_field(figure_caption, "Fig", cached=number)
    figure_caption.add_run(f": {caption}")


# --- tables -----------------------------------------------------------------


def add_table_missing(document: Document, what: str, path: Path) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(f"[MISSING TABLE: {what} — expected {path}]")
    run.font.name = MONO_FONT
    run.bold = True
    shade(paragraph, PLACEHOLDER_FILL)
    print(f"  ! table skipped: {what} (no {path})")


def add_contingency_table(document: Document, results: dict) -> None:
    data = results.get("eval")
    if not data:
        add_table_missing(document, "cluster/label contingency", RESULT_FILES["eval"])
        return
    table_data = data["contingency"]
    clusters = sorted(next(iter(table_data.values())).keys(), key=int)
    table = document.add_table(rows=1, cols=len(clusters) + 2)
    header_row(table, ["True category", *[f"Cluster {c}" for c in clusters], "Total"])
    for label, row in table_data.items():
        cells = table.add_row().cells
        cells[0].text = label
        for index, cluster in enumerate(clusters, start=1):
            cells[index].text = str(row[cluster])
        cells[-1].text = str(sum(row.values()))
    style_table(table)


def add_comparison_table(document: Document, results: dict, name: str) -> None:
    data = results.get(f"cmp_{name}")
    if not data:
        add_table_missing(document, f"{name} comparison", RESULT_FILES.get(f"cmp_{name}", name))
        return
    columns = [
        ("arm", "Arm", None),
        ("features", "Features", None),
        ("adjusted_rand_index", "ARI", ".3f"),
        ("adjusted_mutual_information", "AMI", ".3f"),
        ("homogeneity", "Homog.", ".3f"),
        ("completeness", "Compl.", ".3f"),
        ("silhouette_cosine", "Silhouette", ".3f"),
    ]
    table = document.add_table(rows=1, cols=len(columns))
    header_row(table, [title for _, title, _ in columns])
    for row in data["rows"]:
        cells = table.add_row().cells
        for index, (key, _, fmt) in enumerate(columns):
            cells[index].text = format(row[key], fmt) if fmt else str(row[key])
    style_table(table)


def add_known_item_table(document: Document, results: dict) -> None:
    """The known-item effectiveness table, built from the real run."""
    data = results.get("known")
    if not data:
        add_table_missing(document, "known-item evaluation", RESULT_FILES["known"])
        return
    table = document.add_table(rows=1, cols=6)
    header_row(table, ["Query built from", "Ranker", "Queries", "Success@1",
                       "Success@10", "MRR"])
    for arm in data["arms"]:
        label = ("the document's title" if arm["arm"] == "title"
                 else f"{arm['terms']} abstract terms")
        for ranker, stats in arm["rankers"].items():
            cells = table.add_row().cells
            cells[0].text = label
            cells[1].text = "TF-IDF (cosine)" if ranker == "tfidf" else "BM25F"
            cells[2].text = str(stats["queries"])
            cells[3].text = format(stats["success_at_1"], ".3f")
            cells[4].text = format(stats["success_at_10"], ".3f")
            cells[5].text = format(stats["mrr"], ".3f")
    style_table(table)


def add_ksweep_table(document: Document, results: dict) -> None:
    data = results.get("ksel")
    if not data:
        add_table_missing(document, "k sweep", RESULT_FILES["ksel"])
        return
    table = document.add_table(rows=1, cols=3)
    header_row(table, ["k", "Inertia", "Silhouette (cosine)"])
    for row in data["rows"]:
        cells = table.add_row().cells
        cells[0].text = str(row["k"])
        cells[1].text = format(row["inertia"], ".3f")
        cells[2].text = format(row["silhouette"], ".4f")
    style_table(table)


def add_blank_table(document: Document, title: str, columns: list[str], rows: list[str]) -> None:
    """A shaped, empty table for numbers only the author can supply."""
    table = document.add_table(rows=1, cols=len(columns))
    header_row(table, columns)
    for label in rows:
        cells = table.add_row().cells
        cells[0].text = label
        for index in range(1, len(columns)):
            cells[index].text = "[INSERT]"
    style_table(table)
    inserts.append(f"[INSERT: every cell of the '{title}' table]")


# --- front matter -----------------------------------------------------------


def build_title_page(document: Document, meta: dict) -> None:
    for _ in range(4):
        document.add_paragraph()

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(meta["title"])
    run.bold = True
    run.font.size = Pt(24)
    run.font.color.rgb = HEADING_COLOUR
    title.paragraph_format.space_after = Pt(36)

    for text, size, bold in (
        (meta["module"], 16, True),
        (meta["author"], 14, False),
        (f"Student ID: {meta['student_id']}", 14, False),
        (meta["submission_date"], 12, False),
    ):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(10)
        entry = paragraph.add_run(text)
        entry.font.size = Pt(size)
        entry.bold = bold
    inserts.extend(
        value for value in meta.values() if isinstance(value, str) and value.startswith("[INSERT")
    )


def build_contents(document: Document) -> None:
    document.add_page_break()
    exclude_from_toc(document.add_paragraph("Table of Contents", style="Heading 1"))
    toc = document.add_paragraph()
    toc.paragraph_format.tab_stops.add_tab_stop(
        Cm(16.0), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS
    )
    add_field(toc, r' TOC \o "1-2" \h \z \u ')

    document.add_page_break()
    exclude_from_toc(document.add_paragraph("List of Figures", style="Heading 1"))
    figures = document.add_paragraph()
    figures.paragraph_format.tab_stops.add_tab_stop(Cm(16.0), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    # \c keys the list to the SEQ identifier used by the captions.
    add_field(figures, r' TOC \h \z \c "Fig" ')


def start_numbered_section(document: Document):
    """Begin the body, with footer page numbers restarting at 1.

    The title page and contents sit in section 1 with no footer, so the brief's
    "no page number on the title page, numbering from the Introduction" is
    satisfied structurally rather than by hiding a number.
    """
    section = document.add_section(WD_SECTION.NEW_PAGE)
    section.left_margin = section.right_margin = MARGIN
    section.top_margin = section.bottom_margin = MARGIN
    restart_page_numbering(section, 1)

    add_page_number_footer(section)
    return section


# --- build ------------------------------------------------------------------


def build(out_path: Path) -> None:
    results = load_results()
    print(f"results loaded: {sorted(results) or 'none'}")

    document = Document()
    build_styles(document)

    first = document.sections[0]
    first.left_margin = first.right_margin = MARGIN
    first.top_margin = first.bottom_margin = MARGIN

    build_title_page(document, content.META)
    build_contents(document)
    start_numbered_section(document)

    figure_number = 0
    for element in content.DOCUMENT:
        kind = element[0]
        if kind == "h1":
            document.add_paragraph(element[1], style="Heading 1")
            section_words.append([element[1], 0])
        elif kind == "h2":
            document.add_paragraph(element[1], style="Heading 2")
        elif kind == "p":
            add_prose(document, element[1], results)
        elif kind == "fig":
            figure_number += 1
            add_figure(document, element[1], element[2], figure_number)
        elif kind == "table_contingency":
            add_contingency_table(document, results)
        elif kind == "table_comparison":
            add_comparison_table(document, results, element[1])
        elif kind == "table_known_item":
            add_known_item_table(document, results)
        elif kind == "table_ksweep":
            add_ksweep_table(document, results)
        elif kind == "table_blank":
            add_blank_table(document, element[1], element[2], element[3])
        elif kind == "refs":
            # Each entry is its own paragraph in the hanging-indent style, and none
            # of them count towards the body word budget.
            for entry in content.REFERENCES:
                add_prose(document, entry, results, style="ReferenceEntry")
        elif kind == "appendix":
            for item in content.APPENDIX_ITEMS:
                add_prose(document, item, results, style="List Bullet")
        else:
            raise ValueError(f"unknown element type {kind!r} in report_content.DOCUMENT")

    document.save(out_path)
    report(out_path, figure_number)


def report(out_path: Path, figure_count: int) -> None:
    print(f"\nwritten: {out_path}   ({figure_count} figures)")

    print(f"\nfinished prose:   {body_words} words")
    print(f"draft scaffolds:  {draft_words} words across {draft_sections} paragraphs "
          f"(instructions, not report text -- replace them)")
    if body_words > WORD_BUDGET:
        print(f"  !! ALREADY OVER BUDGET by {body_words - WORD_BUDGET} words (limit {WORD_BUDGET})")
    else:
        print(f"  {WORD_BUDGET - body_words} words of headroom for the {draft_sections} "
              f"sections still to write")

    if section_words:
        # Where the words actually are, so cutting is a decision about which
        # section can afford to lose one rather than a hunt through the file.
        print("\nwords by section (body prose only):")
        budget = WORD_BUDGET
        counted = [row for row in section_words if row[1] > 0]
        share = sum(row[1] for row in counted) or 1
        for heading, count in counted:
            target = round(budget * count / share)
            over = count - target
            flag = f"  <- {over:+d} vs its share" if abs(over) >= 25 else ""
            print(f"  {heading[:38]:<40}{count:>5}{flag}")

    if missing_figures:
        print(f"\nMISSING FIGURES ({len(missing_figures)}) — grey placeholders inserted:")
        for name in missing_figures:
            print(f"  - figures/{name}")

    if unresolved:
        print(f"\nUNRESOLVED RESULT TOKENS ({len(unresolved)}):")
        for name in sorted(set(unresolved)):
            print(f"  - {name}")

    if inserts:
        unique = list(dict.fromkeys(inserts))
        print(f"\nVALUES YOU MUST SUPPLY ({len(unique)}):")
        for item in unique:
            print(f"  - {item}")

    print(
        "\nIn Word: open the file, press Ctrl+A then F9 to populate the table of "
        "contents and the list of figures."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the assessed report as .docx.")
    parser.add_argument("--out", type=Path, default=Path(content.META["filename"]))
    args = parser.parse_args(argv)
    build(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
