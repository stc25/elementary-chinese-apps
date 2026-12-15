"""Charts and tables inside texts.

A text line can be `{figure: {...}}` instead of `{zh: ...}` (see docs/content-format.md). The figure's
Chinese (title, unit, legend, table cells, source, note) is shown as HTML by the `figure` macro, so it
gets pinyin and tap-to-gloss like the rest of the text. This module draws the plot itself as an SVG,
which holds only numbers and the category labels; colours come from CSS classes (no inline styles).

Types:
- bar:   one series, `x` (categories) and `values`
- line:  one or more series: `values`, or `series: [{name, values}]`
- parts: one whole in parts: `parts: [[name, percent], ...]`, drawn as a segmented bar
- table: `columns` and `rows`, an HTML table only

Charts follow the course's data-viz rules: one y axis, zero baseline, thin marks, a legend for two or
more series, a tooltip (<title>) on every mark and the figures as a table for screen readers.
"""
import math

from markupsafe import Markup, escape

from . import content
from .figures import MAX_SERIES, TYPES, fmt, plain_lines, problems, series  # noqa: F401

W, H = 640, 280
LEFT, RIGHT, TOP, BOTTOM = 52, 20, 24, 36


def _label(text, trad):
    """Chinese inside the SVG: both scripts as <tspan>s, of which CSS shows one (like content.script)."""
    text = str(text)
    if not content.CJK.search(text):
        return escape(text)
    simp, full = (content.simplified(text), text) if trad else (text, content.traditional(text))
    if simp == full:
        return escape(simp)
    return Markup('<tspan class="zh-s">{}</tspan><tspan class="zh-t">{}</tspan>').format(simp, full)


def _tip(text, trad):
    """Plain text for a <title> tooltip, in simplified characters."""
    return content.simplified(text) if trad else text


def nice_ticks(top):
    """Round tick values from 0 to at least `top` (about four steps)."""
    if top <= 0:
        return [0, 1]
    raw = top / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    n = math.ceil(top / step - 1e-9)
    ticks = [round(i * step, 10) for i in range(n + 1)]
    return [int(t) if float(t).is_integer() else t for t in ticks]


def _svg(label, body, height=H):
    return Markup('<svg class="chart__svg" viewBox="0 0 {w} {h}" role="img" aria-label="{label}" '
                  'focusable="false">{body}</svg>').format(w=W, h=height, label=label, body=body)


def _axes(ticks, x_labels, trad):
    """Gridlines, y tick labels and x labels; returns (markup, y(value), x centre(i), band width)."""
    plot_h = H - TOP - BOTTOM
    plot_w = W - LEFT - RIGHT
    top = ticks[-1]

    def y(v):
        return TOP + plot_h * (1 - v / top)

    band = plot_w / max(len(x_labels), 1)

    def x(i):
        return LEFT + band * (i + 0.5)

    parts = []
    for t in ticks:
        cls = "chart__baseline" if t == 0 else "chart__grid"
        parts.append(Markup('<line class="{}" x1="{}" x2="{}" y1="{:.1f}" y2="{:.1f}"/>').format(
            cls, LEFT, W - RIGHT, y(t), y(t)))
        parts.append(Markup('<text class="chart__tick" x="{}" y="{:.1f}" text-anchor="end">{}</text>').format(
            LEFT - 8, y(t) + 4, fmt(t)))
    for i, label in enumerate(x_labels):
        parts.append(Markup('<text class="chart__tick" x="{:.1f}" y="{}" text-anchor="middle">{}</text>').format(
            x(i), H - BOTTOM + 20, _label(label, trad)))
    return Markup("").join(parts), y, x, band


def _bar_path(x0, x1, y_top, base, r=4):
    r = min(r, (x1 - x0) / 2, max(base - y_top, 0))
    return (f"M{x0:.1f},{base:.1f} V{y_top + r:.1f} Q{x0:.1f},{y_top:.1f} {x0 + r:.1f},{y_top:.1f} "
            f"H{x1 - r:.1f} Q{x1:.1f},{y_top:.1f} {x1:.1f},{y_top + r:.1f} V{base:.1f} Z")


def bar_svg(fig, trad=False):
    x_labels = fig.get("x", [])
    name, values = series(fig)[0]
    unit = fig.get("unit", "")
    ticks = nice_ticks(max(values))
    axes, y, x, band = _axes(ticks, x_labels, trad)
    width = min(band * 0.6, 48)
    base = y(0)
    marks = []
    for i, v in enumerate(values):
        tip = _tip(f"{x_labels[i]}：{fmt(v)}{unit}", trad)
        marks.append(Markup(
            '<g class="chart__mark"><title>{tip}</title>'
            '<rect class="chart__hit" x="{hx:.1f}" y="{top}" width="{hw:.1f}" height="{hh:.1f}"/>'
            '<path class="chart__bar chart__s1" d="{d}"/>'
            '<text class="chart__value" x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle">{v}</text></g>').format(
                tip=tip, hx=x(i) - band / 2, top=TOP, hw=band, hh=base - TOP,
                d=_bar_path(x(i) - width / 2, x(i) + width / 2, y(v), base),
                cx=x(i), ty=y(v) - 6, v=fmt(v)))
    return _svg(_tip(fig.get("title", ""), trad), axes + Markup("").join(marks))


def line_svg(fig, trad=False):
    x_labels = fig.get("x", [])
    rows = series(fig)
    unit = fig.get("unit", "")
    ticks = nice_ticks(max(max(v) for _, v in rows))
    axes, y, x, band = _axes(ticks, x_labels, trad)
    out = [axes]
    for s, (name, values) in enumerate(rows, 1):
        points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(values))
        out.append(Markup('<polyline class="chart__line chart__s{}" points="{}"/>').format(s, points))
        # Direct labels on the first and last points and the highest and lowest (not on every point).
        labelled = {0, len(values) - 1, values.index(max(values)), values.index(min(values))}
        for i, v in enumerate(values):
            who = f"{name} " if name else ""
            tip = _tip(f"{x_labels[i]}：{who}{fmt(v)}{unit}", trad)
            label = (Markup('<text class="chart__value" x="{:.1f}" y="{:.1f}" text-anchor="middle">{}</text>')
                     .format(x(i), y(v) - 10, fmt(v)) if i in labelled and len(rows) == 1 else "")
            out.append(Markup(
                '<g class="chart__mark"><title>{tip}</title>'
                '<rect class="chart__hit" x="{hx:.1f}" y="{top}" width="{hw:.1f}" height="{hh}"/>'
                '<circle class="chart__dot chart__s{s}" cx="{cx:.1f}" cy="{cy:.1f}" r="4"/>{label}</g>').format(
                    tip=tip, hx=x(i) - band / 2, top=TOP, hw=band, hh=H - TOP - BOTTOM,
                    s=s, cx=x(i), cy=y(v), label=label))
    return _svg(_tip(fig.get("title", ""), trad), Markup("").join(out))


def parts_svg(fig, trad=False):
    """One whole as a horizontal segmented bar with 2px gaps. The percentages go below each segment in
    the text colour (white on the series colours would not reach 4.5:1)."""
    height, bar_y, bar_h, gap = 72, 6, 36, 2
    plot_w = W - 2 * RIGHT
    x0, out = RIGHT, []
    parts = fig.get("parts", [])
    for s, (name, value) in enumerate(parts, 1):
        w = plot_w * value / 100 - (gap if s < len(parts) else 0)
        out.append(Markup(
            '<g class="chart__mark"><title>{tip}</title>'
            '<rect class="chart__part chart__s{s}" x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="4"/>'
            '<text class="chart__value" x="{tx:.1f}" y="{ty}" text-anchor="middle">{v}%</text></g>').format(
                tip=_tip(f"{name}：{fmt(value)}%", trad), s=s, x=x0, y=bar_y, w=w, h=bar_h,
                tx=x0 + w / 2, ty=bar_y + bar_h + 20, v=fmt(value)))
        x0 += w + gap
    return _svg(_tip(fig.get("title", ""), trad), Markup("").join(out), height)


def svg(fig, trad=False):
    draw = {"bar": bar_svg, "line": line_svg, "parts": parts_svg}.get(fig.get("type"))
    return draw(fig, trad) if draw else Markup("")


def table(fig):
    """(columns, rows) for the figure's data table: the table itself, or the figures of a chart."""
    kind = fig.get("type")
    unit = f"（{fig['unit']}）" if fig.get("unit") else ""
    if kind == "table":
        return fig.get("columns", []), [[fmt(c) for c in r] for r in fig.get("rows", [])]
    if kind == "parts":
        return ["", "%"], [[name, fmt(value)] for name, value in fig.get("parts", [])]
    rows = series(fig)
    columns = [""] + [(name or "") + unit for name, _ in rows]
    return columns, [[str(x)] + [fmt(v[i]) for _, v in rows] for i, x in enumerate(fig.get("x", []))]

