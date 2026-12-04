"""Optional Playwright/Edge smoke test. All browser state is temporary and local to MUSE."""

import json
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check():
    trace = []
    path = ROOT / "examples" / "museum-preview.html"
    with tempfile.TemporaryDirectory(dir=ROOT / ".work" / "tmp") as profile, sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            profile,
            channel="msedge",
            headless=True,
            args=["--disable-background-networking", "--no-first-run"],
        )
        try:
            page = browser.pages[0]
            external = []
            page.on(
                "request",
                lambda req: external.append(req.url) if req.url.startswith(("http:", "https:")) else None,
            )
            for width in (320, 768, 1280):
                page.set_viewport_size({"width": width, "height": 800})
                page.goto(path.as_uri())
                page.keyboard.press("Tab")
                first = page.locator(":focus").inner_text()
                if width < 640:
                    page.locator(".compact-nav summary").click()
                page.get_by_role("navigation").get_by_role("link", name="Tickets", exact=True).click()
                horizontal = page.evaluate("document.documentElement.scrollWidth > innerWidth")
                cols = page.locator("article").evaluate("(node)=>getComputedStyle(node).gridTemplateColumns")
                assert not horizontal and first == "Skip to content" and page.url.endswith("#section-2")
                trace.append(
                    {
                        "width": width,
                        "horizontal_overflow": horizontal,
                        "first_keyboard_focus": first,
                        "ticket_anchor": True,
                        "column_tracks": cols,
                    }
                )
            assert not external
            return {
                "status": "VERIFIED",
                "browser": browser.browser.version,
                "viewports": trace,
                "external_requests": external,
            }
        finally:
            browser.close()


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
