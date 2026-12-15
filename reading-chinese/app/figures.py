"""Figures in texts as plain data: checking them and turning them into plain lines.

No imports from the app, so tools/check_content.py can load this file on its own. The drawing is in
app/charts.py.
"""
TYPES = ("bar", "line", "parts", "table")
MAX_SERIES = 3          # validated categorical colour slots (main.css, .chart__s1–s3)


def series(fig):
    """[(name, values)] for a bar or line chart."""
    if fig.get("series"):
        return [(s.get("name", ""), list(s["values"])) for s in fig["series"]]
    return [(fig.get("name", ""), list(fig.get("values", [])))]


def plain_lines(fig):
    """The figure as plain lines of Chinese, for counting, checking and the LLM prompts."""
    out = [fig.get("title", "")]
    if fig.get("unit"):
        out.append(f"单位：{fig['unit']}")
    kind = fig.get("type")
    if kind in ("bar", "line"):
        rows = series(fig)
        for i, x in enumerate(fig.get("x", [])):
            out.append(f"{x}：" + "　".join((f"{n} " if n and len(rows) > 1 else "") + fmt(v[i]) for n, v in rows))
    elif kind == "parts":
        out += [f"{name}：{fmt(value)}%" for name, value in fig.get("parts", [])]
    elif kind == "table":
        out.append("　".join(str(c) for c in fig.get("columns", [])))
        out += ["　".join(str(c) for c in row) for row in fig.get("rows", [])]
    for key, label in (("source", "资料来源："), ("note", "注：")):
        if fig.get(key):
            out.append(label + fig[key])
    return [line for line in out if line]


def problems(fig):
    """What is wrong with a figure, as a list of messages (used by the content checker)."""
    kind = fig.get("type")
    if kind not in TYPES:
        return [f"figure type must be one of {', '.join(TYPES)}"]
    errors = [] if fig.get("title") else ["figure has no title"]
    if kind in ("bar", "line"):
        rows = series(fig)
        if kind == "bar" and len(rows) > 1:
            errors.append("a bar chart has one series; use a line chart or a table for more")
        if len(rows) > MAX_SERIES:
            errors.append(f"at most {MAX_SERIES} series")
        for name, values in rows:
            if len(values) != len(fig.get("x", [])):
                errors.append(f"series {name or 1}: {len(values)} values for {len(fig.get('x', []))} x labels")
            if any(not isinstance(v, (int, float)) for v in values):
                errors.append(f"series {name or 1}: values must be numbers")
            elif any(v < 0 for v in values):
                errors.append(f"series {name or 1}: negative values are not supported")
    elif kind == "parts":
        parts = fig.get("parts", [])
        if not 2 <= len(parts) <= MAX_SERIES:
            errors.append(f"parts needs 2–{MAX_SERIES} entries (fold the rest into 其他)")
        elif abs(sum(p[1] for p in parts) - 100) > 0.5:
            errors.append("parts must add up to 100")
    elif kind == "table":
        width = len(fig.get("columns", []))
        if not width or any(len(r) != width for r in fig.get("rows", [])):
            errors.append("every table row needs one cell per column")
    return errors


def fmt(value):
    """As written in the YAML: 9.0 stays 9.0 (statistics keep the decimal)."""
    return str(value)
