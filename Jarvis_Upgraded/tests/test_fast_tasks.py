"""Faster everyday tasks (19 Dec 2026): websites opened by address, browsers started on a profile, WhatsApp's loading
screen, YouTube playback checks and the app-index rescan. Nothing here launches a program or touches the real screen."""
import json
from types import SimpleNamespace
from unittest import mock

import pytest

from actions import media_player, open_app
from core import app_driver, app_index, command_router, sites, tool_result, ui_agent
from core import screen_reader as sr


# ── fakes ─────────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self):
        self.t = 1000.0

    def sleep(self, s):
        self.t += max(float(s), 0.01)

    def now(self):
        return self.t


def win(title, process="chrome.exe", hwnd=11):
    return SimpleNamespace(hwnd=hwnd, title=title, process_name=process, pid=5, is_minimized=False)


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    fake = SimpleNamespace(sleep=c.sleep, monotonic=c.now, time=c.now, perf_counter=c.now)
    for mod in (sites, app_driver, media_player):
        monkeypatch.setattr(mod, "time", fake)
    return c


@pytest.fixture
def browser(monkeypatch, clock):
    """A browser whose window title changes to `title_after` once a URL is opened."""
    state = SimpleNamespace(opened=[], windows=[win("New Tab - Google Chrome")], title_after="", fg=11)

    def open_url(url, browser="auto", profile=""):
        state.opened.append(url)
        if state.title_after:
            state.windows = [win(state.title_after)]
        return True, "chrome"
    monkeypatch.setattr(app_index, "open_url", open_url)
    monkeypatch.setattr(sites, "_browser_windows", lambda: list(state.windows))
    import sys
    monkeypatch.setitem(sys.modules, "win32gui", SimpleNamespace(GetForegroundWindow=lambda: state.fg))
    return state


# ── core/sites.py ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("said,key", [("YouTube", "youtube"), ("you tube", "youtube"), ("amazon.in", "amazon"),
                                      ("the Flipkart website", "flipkart"), ("Insta", "instagram"), ("maps", "google maps"),
                                      ("twitter", "x"), ("YT Music", "youtube music")])
def test_site_names(said, key):
    assert sites.find(said).key == key


@pytest.mark.parametrize("said", ["WhatsApp", "chrome", "notepad", "", "my project folder"])
def test_programs_are_not_sites(said):
    assert sites.find(said) is None


@pytest.mark.parametrize("text,url", [("github.com", "https://github.com"), ("https://x.com/home", "https://x.com/home"),
                                      ("www.amazon.in/deals", "https://www.amazon.in/deals"), ("python dot org", "https://python.org"),
                                      ("notes.txt", ""), ("hello world", ""), ("report.pdf", "")])
def test_direct_urls(text, url):
    assert sites.direct_url(text) == url


def test_search_addresses_are_encoded():
    assert sites.search_url(sites.find("youtube"), "lofi & rain") == "https://www.youtube.com/results?search_query=lofi+%26+rain"
    assert sites.search_url(sites.find("maps"), "pune station") == "https://www.google.com/maps/search/pune%20station"


def test_browser_name_is_not_part_of_the_page_title():
    assert sites.page_title("lofi - YouTube - Google Chrome") == "lofi - YouTube"
    assert sites.page_title("lofi - YouTube - Personal - Microsoft\u200b Edge") == "lofi - YouTube"
    assert sites.page_title("Nutriflex and 3 more pages - Personal - Microsoft\u200b Edge") == "Nutriflex and 3 more pages"


def test_open_site_confirms_the_results_tab(browser):
    browser.title_after = "lofi music - YouTube - Google Chrome"
    res = sites.open_site("YouTube", "lofi music")
    assert res["ok"] and browser.opened == ["https://www.youtube.com/results?search_query=lofi+music"]
    assert tool_result.classify(res["summary"], "ui_task")[0] is tool_result.Status.SUCCESS


def test_a_tab_that_never_loads_is_not_reported_as_done(browser, clock):
    browser.title_after = "www.youtube.com - Google Chrome"           # what Chrome shows for an error page
    res = sites.open_site("youtube", "lofi")
    assert not res["ok"] and res["summary"].startswith("Not verified")
    assert tool_result.classify(res["summary"], "ui_task")[0] is tool_result.Status.VERIFICATION_REQUIRED
    assert clock.t - 1000.0 < 9.0                                       # gives up after its 8 s, not 14 or 60


def test_site_without_the_query_counts_only_in_the_front_window(browser):
    browser.title_after = "Search · GitHub - Google Chrome"
    assert sites.open_site("github", "jarvis desktop")["ok"]
    browser.fg = 99                                                     # an older GitHub tab in another window
    assert not sites.open_site("github", "jarvis desktop")["ok"]


def test_open_without_waiting_just_requests_the_page(browser):
    res = sites.open_page("https://github.com", wait=0)
    assert res["ok"] and res["summary"].startswith("Launch requested")


# ── browser profiles (no "Who's using Chrome?" picker) ─────────────────────────
@pytest.fixture
def chrome_profiles(monkeypatch, tmp_path):
    def make(profiles: dict, last="Default"):
        root = tmp_path / "User Data"
        root.mkdir(exist_ok=True)
        (root / "Local State").write_text(json.dumps({"profile": {"last_used": last, "info_cache": profiles}}), encoding="utf-8")
        monkeypatch.setattr(app_index, "_PROFILE_ROOTS", {"chrome": str(root), "edge": str(tmp_path / "none"), "brave": str(tmp_path / "none")})
        monkeypatch.setattr(app_index, "_WIN", True)
    return make


FOUR = {"Default": {"name": "Your Chrome", "gaia_given_name": "Priya"}, "Profile 1": {"name": "rohan"},
        "Profile 2": {"name": "Meera"}, "Profile 4": {"name": "Kabir"}}


def test_browser_starts_on_the_last_profile_when_there_are_several(chrome_profiles):
    chrome_profiles(FOUR, last="Profile 2")
    assert app_index.browser_command("chrome", "chrome.exe", "https://a.b") == ["chrome.exe", "--profile-directory=Profile 2", "https://a.b"]
    assert app_index.profile_folder("chrome", "rohan sharma") == "Profile 1"
    assert app_index.profile_folder("chrome", "Priya") == "Default"
    assert app_index.profile_folder("chrome", "nobody") == ""


def test_one_profile_leaves_the_command_unchanged(chrome_profiles):
    chrome_profiles({"Default": {"name": "Person 1"}})
    assert app_index.browser_command("chrome", "chrome.exe", "https://a.b") == ["chrome.exe", "https://a.b"]


@pytest.fixture
def launcher(monkeypatch):
    popen = mock.Mock()
    monkeypatch.setattr(open_app.subprocess, "Popen", popen)
    monkeypatch.setattr(open_app, "_SYSTEM", "Windows")
    monkeypatch.setattr(app_index, "find_browser", lambda name: f"C:/{name}/{name}.exe")
    monkeypatch.setattr(open_app, "_confirm_window", lambda *a, **k: SimpleNamespace(title="New Tab - Google Chrome"))
    return popen


def test_open_chrome_with_a_named_profile(chrome_profiles, launcher):
    chrome_profiles(FOUR)
    out = open_app.open_app({"app_name": "chrome with rohan profile"})
    assert launcher.call_args[0][0] == ["C:/chrome/chrome.exe", "--profile-directory=Profile 1"]
    assert "rohan profile" in out and tool_result.classify(out, "open_app")[0] is tool_result.Status.SUCCESS


def test_an_unknown_profile_is_asked_about_not_guessed(chrome_profiles, launcher):
    chrome_profiles(FOUR)
    out = open_app.open_app({"app_name": "chrome with Rahul profile"})
    launcher.assert_not_called()
    assert "[ASK_USER]" in out and "rohan" in out


def test_plain_chrome_skips_the_picker(chrome_profiles, launcher):
    chrome_profiles(FOUR)
    open_app.open_app({"app_name": "Chrome"})
    assert launcher.call_args[0][0] == ["C:/chrome/chrome.exe", "--profile-directory=Default"]


def test_incognito_window(chrome_profiles, launcher):
    chrome_profiles(FOUR)
    open_app.open_app({"app_name": "chrome in incognito mode"})
    assert launcher.call_args[0][0] == ["C:/chrome/chrome.exe", "--incognito"]


def test_a_chrome_named_app_is_not_a_profile():
    assert open_app._BROWSER_PROFILE.match("chrome remote desktop") is None


# ── open_app: websites ────────────────────────────────────────────────────────
@pytest.fixture
def no_apps(monkeypatch):
    calls = []

    def find(q, limit=5, refresh_on_miss=True):
        calls.append(refresh_on_miss)
        return []
    monkeypatch.setattr(app_index.INDEX, "find", find)
    monkeypatch.setattr(open_app, "_SYSTEM", "Windows")
    monkeypatch.setattr(open_app, "_launch_windows", mock.Mock(side_effect=AssertionError("no launcher for a website")))
    return calls


def test_open_youtube_opens_the_site_and_reports_success(no_apps, browser):
    browser.title_after = "YouTube - Google Chrome"
    out = open_app.open_app({"app_name": "YouTube"})
    assert browser.opened == ["https://www.youtube.com"] and no_apps == [False]      # no 3 s catalogue rescan
    assert tool_result.classify(out, "open_app")[0] is tool_result.Status.SUCCESS


def test_open_a_typed_address(no_apps, browser):
    browser.title_after = "GitHub · Build and ship software - Google Chrome"
    out = open_app.open_app({"app_name": "github.com"})
    assert browser.opened == ["https://github.com"] and out.startswith("Opened")


def test_an_installed_app_that_looks_like_an_address_opens_as_the_app(monkeypatch, browser):
    monkeypatch.setattr(open_app, "_SYSTEM", "Windows")
    entry = SimpleNamespace(name="Paint.NET", kind="lnk", source="startmenu", pwa=False)
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [(100, entry)])
    launch = mock.Mock(return_value=(True, ""))
    monkeypatch.setattr(app_index, "launch", launch)
    assert open_app.open_app({"app_name": "Paint.NET"}, wait_for_window=False) == "Launch requested for Paint.NET."
    assert browser.opened == []


def test_a_loose_app_match_does_not_beat_the_site(monkeypatch, browser):
    monkeypatch.setattr(open_app, "_SYSTEM", "Windows")
    entry = SimpleNamespace(name="XBOX", kind="uwp", source="startmenu", pwa=False)
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [(87, entry)])
    launch = mock.Mock(return_value=(True, ""))
    monkeypatch.setattr(app_index, "launch", launch)
    browser.title_after = "Home / X - Google Chrome"
    open_app.open_app({"app_name": "x"})
    launch.assert_not_called()
    assert browser.opened == ["https://x.com"]


def test_an_installed_app_with_the_name_still_wins(monkeypatch, browser):
    monkeypatch.setattr(open_app, "_SYSTEM", "Windows")
    entry = SimpleNamespace(name="ChatGPT", kind="uwp", source="startmenu", pwa=False, process_stem=lambda: "chatgpt")
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [(100, entry)])
    launch = mock.Mock(return_value=(True, ""))
    monkeypatch.setattr(app_index, "launch", launch)
    assert open_app.open_app({"app_name": "ChatGPT"}, wait_for_window=False) == "Launch requested for ChatGPT."
    assert browser.opened == []


def test_website_fallback_wording_is_not_a_failure():
    text = ("Opened the Netflix website in chrome (https://www.netflix.com), because no Netflix app is installed on this PC. "
            "Tell the user it opened in the browser.")
    assert tool_result.classify(text, "open_app")[0] is tool_result.Status.SUCCESS


# ── app index rescans ─────────────────────────────────────────────────────────
def test_a_missed_name_rescans_the_catalogue_at_most_every_two_minutes(monkeypatch):
    scans = []
    now = [5000.0]
    monkeypatch.setattr(app_index, "time", SimpleNamespace(time=lambda: now[0]))
    entry = app_index.AppEntry(name="Notepad", target="notepad.exe", kind="exe")
    idx = app_index.AppIndex(scanners=[lambda: scans.append(1) or [entry]])
    idx.refresh()
    now[0] += 60
    assert idx.find("nothing") == [] and len(scans) == 2
    now[0] += 30
    assert idx.find("nothing") == [] and len(scans) == 2                 # within two minutes: no second rescan
    assert idx.find("nothing", refresh_on_miss=False) == [] and len(scans) == 2
    now[0] += 200
    idx.find("nothing")
    assert len(scans) == 3


# ── ensure_app ────────────────────────────────────────────────────────────────
def test_an_app_that_is_not_installed_is_not_waited_for(monkeypatch, clock):
    monkeypatch.setattr(sr, "target_window", lambda app="": None)
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [])
    monkeypatch.setattr(open_app, "open_app", lambda p, wait_for_window=True: "I could not find an installed app called 'Foo' on this PC.")
    assert app_driver.ensure_app("Foo") is None
    assert clock.t - 1000.0 < 1.0


def test_a_slow_app_gets_its_window_within_the_longer_wait(monkeypatch, clock):
    appears_at = 1000.0 + 18.0                                          # WhatsApp's web view took more than 14 s
    w = win("WhatsApp", "WhatsApp.Root.exe")
    monkeypatch.setattr(sr, "target_window", lambda app="": w if clock.t >= appears_at else None)
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [])
    monkeypatch.setattr(open_app, "open_app", lambda p, wait_for_window=True: "Launch requested for WhatsApp.")
    assert app_driver.ensure_app("WhatsApp") is w


def test_a_site_name_opens_the_site_instead_of_looking_for_an_app(monkeypatch, browser):
    tab = win("YouTube - Google Chrome")
    browser.title_after = tab.title
    seen = iter([None, tab, tab])
    monkeypatch.setattr(sr, "target_window", lambda app="": next(seen))
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [])
    monkeypatch.setattr(open_app, "open_app", mock.Mock(side_effect=AssertionError("not an installed app")))
    assert app_driver.ensure_app("YouTube") is tab and browser.opened == ["https://www.youtube.com"]


# ── WhatsApp's loading screen ─────────────────────────────────────────────────
def mkline(text, x, y):
    words, cx = [], x
    for w in text.split():
        words.append(sr.Word(text=w, l=cx, t=y, r=cx + 8 * len(w), b=y + 18))
        cx += 8 * len(w) + 8
    return sr.Line(text=text, words=words, l=x, t=y, r=max(cx - 8, x + 1), b=y + 18)


class LoadingWhatsApp:
    """Shows its splash until `ready_at`, then the chat list with a search box. Ctrl+F only works once it is ready."""

    def __init__(self, clock, ready_at):
        self.clock, self.ready_at, self.focus, self.search, self.typed = clock, ready_at, "", "", []

    def ready(self):
        return self.clock.t >= self.ready_at

    def perceive(self, hwnd=None, with_controls=True, region=None, **kw):
        if not self.ready():
            texts = [("WhatsApp", 300, 200), ("Loading your chats", 280, 240), ("End-to-end encrypted", 270, 600)]
        else:
            texts = [("Chats", 20, 40), (self.search or "Search or start a new chat", 40, 90), ("All", 20, 130), ("Unread 21", 60, 130)]
        lines = [mkline(t, x, y) for t, x, y in texts]
        return sr.View(lines=lines, left=0, top=0, width=1000, height=800, title="WhatsApp", process="WhatsApp.Root.exe")

    def press(self, k):
        if k == "ctrl+f" and self.ready():
            self.focus = "search"
        return k

    def click(self, x, y, **kw):
        if self.ready() and y < 110:
            self.focus = "search"

    def type_text(self, t, enter=False):
        self.typed.append((t, self.ready()))
        if self.focus == "search":
            self.search = t


def test_search_waits_for_whatsapp_to_finish_loading(monkeypatch, clock):
    app = LoadingWhatsApp(clock, ready_at=1000.0 + 9.0)
    w = win("WhatsApp", "WhatsApp.Root.exe", hwnd=7)
    monkeypatch.setattr(app_driver, "ensure_app", lambda a, wait=30.0: w)
    monkeypatch.setattr(app_driver, "front", lambda h: True)
    monkeypatch.setattr(sr, "perceive", app.perceive)
    monkeypatch.setattr(sr, "frac_rect", lambda h, a, b, c, d: (int(1000 * a), int(800 * b), int(1000 * c), int(800 * d)))
    monkeypatch.setattr(app_driver.inputs, "press", app.press)
    monkeypatch.setattr(app_driver.inputs, "click", app.click)
    monkeypatch.setattr(app_driver.inputs, "type_text", app.type_text)
    res = app_driver.search_in_app("Suresh M", "WhatsApp", submit=False, ready_wait=0.15)
    assert res["ok"], res["summary"]
    assert app.typed and all(ready for _t, ready in app.typed)          # nothing was typed into the splash screen


def test_loading_screen_is_not_mistaken_for_a_drawn_window():
    prof = app_driver.search_profile("WhatsApp.Root.exe", "WhatsApp")
    splash = sr.View(lines=[mkline(t, 300, 200 + i * 40) for i, t in
                            enumerate(["WhatsApp", "Loading your chats", "End-to-end encrypted"])], left=0, top=0, width=1000, height=800)
    assert not app_driver._is_ready(splash, prof)
    tabs = sr.View(lines=[mkline("Unread 21", 60, 130)], left=0, top=0, width=1000, height=800)
    assert app_driver._is_ready(tabs, prof)


# ── ui_task on websites ───────────────────────────────────────────────────────
@pytest.mark.parametrize("goal,app,url", [
    ("search for 'lofi music'", "youtube", "https://www.youtube.com/results?search_query=lofi+music"),
    ("search headphones on amazon", "", "https://www.amazon.in/s?k=headphones"),
    ("search songs in hindi on youtube", "", "https://www.youtube.com/results?search_query=songs+in+hindi"),
    ("search for 'running shoes'", "Flipkart", "https://www.flipkart.com/search?q=running+shoes"),
])
def test_site_searches_open_the_results_page(monkeypatch, browser, goal, app, url):
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [])
    browser.title_after = "results - Google Chrome"
    ui_agent.site_search(goal, app)
    assert browser.opened == [url]


def test_an_installed_desktop_app_keeps_its_own_search(monkeypatch, browser):
    entry = SimpleNamespace(name="Spotify", kind="uwp", pwa=False)
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [(100, entry)])
    assert ui_agent.site_search("search for 'arijit singh'", "spotify") is None and browser.opened == []


def test_chat_app_searches_are_not_site_searches(browser):
    assert ui_agent.site_search("search for 'Suresh M'", "WhatsApp") is None


def test_run_goal_uses_the_site_page_before_any_model(monkeypatch, browser):
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [])
    monkeypatch.setattr(sr, "is_locked", lambda: False)
    monkeypatch.setattr(ui_agent.router, "chat", mock.Mock(side_effect=AssertionError("no model call")))
    browser.title_after = "lofi - YouTube - Google Chrome"
    res = ui_agent.run_goal("search for 'lofi'", app="youtube")
    assert res["ok"] and res["steps"] == 1


# ── YouTube playback ──────────────────────────────────────────────────────────
@pytest.fixture
def youtube(monkeypatch, clock):
    st = SimpleNamespace(sessions=[], keys=[], after_k=None, before="same")
    monkeypatch.setattr(media_player, "_SYSTEM", "Windows")
    monkeypatch.setattr(media_player, "resolve_youtube", lambda q: {"id": "abc", "url": "https://www.youtube.com/watch?v=abc",
                                                                    "title": "Barsaat - Banjaare (Official Video)", "channel": ""})
    monkeypatch.setattr(app_index, "open_url", lambda url, b="auto", profile="": (True, "chrome"))
    monkeypatch.setattr(app_index.INDEX, "find", lambda *a, **k: [])
    monkeypatch.setattr(media_player, "_windows", lambda visible_only=False: [win("Barsaat - Banjaare (Official Video) - YouTube - Google Chrome")])
    monkeypatch.setattr(media_player, "_sessions", lambda: list(st.sessions))
    monkeypatch.setattr(media_player, "_snapshot", lambda: None if st.before is None else
                        media_player._playing_keys(st.sessions if st.before == "same" else st.before))

    def press(k):
        st.keys.append(k)
        if st.after_k is not None:
            st.sessions = st.after_k
    monkeypatch.setattr(app_driver, "front", lambda h: True)
    monkeypatch.setattr(app_driver.inputs, "press", press)
    return st


def test_youtube_confirmed_playing_without_touching_the_keyboard(youtube):
    youtube.sessions = [{"status": "Playing", "title": "Barsaat - Banjaare (Official Video)", "app": "chrome"}]
    out = media_player._play_youtube("barsaat", "auto", None)
    assert "Confirmed by Windows" in out and youtube.keys == []


def test_youtube_is_never_paused_by_a_blind_play_key(youtube):
    youtube.sessions = [{"status": "Playing", "title": "Some other song", "app": "Spotify"}]
    out = media_player._play_youtube("barsaat", "auto", None)
    assert out.startswith("Now playing") and youtube.keys == []


def test_youtube_paused_by_the_browser_is_started(youtube):
    youtube.sessions = [{"status": "Paused", "title": "Barsaat - Banjaare (Official Video)", "app": "chrome"}]
    youtube.after_k = [{"status": "Playing", "title": "Barsaat - Banjaare (Official Video)", "app": "chrome"}]
    out = media_player._play_youtube("barsaat", "auto", None)
    assert youtube.keys == ["k"] and "Pressed Play" in out


def test_youtube_that_stays_paused_is_reported_honestly(youtube):
    youtube.sessions = [{"status": "Paused", "title": "Barsaat - Banjaare (Official Video)", "app": "chrome"}]
    out = media_player._play_youtube("barsaat", "auto", None)
    assert out.startswith("Not verified") and tool_result.classify(out, "play_media")[0] is tool_result.Status.VERIFICATION_REQUIRED


def test_youtube_playing_answer_does_not_wait_out_the_session_timer(youtube, clock):
    youtube.sessions = [{"status": "Playing", "title": "Barsaat - Banjaare (Official Video)", "app": "chrome"}]
    media_player._play_youtube("barsaat", "auto", None)
    assert clock.t - 1000.0 < 1.0


def test_a_youtube_ad_counts_as_the_video_starting(youtube, clock):
    youtube.before = []                                                 # nothing was playing before the open
    youtube.sessions = [{"status": "Playing", "title": "Antigravity | Genzbestie", "app": "Chrome"}]
    out = media_player._play_youtube("barsaat", "auto", None)
    assert "ad first" in out and youtube.keys == [] and clock.t - 1000.0 < 1.0


def test_a_browser_that_was_already_playing_is_not_taken_for_the_video(youtube, clock):
    youtube.sessions = [{"status": "Playing", "title": "Another video", "app": "Chrome"}]   # playing before, too
    out = media_player._play_youtube("barsaat", "auto", None)
    assert "ad first" not in out and "window is open" in out and youtube.keys == []


def test_without_a_snapshot_nothing_counts_as_newly_started(youtube):
    youtube.before = None                                               # Windows could not be asked beforehand
    youtube.sessions = [{"status": "Playing", "title": "Another video", "app": "Chrome"}]
    assert "ad first" not in media_player._play_youtube("barsaat", "auto", None)


# ── typed commands ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("said,expected", [
    ("search flipkart for running shoes", ("ui_task", {"goal": "search for 'running shoes'", "app": "Flipkart"})),
    ("search youtube for lofi", ("ui_task", {"goal": "search for 'lofi'", "app": "YouTube"})),
    ("go to github.com", ("open_app", {"app_name": "github.com"})),
    ("visit amazon", ("open_app", {"app_name": "amazon"})),
    ("open chrome with rohan profile", ("open_app", {"app_name": "chrome with rohan profile"})),
    ("open edge in incognito", ("open_app", {"app_name": "edge in incognito"})),
])
def test_router_web_commands(said, expected):
    assert command_router.route(said) == expected


@pytest.mark.parametrize("said", ["go to the kitchen", "search my notes for milk", "go to sleep"])
def test_router_leaves_other_sentences_alone(said):
    found = command_router.route(said)
    assert found is None or found[0] not in ("open_app", "ui_task")
