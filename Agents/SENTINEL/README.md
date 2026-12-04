# SENTINEL

SENTINEL is a one-shot, read-only security specialist for JARVIS. Give it approved files and it returns evidence-linked findings, their limits, a proposed correction and a way to check that correction. Its local tools run on Python 3.13 with zero third-party runtime dependencies.

## Run the packaged examples

From the project directory, try the synthetic audit, a dependency review, and a before-and-after access-control check.

```powershell
python -m sentinel --health
python -m sentinel --mock --query "Review credentials"
python -m sentinel --mode dependencies --input sentinel/samples/dependencies/requirements.txt --format markdown
python -m sentinel --mode verify --input sentinel/samples/verification/before.json --format text
python -m sentinel --mode verify --input sentinel/samples/verification/after.json --format text
python -m sentinel --evaluate
```

The dependency example identifies the affected declared release and the first fixed release in the bundled advisory. The first verification returns a failed cross-account read check. The corrected fixture passes all six allow and deny checks. The first command that runs verification intentionally exits with code 1.

## Assess an approved project

```powershell
python -m sentinel --mode audit --workspace .\authorized_project
python -m sentinel --mode privacy --input sentinel/samples/privacy/data_flow.json
python -m sentinel --mode permissions --input sentinel/samples/permissions/agent.json --tool-policy sentinel/samples/permissions/approved_tools.json
python -m sentinel --mode policy --input sentinel/samples/policy/proposal.json --authority sentinel/samples/policy/authority.json
python -m sentinel --mode threat-model --input sentinel/samples/model/architecture.json
python -m sentinel --mode incident --input sentinel/samples/incident/events.jsonl --format text
python -m sentinel --list-tools
python -m sentinel --diagnostics
```

Replace `.\authorized_project` with an approved project directory. A query by itself asks for scope. With `--workspace`, repeated `--input` arguments narrow the selection to named files under that root. With no workspace, the first input's parent becomes the root. Use `--format markdown` or `--format text` for a human-readable report. `--output FILE` and `--finding-export FILE` create new local files when explicitly requested. Exit code 0 means the requested assessment completed and any regression checks passed. Findings can still be present. Code 1 covers partial assessments, blocked tasks and failed regression checks. Code 2 covers CLI setup or export errors.

Shared reports use an evidence reference derived from each relative filename. Resolve one locally with `python -m sentinel --workspace .\authorized_project --locate REF`. `--file-ref relative/path.py` computes a reference in the opposite direction. Line numbers are one-based. A line of zero means the evidence uses a document pointer or a whole-file observation.

## Install and test

The [release wheel](dist/sentinel_defensive_agent-1.0.0-py3-none-any.whl) runs in an existing Python 3.13 environment.

```powershell
python -m pip install --no-index --no-deps dist/sentinel_defensive_agent-1.0.0-py3-none-any.whl
sentinel --health
python -m unittest discover -v
```

Source installation uses `python -m pip install .`. Differential tests load local peer sources read-only. Their nested validators use the optional `contract-tests` extra. The test output identifies skipped references on a machine without the peers. `python -m sentinel --evaluate` always uses packaged fixtures and requires no extra installation.

## Evidence and integration

[Evaluation results](reports/EVALUATION_RESULTS.md) cover the labeled corpus, runtime measurements and all 13 acceptance scenarios. [Capabilities](reports/SECURITY_CAPABILITIES.md) describes what each check can establish. [JARVIS integration](reports/JARVIS_INTEGRATION.md) shows the trusted caller boundary and a working invocation. [Remaining limitations](reports/REMAINING_LIMITATIONS.md) identifies coverage gaps and deployment dependencies.
