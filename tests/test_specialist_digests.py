"""Stage 1: every specialist verifies on a fresh copy of the git-tracked files, on Windows and Linux.

The test copies only git-tracked files (the ten specialists and the PRIME registry) into a temporary folder and runs
Package.verify() there with that copy's own code, in an isolated interpreter. No network, no dependencies beyond the
standard library and git. Run from the repository root: python -m pytest tests/test_specialist_digests.py
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
AGENTS = ("atlas", "athena", "chronos", "forge", "muse", "nexus", "oracle", "quantum", "sentinel", "titan")
VERIFY = r"""
import json, sys
sys.path.insert(0, sys.argv[1] + "/Jarvis_Upgraded")
from core.prime.registry import Registry, VERSIONS
reg = Registry(root=sys.argv[1] + "/Agents", settings=sys.argv[1] + "/no-settings.json")
out = {}
for agent in VERSIONS:
    try:
        reg.package(agent).verify(); out[agent] = "OK"
    except Exception as e:
        out[agent] = f"{type(e).__name__}: {e}"
print(json.dumps(out))
"""


def _tracked(*paths):
    if shutil.which("git") is None:
        pytest.skip("git is not installed, so the tracked file list cannot be read")
    probe = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=REPO, capture_output=True, text=True)
    if probe.returncode or probe.stdout.strip() != "true":
        pytest.skip("not a git checkout (for example an extracted release archive)")
    out = subprocess.run(["git", "ls-files", "-z", "--", *paths], cwd=REPO, capture_output=True, check=True).stdout
    return [name for name in out.decode("utf-8").split("\0") if name]


@pytest.fixture
def fresh_copy(tmp_path):
    copy = tmp_path / "checkout"
    for name in _tracked("Agents", "Jarvis_Upgraded/core/__init__.py", "Jarvis_Upgraded/core/prime"):
        dest = copy / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / name, dest)
    return copy


def _verify(copy):
    run = subprocess.run([sys.executable, "-I", "-c", VERIFY, str(copy)], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_all_ten_specialists_verify_on_a_fresh_copy(fresh_copy):
    results = _verify(fresh_copy)
    assert sorted(results) == sorted(AGENTS)
    assert results == {agent: "OK" for agent in AGENTS}


def test_line_endings_do_not_change_the_digest(fresh_copy):
    """A Windows checkout (CRLF) and a Linux checkout (LF) of the same commit must give the same digest."""
    for agent_dir in (fresh_copy / "Agents").iterdir():
        for path in agent_dir.rglob("*.py"):
            data = path.read_bytes().replace(b"\r\n", b"\n")
            path.write_bytes(data.replace(b"\n", b"\r\n"))                   # every Python file to CRLF
    assert set(_verify(fresh_copy).values()) == {"OK"}


def test_an_extra_file_in_a_package_is_still_refused(fresh_copy):
    (fresh_copy / "Agents" / "TITAN" / "titan" / "injected.py").write_text("print('not reviewed')\n")
    results = _verify(fresh_copy)
    assert results["titan"].startswith("ValueError") and "differs from the reviewed source" in results["titan"]
    assert all(v == "OK" for k, v in results.items() if k != "titan")


def test_changed_content_is_still_refused(fresh_copy):
    target = next(p for p in sorted((fresh_copy / "Agents" / "ORACLE" / "oracle").rglob("*.py")))
    target.write_bytes(target.read_bytes() + b"\n# changed\n")
    assert "differs from the reviewed source" in _verify(fresh_copy)["oracle"]


def test_a_missing_file_is_refused(fresh_copy):
    victim = next(p for p in sorted((fresh_copy / "Agents" / "MUSE" / "muse").rglob("*.py")) if p.name != "__init__.py")
    victim.unlink()
    assert "differs from the reviewed source" in _verify(fresh_copy)["muse"]


def test_file_order_is_the_same_on_every_os(tmp_path):
    """Windows paths sort case-insensitively; the fingerprint must use one order everywhere (plain string order)."""
    sys.path.insert(0, str(REPO / "Jarvis_Upgraded"))
    from types import SimpleNamespace
    from core.prime.registry import Package
    pkg_dir = tmp_path / "pkg"
    # Distinct names even on a case-insensitive file system. Plain string order puts upper case first;
    # Windows path order would give a.py, B.py, b2.py, C/x.txt instead.
    for name in ("b2.py", "B.py", "a.py", "C/x.txt"):
        (pkg_dir / name).parent.mkdir(parents=True, exist_ok=True)
        (pkg_dir / name).write_text(name)
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    pkg = Package(SimpleNamespace(agent_id="pkg"), tmp_path, Path(sys.executable))
    assert pkg.files() == ["B.py", "C/x.txt", "a.py", "b2.py"]
