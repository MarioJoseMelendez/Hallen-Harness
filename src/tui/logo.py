"""Hallen lockup in terminal characters: Falen mark and wordmark.

The icon is the Falen mark redrawn as ASCII blocks; the wordmark is an ANSI-shadow
rendering of HALLEN. Everything here is plain text so the welcome screen can colour it.
"""

from __future__ import annotations

from dataclasses import dataclass

# The Falen mark, generated once from the logo source (the two lobes on the pink square).
ICON = (
    "  ▒▓███████▓▓▒",
    " ▓█████████████▓ ░▓▓▓▓███▓▒",
    "▓██████▒ ░▓██████░▓████████▒",
    "███████░  ▓██████▓ ░████████",
    "████████  ███████▓  ░███████",
    "░████████ ▒███████░ ░██████▓",
    "  ░▒▒▓▓▓▓▒ ▒██████████████▒",
    "             ▒▓████████▓▒",
)

_GLYPHS = {
    "H": ("██╗  ██╗", "██║  ██║", "███████║", "██╔══██║", "██║  ██║", "╚═╝  ╚═╝"),
    "A": (" █████╗ ", "██╔══██╗", "███████║", "██╔══██║", "██║  ██║", "╚═╝  ╚═╝"),
    "L": ("██╗     ", "██║     ", "██║     ", "██║     ", "███████╗", "╚══════╝"),
    "E": ("███████╗", "██╔════╝", "█████╗  ", "██╔══╝  ", "███████╗", "╚══════╝"),
    "N": ("███╗ ██╗", "████╗██║", "██╔████║", "██║╚███║", "██║ ╚██║", "╚═╝  ╚═╝"),
}

WORDMARK = tuple(
    " ".join(_GLYPHS[letter][row] for letter in "HALLEN") for row in range(6)
)

TAGLINE = ("Make science for everyone",)

ICON_WIDTH = max(len(line) for line in ICON)
WORD_WIDTH = max(len(line) for line in WORDMARK)
SIDE_BY_SIDE = ICON_WIDTH + 2 + WORD_WIDTH


@dataclass(frozen=True)
class Segment:
    """A run of text that shares one colour role: icon, word, tag or blank."""

    text: str
    role: str


def _padded(lines: tuple[str, ...] | list[str], width: int) -> list[str]:
    return [line.ljust(width) for line in lines]


def _tagline_rows() -> list[list[Segment]]:
    return [[Segment(text, "tag")] for text in TAGLINE]


def lockup(width: int, height: int = 99) -> list[list[Segment]]:
    """The lockup for a screen: side by side when it fits, stacked when it does not.

    On short stacked terminals the tagline is dropped so the menu still fits.
    """
    icon = _padded(ICON, ICON_WIDTH)
    word = _padded(WORDMARK, WORD_WIDTH)

    if width >= SIDE_BY_SIDE:
        height_rows = max(len(icon), len(word))
        icon_top = (height_rows - len(icon)) // 2
        word_top = (height_rows - len(word)) // 2
        rows: list[list[Segment]] = []
        for row in range(height_rows):
            icon_line = icon[row - icon_top] if 0 <= row - icon_top < len(icon) else " " * ICON_WIDTH
            word_line = word[row - word_top] if 0 <= row - word_top < len(word) else " " * WORD_WIDTH
            rows.append([Segment(icon_line, "icon"), Segment("  ", "blank"), Segment(word_line, "word")])
        rows.append([])
        rows.extend(_tagline_rows())
        return rows

    rows = [[Segment(line, "icon")] for line in icon]
    rows.append([])
    rows.extend([Segment(line, "word")] for line in word)
    if height >= 26:
        rows.append([])
        rows.extend(_tagline_rows())
    return rows
