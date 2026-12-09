"""competition/orchestrate_check.py on synthetic files only (no network, no real submission)."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from competition import orchestrate_check as oc  # noqa: E402

FAKE_KEY = "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"          # built at run time: no key-shaped literal in this file
README = "# Agent\n\nSetup: pip install -r requirements.txt\nRun: python main.py\nSet the OPENAI_API_KEY environment variable.\n"


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def run(argv):
    report_path = Path(argv[argv.index("--json") + 1]) if "--json" in argv else None
    code = oc.main(argv)
    return code, json.loads(report_path.read_text(encoding="utf-8")) if report_path else None


def messages(report, level="FAIL"):
    return [i["message"] for i in report["items"] if i["level"] == level]


def good_zip(tmp_path, extra=None):
    files = {"agent/README.md": README, "agent/main.py": "import os\nkey = os.environ['OPENAI_API_KEY']\n",
             "agent/requirements.txt": "requests\n"}
    files.update(extra or {})
    return make_zip(tmp_path / "code.zip", files)


def test_a_clean_zip_passes(tmp_path):
    code, report = run(["--zip", str(good_zip(tmp_path)), "--json", str(tmp_path / "r.json")])
    assert code == 0 and report["verdict"] == "PASS" and not messages(report)
    assert any("README agent/README.md found" in m for m in messages(report, "OK"))


@pytest.mark.parametrize("extra, phrase", [
    ({"agent/.venv/lib/x.py": "x"}, "environment, cache or build output"),
    ({"agent/__pycache__/main.cpython-313.pyc": "x"}, "environment, cache or build output"),
    ({"agent/build/lib/x.py": "x"}, "environment, cache or build output"),
    ({"agent/pkg.egg-info/PKG-INFO": "x"}, "environment, cache or build output"),
    ({"agent/main.pyc": "x"}, "compiled file"),
    ({"agent/.env": "OPENAI_API_KEY=abc"}, "environment file"),
    ({"../evil.py": "x"}, "unsafe path"),
    ({"/abs.py": "x"}, "unsafe path"),
])
def test_zip_contents_that_must_be_excluded_fail(tmp_path, extra, phrase):
    code, report = run(["--zip", str(good_zip(tmp_path, extra)), "--json", str(tmp_path / "r.json")])
    assert code == 1 and any(phrase in m for m in messages(report))


def test_an_example_env_file_is_allowed(tmp_path):
    code, report = run(["--zip", str(good_zip(tmp_path, {"agent/.env.example": "OPENAI_API_KEY=\n"})),
                        "--json", str(tmp_path / "r.json")])
    assert code == 0


def test_secrets_fail_and_their_values_are_never_shown(tmp_path, capsys):
    path = good_zip(tmp_path, {"agent/config.py": f"API = '{FAKE_KEY}'\n"})
    code, report = run(["--zip", str(path), "--json", str(tmp_path / "r.json")])
    out = capsys.readouterr().out
    assert code == 1 and any("secret-looking value (OpenAI-style key) in agent/config.py:1" in m for m in messages(report))
    assert FAKE_KEY not in out and FAKE_KEY not in (tmp_path / "r.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("line", ["password = os.environ['DB_PASSWORD']", "api_key = 'your-api-key-here-please'",
                                  "API_KEY = ''", "token = get_token()"])
def test_ordinary_code_is_not_called_a_secret(line):
    assert oc.secrets_in(line) == []


def test_hard_coded_credentials_are_found():
    assert oc.secrets_in("password = 'Tr0ub4dor&3horse-battery'")[0][0] == "hard-coded credential"
    assert oc.secrets_in("-----BEGIN OPENSSH PRIVATE KEY-----")[0][0] == "private key"


def test_size_over_the_limit_fails_and_over_the_target_warns(tmp_path):
    path = good_zip(tmp_path, {"agent/blob.txt": "x" * 5000})
    size = path.stat().st_size
    code, report = run(["--zip", str(path), "--limit", str(size - 1), "--json", str(tmp_path / "r.json")])
    assert code == 1 and "limit" in messages(report)[0]
    report = oc.Report()
    oc.check_zip(path, report, limit=size + 10, target=size - 1)
    assert report.items[0][1] == "WARN"


def test_a_missing_readme_fails_and_a_thin_one_warns(tmp_path):
    path = make_zip(tmp_path / "a.zip", {"main.py": "print(1)\n"})
    code, report = run(["--zip", str(path), "--json", str(tmp_path / "r.json")])
    assert code == 1 and any("no README" in m for m in messages(report))
    path = make_zip(tmp_path / "b.zip", {"README.md": "Hello\n", "main.py": "print(1)\n"})
    code, report = run(["--zip", str(path), "--json", str(tmp_path / "r.json")])
    assert code == 0 and any("does not mention: setup, run, environment variables" in m for m in messages(report, "WARN"))


def test_provided_data_is_found_even_when_renamed(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "tickets.csv").write_text("id,text\n1,hello\n", encoding="utf-8")
    path = good_zip(tmp_path, {"agent/inputs/copy.csv": "id,text\n1,hello\n"})
    code, report = run(["--zip", str(path), "--data", str(data), "--json", str(tmp_path / "r.json")])
    assert code == 1 and any("provided data file must be excluded: agent/inputs/copy.csv (same content as tickets.csv)"
                             in m for m in messages(report))


def test_personal_paths_warn(tmp_path):
    path = good_zip(tmp_path, {"agent/paths.py": "DATA = 'C:\\\\Users\\\\someone\\\\data'\n"})
    code, report = run(["--zip", str(path), "--json", str(tmp_path / "r.json")])
    assert code == 0 and any("personal folder path in agent/paths.py" in m for m in messages(report, "WARN"))


def test_a_broken_zip_fails(tmp_path):
    path = tmp_path / "x.zip"
    path.write_bytes(b"not a zip")
    code, report = run(["--zip", str(path), "--json", str(tmp_path / "r.json")])
    assert code == 1 and "not a readable ZIP file" in messages(report)


# ---- output -----------------------------------------------------------------------------------------------------------

def spec(tmp_path, **extra):
    inputs = tmp_path / "input.csv"
    inputs.write_text("ticket_id,text\nT1,a\nT2,b\nT3,c\n", encoding="utf-8")
    doc = {"format": "csv", "id_column": "ticket_id", "columns": ["ticket_id", "status", "justification"],
           "allowed": {"status": ["replied", "escalated"]}, "required_non_empty": ["justification"],
           "input": {"path": str(inputs), "id_column": "ticket_id"}}
    doc.update(extra)
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def check(tmp_path, csv_text, **extra):
    out = tmp_path / "output.csv"
    out.write_text(csv_text, encoding="utf-8")
    return run(["--output", str(out), "--spec", str(spec(tmp_path, **extra)), "--json", str(tmp_path / "r.json")])


GOOD = "ticket_id,status,justification\nT1,replied,doc 4 says so\nT2,escalated,needs a human\nT3,replied,doc 9\n"


def test_a_complete_output_passes(tmp_path):
    code, report = check(tmp_path, GOOD)
    assert code == 0 and any("3 expected, 0 missing, 0 unexpected" in m for m in messages(report, "OK"))


@pytest.mark.parametrize("csv_text, phrase", [
    ("ticket_id,status,justification\nT1,replied,x\nT2,replied,y\n", "1 missing"),
    (GOOD + "T9,replied,z\n", "1 unexpected"),
    (GOOD + "T1,replied,again\n", "duplicate ticket_id: T1"),
    ("ticket_id,status,justification\nT1,replied,x\nT2,maybe,y\nT3,replied,z\n", "status='maybe' is not an allowed value"),
    ("ticket_id,status,justification\nT1,replied,\nT2,replied,y\nT3,replied,z\n", "record 1: justification is empty"),
    ("ticket_id,status\nT1,replied\nT2,replied\nT3,replied\n", "missing columns: justification"),
    (",status,justification\n,replied,x\n", "without ticket_id"),
    ("ticket_id,status,justification\n", "0 record(s)"),
])
def test_output_problems_fail(tmp_path, csv_text, phrase):
    code, report = check(tmp_path, csv_text)
    assert code == 1 and any(phrase in m for m in messages(report)), messages(report)


def test_exact_columns_and_case_rules(tmp_path):
    code, report = check(tmp_path, "status,ticket_id,justification\nreplied,T1,a\nreplied,T2,b\nreplied,T3,c\n",
                         exact_columns=True)
    assert code == 1 and "columns are not in the required order" in messages(report)
    code, _ = check(tmp_path, GOOD.replace("replied", "Replied"), case_insensitive=True)
    assert code == 0


def test_jsonl_output_and_a_bom_warning(tmp_path):
    out = tmp_path / "output.jsonl"
    rows = [{"ticket_id": f"T{i}", "status": "replied", "justification": "ok"} for i in (1, 2, 3)]
    out.write_bytes(b"\xef\xbb\xbf" + "\n".join(json.dumps(r) for r in rows).encode("utf-8"))
    code, report = run(["--output", str(out), "--spec", str(spec(tmp_path, format="jsonl")), "--json", str(tmp_path / "r.json")])
    assert code == 0 and any("byte-order mark" in m for m in messages(report, "WARN"))


def test_unreadable_output_fails(tmp_path):
    out = tmp_path / "output.json"
    out.write_text("{not json", encoding="utf-8")
    code, report = run(["--output", str(out), "--spec", str(spec(tmp_path, format="json")), "--json", str(tmp_path / "r.json")])
    assert code == 1 and any("cannot be read as json" in m for m in messages(report))


def test_without_a_spec_only_the_size_is_checked(tmp_path):
    out = tmp_path / "output.csv"
    out.write_text(GOOD, encoding="utf-8")
    code, report = run(["--output", str(out), "--json", str(tmp_path / "r.json")])
    assert code == 0 and any("only the size was checked" in m for m in messages(report, "WARN"))


# ---- transcript and arguments -------------------------------------------------------------------------------------------

def test_transcript_secrets_fail_without_showing_them(tmp_path, capsys):
    chat = tmp_path / "chat.md"
    chat.write_text(f"User: here is my key {FAKE_KEY}\nAssistant: please use an environment variable\n", encoding="utf-8")
    code, report = run(["--transcript", str(chat), "--json", str(tmp_path / "r.json")])
    assert code == 1 and any("(OpenAI-style key) at line 1" in m for m in messages(report))
    assert FAKE_KEY not in capsys.readouterr().out


def test_empty_or_missing_transcripts_fail(tmp_path):
    empty = tmp_path / "chat.md"
    empty.write_text("", encoding="utf-8")
    assert run(["--transcript", str(empty), "--json", str(tmp_path / "r.json")])[0] == 1
    assert run(["--transcript", str(tmp_path / "none.md"), "--json", str(tmp_path / "r.json")])[0] == 1


def test_a_clean_transcript_passes_and_personal_paths_warn(tmp_path):
    chat = tmp_path / "chat.md"
    chat.write_text("User: run the tests in C:\\Users\\someone\\agent\nAssistant: 12 passed\n", encoding="utf-8")
    code, report = run(["--transcript", str(chat), "--json", str(tmp_path / "r.json")])
    assert code == 0 and any("personal folder paths" in m for m in messages(report, "WARN"))


def test_no_files_is_a_usage_error():
    assert oc.main([]) == 2


def test_provided_data_is_found_whatever_its_line_endings(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "kb.md").write_bytes(b"line one\r\nline two\r\n")
    for copy in (b"line one\r\nline two\r\n", b"line one\nline two\n"):
        path = good_zip(tmp_path, {"agent/kb.md": copy})
        code, report = run(["--zip", str(path), "--data", str(data), "--json", str(tmp_path / "r.json")])
        assert code == 1 and any("same content as kb.md" in m for m in messages(report))
