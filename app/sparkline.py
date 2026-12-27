"""
sparkline.py - The small trend line in each KPI card, drawn as a tiny SVG image.

A plain SVG is used instead of a Plotly chart: it needs no axes or tooltips, and five more
Plotly charts would make every update slower. The baseline is zero in every card, so small
changes are not blown up.
"""

from __future__ import annotations

from urllib.parse import quote

from .theme import ACCENT, GRID, NEUTRAL_LIGHT

WIDTH, HEIGHT, PAD = 120, 26, 3


def _path(points: list[tuple[float, float] | None]) -> str:
    """SVG path; a missing month (None) leaves a gap."""
    out, pen_down = [], False
    for p in points:
        if p is not None:
            out.append(f"{'L' if pen_down else 'M'}{p[0]:.1f} {p[1]:.1f}")
        pen_down = p is not None
    return "".join(out)


def sparkline(values: list[float | None], active: list[bool]) -> str:
    """Image source for one line. `active` marks the months inside the current time filter (dark);
    the other months stay visible in light grey."""
    known = [v for v in values if v is not None]
    if not known:
        return ""
    low, high = min(0.0, *known), max(0.0, *known)
    span = (high - low) or 1.0
    step = (WIDTH - 2 * PAD) / max(len(values) - 1, 1)

    def y(v: float) -> float:
        return HEIGHT - PAD - (v - low) / span * (HEIGHT - 2 * PAD)

    points = [None if v is None else (PAD + i * step, y(v)) for i, v in enumerate(values)]
    inside = [p if on else None for p, on in zip(points, active)]
    line = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">'
           f'<path d="M0 {y(0):.1f}H{WIDTH}" stroke="{GRID}"/>'
           f'<path d="{_path(points)}" stroke="{NEUTRAL_LIGHT}" stroke-width="1.6" {line}/>'
           f'<path d="{_path(inside)}" stroke="{ACCENT}" stroke-width="1.8" {line}/></svg>')
    return "data:image/svg+xml," + quote(svg)
