"""Pure painting helpers for the TUI: colour ramps, dithered gradients and textures."""

from __future__ import annotations

import math

from rich.text import Text

from . import theme


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    """Blend two hex colours; t=0 is a, t=1 is b."""
    t = max(0.0, min(1.0, t))
    ar, ag, ab = _rgb(a)
    br, bg, bb = _rgb(b)
    return (
        f"#{round(ar + (br - ar) * t):02x}"
        f"{round(ag + (bg - ag) * t):02x}"
        f"{round(ab + (bb - ab) * t):02x}"
    )


def ramp(stops: list[str] | tuple[str, ...], t: float) -> str:
    """Walk a colour ramp in even steps."""
    t = max(0.0, min(1.0, t))
    position = t * (len(stops) - 1)
    index = min(int(position), len(stops) - 2)
    return mix(stops[index], stops[index + 1], position - index)


def noise(x: int, y: int, seed: int = 0) -> float:
    """Deterministic value in 0..1 for one grid cell."""
    value = math.sin(x * 12.9898 + y * 78.233 + seed * 37.719) * 43758.5453
    return value - math.floor(value)


def gradient_text(
    text: str,
    stops: list[str] | tuple[str, ...],
    *,
    bold: bool = False,
    seed: int = 0,
) -> Text:
    """One line whose colours run through a ramp with a fine grain."""
    out = Text(no_wrap=True)
    span = max(1, len(text) - 1)
    for x, char in enumerate(text):
        color = ramp(stops, x / span)
        color = mix(color, theme.INK, 0.22 * noise(x, seed, seed))
        out.append(char, style=f"bold {color}" if bold else color)
    return out


def textured_rule(
    width: int,
    stops: list[str] | tuple[str, ...],
    *,
    tick: int = 0,
    seed: int = 0,
) -> Text:
    """A hairline rule with a gradient and a very slow moving grain."""
    out = Text(no_wrap=True)
    span = max(1, width - 1)
    phase = tick * 0.09
    for x in range(width):
        color = ramp(stops, x / span)
        grain = 0.5 + 0.5 * noise(x, 0, seed)
        wave = 0.5 + 0.5 * math.sin(x * 0.18 - phase + seed * 0.7)
        breath = 0.5 + 0.5 * math.sin(x * 0.06 + phase * 0.45 + seed)
        shade = 0.16 + 0.30 * (1.0 - wave) + 0.12 * (1.0 - breath)
        color = mix(color, theme.INK, min(0.8, shade))
        glyph = "╌" if grain < 0.22 else "─"
        if grain > 0.92:
            glyph = "·"
        out.append(glyph, style=color)
    return out


def shimmer_text(
    text: str,
    tick: int,
    *,
    base: str = theme.MUTED,
    highlight: str = theme.ROSE,
) -> Text:
    """Text in a dim base colour with a soft travelling highlight."""
    out = Text(no_wrap=True)
    span = max(1, len(text))
    head = (tick * 0.9) % (span + 10) - 5
    for x, char in enumerate(text):
        glow = max(0.0, 1.0 - abs(x - head) / 5.0)
        color = mix(base, highlight, glow)
        out.append(char, style=f"bold {color}" if glow > 0.55 else color)
    return out


def cover(
    width: int,
    height: int,
    seed: int,
    *,
    fade: float = 0.0,
    phase: float = 0.0,
) -> list[list[tuple[str, str]]]:
    """A small dithered gradient block; each seed draws its own aurora."""
    glyphs = " ░░▒▒▓▓▓█"
    stops = (theme.ROSE_DEEP, theme.ROSE, theme.ROSE_SOFT)
    rows: list[list[tuple[str, str]]] = []
    for y in range(height):
        row: list[tuple[str, str]] = []
        for x in range(width):
            wave = 0.5 + 0.5 * math.sin(x * 0.6 + y * 1.2 + seed * 0.9)
            drift = 0.5 + 0.5 * math.sin(x * 0.25 - y * 0.7 + seed * 0.5)
            value = 0.50 * noise(x, y, seed) + 0.30 * wave + 0.20 * drift
            glyph = glyphs[min(len(glyphs) - 1, int(value * len(glyphs)))]
            # The dither stays still; a slow glow travels through the colours.
            glow = 0.5 + 0.5 * math.sin(phase * 0.7 + x * 0.35 - y * 0.5 + seed)
            color = ramp(stops, min(1.0, value + 0.18 * (glow - 0.5)))
            if fade:
                color = mix(color, theme.PANEL, fade)
            row.append((glyph, color))
        rows.append(row)
    return rows


def card_wash(
    x: int,
    y: int,
    width: int,
    seed: int,
    selected: bool,
    *,
    phase: float = 0.0,
) -> str:
    """Dithered gradient wash behind a card's text."""
    if selected:
        base, glow = "#120e12", "#2b111d"
    else:
        base, glow = "#0d0b0d", "#151014"
    horizontal = 1.0 - 0.55 * (x / max(1, width - 1))
    drift = 0.5 + 0.5 * math.sin(x * 0.06 - phase * 0.5 + y * 0.4)
    t = (0.20 + 0.45 * noise(x, y, seed) + 0.15 * drift) * horizontal
    return mix(base, glow, min(1.0, t))


class Canvas:
    """A grid of characters, each with its own foreground and background colour."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.cells = [[[" ", "", ""] for _ in range(width)] for _ in range(height)]

    def put(self, x: int, y: int, text: str, style: str) -> None:
        """Write text at x, y, keeping each cell's background."""
        if not 0 <= y < self.height:
            return
        for offset, char in enumerate(text):
            column = x + offset
            if 0 <= column < self.width:
                self.cells[y][column][0] = char
                self.cells[y][column][1] = style

    def put_pairs(self, x: int, y: int, pairs: list[tuple[str, str]]) -> None:
        """Write characters that each carry their own colour."""
        if not 0 <= y < self.height:
            return
        for offset, (char, style) in enumerate(pairs):
            column = x + offset
            if 0 <= column < self.width:
                self.cells[y][column][0] = char
                self.cells[y][column][1] = style

    def to_text(self) -> Text:
        """The grid as one Rich Text, merging runs that share a style."""
        out = Text(no_wrap=True)
        for y, row in enumerate(self.cells):
            run: list[str] = []
            run_style: str | None = None
            for char, style, background in row:
                if background:
                    full = f"{style} on {background}" if style else f"on {background}"
                else:
                    full = style
                if full == run_style:
                    run.append(char)
                else:
                    if run:
                        out.append("".join(run), style=run_style)
                    run = [char]
                    run_style = full
            if run:
                out.append("".join(run), style=run_style)
            if y < self.height - 1:
                out.append("\n")
        return out
