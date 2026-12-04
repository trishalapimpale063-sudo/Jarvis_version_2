# Model and provider APIs

| Operation | Availability | Requirements |
|---|---|---|
| Deterministic package, inspection and export | VERIFIED | No provider or API key. Raster operations require Pillow. |
| Injected text gateway | VERIFIED | An async complete method accepting ModelRequest. The ATLAS mock reply passed through the real entry point. |
| Standalone Ollama | VERIFIED | Explicit loopback model selection. A paired run used the already installed qwen2.5:1.5b. |
| OpenAI-compatible endpoint / OmniRoute | PARTIAL | Implemented transport. Live OmniRoute credentials and dispatch were not tested. |
| Multimodal | MOCK_TESTED | Gateway declares supports_vision, host grants model_use, file_read and multimodal_share. |
| Image generation | MOCK_TESTED | Host supplies an ImageProvider, artifact store and image_generate grant. The detached fixture returned a real, validated PNG. |
| Provider absent | VERIFIED | Image mode returns a prompt brief. A requested provider action carries a qualified result. |

~~~powershell
$env:MUSE_OLLAMA_MODEL = 'qwen2.5:1.5b'
.\.venv\Scripts\python.exe -m muse --provider ollama --diagnostics
.\.venv\Scripts\python.exe -m muse --provider ollama --mode website --input examples\museum-brief.json
~~~

For a compatible endpoint, set `MUSE_OPENAI_BASE_URL`, `MUSE_OPENAI_MODEL` and a process-level `MUSE_OPENAI_API_KEY` if required. Select `--provider openai-compatible`. Remote hosts require HTTPS and explicit `--allow-remote`. Standalone HTTP clients disable redirects and inherited proxies. The sample environment file is a reference and is never automatically loaded.

ModelRequest contains messages, schema, max_tokens, model and tools. ModelReply contains content, optional reported input/output tokens and tool calls. A reply can provide JSON content or one schema-matching result function. StreamingAdapter accepts a host stream and forwards chunks to its callback. Model-selected function data is validated as a result. It grants no tool authority.

The host controls model selection, timeout and retry limit. Only explicit rate-limit refusals can retry, within the call budget. Tasks account for actual submissions and reported tokens. A missing output-token count reserves the requested allowance. Image-provider billing is recorded only when supplied. Model directions are qualified proposals.

For image generation, the host reviews consent, rights and content for the exact job. Add `muse.providers.image_job_id(prompt, [width, height], [(name, sha256), ...])` to the trusted context's approved_image_jobs. An empty list represents a job without references. A change to the prompt, dimensions, file names or file contents needs its own approved job ID. The provider should report usage and honor cancellation.

The urllib standalone transport runs blocking HTTP in a worker thread. Cancelling the task stops consumption locally. The remote service and worker may continue until its timeout. The injected async interface supports cooperative cancellation end to end.
