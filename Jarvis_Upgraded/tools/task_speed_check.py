"""
tools/task_speed_check.py: time everyday tasks on THIS PC, through the same code JARVIS runs.

    python tools/task_speed_check.py                         websites: open, search on YouTube / Amazon / Flipkart / Google, an address
    python tools/task_speed_check.py --contact "Name"        also searches WhatsApp for that contact (search only, then cleared)
    python tools/task_speed_check.py --play "song name"      also plays it on YouTube, checks it, then pauses it

Safe by design: nothing is sent, bought, posted or deleted. WhatsApp is only searched (no chat is opened, nothing is
typed into a chat). Each browser tab it opens is closed again once its title confirms it is the tab this check opened.
Keep your hands off the keyboard and mouse while it runs. Results go to logs/task_speed_<time>.json.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for _stream in (sys.stdout, sys.stderr):           # JARVIS's own log lines use arrows and emoji
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
os.environ.setdefault("JARVIS_DISABLE_INDEXING", "1")

from core import tool_result                      # noqa: E402

RESULTS: list[dict] = []


def record(name: str, started: float, output, tool: str) -> dict:
    text = output if isinstance(output, str) else (output or {}).get("summary", "")
    if isinstance(output, dict) and "ok" in output and not isinstance(output, str):
        status = "success" if output["ok"] else ("verification_required" if text.startswith("Not verified") else "failed")
    else:
        status = tool_result.classify(text, tool)[0].value
    row = {"task": name, "seconds": round(time.perf_counter() - started, 2), "status": status, "result": text[:220]}
    RESULTS.append(row)
    print(f"{row['seconds']:6.2f} s  {status:22} {name}\n          {row['result'][:150]}")
    return row


def close_our_tab(expect: str) -> None:
    """Ctrl+W on the front browser tab, only when its title shows what this check opened."""
    try:
        import win32gui
        from core import inputs, sites
        title = sites.page_title(win32gui.GetWindowText(win32gui.GetForegroundWindow())).lower()
        if expect.lower() in title:
            inputs.press("ctrl+w")
            time.sleep(0.4)
    except Exception as e:
        print(f"          (tab left open: {type(e).__name__})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--contact", default="", help="a WhatsApp contact to search for (search only)")
    ap.add_argument("--play", default="", help="a song to play on YouTube, then pause")
    ap.add_argument("--keep-tabs", action="store_true")
    a = ap.parse_args()
    from core import vision
    vision._dpi_aware()
    from core import screen_reader as sr
    if sr.is_locked():
        print("The PC is locked. Unlock it and run this again.")
        return 2
    from core import app_index
    app_index.INDEX.refresh()                      # JARVIS builds this at start-up
    from actions import open_app
    from core import ui_agent

    t = time.perf_counter()
    record("open YouTube (website)", t, open_app.open_app({"app_name": "YouTube"}), "open_app")
    a.keep_tabs or close_our_tab("youtube")

    for goal, app, expect in (("search for 'lofi music'", "youtube", "youtube"),
                              ("search wireless headphones on amazon", "", "amazon"),
                              ("search for 'running shoes'", "Flipkart", "flipkart"),
                              ("search for 'how rainbows form'", "google", "google")):
        t = time.perf_counter()
        record(f"ui_task: {goal} [{app or 'site named in the goal'}]", t, ui_agent.run_goal(goal, app=app), "ui_task")
        a.keep_tabs or close_our_tab(expect)

    t = time.perf_counter()
    record("open github.com (address)", t, open_app.open_app({"app_name": "github.com"}), "open_app")
    a.keep_tabs or close_our_tab("github")

    if a.contact:
        from core import app_driver
        t = time.perf_counter()
        res = app_driver.search_in_app(a.contact, "WhatsApp", submit=False, ready_wait=0.15 if sr.target_window("WhatsApp") else 20.0)
        record(f"WhatsApp: search for a contact (search only)", t, res, "ui_task")
        if res.get("view") is not None:
            app_driver._clear_search(res["view"].hwnd, a.contact)

    if a.play:
        from actions import media_player
        t = time.perf_counter()
        out = media_player.play_media({"query": a.play, "platform": "youtube"})
        record(f"play on YouTube", t, out, "play_media")
        try:
            from core import app_driver, inputs
            w = sr.target_window("youtube")
            if w is not None and app_driver.front(w.hwnd):
                inputs.press("k")                    # pause it again
                print("          (paused)")
        except Exception as e:
            print(f"          (could not pause: {type(e).__name__})")

    out = ROOT / "logs" / f"task_speed_{time.strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(RESULTS, indent=1), encoding="utf-8")
    print(f"\nSaved {out}")
    return 0 if all(r["status"] == "success" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
