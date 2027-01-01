"""The welcome animation: pink clouds clear from the middle and reveal the lockup."""

from __future__ import annotations

import math

from rich.text import Text

from . import theme
from .logo import Segment

FRAMES = 24
FRAME_SECONDS = 0.055

CLOUD_GLYPHS = "░▒▓█"
CLOUD_SHADES = (theme.ROSE_DEEP, theme.ROSE, theme.ROSE_SOFT)
ROLE_COLORS = {
    "icon": theme.ROSE,
    "word": theme.PAPER,
    "tag": theme.MUTED,
    "blank": "",
}


def _wave(x: int, y: int, tick: int) -> float:
    """A smooth, deterministic cloud field in the range 0..1."""
    value = (
        math.sin(x * 0.31 + y * 0.72 - tick * 0.41)
        + math.sin(x * 0.12 - y * 0.38 + tick * 0.27)
        + math.sin(x * 0.06 + y * 0.17 + tick * 0.11)
    ) / 3
    return (value + 1) / 2


def _covered(x: int, y: int, tick: int, total: int, width: int, height: int) -> bool:
    """Clouds clear from the middle outwards as the animation advances."""
    progress = tick / max(1, total - 1)
    cx = max(1.0, (width - 1) / 2)
    cy = max(1.0, (height - 1) / 2)
    distance = math.hypot((x - cx) / cx, (y - cy) / cy)
    if distance < progress * 1.55:
        return False
    return _wave(x, y, tick) < 0.15 + 0.85 * (1 - progress)


def _cloud(x: int, y: int, tick: int) -> tuple[str, str]:
    value = _wave(x, y, tick)
    glyph = CLOUD_GLYPHS[min(len(CLOUD_GLYPHS) - 1, int(value * len(CLOUD_GLYPHS)))]
    shade = CLOUD_SHADES[min(len(CLOUD_SHADES) - 1, int(value * len(CLOUD_SHADES)))]
    return glyph, shade


def _render_row(
    row: list[Segment], y: int, tick: int, total: int, width: int, height: int
) -> Text:
    text = Text()
    row_width = sum(len(segment.text) for segment in row)
    x = (width - row_width) // 2
    for segment in row:
        color = ROLE_COLORS.get(segment.role, "")
        for char in segment.text:
            if _covered(x, y, tick, total, width, height):
                glyph, shade = _cloud(x, y, tick)
                text.append(glyph, style=shade)
            else:
                text.append(char, style=color)
            x += 1
    return text


def render_frame(rows: list[list[Segment]], tick: int, total: int = FRAMES) -> Text:
    """One frame of the reveal. Deterministic: same inputs, same output."""
    width = max((sum(len(segment.text) for segment in row) for row in rows), default=1)
    height = len(rows)
    frame = Text(justify="center")
    for y, row in enumerate(rows):
        frame.append_text(_render_row(row, y, tick, total, width, height))
        if y < height - 1:
            frame.append("\n")
    return frame
