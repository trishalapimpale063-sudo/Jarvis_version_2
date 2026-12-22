"""Explicit folder mappings. A missing or invalid target never falls back to app or web search."""
import os
import re
from pathlib import Path
from memory.config_manager import get_pref

def name(text):
    match=re.fullmatch(r"(?:my )?([\w .-]{1,44}) folder[.!?]?",text.strip(),re.I)
    return match[1].strip().casefold() if match else ""

def launch(alias):
    path=(get_pref("desktop_folders",{}) or {}).get(alias)
    if not path:
        return "[ASK_USER] Choose a location for this folder in Command settings → Places."
    directory=Path(path)
    if not directory.is_absolute() or str(directory).startswith("\\\\") or not directory.is_dir():
        return "Could not find that saved folder. Check Places."
    try:
        os.startfile(str(directory),"explore")
    except OSError:
        return "Could not open that folder."
    return "Unverified. Requested the saved folder in File Explorer."

def search(query):
    from core.app_index import INDEX
    from core.profiles import labels,settings
    from core.skills.store import SkillStore
    rows=["App · "+a.name for _,a in INDEX.find(query,refresh_on_miss=False)]
    items=["Folder · "+a+" folder" for a in get_pref("desktop_folders",{})]
    items+=["Chrome · "+label for _,label in labels("chrome")]
    items+=["Chrome alias · "+alias for alias in settings("chrome").get("aliases",{})]
    items+=["Skill · "+s.name for s in SkillStore().all(False)]
    return rows+[s for s in items if query.casefold() in s.casefold()][:15]
