"""Dependency-free static SVG export of QUANTUM visualization specs.

Covers histogram, bar, model_comparison, line, forecast, scatter, residuals, box, heatmap and
confusion_matrix. Bars always start at zero. Forecast marks are dashed and labelled. Text is
XML-escaped. Matplotlib is not required (and not installed by default).
"""

from html import escape

W, H, L, R, T, B = 640, 400, 70, 20, 40, 60


def _scale(lo: float, hi: float, a: float, b: float):
    span = (hi - lo) or 1.0
    return lambda v: a + (float(v) - lo) / span * (b - a)


def _frame(title: str, xlabel: str, ylabel: str, body: list[str], ylo: float | None = None, yhi: float | None = None, y=None) -> str:
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{W / 2}" y="22" text-anchor="middle" font-size="14" font-weight="bold">{escape(title)}</text>',
             f'<line x1="{L}" y1="{H - B}" x2="{W - R}" y2="{H - B}" stroke="#333"/>', f'<line x1="{L}" y1="{T}" x2="{L}" y2="{H - B}" stroke="#333"/>',
             f'<text x="{(L + W - R) / 2}" y="{H - 12}" text-anchor="middle">{escape(xlabel)}</text>',
             f'<text x="16" y="{(T + H - B) / 2}" text-anchor="middle" transform="rotate(-90 16 {(T + H - B) / 2})">{escape(ylabel)}</text>']
    if y is not None and ylo is not None and yhi is not None:
        for i in range(5):
            v = ylo + (yhi - ylo) * i / 4
            parts.append(f'<text x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v:.4g}</text>')
            parts.append(f'<line x1="{L}" y1="{y(v):.1f}" x2="{W - R}" y2="{y(v):.1f}" stroke="#eee"/>')
    return "\n".join([*parts, *body, "</svg>"])


def _bars(spec: dict, cat: str, val: str) -> str:
    rows = spec["data"]
    top = max([r[val] for r in rows] + [0]) or 1
    y = _scale(0, top, H - B, T)
    bw = (W - L - R) / max(1, len(rows))
    body = []
    for i, r in enumerate(rows):
        x = L + i * bw
        body.append(f'<rect x="{x + 2:.1f}" y="{y(r[val]):.1f}" width="{max(1, bw - 4):.1f}" height="{H - B - y(r[val]):.1f}" fill="#4C78A8"/>')
        if len(rows) <= 25:
            body.append(f'<text x="{x + bw / 2:.1f}" y="{H - B + 14}" text-anchor="middle" font-size="9">{escape(str(r[cat])[:12])}</text>')
    return _frame(spec["title"], spec["x"]["label"], spec["y"]["label"], body, 0, top, y)


def render(spec: dict) -> str:
    kind = spec["chart_type"]
    if kind == "histogram":
        rows = spec["data"]
        top = max(r["count"] for r in rows) or 1
        x = _scale(rows[0]["bin_start"], rows[-1]["bin_end"], L, W - R)
        y = _scale(0, top, H - B, T)
        body = [f'<rect x="{x(r["bin_start"]):.1f}" y="{y(r["count"]):.1f}" width="{max(0.5, x(r["bin_end"]) - x(r["bin_start"]) - 1):.1f}" height="{H - B - y(r["count"]):.1f}" fill="#4C78A8"/>' for r in rows]
        body += [f'<text x="{L}" y="{H - B + 14}" font-size="9">{rows[0]["bin_start"]:.4g}</text>', f'<text x="{W - R}" y="{H - B + 14}" text-anchor="end" font-size="9">{rows[-1]["bin_end"]:.4g}</text>']
        return _frame(spec["title"], spec["x"]["label"], spec["y"]["label"], body, 0, top, y)
    if kind == "bar":
        val = spec["y"]["field"]
        return _bars(spec, spec["x"]["field"], val)
    if kind == "model_comparison":
        return _bars(spec, "model", "mean")
    if kind in {"line", "forecast"}:
        rows = spec["data"]
        ys = [r["y"] for r in rows] + [v for r in rows for k, v in r.items() if k.startswith(("low_", "high_"))]
        lo, hi = min(ys), max(ys)
        x = _scale(0, max(1, len(rows) - 1), L, W - R)
        y = _scale(lo, hi, H - B, T)
        body = []
        obs = [(i, r) for i, r in enumerate(rows) if r.get("kind", "observed") == "observed"]
        fc = [(i, r) for i, r in enumerate(rows) if r.get("kind") == "forecast"]
        if obs:
            body.append('<polyline fill="none" stroke="#4C78A8" stroke-width="1.5" points="' + " ".join(f"{x(i):.1f},{y(r['y']):.1f}" for i, r in obs) + '"/>')
        if fc:
            key = next((k for k in fc[0][1] if k.startswith("low_")), None)
            if key:
                hk = "high_" + key[4:]
                pts = [f"{x(i):.1f},{y(r[hk]):.1f}" for i, r in fc] + [f"{x(i):.1f},{y(r[key]):.1f}" for i, r in reversed(fc)]
                body.append(f'<polygon points="{" ".join(pts)}" fill="#F58518" fill-opacity="0.2"/>')
            start = obs[-1:] + fc
            body.append('<polyline fill="none" stroke="#F58518" stroke-width="1.5" stroke-dasharray="5,3" points="' + " ".join(f"{x(i):.1f},{y(r['y']):.1f}" for i, r in start) + '"/>')
            body.append(f'<text x="{W - R}" y="{T + 12}" text-anchor="end" fill="#F58518">dashed = forecast (not observed)</text>')
        return _frame(spec["title"], spec["x"]["label"], spec["y"]["label"], body, lo, hi, y)
    if kind in {"scatter", "residuals"}:
        rows = spec["data"]
        xf, yf = ("x", "y") if kind == "scatter" else ("predicted", "residual")
        xs, ys = [r[xf] for r in rows], [r[yf] for r in rows]
        x, y = _scale(min(xs), max(xs), L, W - R), _scale(min(ys), max(ys), H - B, T)
        body = [f'<circle cx="{x(a):.1f}" cy="{y(b):.1f}" r="2.5" fill="#4C78A8" fill-opacity="0.6"/>' for a, b in zip(xs, ys, strict=True)]
        if kind == "residuals" and min(ys) <= 0 <= max(ys):
            body.append(f'<line x1="{L}" y1="{y(0):.1f}" x2="{W - R}" y2="{y(0):.1f}" stroke="#E45756" stroke-dasharray="4,2"/>')
        return _frame(spec["title"], spec["x"]["label"], spec["y"]["label"], body, min(ys), max(ys), y)
    if kind == "box":
        rows = spec["data"]
        lo, hi = min(r["whisker_low"] for r in rows), max(r["whisker_high"] for r in rows)
        y = _scale(lo, hi, H - B, T)
        bw = (W - L - R) / max(1, len(rows))
        body = []
        for i, r in enumerate(rows):
            cx = L + (i + 0.5) * bw
            body += [f'<line x1="{cx:.1f}" y1="{y(r["whisker_low"]):.1f}" x2="{cx:.1f}" y2="{y(r["whisker_high"]):.1f}" stroke="#333"/>',
                     f'<rect x="{cx - bw / 4:.1f}" y="{y(r["q3"]):.1f}" width="{bw / 2:.1f}" height="{max(1, y(r["q1"]) - y(r["q3"])):.1f}" fill="#9ECAE9" stroke="#333"/>',
                     f'<line x1="{cx - bw / 4:.1f}" y1="{y(r["median"]):.1f}" x2="{cx + bw / 4:.1f}" y2="{y(r["median"]):.1f}" stroke="#E45756" stroke-width="2"/>',
                     f'<text x="{cx:.1f}" y="{H - B + 14}" text-anchor="middle" font-size="9">{escape(str(r["group"])[:12])}</text>']
        return _frame(spec["title"], spec["x"]["label"], spec["y"]["label"], body, lo, hi, y)
    if kind in {"heatmap", "confusion_matrix"}:
        rows = spec["data"]
        rk, ck, vk = ("row", "column", "value") if kind == "heatmap" else ("actual", "predicted", "count")
        labels_r = list(dict.fromkeys(r[rk] for r in rows))
        labels_c = list(dict.fromkeys(r[ck] for r in rows))
        vals = [r[vk] for r in rows if r[vk] is not None]
        vmax = max([abs(v) for v in vals] + [1e-12])
        cw, ch = (W - L - R) / len(labels_c), (H - T - B) / len(labels_r)
        body = []
        for r in rows:
            i, j, v = labels_r.index(r[rk]), labels_c.index(r[ck]), r[vk]
            if v is None:
                fill = "#ddd"
            elif kind == "heatmap":
                a = abs(v) / vmax
                fill = f"rgb({int(255 - 200 * a) if v > 0 else 255},{int(255 - 150 * a)},{255 if v > 0 else int(255 - 200 * a)})"
            else:
                a = v / vmax
                fill = f"rgb({int(255 - 180 * a)},{int(255 - 120 * a)},255)"
            body.append(f'<rect x="{L + j * cw:.1f}" y="{T + i * ch:.1f}" width="{cw:.1f}" height="{ch:.1f}" fill="{fill}" stroke="white"/>')
            if len(labels_c) <= 12:
                body.append(f'<text x="{L + (j + 0.5) * cw:.1f}" y="{T + (i + 0.5) * ch + 4:.1f}" text-anchor="middle" font-size="9">{"" if v is None else f"{v:.2g}" if kind == "heatmap" else v}</text>')
        for i, lab in enumerate(labels_r[:20]):
            body.append(f'<text x="{L - 4}" y="{T + (i + 0.5) * ch + 4:.1f}" text-anchor="end" font-size="9">{escape(str(lab)[:10])}</text>')
        for j, lab in enumerate(labels_c[:20]):
            body.append(f'<text x="{L + (j + 0.5) * cw:.1f}" y="{H - B + 14}" text-anchor="middle" font-size="9">{escape(str(lab)[:10])}</text>')
        return _frame(spec["title"], spec["x"]["label"], spec["y"]["label"], body)
    raise ValueError(f"No SVG renderer for chart type {kind}")
