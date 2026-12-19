"""Offline screen-target benchmark. Only synthetic labels and rendered text, never the user's desktop."""
import json
import os
from pathlib import Path


# Label, role, left, top. Vary order so traversal order alone cannot pick a location.
def cases():
    for word in ("Open", "Details", "Preview", "Options"):
        columns = [(word, "Button", 590, 31), (word, "Button", 28, 33)]
        rows = [(word, "Button", 195, 273), (word, "Button", 195, 31), (word, "Button", 195, 150)]
        yield word, columns, None
        yield f"left {word} button", columns, 1
        yield f"{word} on the right", columns, 0
        yield f"second {word} button", rows, 2
        yield f"{word} at the bottom", rows, 0
        yield f"top {word} button", rows, 1
        yield f"{word} next to Notes", rows + [("Notes", "TabItem", 20, 150)], 2
        yield f"{word} button", [(word, "Hyperlink", 20, 110), (word, "Button", 325, 100)], 1
        yield f"{word} link", [(word, "Hyperlink", 20, 110), (word, "Button", 325, 100)], 0
        yield f"{word} below Status", rows + [("Status", "Button", 195, 211)], 0
        yield f"{word} above Status", rows + [("Status", "Button", 195, 211)], 2
        yield f"{word} near Missing", columns, None
        yield word, [(word, "Button", 45, 45), (word + " settings", "Button", 45, 90)], 0
    for word in ("Print", "Downloads", "Settings", "Bookmarks", "Filters", "Appearance"):
        yield word, [(word, "Button", 10, 10)], 0
        yield word, [("More", "Button", 75, 95), (word, "Button", 50, 60)], 1
        yield word, [("More", "Button", 75, 95)], None
    for query, name in [("Page 2", "Page 20"), ("5", "15"), ("File 10", "File 11"),
                        ("Play", "Playback"), ("Do", "Undo"), ("Save", "Do not save")]:
        yield query, [(name, "Button", 30, 55)], None
    yield "Zoom +", [("Zoom −", "Button", 220, 60), ("Zoom +", "Button", 390, 60)], 1
    yield "A", [("A", "TabItem", 40, 20), ("B", "TabItem", 90, 20)], 0


def targets():
    """How the desktop reader picks a control by its label (Skydive's matcher was removed on 17 Dec 2026)."""
    from core import screen_reader as sr
    results = {}
    for mode in ("Desktop",):
        counts = {"correct_target": 0, "correct_pause": 0, "wrong_target": 0, "missed": 0}
        failures = []
        for query, items, expected in cases():
            rects = [(x, y, x + 98, y + 26) for _name, _role, x, y in items]
            view = sr.View(width=910, height=460, controls=[
                sr.Control(role, name, "", *rect) for (name, role, _x, _y), rect in zip(items, rects)])
            hit = sr.locate(view, query)
            got = None if not hit else next((i for i, r in enumerate(rects) if hit.box == r), -1)
            if got == expected:
                counts["correct_pause" if got is None else "correct_target"] += 1
            else:
                counts["missed" if got is None else "wrong_target"] += 1
                failures.append([query, expected, got])
        results[mode] = dict(counts, total=sum(counts.values()), failures=failures)
    return results


def rendered():
    from PIL import Image, ImageDraw, ImageFont
    from core import screen_reader as sr
    result = []
    labels = ["Project overview", "Upcoming meetings", "Activity report", "Window settings",
              "Backup available", "Invoice 58072", "Search documents", "Reference 31409"]
    for size, theme in [(13, "light"), (10, "dark"), (9, "mixed"), (8, "mixed")]:
        dark = theme == "dark"
        img = Image.new("RGB", (840, 310), "#11151a" if dark else "#fafafa")
        d = ImageDraw.Draw(img)
        font = ImageFont.truetype("segoeui.ttf", size)
        for i, label in enumerate(labels):
            x, y = 24 + 420 * (i % 2), 34 + 69 * (i // 2)
            on_dark = dark or (theme == "mixed" and i % 2)
            d.rectangle((x - 8, y - 7, x + 225, y + 28), fill="#151924" if on_dark else "#ffffff")
            d.text((x, y), label, font=font, fill="#eeeeee" if on_dark else "#111111")
        lines = sr.ocr_image(img, -840, 40, accurate=True)
        correct = 0
        for i, label in enumerate(labels):
            x, y = 24 + 420 * (i % 2) - 840, 34 + 69 * (i // 2) + 40
            words = [w.text for ln in lines for w in ln.words if x-8 <= w.l < x+225 and y-7 <= w.t <= y+28]
            if sr.norm(" ".join(words)) == sr.norm(label):
                correct += 1
        result.append(dict(text_size=size, theme=theme, exact_labels=correct, total=len(labels)))
    return result


if __name__ == "__main__":
    import shutil
    import sys
    import run_tests
    destination = Path(sys.argv[1]).resolve()
    os.environ.update(QT_QPA_PLATFORM="offscreen", JARVIS_LOCAL_AI_DISCOVERY="0", JARVIS_DISABLE_ROUTINES="1")
    workspace = run_tests.prepare_workspace()
    try:
        result = {"targets": targets(), "rendered": rendered()}
        destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
        for mode, scores in result["targets"].items():
            print(mode, {k: v for k, v in scores.items() if k != "failures"})
        print(result["rendered"])
    finally:
        os.chdir(run_tests.ROOT)
        shutil.rmtree(workspace, ignore_errors=True)
