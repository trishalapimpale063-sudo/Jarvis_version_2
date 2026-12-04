# FORGE

FORGE is a one-shot software engineering specialist for JARVIS. Give it a project folder and an objective. It can locate source evidence, explain a reproducible failure, propose a small diff and verify an approved change. Its default mode is read-only. The core runs offline on the Python standard library.

## Try the included failure

From this directory in Windows PowerShell:

```powershell
.\Run-FORGE.ps1 --health
.\Run-FORGE.ps1 --workspace examples/calculator --mode propose --query "Investigate the failing subtotal test"
.\Run-FORGE.ps1 --workspace examples/review --query "Find architectural weaknesses"
.\Run-FORGE.ps1 --evaluate
```

The calculator intentionally adds quantity and price. Its tests specify that three units priced at seven should total 21 and zero units should total zero. Inspect `findings[0].data.verification` for actual and expected values, and `findings[0].data.patches[0].diff` for the proposed change. The sample stays available for repeated demonstrations.

On macOS or Linux, use Python 3.11 or later:

```sh
python3 -m forge --workspace examples/calculator --mode propose --query "Investigate the failing subtotal test"
python3 -m forge --evaluate
```

## Install

The distribution contains a prebuilt universal wheel in `dist/`. To install it into an existing Python environment, run the following from the extracted folder:

```sh
python -m pip install --no-index --no-deps dist/forge_engineering_agent-1.0.0-py3-none-any.whl
python -m forge --health
forge-agent --list-tools
```

Source installations use `python -m pip install .` and require setuptools at build time. Use the bundled wheel for offline installation. The source launcher also works without installation. The packaged evaluation generates its own disposable fixtures.

## Review, apply and roll back

The following PowerShell session works on a disposable copy. Run it from the project root, which also contains the launcher. The checkpoint directory belongs to the caller and sits outside the sample workspace. Read the displayed diff before running the apply command.

```powershell
$demo = Join-Path ([System.IO.Path]::GetTempPath()) ("forge-demo-" + [guid]::NewGuid())
$project = Join-Path $demo "calculator"
$state = Join-Path $demo "checkpoints"
New-Item -ItemType Directory -Path $demo | Out-Null
Copy-Item -LiteralPath examples/calculator -Destination $project -Recurse
$review = .\Run-FORGE.ps1 --workspace $project --mode propose --query "Fix the failing subtotal test" | ConvertFrom-Json
$patch = $review.findings[0].data.patches[0]
$patch.diff
```

After approving that edit, send its exact bytes and approval ID. Using JSON on stdin also works in Windows PowerShell versions with older native argument quoting.

```powershell
$task = @{
    protocol_version = "1.0"
    task_id = "calculator-fix"
    agent_id = "forge"
    query = "Fix subtotal"
    objective = "Apply the reviewed correction and verify it"
    allowed_tools = @("apply_patch", "verify")
    context = @{ edit = $patch.edit }
}
$result = $task | ConvertTo-Json -Depth 8 | .\Run-FORGE.ps1 --workspace $project --mode implement --approve $patch.id --state-dir $state --request - | ConvertFrom-Json
$result.verification
$checkpoint = $result.findings[0].data.checkpoint
.\Run-FORGE.ps1 --workspace $project --mode implement --checkpoint $checkpoint --approve $checkpoint --state-dir $state
```

If an editor changes the file after review, FORGE rejects the old approval. Rollback also checks the current digest. Recovery details are in the security report.

## Integrate and verify

- [JARVIS integration](reports/JARVIS_INTEGRATION.md) includes an async example, host grants, model injection and cancellation.
- [Protocol compatibility](reports/PROTOCOL_COMPATIBILITY.md) records differential checks against ATLAS and TITAN.
- [Engineering capabilities](reports/ENGINEERING_CAPABILITIES.md) lists each acceptance criterion and its scope.
- [Evaluation results](reports/EVALUATION_RESULTS.md) and [raw scenario results](reports/evaluation.json) contain the observed outcomes.
- [Architecture](reports/ARCHITECTURE.md), [API requirements](reports/API_REQUIREMENTS.md), [security](reports/SECURITY.md), [performance](reports/PERFORMANCE.md) and [remaining limitations](reports/REMAINING_LIMITATIONS.md) cover implementation and deployment boundaries.

Run the development suite with `python -B -m unittest discover -s tests -v`. To include cross-agent tests, set `FORGE_ATLAS_REFERENCE` and `FORGE_TITAN_REFERENCE` to the corresponding trusted Python package directories. FORGE imports those references only in the development tests. Production installation does not require either project.
