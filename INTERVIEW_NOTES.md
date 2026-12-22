# Technical interview notes

## How do you know a tool actually succeeded?

The old build helpers sometimes inferred execution from printed text. A silent exit with code 9 and a successful program printing “failed requests: 0” demonstrate opposite errors. The adapter carries the real exit code, failure category, output and verification state. A string-compatible wrapper lets older callers display the same output. The caller still needs a separate check before claiming the requested behavior works. Both helpers were tested against the same five synthetic subprocess outcomes.

## Why validate both a plan and an individual call?

The planner can reject missing steps, impossible dependencies and malformed arguments before any work starts. References are resolved later, so their final values need another check. A directed acyclic graph orders dependent work. Nested schema validation distinguishes booleans from integers, checks constraints and rejects unknown fields when the schema requires it. Tests include an out-of-range number, a reference to a missing step and a nested amount without its required unit.

## How does rollback avoid losing someone else's edit?

Independent replacements once started from the same original bytes. A later replacement could erase the earlier one. The revised transaction stages an evolving copy, saves original bytes, records paths it creates and checks the current file digest before publishing. A workspace lock coordinates cooperating writers. Recovery can distinguish a newly created file from a replaced one. Tests interrupt publication, undo new directories, restore line endings and preserve a conflicting writer's changes. A series of per-file replacements is still vulnerable to interruption between files.

## Why can a timed-out tool still be dangerous?

The waiting task may time out while its worker thread continues. A retry can duplicate an action. A reentrant lock now protects the lifetime of guarded handlers. A context variable carries a stop event to cooperating tools. The test deliberately holds the first handler open and checks that a second invocation cannot enter it. Arbitrary running Python code cannot be safely cancelled by force.

## How do you distinguish a question from a command?

A mention of a deliverable once triggered project routing even in questions and negations. The router checks intent and the desktop withholds action tools for recognized project discussions. Simple supported arithmetic and study questions can be handled locally. The regression suite pairs “How do I build a website?” with an explicit request to make one. The original intent set improved from 21 to 29 correct and later reached 30. A fresh holdout is still needed.

## How do agents collaborate without sharing everything?

The coordinator selects a bounded set of workers, checks manifests and reviewed source, and passes each worker an objective and scoped capabilities. Results must carry consistent source identifiers and usage. A single NEXUS review can use eligible public evidence. Private file context remains scoped to its recipient. Tests cover malformed evidence, export scope, cancellation and a real local ATHENA plus NEXUS calculation. A valid source identifier proves linkage only. The claim still needs evidence.

## What happens when a provider fails halfway through its deadline?

Previously a second provider could receive a fresh copy of the original timeout. The router calculates remaining time from the shared deadline. Strict argument parsing rejects duplicate object keys, invalid numbers and the wrong JSON shape before dispatch. The gateway reconciles reserved and reported usage. Mock tests leave four seconds after six of ten have elapsed and reject a response exceeding the parent token allowance.

## Why did renaming need changes outside the settings form?

Several widgets and prompts held their own default name, and a live connection could reuse its previous instructions. The shared preference now supplies the name for the desktop, local replies and model prompts. Saving refreshes existing labels and requests a new Live configuration. The tests change the name in the actual form, ask an identity question, switch specialists, reopen the window and inspect the generated instructions. Historical message text stays intact. The wake detector is an independent trained component.

## How is the animation integrated with the application?

The preset reuses the editor, attachment controls, history and streamed response widgets. A Qt animation interpolates the editor geometry and card positions. Gradients, layered curves and input amplitude shape the orb. The canvas limits redraws to the animated region when possible. The dots follow the lifetime of the waiting message. Tests advance the transition explicitly, check the timer after the first reply text, switch presets and verify Still mode. A Windows capture verifies the layout visually.

## What would you measure next?

Repeat the latency and memory tests over longer sessions, control for cache effects and package versions, and collect an independent set of real-world intents with consent. Evaluate live speech, reconnects and model compliance separately when authorized. The [benchmark results](BENCHMARK_RESULTS.md) and [limitations](REMAINING_LIMITATIONS.md) explain why the current evidence supports local evaluation.
