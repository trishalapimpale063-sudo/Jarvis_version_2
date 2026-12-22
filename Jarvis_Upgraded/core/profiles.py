"""Profile resolution from the existing Chromium metadata reader and visible browser UI."""
import re
from threading import Lock
from time import monotonic
from core import app_index
from memory.config_manager import get_pref

ORDINALS="first second third fourth fifth sixth seventh eighth ninth tenth".split()
_LOCK=Lock()
_pending={}
_VALID=re.compile(r"Default|Profile [0-9]{1,5}")
_PROCESSES={"chrome":"chrome.exe","brave":"brave.exe","edge":"msedge.exe"}


def requested(text):
    match=re.fullmatch(r"(?:open|launch|switch to|use)\s+(?:(youtube) (?:in|with) )?(?:(?:my|the) )?([\w .'-]{1,60}?)\s+(?:(chrome|edge|brave) )?profile[.?!]?",text.strip(),re.I)
    if not match or re.search(r"\b(?:and|then|with|using|in|chrome|edge|brave|delete|edit)\b",match[2],re.I):
        return None
    site,who,browser=match.groups()
    return "open_app",{"app_name":("YouTube in " if site else "")+(browser or "chrome")+" with "+who+" profile"}


def settings(browser):
    return (get_pref("browser_profiles",{}) or {}).get(browser,{}) or {}


def labels(browser):
    return [(f,label) for f,label in app_index.browser_profiles(browser)[0] if _VALID.fullmatch(f)]


def resolve(browser,requested,visible=()):
    rows=labels(browser)
    valid={f for f,_ in rows}
    config=settings(browser)
    key=requested.casefold().strip()
    if not key:
        default=config.get("default")
        return default if default in valid else app_index.profile_folder(browser)
    if key in ORDINALS or re.fullmatch(r"\d{1,2}(?:st|nd|rd|th)?",key):
        ix=ORDINALS.index(key) if key in ORDINALS else int(re.match(r"\d+",key)[0])-1
        order=visible or config.get("order",[])
        if not isinstance(order,(list,tuple)) or len(set(order))!=len(order):
            return ""
        return order[ix] if 0<=ix<len(order) and order[ix] in valid else ""
    alias=config.get("aliases",{}).get(key)
    if alias is not None:
        return alias if alias in valid else ""
    exact={f for f,label in rows if key==label.casefold()}
    if len(exact)==1:
        return exact.pop()
    # A unique prefix of a similar name is never enough to launch.
    return ""


def windows(browser):
    from core.computer_observer import list_windows
    return [w for w in list_windows() if w.process_name.lower()==_PROCESSES[browser] and w.is_visible]


def control_rows(window,browser,chooser=False):
    """Return exact unique accessibility matches only. Never read a web page's buttons as browser chrome."""
    from pywinauto import Desktop
    root=Desktop(backend="uia").window(handle=window.hwnd).wrapper_object()
    rows=labels(browser)
    seen={}
    for button in root.descendants(control_type="Button",depth=9)[:140]:
        if not button.is_visible():
            continue
        parent=button.parent()
        roles=[]
        for _ in range(10):
            if not parent or parent==root:
                break
            roles.append(parent.element_info.control_type)
            parent=parent.parent()
        if not chooser and ("Document" in roles or "ToolBar" not in roles):
            continue
        label=button.window_text().casefold().strip()
        if not chooser and "profile" not in label:
            continue
        matches={f for f,name in rows if label in {name.casefold(), "profile: "+name.casefold(),name.casefold()+" profile","profile "+name.casefold()}}
        if len(matches)==1:
            rect=button.rectangle()
            seen.setdefault(matches.pop(),(rect.top,rect.left,button))
    return sorted(((v[0],v[1],f,v[2]) for f,v in seen.items()),key=lambda x:x[:2])


def chooser(browser):
    try:
        for w in windows(browser):
            if w.title.casefold().strip() in {"who's using chrome?","who’s using chrome?","google chrome - choose a profile","choose a profile"}:
                buttons=control_rows(w,browser,True)
                if set(x[2] for x in buttons)=={f for f,_ in labels(browser)}:
                    return {x[2]:x[3] for x in buttons}
    except Exception:
        pass
    return {}


def existing(browser,folder):
    try:
        from core.computer_observer import activate_window,get_active_window
        for win in windows(browser):
            if not folder or any(row[2]==folder for row in control_rows(win,browser)):
                if activate_window(win) and getattr(get_active_window(),"hwnd",0)==win.hwnd:
                    return True
    except Exception:
        pass
    return False


def reserve(path,folder,site,action):
    key=(path,folder,site)
    with _LOCK:
        now=monotonic()
        for item in list(_pending):
            if _pending[item]<now:
                _pending.pop(item)
        if key in _pending:
            return "Unverified. Launch already requested. Waiting for the browser. Do not launch again."
        _pending[key]=now+15
    try:
        return action()
    except OSError:
        with _LOCK:
            _pending.pop(key,None)
        raise
