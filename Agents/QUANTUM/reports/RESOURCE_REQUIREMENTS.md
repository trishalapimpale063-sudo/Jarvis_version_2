# Resource requirements

## Machine inspected (2026-12-01)

Intel Core Ultra 5 225H, 14 logical CPUs, 15.5 GB RAM (2.8 GB free during the audit, as other applications were running), Intel integrated graphics (no CUDA, no `nvidia-smi`), Windows 11, Python 3.13.14 (Microsoft Store build). Free disk: D: 215 GB, C: 139 GB.

## Installed footprint (measured)

| Item | Size |
|---|---|
| `D:\QUANTUM\.venv` (after editable install and bytecode caches) | 337 MB |
| — of which scipy | 108.5 MB (+19.3 MB scipy.libs) |
| — pandas | 67.9 MB |
| — numpy | 30.9 MB (+20.2 MB numpy.libs) |
| — scikit-learn | 40.1 MB |
| QUANTUM source, tests, reports, examples (excluding .venv and .git) | 1.1 MB |

Base dependencies: jsonschema, numpy, pandas, scipy, scikit-learn. The version ranges in `pyproject.toml` admit the exact versions pinned in `D:\Jarvis_Upgraded\requirements-lock.txt` (numpy 2.5.4, pandas 3.1.1, scipy 1.18.1, scikit-learn 1.9.1), which are the versions installed and tested here. Installing QUANTUM into the JARVIS environment therefore adds only jsonschema (1.8 MB measured, with referencing, rpds-py and attrs). A separate venv was used for development (as for every other specialist) so that neither the global Python nor JARVIS was changed.

Optional extras: `excel` (openpyxl, defusedxml; installed, 2.1 MB measured), `hardware` (psutil; installed, 0.8 MB measured), `parquet` (pyarrow; roughly 100 MB by its published wheel size, not measured here; **not installed**). Matplotlib is not needed (SVG export is built in).

## Runtime (measured; see PERFORMANCE)

| Workload | Wall time | Memory |
|---|---|---|
| `import quantum` (lazy) | 0.002 s | — |
| First import of the agent (pandas, SciPy, scikit-learn) | 1.0 s warm; **87 s on the very first run after installation** (bytecode compilation and antivirus scanning of new binaries) | parent process about 160 MB |
| Explore 200 rows | 0.11–0.14 s | — |
| Explore 200,000 rows × 4 columns (8.6 MB CSV) | 4.6 s (2.1 s with a 50,000-row sample) | parent about 205 MB |
| Train on 500 rows, 7 candidates, isolated | 3.6–6.6 s | child peak RSS 173 MB |

## Budgets (host-controlled `ResourceBudget`)

Defaults:
- 2 workers;
- 1,536 MB RAM and 120 s per training job;
- 50 MB of artifacts per task;
- 1,000,000 rows, 500 columns, 200 MB per file;
- 6 candidate models, 12 search iterations;
- no GPU;
- training isolated in a child process.

Enforcement:
1. **Pre-flight**: requests over a hard limit or over the estimate are declined (`blocked`, `requires_confirmation`) before anything runs. Scenario 10 is VERIFIED.
2. **Runtime**: the child process tree is killed when the time limit, RAM limit, deadline or cancellation is reached. VERIFIED: a 1 s limit killed a sleeping job at 1.09 s, and a 400 MB limit stopped an allocating job at 402 MB.
3. Threads in native libraries are capped with threadpoolctl.

The time and RAM estimates are coarse per-family cost models. They decide whether to start; the runtime limits are the real enforcement. RAM enforcement is a polled soft limit (50 ms), so a very fast allocation can briefly overshoot before the kill.

## Local model for live runs (installed with approval, on D:)

Ollama 0.40.19 standalone (`ollama-windows-amd64.zip`, 1.72 GB download, SHA-256 verified against the release checksum). Extracted to `D:\Ollama` **without** the NVIDIA CUDA runtimes (2.24 GB; this laptop has no NVIDIA GPU): 127 MB on disk. The zip was deleted. Model qwen2.5:1.5b (986 MB download, digest verified) in `D:\Ollama\models` (941 MiB). Ollama also keeps a few KB of identity keys in `C:\Users\<user>\.ollama`. Nothing is installed system-wide and nothing starts automatically; `D:\Ollama\start-ollama.cmd` starts the server on 127.0.0.1:11434 with models on D:. With only about 2 GB of RAM free, Ollama restarted its model runner after the laptop woke from sleep.

## Deep learning: not activated

Required checks before activation, with today's answers:
1. Hardware: no CUDA GPU; CPU only.
2. Framework compatibility: PyTorch CPU wheels exist for Python 3.13 but were not installed or tested.
3. Necessity: no current QUANTUM task needs it. Tabular tasks are better served by tree ensembles, and there are no image, audio or large-text workloads.
4. Storage: a CPU-only PyTorch install is roughly 200–300 MB (an estimate, not measured here); a CUDA build is several GB and has no use on this machine.
5. Datasets and limits: none defined.
6. Authorisation: not requested.

If a real need appears, add a `deep_learning` extra with a single CPU framework (ONNX Runtime for inference only, or PyTorch CPU), report the measured size, and get approval first. Training foundation models is out of scope for this hardware.
