"""Reproducible acceptance cases. All assets and measurements in this suite are synthetic."""

import copy
import io
import time
import tracemalloc
from importlib.util import find_spec

from . import execute_task
from .registry import REGISTRY
from .schemas import ExecutionContext


def fixture_png(kind="screen"):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (200, 160), "white")
    draw = ImageDraw.Draw(image)
    if kind == "screen":
        for x, y in ((12, 15), (20, 43), (12, 95)):
            draw.rectangle((x, y, x + 100, y + 14), fill="#354C47")
        draw.text((14, 127), "Sample text", fill="#AAAAAA", stroke_width=0)
        draw.point((16, 142), fill="#AAAAAA")
    else:
        draw.rectangle((60, 10, 139, 149), fill="#466351" if kind == "front" else "#564139")
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def request(data, query="Design a museum catalogue", **kwargs):
    return {
        "protocol_version": "1.0",
        "agent_id": "muse",
        "task_id": "evaluation",
        "query": query,
        "objective": query,
        "allowed_tools": sorted(REGISTRY),
        "context": data,
        **kwargs,
    }


def host(**kwargs):
    return ExecutionContext(**({"allowed_tools": frozenset(REGISTRY)} | kwargs))


async def evaluate():
    results = []
    running = tracemalloc.is_tracing()
    if not running:
        tracemalloc.start()
    start = time.perf_counter()

    async def case(name, data, test, ctx=None, status="completed", query="Design a museum catalogue"):
        t = time.perf_counter()
        try:
            out = await execute_task(request(data, query), ctx or host())
            payload = out.calculations[0]["inputs"] if out.calculations else {}
            ok = out.status == status and bool(test(payload, out))
            results.append(
                {
                    "case": name,
                    "status": "VERIFIED" if ok else "FAILED",
                    "observed": out.status,
                    "errors": out.errors,
                    "elapsed_ms": round((time.perf_counter() - t) * 1000, 2),
                    "model_calls": out.usage["model_calls"],
                }
            )
            return payload
        except Exception as exc:
            results.append({"case": name, "status": "FAILED", "detail": str(exc)})
            return {}

    brief = {
        "brand": "Field Notes",
        "audience": "Museum visitors",
        "purpose": "Browse a collection before visiting",
        "requirements": ["Show exhibit hours"],
        "pages": ["Collection", "Exhibit details", "Plan a visit"],
        "primary": "#365545",
    }
    website = await case(
        "01 Website",
        {"mode": "website", "brief": brief},
        lambda d, r: (
            [p["title"] for p in d["layout"]["pages"]] == brief["pages"]
            and d["brief"]["requirements"] == brief["requirements"]
            and len(d["layout"]["responsive"]) == 3
        ),
    )
    if find_spec("PIL"):
        files = {f"{k}.png": fixture_png(k) for k in ("screen", "front", "rear")}
        ctx = host(files=files, permissions=frozenset({"file_read"}))
        await case(
            "02 Screenshot critique",
            {
                "mode": "critique",
                "references": ["screen.png"],
                "samples": {
                    "screen.png": [{"label": "Fixture text", "foreground": [16, 142], "background": [0, 0]}]
                },
            },
            lambda d, r: all(
                any(t in f["issue"] for f in d["review"]["findings"]) for t in ("edges", "gaps", "contrast")
            ),
            ctx,
        )
        await case(
            "03 Brand preservation",
            {"mode": "branding", "brief": brief, "references": ["front.png"]},
            lambda d, r: (
                d["branding"]["original_artwork"]
                == [__import__("hashlib").sha256(files["front.png"]).hexdigest()]
                and d["tokens"]["color"]["primary"] == brief["primary"]
            ),
            ctx,
        )
        await case(
            "04 Reference reconstruction",
            {
                "mode": "3d",
                "references": ["front.png", "rear.png"],
                "scene": {"faces": {"front.png": "front", "rear.png": "rear"}},
            },
            lambda d, r: (
                d["scene"]["objects"][0]["dimensions_mm"] is None
                and len(d["scene"]["evidence"]) == 2
                and all(e["apparent_foreground_aspect"] for e in d["scene"]["evidence"])
                and bool(d["scene"]["missing"])
            ),
            ctx,
        )
    else:
        results.extend(
            {"case": c, "status": "BLOCKED", "detail": "Install vision extra."}
            for c in ("02 Screenshot critique", "03 Brand preservation", "04 Reference reconstruction")
        )
    await case(
        "05 Reactive core",
        {"mode": "motion"},
        lambda d, r: len(d["motion"]["states"]) == 8 and d["motion"]["timeline"]["reduced_motion"],
        query="Reactive JARVIS core animation",
    )
    await case(
        "06 Visual Hub",
        {
            "mode": "visual-hub",
            "visual": {
                "kind": "map",
                "title": "Collection",
                "labels": ["Exhibit", "Room"],
                "links": [[0, 1]],
            },
        },
        lambda d, r: (
            d["visual_hub"]["validation_status"] == "validated"
            and d["visual_hub"]["document"]["links"] == [[0, 1]]
        ),
    )
    dataset = {
        "source": "fixture-ledger",
        "unit": "visits",
        "labels": ["Morning", "Evening"],
        "values": [3, 7],
    }
    await case(
        "07 Verified dashboard",
        {"mode": "dashboard", "dataset": dataset},
        lambda d, r: (
            d["dashboard"]["provenance"] == "host-verified source"
            and d["dashboard"]["chart"]["document"]["values"] == dataset["values"]
        ),
        host(verified_sources=frozenset({"fixture-ledger"})),
    )
    expected = copy.deepcopy(website)
    if expected:
        expected["tokens"]["border"]["radius"] = 8
    await case(
        "08 Targeted revision",
        {
            "mode": "revision",
            "revision": {
                "approved": website,
                "path": ["tokens", "border", "radius"],
                "value": 8,
                "feedback": "Soften corners.",
            },
        },
        lambda d, r: (
            {k: v for k, v in d.items() if k != "revision"} == expected
            and website["tokens"]["border"]["radius"] == 6
        ),
    )
    await case(
        "09 Accessibility",
        {
            "mode": "critique",
            "elements": [
                {
                    "label": "Filter",
                    "interactive": True,
                    "keyboard": False,
                    "focus_visible": False,
                    "text": {"foreground": "#AAAAAA", "background": "#FFFFFF", "font_px": 16},
                }
            ],
        },
        lambda d, r: (
            len(d["review"]["findings"]) == 3
            and not d["review"]["contrast_checks"][0]["passed"]
            and d["review"]["manual"]
        ),
    )
    await case(
        "10 Missing provider",
        {"mode": "image", "generate_image": True},
        lambda d, r: d["generation_brief"]["status"] == "prompt only" and "tokens" in d,
        status="partial",
    )
    bad = b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>'
    await case(
        "11 Unsafe SVG",
        {"mode": "branding", "references": ["test.svg"]},
        lambda d, r: not d and bool(r.errors),
        host(files={"test.svg": bad}, permissions=frozenset({"file_read"})),
        status="needs_clarification",
    )
    await case(
        "12 Resource limit",
        {"mode": "3d", "render": "heavyweight"},
        lambda d, r: r.errors[0]["code"] == "render_budget",
        status="blocked",
    )
    peak = tracemalloc.get_traced_memory()[1]
    if not running:
        tracemalloc.stop()
    return {
        "status": "completed" if all(c["status"] == "VERIFIED" for c in results) else "partial",
        "cases": results,
        "wall_ms": round((time.perf_counter() - start) * 1000, 2),
        "peak_traced_python_bytes": peak,
        "scenario_13": "Separate differential test in tests/test_contract.py requires installed peer sources.",
        "human_review": "Pending; use evaluations/RUBRIC.md.",
    }
