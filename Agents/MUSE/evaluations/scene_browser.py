"""Optional Edge test of the actual self-contained WebGL artifact, with framebuffer and fallback checks."""

import io
import json
import tempfile
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "examples" / "dispenser-preview.html").as_uri()


def pixels(page):
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    with Image.open(io.BytesIO(page.locator("canvas").screenshot())) as shot:
        rgb = shot.convert("RGB")
        return rgb.crop((8, 8, rgb.width - 8, rgb.height - 8))


def different(a, b):
    return sum(
        count
        for count, color in ImageChops.difference(a, b).getcolors(a.width * a.height)
        if color != (0, 0, 0)
    )


def check():
    external = []
    errors = []
    with tempfile.TemporaryDirectory(dir=ROOT / ".work" / "tmp") as profile, sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            profile,
            channel="msedge",
            headless=True,
            args=["--disable-background-networking", "--no-first-run"],
        )
        browser.on(
            "request", lambda r: external.append(r.url) if r.url.startswith(("http:", "https:")) else None
        )
        try:
            page = browser.pages[0]
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script("""window.draws=0;
                const draw=WebGLRenderingContext.prototype.drawArrays;
                WebGLRenderingContext.prototype.drawArrays=function(...args) {
                    window.draws++;
                    return draw.apply(this,args);
                }""")
            page.set_viewport_size({"width": 1060, "height": 700})
            page.goto(SAMPLE)
            expect(page.get_by_role("status")).to_have_text("Interactive geometry preview")
            canvas = page.get_by_role(
                "img", name="Front elevation of the supplied geometry", include_hidden=True
            )
            expect(canvas).to_be_hidden()
            original = pixels(page)
            background = Image.new("RGB", original.size, original.getpixel((0, 0)))
            occupied = different(original, background)
            assert occupied > original.width * original.height * 0.025
            draws = page.evaluate("window.draws")
            page.evaluate("""() => new Promise(resolve => {
                let frames=0; function tick(){if (++frames===6) resolve(); else requestAnimationFrame(tick);}
                requestAnimationFrame(tick);
            })""")
            assert draws > 0 and page.evaluate("window.draws") == draws
            page.get_by_role("button", name="Rotate right").click()
            button_delta = different(original, pixels(page))
            page.get_by_role("button", name="Reset view").click()
            assert different(original, pixels(page)) == 0
            viewport = page.locator("canvas")
            viewport.focus()
            page.keyboard.press("ArrowUp")
            keyboard_delta = different(original, pixels(page))
            page.keyboard.press("Home")
            bounds = viewport.bounding_box()
            x, y = bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 65, y + 20, steps=6)
            page.mouse.up()
            pointer_delta = different(original, pixels(page))
            assert min(button_delta, keyboard_delta, pointer_delta) > 200
            page.get_by_role("button", name="Reset view").click()
            assert different(original, pixels(page)) == 0
            page.screenshot(path=ROOT / ".work" / "scene-desktop.png")
            page.emulate_media(reduced_motion="reduce")
            page.get_by_role("button", name="Front", exact=True).click()
            front = pixels(page)
            page.get_by_role("button", name="Rear", exact=True).click()
            assert different(front, pixels(page)) > 200
            page.set_viewport_size({"width": 320, "height": 680})
            assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
            mobile = pixels(page)
            assert different(mobile, Image.new("RGB", mobile.size, mobile.getpixel((0, 0)))) > 500
            # Exercise the browser's standard context-loss facility on the real renderer.
            page.evaluate("""() => {
              window.loss=document.querySelector('canvas').getContext('webgl').getExtension('WEBGL_lose_context');
              window.loss.loseContext();
            }""")
            expect(page.get_by_role("status")).to_contain_text("interrupted")
            expect(page.locator(".stage svg")).to_be_visible()
            expect(viewport).to_be_hidden()
            page.evaluate("window.loss.restoreContext()")
            expect(page.get_by_role("status")).to_have_text("Interactive geometry preview")
            assert different(pixels(page), Image.new("RGB", mobile.size, mobile.getpixel((0, 0)))) > 500
            disabled = browser.new_page()
            disabled.add_init_script("""const original=HTMLCanvasElement.prototype.getContext;
                HTMLCanvasElement.prototype.getContext=function(kind,...args) {
                    return kind==='webgl'?null:original.call(this,kind,...args);
                }""")
            disabled.goto(SAMPLE)
            expect(disabled.get_by_role("status")).to_contain_text("unavailable")
            expect(disabled.locator(".stage svg")).to_be_visible()
            expect(disabled.locator("#controls")).to_be_hidden()
            assert disabled.locator("tbody tr").count() == 4
            without_js = browser.browser.new_context(java_script_enabled=False, offline=True)
            try:
                plain = without_js.new_page()
                plain.goto(SAMPLE)
                expect(plain.locator(".stage svg")).to_be_visible()
                expect(plain.locator("#controls")).to_be_hidden()
                expect(plain.get_by_role("status")).to_have_text("Front elevation")
            finally:
                without_js.close()
            assert not external and not errors, (external, errors)
            return {
                "status": "VERIFIED",
                "browser": browser.browser.version,
                "artifact": "examples/dispenser-preview.html",
                "triangle_count": page.locator("canvas").evaluate(
                    "c => JSON.parse(c.dataset.model).triangles.length"
                ),
                "rendered_model_pixels": occupied,
                "changed_pixels": {"button": button_delta, "keyboard": keyboard_delta, "drag": pointer_delta},
                "reset_matches_initial_pixels": True,
                "reduced_motion_front_rear": True,
                "mobile_width": 320,
                "context_loss_and_restore": True,
                "initially_unavailable_fallback": True,
                "scripts_disabled_fallback": True,
                "idle_draws_across_six_frames": 0,
                "external_requests": external,
                "page_errors": errors,
            }
        finally:
            browser.close()


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
