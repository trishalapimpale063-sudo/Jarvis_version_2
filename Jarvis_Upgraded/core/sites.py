"""
core/sites.py: websites people name as if they were apps ("open YouTube", "search headphones on Amazon").

Before this module, "search lofi on YouTube" looked for a YouTube *app* window, waited up to 14 s for one that would
never appear, and then handed the job to the vision agent (one screenshot and one model call per click). A site's own
search address does the same job in one step: open https://www.youtube.com/results?search_query=lofi in the browser,
then confirm that the browser shows that page. No screen reading and no AI model are involved.

Only well-known sites with stable, public search addresses are listed. Anything else still goes the old way.
"""
from __future__ import annotations

import re
import time
import urllib.parse
from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    key: str
    label: str
    home: str
    search: str = ""          # search address with {q} for the URL-encoded query; "" = this site has no public one
    title: str = ""           # a word the browser tab title shows on this site (lower case)
    space: str = "+"          # how the search address joins words: "+" (query string) or "%20" (path)


SITES: dict[str, Site] = {s.key: s for s in (
    Site("youtube", "YouTube", "https://www.youtube.com", "https://www.youtube.com/results?search_query={q}", "youtube"),
    Site("youtube music", "YouTube Music", "https://music.youtube.com", "https://music.youtube.com/search?q={q}", "youtube music"),
    Site("google", "Google", "https://www.google.com", "https://www.google.com/search?q={q}", "google"),
    Site("google images", "Google Images", "https://images.google.com", "https://www.google.com/search?tbm=isch&q={q}", "google"),
    Site("google news", "Google News", "https://news.google.com", "https://news.google.com/search?q={q}", "google news"),
    Site("google maps", "Google Maps", "https://www.google.com/maps", "https://www.google.com/maps/search/{q}", "google maps", "%20"),
    Site("google drive", "Google Drive", "https://drive.google.com", "https://drive.google.com/drive/search?q={q}", "google drive"),
    Site("gmail", "Gmail", "https://mail.google.com", "https://mail.google.com/mail/u/0/#search/{q}", "gmail", "%20"),
    Site("bing", "Bing", "https://www.bing.com", "https://www.bing.com/search?q={q}", "bing"),
    Site("duckduckgo", "DuckDuckGo", "https://duckduckgo.com", "https://duckduckgo.com/?q={q}", "duckduckgo"),
    Site("wikipedia", "Wikipedia", "https://en.wikipedia.org", "https://en.wikipedia.org/w/index.php?search={q}", "wikipedia"),
    Site("amazon", "Amazon", "https://www.amazon.in", "https://www.amazon.in/s?k={q}", "amazon"),
    Site("flipkart", "Flipkart", "https://www.flipkart.com", "https://www.flipkart.com/search?q={q}", "flipkart"),
    Site("github", "GitHub", "https://github.com", "https://github.com/search?q={q}", "github"),
    Site("stack overflow", "Stack Overflow", "https://stackoverflow.com", "https://stackoverflow.com/search?q={q}", "stack overflow"),
    Site("reddit", "Reddit", "https://www.reddit.com", "https://www.reddit.com/search/?q={q}", "reddit"),
    Site("x", "X", "https://x.com", "https://x.com/search?q={q}", " / x"),
    Site("instagram", "Instagram", "https://www.instagram.com", "https://www.instagram.com/explore/search/keyword/?q={q}", "instagram"),
    Site("facebook", "Facebook", "https://www.facebook.com", "https://www.facebook.com/search/top/?q={q}", "facebook"),
    Site("linkedin", "LinkedIn", "https://www.linkedin.com", "https://www.linkedin.com/search/results/all/?keywords={q}", "linkedin"),
    Site("pinterest", "Pinterest", "https://www.pinterest.com", "https://www.pinterest.com/search/pins/?q={q}", "pinterest"),
    Site("quora", "Quora", "https://www.quora.com", "https://www.quora.com/search?q={q}", "quora"),
    Site("imdb", "IMDb", "https://www.imdb.com", "https://www.imdb.com/find/?q={q}", "imdb"),
    Site("netflix", "Netflix", "https://www.netflix.com", "https://www.netflix.com/search?q={q}", "netflix"),
    Site("spotify", "Spotify", "https://open.spotify.com", "https://open.spotify.com/search/{q}", "spotify", "%20"),
    Site("chatgpt", "ChatGPT", "https://chatgpt.com", "", "chatgpt"),
    Site("whatsapp web", "WhatsApp Web", "https://web.whatsapp.com", "", "whatsapp"),
    Site("telegram web", "Telegram Web", "https://web.telegram.org", "", "telegram"),
    Site("discord web", "Discord", "https://discord.com/app", "", "discord"),
    Site("hotstar", "JioHotstar", "https://www.hotstar.com", "", "hotstar"),
    Site("prime video", "Prime Video", "https://www.primevideo.com", "", "prime video"),
    Site("canva", "Canva", "https://www.canva.com", "", "canva"),
    Site("google docs", "Google Docs", "https://docs.google.com", "", "google docs"),
    Site("google sheets", "Google Sheets", "https://sheets.google.com", "", "google sheets"),
)}

# Other ways people say the same site. Keys are compared after lower-casing and squeezing spaces.
_ALIASES = {
    "you tube": "youtube", "yt": "youtube", "youtube.com": "youtube", "www.youtube.com": "youtube",
    "yt music": "youtube music", "music.youtube.com": "youtube music",
    "google.com": "google", "google search": "google", "maps": "google maps", "google map": "google maps",
    "drive": "google drive", "gdrive": "google drive", "g mail": "gmail", "google mail": "gmail", "mail": "gmail",
    "amazon.in": "amazon", "amazon india": "amazon", "amazon.com": "amazon", "flipkart.com": "flipkart",
    "github.com": "github", "git hub": "github", "stackoverflow": "stack overflow", "stack overflow.com": "stack overflow",
    "twitter": "x", "x.com": "x", "twitter.com": "x", "insta": "instagram", "instagram.com": "instagram",
    "fb": "facebook", "facebook.com": "facebook", "linked in": "linkedin", "wiki": "wikipedia", "wikipedia.org": "wikipedia",
    "chat gpt": "chatgpt", "chatgpt.com": "chatgpt", "jiohotstar": "hotstar", "disney hotstar": "hotstar",
    "amazon prime": "prime video", "prime": "prime video", "spotify web": "spotify", "open.spotify.com": "spotify",
    "reddit.com": "reddit", "imdb.com": "imdb", "netflix.com": "netflix", "pinterest.com": "pinterest",
}
_TRIM = re.compile(r"^(?:the\s+)|\s+(?:website|web\s*site|site|web|page|homepage|home\s+page|dot\s+com)$", re.I)
_DOMAIN = re.compile(r"^(?:https?://)?(?:www\.)?(?:[a-z0-9-]+\.)+(?:com|in|org|net|io|co|ai|dev|app|edu|gov|me|tv|info|xyz|co\.in|org\.in)(?:/\S*)?$", re.I)


def _key(name: str) -> str:
    k = re.sub(r"\s+", " ", (name or "").strip().lower()).strip(" .!?\"'")
    for _ in range(2):
        k = _TRIM.sub("", k).strip()
    return k


def find(name: str) -> Site | None:
    """The known site a spoken name means, or None. 'YouTube', 'you tube', 'amazon.in', 'the Flipkart website'."""
    k = _key(name)
    if not k:
        return None
    k = _ALIASES.get(k, k)
    return SITES.get(k)


def direct_url(text: str) -> str:
    """A web address typed or spoken as such ('github.com', 'https://x.com/home'), as a full https URL. '' otherwise."""
    t = (text or "").strip().strip("\"'<>").rstrip(".!?")
    t = re.sub(r"\s+dot\s+", ".", t, flags=re.I)
    if " " in t or not _DOMAIN.match(t):
        return ""
    return t if t.lower().startswith(("http://", "https://")) else "https://" + t


def search_url(site: Site, query: str) -> str:
    q = urllib.parse.quote_plus(query) if site.space == "+" else urllib.parse.quote(query)
    return site.search.format(q=q) if site.search else site.home


_BROWSER_PROCS = ("chrome", "msedge", "firefox", "brave", "opera", "vivaldi")


def _browser_windows():
    try:
        from core import computer_observer as co
        return [w for w in co.list_windows(visible_only=True, skip_system=False)
                if any(b in (w.process_name or "").lower() for b in _BROWSER_PROCS)]
    except Exception:
        return []


# Edge adds its profile name ("... - Personal - Microsoft Edge"); the others only their own name.
_BROWSER_SUFFIX = re.compile(r"\s+-\s+(?:(?:[^-]{1,40}?\s+-\s+)?microsoft\W*edge|google\s+chrome|mozilla\s+firefox|firefox|brave|opera|vivaldi)\s*$", re.I)
_BARE_HOST = re.compile(r"^(?:https?://)?[\w.-]+\.[a-z]{2,}(?:/\S*)?$", re.I)     # a tab still loading, or an error page


def page_title(window_title: str) -> str:
    """A browser window's title without the browser's own name ('lofi - YouTube - Google Chrome' -> 'lofi - YouTube')."""
    return _BROWSER_SUFFIX.sub("", (window_title or "").strip()).strip()


def shown(site: Site | None, query: str = "", url: str = "") -> tuple[str, int]:
    """(title, strength) of the browser tab that best shows this page. strength 2: the site and the query words are in
    the title; 1: the site only (some sites never put the query in the title); 0: nothing ('' title)."""
    words = [w[:5] for w in re.findall(r"\w+", (query or "").lower()) if len(w) > 2][:5]
    host = (urllib.parse.urlparse(url).hostname or "") if url else ""
    host_word = host.removeprefix("www.").split(".")[0] if host else ""
    try:
        import win32gui
        fg = win32gui.GetForegroundWindow()
    except Exception:
        fg = 0
    best = ("", 0)
    for w in _browser_windows():
        t = page_title(w.title).lower()
        if not t or _BARE_HOST.match(t):
            continue
        if site is not None:
            if site.title and site.title not in t:
                continue
        elif host_word and host_word not in t.replace(" ", ""):
            continue
        if not words or any(x in t for x in words):
            strength = 2
        elif w.hwnd == fg:              # the site without the query: only the window that just came to the front counts
            strength = 1
        else:
            continue
        if strength > best[1]:
            best = (page_title(w.title), strength)
    return best


def open_page(url: str, *, site: Site | None = None, query: str = "", browser: str = "", wait: float = 8.0,
              cancel=None) -> dict:
    """Open one address in the browser and confirm a browser tab shows it. -> {'ok', 'summary', 'title', 'browser'}.
    The open itself takes well under a second; the rest is the page loading."""
    from core import app_index
    if not browser:
        try:
            from memory import config_manager as cfg
            browser = cfg.get_preferred_browser()
        except Exception:
            browser = "auto"
    started = time.monotonic()
    ok, used = app_index.open_url(url, browser or "auto")
    if not ok:
        return {"ok": False, "summary": f"I could not open a browser for {url}.", "title": "", "browser": ""}
    what = (f"{site.label} results for '{query}'" if site and query else site.label if site else url)
    if wait <= 0:
        return {"ok": True, "summary": f"Launch requested for {what} in {used}.", "title": "", "browser": used}
    end = started + wait
    title, strength = "", 0
    while True:
        if cancel is not None and cancel.is_set():
            return {"ok": False, "summary": f"Stopped on request after opening {what} in {used}.", "title": "", "browser": used}
        title, strength = shown(site, query, url)
        if strength == 2 or time.monotonic() >= end:
            break
        time.sleep(0.25)
    took = time.monotonic() - started
    if title:
        return {"ok": True, "summary": f"Opened {what} in {used}; the browser shows '{title[:90]}' ({took:.1f} s).",
                "title": title, "browser": used}
    return {"ok": False, "unverified": True, "browser": used, "title": "",
            "summary": f"Not verified: I opened {what} in {used} ({url}), but no browser tab showed it within {wait:.0f} seconds. "
                       f"It may still be loading."}


def open_site(name_or_url: str, query: str = "", *, browser: str = "", wait: float = 8.0, cancel=None) -> dict | None:
    """Open a known site (its search page when a query is given) or a typed address. None when it is neither."""
    site = find(name_or_url)
    if site is not None:
        url = search_url(site, query) if query and site.search else site.home
        return open_page(url, site=site, query=query if site.search else "", browser=browser, wait=wait, cancel=cancel)
    url = direct_url(name_or_url)
    if url:
        return open_page(url, browser=browser, wait=wait, cancel=cancel)
    return None
