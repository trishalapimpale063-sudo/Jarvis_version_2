# MUSE

MUSE is a Python 3.13 creative design specialist. A task returns a design package, measured critique, or tool result in the JARVIS specialist protocol. It runs locally with deterministic design tools. A host can add text reasoning, approved visual input, or image generation.

## Run the local build

From this checkout in PowerShell, use the prepared interpreter.

~~~powershell
.\.venv\Scripts\python.exe -m muse --mode website --input examples\museum-brief.json
.\.venv\Scripts\python.exe -m muse --mock --query "Design a healthy snack website"
.\.venv\Scripts\python.exe -m muse --mode prototype --input examples\museum-brief.json --export html
.\.venv\Scripts\python.exe -m muse --input examples\dashboard.json
.\.venv\Scripts\python.exe -m muse --input examples\hub-map.json
.\.venv\Scripts\python.exe -m muse --input examples\dispenser-scene.json --export scene-html
.\.venv\Scripts\python.exe -m muse --mode motion --query "Design a reactive JARVIS core"
.\.venv\Scripts\python.exe -m muse --mode design-system --input examples\museum-brief.json --tokens
.\.venv\Scripts\python.exe -m muse --list-tools
.\.venv\Scripts\python.exe -m muse --health
.\.venv\Scripts\python.exe -m muse --diagnostics
~~~

The JSON payload is in `calculations[].inputs`. HTML export returns an `artifact.ref` relative to the output store, which defaults to `.muse`. Open [the sample museum prototype](examples/museum-preview.html) directly in a browser. The example uses an illustrative museum brief.

Open the [interactive dispenser preview](examples/dispenser-preview.html) to inspect a four-part assembly with illustrative dimensions. Drag to orbit, use the arrow keys to turn or tilt, or select Front or Rear. The opt-in `scene-html` export packages the geometry and viewer in one local HTML file. The regular `html` export produces a static front elevation. Scenes with missing dimensions identify the affected parts in the table. [Scene input](examples/dispenser-scene.json)

For another Python 3.13 installation, create an environment and install the package. The vision extra enables raster processing. The core installation needs only the declared JSON Schema dependency and its dependencies.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[vision]"
.\.venv\Scripts\python.exe -m muse --health
~~~

## Supply a brief or reference

A brief can contain purpose, audience, brand, primary color, objectives, requirements, preferences, pages, approved page copy and functional constraints. Full task context can also include a mode, theme, scene settings, a dataset, a native Visual Hub document, or declared accessibility elements. See the [example brief](examples/museum-brief.json) and the input schema for `design_package` under `--list-tools`.

Use `--input` for a brief, approved design JSON, or screenshot. Use repeated `--reference` options for individual authorized files, including the front and rear photographs referenced by a scene brief. Every selected file must resolve inside `--workspace`. A JSON file naming an image still requires selection of that image. `--inspect` returns metadata. The CLI returns exit code 0 for completed requests and 2 for other task statuses.

## Verify

~~~powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m muse --evaluate
~~~

The installed CLI runs twelve portable acceptance fixtures. The source suite also runs the thirteenth scenario against actual sibling implementations when present. The [evaluation report](reports/EVALUATION_RESULTS.md) includes the browser run and the paired local-model comparison.

## Integrate

Use `muse:execute_task` and the [agent manifest](agent.json). The host owns permissions, cancellation, model access, file snapshots, storage and specialist delegation. See the [JARVIS integration guide](reports/JARVIS_INTEGRATION.md), [protocol evidence](reports/PROTOCOL_COMPATIBILITY.md), [API requirements](reports/API_REQUIREMENTS.md) and [remaining limitations](reports/REMAINING_LIMITATIONS.md).
