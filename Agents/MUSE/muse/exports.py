"""Local exports from validated design data."""

import html
import json

from .assets import sanitize_svg
from .system import css_variables
from .workflow import validate_package


def esc(text):
    return html.escape(str(text), quote=True)


def flow_svg(labels):
    w = 520
    h = 30 + len(labels) * 56
    blocks = []
    for i, label in enumerate(labels):
        y = 18 + i * 56
        blocks.append(f'<rect x="12" y="{y}" width="492" height="38" fill="#F4F2EB" stroke="#37483C"/>')
        blocks.append(f'<text x="26" y="{y + 25}" fill="#182921">{esc(label[:60])}</text>')
        if i + 1 < len(labels):
            blocks.append(f'<line x1="38" x2="38" y1="{y + 38}" y2="{y + 56}" stroke="#37483C"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><title>Proposed user flow</title>{"".join(blocks)}</svg>'


def preview(d):
    tokens = d["tokens"]
    brief = d["brief"]
    title = brief.get("brand") or brief["purpose"]
    introduction = brief.get("introduction")
    hero_copy = f"<p>{esc(introduction)}</p>" if introduction else ""
    design_layout = d.get("layout", {})
    pages = design_layout.get("pages", [])
    if "slides" in d:
        pages = [{"title": s["title"], "purpose": s["content"]} for s in d["slides"]]
    if not pages:
        pages = [
            {"title": k.replace("_", " ").title(), "purpose": v}
            for k, v in d["direction"].items()
            if k in ("composition", "imagery", "feasibility")
        ]
    nav = "".join(f'<a href="#section-{i}">{esc(p["title"])}</a>' for i, p in enumerate(pages))
    sections = "".join(
        f'<section id="section-{i}"><h2>{esc(p["title"])}</h2><p>{esc(p["purpose"])}</p></section>'
        for i, p in enumerate(pages)
    )
    chart = d.get("dashboard", d.get("chart", {}))
    if chart.get("state") == "ready":
        doc = chart["chart"]["document"]
        rows = "".join(
            f"<tr><th scope=row>{esc(k)}</th><td>{v}</td></tr>" for k, v in zip(doc["labels"], doc["values"])
        )
        sections = (
            f"<section><h2>{esc(doc['title'])}</h2><table><caption>{esc(doc['explanation'])}</caption><thead><tr><th>Category</th><th>{esc(chart['chart']['unit'])}</th></tr></thead><tbody>{rows}</tbody></table></section>"
            + sections
        )
    medium = tokens["breakpoints"]["medium"]
    wide = tokens["breakpoints"]["wide"]
    display_family = (
        "Georgia,serif" if tokens["type"]["display"] == "Georgia, serif" else "system-ui,sans-serif"
    )
    css = (
        css_variables(tokens)
        + """
*{box-sizing:border-box}html{scroll-padding:1rem}body{margin:0;background:var(--background);color:var(--text);
 font:var(--size-body)/var(--body-leading) system-ui,sans-serif}main,nav,footer{max-width:72rem;margin:auto;padding:1.5rem clamp(1rem,5vw,4rem)}
nav{display:flex;align-items:center;gap:1.3rem;flex-wrap:wrap;border-bottom:1px solid currentColor}a{color:inherit;text-underline-offset:.28em}
header{max-width:58rem;padding:clamp(2rem,8vw,7rem) 0}h1{font-size:clamp(2rem,6vw,4.8rem);line-height:1.04;margin:0;overflow-wrap:anywhere}
h2{font-size:var(--size-h2);line-height:1.2}p{max-width:var(--reading-measure)}article{display:grid;gap:var(--space-6)}
section{border-top:1px solid currentColor;padding:.5rem 0;min-width:0;overflow-wrap:anywhere}a:focus-visible{outline:3px solid var(--focus);outline-offset:3px}
.action{display:inline-block;background:var(--primary);color:var(--on-primary);padding:.65rem 1rem;border-radius:var(--corner-radius)}
.skip{position:absolute;left:1rem;top:-5rem}.skip:focus{top:1rem;background:var(--surface)}
table{border-collapse:collapse;text-align:left}th,td{padding:.4rem .8rem;border-bottom:1px solid currentColor}caption{text-align:left}footer{font-size:.9rem}
"""
        + f"h1,h2{{font-family:{display_family}}}.wide-nav{{display:none}}summary{{cursor:pointer}}"
        + f"@media(min-width:{medium}px){{article{{grid-template-columns:repeat(2,minmax(0,1fr))}}.compact-nav{{display:none}}.wide-nav{{display:flex}}}}"
        + f"@media(min-width:{wide}px){{article{{grid-template-columns:repeat(12,minmax(0,1fr))}}article>section{{grid-column:span 6}}}}"
    )
    if "motion" in d:
        timeline = d["motion"]["timeline"]
        prop = timeline["property"]

        def frame(value):
            return f"opacity:{value}" if prop == "opacity" else f"transform:scale({value})"

        frames = "".join(f"{f['offset'] * 100:g}%{{{frame(f['value'])}}}" for f in timeline["keyframes"])
        css += f"@keyframes cue{{{frames}}}details[open] .sample-cue{{animation:cue {timeline['duration_ms']}ms {timeline['easing']} both}}@media(prefers-reduced-motion:reduce){{details[open] .sample-cue{{animation:none}}}}"
        sections += '<section><h2>Transition preview</h2><details><summary>Show sample state</summary><p class="sample-cue">Sample state displayed</p></details></section>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{esc(title)}</title><style>{css}</style></head><body><a class="skip" href="#main">Skip to content</a>
<nav class="wide-nav" aria-label="Sections">{nav}</nav><details class="compact-nav"><summary>Sections</summary><nav aria-label="Sections">{nav}</nav></details><main id="main"><header><h1>{esc(title)}</h1>{hero_copy}
<a class="action" href="#section-0">{esc(design_layout.get("primary_action", "Explore the concept"))}</a></header><article>{sections}</article></main>
<footer>Local design prototype · Section links are interactive.</footer></body></html>"""


def export(d, fmt):
    validate_package(d)
    if fmt == "json":
        return json.dumps(d, ensure_ascii=False, indent=2)
    if fmt == "css":
        return css_variables(d["tokens"])
    if fmt == "scene-html" or (fmt == "html" and "scene" in d):
        if "scene" not in d:
            raise ValueError("An interactive scene export requires a 3D design package.")
        from .scene_preview import scene_html

        return scene_html(d, interactive=fmt == "scene-html")
    if fmt == "html":
        return preview(d)
    if fmt == "svg":
        out = flow_svg(d.get("layout", {}).get("journey") or [d["direction"]["selected"]])
        sanitize_svg(out.encode())
        return out
    if fmt == "md":
        # Plain code block prevents user material from becoming active Markdown links or raw HTML.
        details = json.dumps(d, ensure_ascii=False, indent=2)
        return (
            "# MUSE implementation brief\n\n"
            + "\n".join("    " + line for line in details.splitlines())
            + "\n"
        )
    raise ValueError("Unknown export format.")
