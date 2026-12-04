# Resource requirements

The audited Windows machine reported an Intel Core Ultra 5 225H, 14 logical processors, 16,664,707,072 bytes of physical memory and Intel Graphics. At initial audit drive D had approximately 229 GB free. Python 3.13.14 executed the source package and the installed wheel.

| Measured item | Size |
|---|---:|
| MUSE 1.1 distribution wheel | 69,602 bytes |
| Files directly in the source package directory in this checkout | 193,405 bytes |
| Prepared development environment, including packaging and schema libraries | 15,859,108 bytes |

The development environment reuses the host's existing Pillow and Python installation through system site packages. The recorded environment size excludes those shared installations. The installable package declares jsonschema as its base dependency and Pillow as a vision extra. Discovery and a website task succeeded with Pillow imports disabled. No GPU framework, image model, browser download or 3D application was installed. The comparison used an already installed 986,061,892-byte Ollama model on loopback. Its existing service and model files are outside MUSE's storage figures.

| Operation | Default hard boundary |
|---|---|
| Wire input and plan | 100,000 serialized characters; up to 12 tool steps |
| References | 8 unique snapshots per task; 6 MiB per asset |
| Raster | One frame; up to 8 million pixels; up to 8,192 pixels on either axis |
| SVG | 256,000 source bytes; 2,000 nodes; allowlisted attributes |
| Visual model request | Up to two optimized thumbnails; each encoded source PNG at most 1 MB before base64 |
| Image generation | One image per task, at most 1,024 pixels per side and 786,432 total pixels |
| Artifact | 2,000,000 bytes per output with content deduplication |
| Interactive preview | At most 12 scene objects and 2,048 triangles, subject to the lower scene budget. The WebGL drawing buffer is capped at 1,400 pixels on each axis. |
| Record | 200 KB per value, at most 32 live versions and 2 MB per record |
| Live model | Per-request call and output-token budgets, bounded retries and host timeout |

The CLI prepares the preview mesh on the CPU. A local WebGL-capable browser draws it on demand. The browser test observed zero draws over six idle animation frames. Device-specific performance, GPU memory, concurrent tasks and total storage need profiling on deployment hardware. [Package measurements](performance.json) · [Browser measurements](scene-browser.json)
