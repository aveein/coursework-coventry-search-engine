"""Build the run-and-explain tutorial as a .docx.

    python3 build_tutorial.py
    python3 build_tutorial.py --out Tutorial.docx

Layout only; prose lives in `tutorial_content.py`. Styling is shared with the
assessed report through `docx_style`, so the two documents read as one family
without either script owning the other's formatting.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.shared import Cm, Pt, RGBColor

import tutorial_content as content
from docx_style import (
    CODE_FILL,
    HEADING_COLOUR,
    MARGIN,
    add_code_block,
    add_field,
    add_page_number_footer,
    add_rich_text,
    build_styles,
    exclude_from_toc,
    header_row,
    restart_page_numbering,
    shade,
    style_table,
)

OUTPUT_FILL = "EDEFF2"
NOTE_FILL = "FFF4CE"

inserts: list[str] = []


def build_title_page(document: Document, meta: dict) -> None:
    for _ in range(5):
        document.add_paragraph()

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(meta["title"])
    run.bold = True
    run.font.size = Pt(30)
    run.font.color.rgb = HEADING_COLOUR
    title.paragraph_format.space_after = Pt(6)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(meta["subtitle"])
    run.font.size = Pt(14)
    run.italic = True
    subtitle.paragraph_format.space_after = Pt(40)

    for text, size, bold in (
        (meta["module"], 15, True),
        (meta["author"], 13, False),
        (f"Student ID: {meta['student_id']}", 13, False),
        (meta["date"], 12, False),
    ):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(8)
        entry = paragraph.add_run(text)
        entry.font.size = Pt(size)
        entry.bold = bold

    inserts.extend(
        value for value in meta.values()
        if isinstance(value, str) and value.startswith("[INSERT")
    )


def build_contents(document: Document) -> None:
    document.add_page_break()
    exclude_from_toc(document.add_paragraph("Contents", style="Heading 1"))
    toc = document.add_paragraph()
    toc.paragraph_format.tab_stops.add_tab_stop(
        Cm(16.0), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS
    )
    add_field(
        toc,
        r' TOC \o "1-2" \h \z \u ',
        "Press Ctrl+A then F9 to populate this table.",
    )


def start_body_section(document: Document):
    """Body section with its own footer, so the title page carries no number."""
    section = document.add_section(WD_SECTION.NEW_PAGE)
    section.left_margin = section.right_margin = MARGIN
    section.top_margin = section.bottom_margin = MARGIN
    restart_page_numbering(section, 1)
    add_page_number_footer(section)
    return section


def add_output_block(document: Document, text: str) -> None:
    """Captured terminal output, tinted differently from a command to type.

    The visual distinction is functional: a reader skimming for something to run
    should not have to parse prose to tell a command from its result.
    """
    rows = text.strip("\n").split("\n")
    for position, line in enumerate(rows):
        paragraph = document.add_paragraph(line or " ", style="CodeBlock")
        shade(paragraph, OUTPUT_FILL)
        for run in paragraph.runs:
            run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        if position == 0:
            paragraph.paragraph_format.space_before = Pt(6)
        if position == len(rows) - 1:
            paragraph.paragraph_format.space_after = Pt(12)


def add_note(document: Document, text: str) -> None:
    paragraph = add_rich_text(document, text)
    paragraph.paragraph_format.left_indent = Cm(0.5)
    paragraph.paragraph_format.right_indent = Cm(0.5)
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(12)
    for run in paragraph.runs:
        run.font.size = Pt(11)
    shade(paragraph, NOTE_FILL)


def add_table(document: Document, spec: tuple) -> None:
    columns, rows = spec
    table = document.add_table(rows=1, cols=len(columns))
    header_row(table, columns)
    for values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(values):
            cells[index].text = ""
            # First column of a reference table is an identifier, so it is set in
            # the monospace style rather than body font.
            run = cells[index].paragraphs[0].add_run(value)
            if index == 0 and not value[0].isupper():
                run.style = document.styles["InlineCode"]
    style_table(table)


def add_troubleshooting(document: Document) -> None:
    for symptom, remedy in content.TROUBLE:
        heading = add_rich_text(document, symptom, style="Heading 2")
        heading.paragraph_format.space_before = Pt(12)
        add_rich_text(document, remedy)


def build(out_path: Path) -> None:
    document = Document()
    build_styles(document)

    first = document.sections[0]
    first.left_margin = first.right_margin = MARGIN
    first.top_margin = first.bottom_margin = MARGIN

    build_title_page(document, content.META)
    build_contents(document)
    start_body_section(document)

    for element in content.DOCUMENT:
        kind = element[0]
        if kind == "h1":
            document.add_paragraph(element[1], style="Heading 1")
        elif kind == "h2":
            document.add_paragraph(element[1], style="Heading 2")
        elif kind == "p":
            paragraph = add_rich_text(document, element[1])
            inserts.extend(re.findall(r"\[INSERT: [^\]]+\]", element[1]))
        elif kind == "code":
            add_code_block(document, element[1])
        elif kind == "out":
            add_output_block(document, element[1])
        elif kind == "note":
            add_note(document, element[1])
        elif kind == "table":
            add_table(document, element[1])
        elif kind == "trouble":
            add_troubleshooting(document)
        else:
            raise ValueError(f"unknown element type {kind!r} in tutorial_content.DOCUMENT")

    document.save(out_path)

    headings = sum(1 for e in content.DOCUMENT if e[0] in ("h1", "h2"))
    blocks = sum(1 for e in content.DOCUMENT if e[0] in ("code", "out"))
    print(f"written: {out_path}")
    print(f"  {headings} headings, {blocks} command/output blocks, "
          f"{len(content.TROUBLE)} troubleshooting entries")
    if inserts:
        unique = list(dict.fromkeys(inserts))
        print(f"\nVALUES YOU MUST SUPPLY ({len(unique)}):")
        for item in unique:
            print(f"  - {item}")
    print("\nIn Word: press Ctrl+A then F9 to populate the contents.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the run-and-explain tutorial.")
    parser.add_argument("--out", type=Path, default=Path(content.META["filename"]))
    build(parser.parse_args(argv).out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
