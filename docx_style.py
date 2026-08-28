"""Shared Word styling and low-level OOXML helpers.

Extracted so the assessed report and the tutorial are visibly the same document
family without either script owning the other's layout. python-docx exposes no
API for fields, paragraph shading or page-numbering restarts, so those are built
directly from OOXML elements here rather than in two places.
"""

from __future__ import annotations

from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

__all__ = [
    "BODY_FONT", "MONO_FONT", "BODY_SIZE", "LINE_SPACING", "MARGIN",
    "HEADING_COLOUR", "CAPTION_COLOUR", "PLACEHOLDER_FILL", "CODE_FILL",
    "add_field", "add_seq_field", "shade", "exclude_from_toc",
    "restart_page_numbering", "build_styles", "style_table", "header_row",
    "add_page_number_footer", "add_code_block", "add_rich_text",
]

BODY_FONT = "Calibri"
MONO_FONT = "Consolas"
BODY_SIZE = Pt(12)
LINE_SPACING = 1.5
MARGIN = Cm(2.54)
HEADING_COLOUR = RGBColor(0x1F, 0x3B, 0x63)
CAPTION_COLOUR = RGBColor(0x44, 0x44, 0x44)
PLACEHOLDER_FILL = "D9D9D9"
CODE_FILL = "F2F4F7"


# --- fields -----------------------------------------------------------------


def _field_run(paragraph, char_type: str, dirty: bool = False):
    run = paragraph.add_run()
    element = OxmlElement("w:fldChar")
    element.set(qn("w:fldCharType"), char_type)
    if dirty:
        element.set(qn("w:dirty"), "true")
    run._r.append(element)


def _instruction(paragraph, text: str):
    run = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = text
    run._r.append(instr)


def add_field(paragraph, instruction: str, placeholder: str = "") -> None:
    """Insert a field code such as TOC or PAGE.

    `dirty` asks Word to recalculate the field when the document opens, which is
    what lets the contents populate without the reader knowing to press F9.
    """
    _field_run(paragraph, "begin", dirty=True)
    _instruction(paragraph, instruction)
    _field_run(paragraph, "separate")
    if placeholder:
        paragraph.add_run(placeholder)
    _field_run(paragraph, "end")


def add_seq_field(paragraph, name: str, cached: int | None = None) -> None:
    """A SEQ counter, so Word owns numbering and renumbers on insertion.

    `cached` supplies the field's displayed result. Without it the caption reads
    "Fig :" until the reader presses F9, and a PDF exported before that keeps the
    blank permanently. Word recomputes the value on any field update, so the
    cached number is a display fallback rather than a second source of truth.
    """
    _field_run(paragraph, "begin", dirty=True)
    _instruction(paragraph, f" SEQ {name} \\* ARABIC ")
    if cached is not None:
        _field_run(paragraph, "separate")
        paragraph.add_run(str(cached))
    _field_run(paragraph, "end")


def add_page_number_footer(section) -> None:
    section.footer.is_linked_to_previous = False
    paragraph = section.footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _field_run(paragraph, "begin")
    _instruction(paragraph, " PAGE ")
    _field_run(paragraph, "end")


# --- paragraph-level OOXML --------------------------------------------------


def shade(paragraph, fill: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    paragraph._p.get_or_add_pPr().append(shd)


def exclude_from_toc(paragraph):
    """Keep a heading out of the table of contents.

    Front-matter headings carry Heading 1 formatting for visual consistency, but
    listing them inside the contents they introduce is noise. Outline level 9 is
    Word's body-text level, which the TOC \\o switch ignores while leaving the
    visual style untouched.
    """
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), "9")
    paragraph._p.get_or_add_pPr().append(outline)
    return paragraph


def restart_page_numbering(section, start: int = 1) -> None:
    pg = OxmlElement("w:pgNumType")
    pg.set(qn("w:start"), str(start))
    section._sectPr.append(pg)


# --- styles -----------------------------------------------------------------


def build_styles(document) -> None:
    """Apply the house style. Safe to call once per document."""
    normal = document.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = BODY_SIZE
    normal.paragraph_format.line_spacing = LINE_SPACING
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for name, size, space_before in (("Heading 1", 18, 18), ("Heading 2", 14, 12)):
        style = document.styles[name]
        style.font.name = BODY_FONT
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = HEADING_COLOUR
        style.paragraph_format.space_before = Pt(space_before)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.15
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        style.quick_style = True

    caption = document.styles["Caption"]
    caption.font.name = BODY_FONT
    caption.font.size = Pt(10)
    caption.font.italic = True
    caption.font.bold = False
    caption.font.color.rgb = CAPTION_COLOUR
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_after = Pt(14)
    caption.paragraph_format.line_spacing = 1.0

    code = document.styles.add_style("InlineCode", WD_STYLE_TYPE.CHARACTER)
    code.font.name = MONO_FONT
    code.font.size = Pt(10.5)

    # Commands and captured output. Left-aligned and single-spaced: justifying a
    # terminal transcript inserts spaces that change what the reader would type.
    block = document.styles.add_style("CodeBlock", WD_STYLE_TYPE.PARAGRAPH)
    block.base_style = document.styles["Normal"]
    block.font.name = MONO_FONT
    block.font.size = Pt(10)
    block.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    block.paragraph_format.line_spacing = 1.0
    block.paragraph_format.space_after = Pt(0)
    block.paragraph_format.left_indent = Cm(0.5)

    refs = document.styles.add_style("ReferenceEntry", WD_STYLE_TYPE.PARAGRAPH)
    refs.base_style = document.styles["Normal"]
    refs.paragraph_format.left_indent = Cm(1.27)
    refs.paragraph_format.first_line_indent = Cm(-1.27)
    refs.paragraph_format.space_after = Pt(10)
    refs.paragraph_format.line_spacing = 1.5


# --- content helpers --------------------------------------------------------


def add_rich_text(document, text: str, style: str | None = None):
    """One paragraph, styling `backticked` spans in the monospace character style."""
    paragraph = document.add_paragraph(style=style)
    for index, part in enumerate(text.split("`")):
        if not part:
            continue
        run = paragraph.add_run(part)
        if index % 2 == 1:
            run.style = document.styles["InlineCode"]
    return paragraph


def add_code_block(document, lines: str) -> None:
    """A shaded, monospaced transcript block.

    Each line is its own paragraph so Word never reflows a command across two
    lines in a way that would change what the reader copies out of it.
    """
    rows = lines.strip("\n").split("\n")
    for position, line in enumerate(rows):
        paragraph = document.add_paragraph(line or " ", style="CodeBlock")
        shade(paragraph, CODE_FILL)
        if position == 0:
            paragraph.paragraph_format.space_before = Pt(8)
        if position == len(rows) - 1:
            paragraph.paragraph_format.space_after = Pt(12)


def style_table(table) -> None:
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row in table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.line_spacing = 1.0
                paragraph.paragraph_format.space_after = Pt(2)
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in paragraph.runs:
                    run.font.size = Pt(10)


def header_row(table, headings: list[str]) -> None:
    for index, heading in enumerate(headings):
        cell = table.cell(0, index)
        cell.text = ""
        run = cell.paragraphs[0].add_run(heading)
        run.bold = True
