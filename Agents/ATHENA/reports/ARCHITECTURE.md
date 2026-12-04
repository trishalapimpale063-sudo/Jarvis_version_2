# Architecture

The project began in an empty directory with no Git repository. ATHENA carries its own protocol types and gateway adapter so its installation can run independently. Development and packaging took place inside ATHENA. Reference reads covered the five existing specialists and the Windows JARVIS router.

| Layer | Responsibility |
|---|---|
| schemas, agent, routing | Validate the wire envelope, reconcile host permissions, interpret the task, select a tool, assemble a result and enforce the deadline. |
| registry, validation | Publish bounded inputs and outputs. Validate inputs before dispatch and academic outputs before serialization. |
| execution, worker | Move expensive symbolic math and document parsing into a short-lived resource-limited child. |
| mathematics, chemistry, physics, computing, visuals | Produce calculations, explanations, traces, controls and verification evidence. |
| teaching, assessment, planning, extensions | Select teaching methods, generate questions, check responses and plan revision. |
| documents, curriculum, memory | Keep approved documents, versioned academic metadata and optional learner records distinct. |
| gateway, cli, evaluation | Accept model adapters, expose standalone commands and exercise the public entry point. |

The task route can use a topic alias, explicit tool invocation or a schema-constrained model selection. The model can choose from the lesson catalogue. All actual computations and permissions remain in application code. A delegation suggestion returns to the orchestrator for a decision.
