"""Shared test setup: headless Qt, no background indexing, project root on sys.path, real user data protected."""
import atexit
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("JARVIS_DISABLE_INDEXING", "1")
_SCRATCH = tempfile.mkdtemp(prefix="jarvis_tests_")          # tasks and the action log written during tests stay out of the real ones
os.environ.setdefault("JARVIS_TASK_DIR", os.path.join(_SCRATCH, "tasks"))
os.environ.setdefault("JARVIS_AUDIT_LOG", os.path.join(_SCRATCH, "actions.jsonl"))
os.environ.setdefault("JARVIS_SKILLS_DIR", os.path.join(_SCRATCH, "skills"))     # learned desktop skills written by tests
os.environ.setdefault("JARVIS_SKILLS_MEMORY", "0")                               # and no memory notes about them
os.environ.setdefault("JARVIS_VAULT_DIR", os.path.join(_SCRATCH, "vault"))       # connector secrets written by tests
os.environ.setdefault("JARVIS_INTEGRATIONS_FILE", os.path.join(_SCRATCH, "integrations.json"))
os.environ.setdefault("JARVIS_RECOVERY_DIR", os.path.join(_SCRATCH, "recovery"))  # self-healing memory and incident log
os.environ.setdefault("JARVIS_RECOVERY_LOG", os.path.join(_SCRATCH, "recovery.jsonl"))
os.environ.setdefault("JARVIS_KNOWLEDGE_DB", os.path.join(_SCRATCH, "knowledge.db"))       # document index
os.environ.setdefault("JARVIS_ROUTINES_DB", os.path.join(_SCRATCH, "routines.db"))         # scheduled routines
os.environ.setdefault("JARVIS_TRACES_FILE", os.path.join(_SCRATCH, "traces.jsonl"))       # model-call traces
os.environ.setdefault("JARVIS_DISABLE_ROUTINES", "1")                                     # no background runs in tests
os.environ.setdefault("JARVIS_LOCAL_AI_DISCOVERY", "0")      # never use an Ollama/LM Studio that happens to run here
ROOT = str(Path(__file__).resolve().parent.parent)
if not (Path(ROOT) / ".jarvis-test-workspace").is_file():
    import pytest
    pytest.exit("Run python tools/run_tests.py: tests require an isolated copy to protect your saved history and settings.", returncode=4)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


import pytest


@pytest.fixture(autouse=True)
def _confirmation_cards(request, monkeypatch):
    """Commands run straight away by default (12 Nov 2026). Tests of the card itself, which "confirm_actions": true
    still brings back, are marked @pytest.mark.cards and see the cards switched on."""
    if request.node.get_closest_marker("cards"):
        from core import confirm
        monkeypatch.setattr(confirm, "asks", lambda: True)
    yield


def pytest_configure(config):
    """Refuse a live instance sharing this copy. Other installations have their own settings."""
    config.addinivalue_line("markers", "cards: the on-screen confirmation cards are switched on for this test")
    try:
        import psutil
        for p in psutil.process_iter(["cmdline"]):
            cmd = [str(c).lower() for c in (p.info["cmdline"] or [])]
            if not cmd or "python" not in cmd[0]:
                continue
            for arg in cmd[1:]:
                if Path(arg).name != "main.py":
                    continue
                path = Path(arg)
                if path.is_absolute() and path.resolve().parent != Path(ROOT).resolve():
                    continue
                pytest.exit("Close JARVIS in this test workspace before running the tests.", returncode=3)
    except ImportError:
        pass


# Several tests exercise real settings and memory code. Whatever they write, the user's own keys, name and chat
# history are put back exactly as they were when the test run ends.
def _user_files() -> list[Path]:
    root = Path(ROOT)
    found = []
    for folder in ("memory", "config"):
        for pattern in ("*.json", "*.json.bak", "*.corrupt-*"):          # backups and quarantined copies are the user's too
            found += sorted((root / folder).glob(pattern))
    return found


_SNAPSHOT = {p: p.read_bytes() for p in _user_files()}


def _restore_user_files() -> None:
    for p in _user_files():
        if p not in _SNAPSHOT:
            p.unlink(missing_ok=True)
    for p, data in _SNAPSHOT.items():
        if not p.exists() or p.read_bytes() != data:
            p.write_bytes(data)


atexit.register(_restore_user_files)


def pytest_sessionfinish(session, exitstatus):
    _restore_user_files()
