"""Render real command output and real source into figure images.

WHY RENDER RATHER THAN PHOTOGRAPH A TERMINAL
--------------------------------------------
The content is captured by actually running the command and reading its stdout,
so what appears in the image is real output, not a mock-up. Rendering it under
program control simply makes the result legible at report scale: a photographed
terminal is unreadable once scaled to the width of a page, and re-running the
same command produces the same figure, which a screenshot does not.

Nothing here fabricates content. Every function takes text or source that was
produced elsewhere and lays it out.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

__all__ = ["terminal_png", "code_png", "chrome_screenshot", "run_capture",
           "CapturedCommandFailed"]


class CapturedCommandFailed(RuntimeError):
    """A command captured for a figure failed; no figure is produced from it."""

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# A dark terminal palette, high contrast so the figure survives greyscale printing.
TERM_BG = (30, 33, 39)
TERM_CHROME = (46, 50, 58)
TERM_FG = (223, 228, 235)
TERM_DIM = (140, 148, 160)
TERM_ACCENT = (126, 200, 130)
TERM_WARN = (232, 156, 92)
TERM_KEY = (122, 176, 240)

CODE_BG = (252, 252, 253)
CODE_FG = (32, 34, 38)
CODE_COMMENT = (120, 128, 140)
CODE_KEYWORD = (150, 60, 160)
CODE_STRING = (30, 130, 90)
CODE_GUTTER = (168, 175, 186)

_KEYWORDS = {
    "def", "class", "return", "if", "elif", "else", "for", "while", "in", "not",
    "and", "or", "import", "from", "as", "with", "try", "except", "raise", "None",
    "True", "False", "is", "lambda", "yield", "continue", "break", "pass", "self",
}


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def _line_colour(line: str) -> tuple[int, int, int]:
    stripped = line.strip()
    if stripped.startswith("$"):
        return TERM_ACCENT
    if stripped.startswith(("WARNING", "!", "SOURCE REFUSED", "ABORTED")):
        return TERM_WARN
    if stripped.startswith("==="):
        return TERM_KEY
    if stripped.startswith("#"):
        return TERM_DIM
    return TERM_FG


def terminal_png(
    text: str,
    path: str | Path,
    title: str = "bash",
    font_size: int = 15,
    max_width: int = 118,
) -> Path:
    """Lay out captured stdout as a terminal window."""
    raw = text.rstrip("\n").split("\n")
    lines: list[str] = []
    for line in raw:
        line = line.replace("\t", "    ")
        # Wrap rather than clip: a truncated log line in a figure is worse than a
        # wrapped one, because the reader cannot tell something was removed.
        while len(line) > max_width:
            cut = line.rfind(" ", 0, max_width)
            cut = cut if cut > max_width // 2 else max_width
            lines.append(line[:cut])
            line = "  " + line[cut:].lstrip()
        lines.append(line)

    font = _font(MONO, font_size)
    bold = _font(MONO_BOLD, font_size)
    line_height = font_size + 6
    pad = 18
    chrome = 34
    width = pad * 2 + int(font.getlength("M") * max_width)
    height = chrome + pad * 2 + line_height * len(lines)

    image = Image.new("RGB", (width, height), TERM_BG)
    draw = ImageDraw.Draw(image)

    draw.rectangle([0, 0, width, chrome], fill=TERM_CHROME)
    for index, colour in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        draw.ellipse([16 + index * 20, 12, 26 + index * 20, 22], fill=colour)
    draw.text((86, 9), title, font=_font(MONO, font_size - 2), fill=TERM_DIM)

    y = chrome + pad
    for line in lines:
        colour = _line_colour(line)
        draw.text((pad, y), line, font=bold if line.strip().startswith("$") else font, fill=colour)
        y += line_height

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def code_png(
    source: str,
    path: str | Path,
    title: str,
    first_line: int = 1,
    font_size: int = 15,
) -> Path:
    """Render source with light syntax colouring and a line gutter."""
    lines = source.rstrip("\n").split("\n")
    font = _font(MONO, font_size)
    bold = _font(MONO_BOLD, font_size)
    header = _font(SANS_BOLD, font_size + 1)

    char = font.getlength("M")
    line_height = font_size + 7
    pad = 18
    chrome = 34
    gutter = int(char * (len(str(first_line + len(lines))) + 2))
    longest = max((len(line.replace("\t", "    ")) for line in lines), default=40)
    width = pad * 2 + gutter + int(char * min(max(longest, 50), 120))
    height = chrome + pad * 2 + line_height * len(lines)

    image = Image.new("RGB", (width, height), CODE_BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, width, chrome], fill=(238, 240, 244))
    draw.text((pad, 8), title, font=header, fill=(70, 76, 86))
    draw.line([(pad + gutter - 6, chrome), (pad + gutter - 6, height)], fill=(226, 229, 234))

    y = chrome + pad
    for offset, line in enumerate(lines):
        number = str(first_line + offset)
        draw.text((pad + gutter - 12 - font.getlength(number), y), number,
                  font=font, fill=CODE_GUTTER)
        text = line.replace("\t", "    ")
        stripped = text.strip()
        x = pad + gutter
        if stripped.startswith("#"):
            draw.text((x, y), text, font=font, fill=CODE_COMMENT)
        elif stripped.startswith(('"""', "'''")) or stripped.startswith(('"', "'")):
            draw.text((x, y), text, font=font, fill=CODE_STRING)
        else:
            # Word-level colouring: enough to read as code without pulling in a
            # highlighting dependency for four figures.
            cursor = x
            token = ""
            for character in text + " ":
                if character.isalnum() or character == "_":
                    token += character
                    continue
                if token:
                    colour = CODE_KEYWORD if token in _KEYWORDS else CODE_FG
                    use = bold if token in _KEYWORDS else font
                    draw.text((cursor, y), token, font=use, fill=colour)
                    cursor += use.getlength(token)
                    token = ""
                if character:
                    draw.text((cursor, y), character, font=font, fill=CODE_FG)
                    cursor += font.getlength(character)
        y += line_height

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def run_capture(command: list[str], cwd: str | Path = ".", timeout: int = 900,
                allow_exit_codes: tuple[int, ...] = (0,)) -> str:
    """Run a command and return its combined output, prefixed with the command.

    The `$` line is added so the figure shows what produced the output; the
    output itself is untouched.
    """
    printable = " ".join(command)
    result = subprocess.run(
        command, cwd=str(cwd), capture_output=True, text=True, timeout=timeout
    )
    body = (result.stdout or "") + (result.stderr or "")
    # A crashed command must never be rendered as evidence. One figure shipped
    # with a Traceback inside it before this check existed, and it was only
    # caught by looking at the document.
    # Some commands signal a defined outcome with a non-zero code -- the source
    # refusal exits 3 -- so the caller declares which codes are expected. A
    # traceback is never acceptable regardless of exit code.
    if result.returncode not in allow_exit_codes or "Traceback (most recent call last)" in body:
        raise CapturedCommandFailed(
            f"{printable} exited {result.returncode}\n{body.strip()[:600]}"
        )
    return f"$ {printable}\n{body}"


def chrome_screenshot(
    url: str,
    path: str | Path,
    width: int = 1280,
    height: int = 900,
    binary: str = "google-chrome",
) -> Path | None:
    """Screenshot a live page with headless Chrome, or None if it is unavailable."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                binary, "--headless=new", "--disable-gpu", "--no-sandbox",
                "--hide-scrollbars", f"--window-size={width},{height}",
                f"--screenshot={path}", url,
            ],
            capture_output=True, timeout=120, check=True,
        )
    except (subprocess.SubprocessError, FileNotFoundError):
        return None
    return path if path.exists() else None
