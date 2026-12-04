"""Child-process entry for sandbox jobs: read (target, payload, workers) from stdin, write the result to stdout.

Run only by quantum.runtime.sandbox.run_isolated, which supplies the pickle over a private pipe.
"""

import importlib
import pickle
import sys


def main() -> None:
    raw = sys.stdin.buffer.read()
    result_stream = sys.stdout.buffer
    sys.stdout = sys.stderr  # stray prints from libraries must not corrupt the result channel
    try:
        from threadpoolctl import threadpool_limits

        from quantum.runtime.sandbox import ALLOWED_TARGETS

        target, payload, workers = pickle.loads(raw)
        if target not in ALLOWED_TARGETS:
            raise PermissionError("target not allow-listed")
        module, func = target.split(":")
        fn = getattr(importlib.import_module(module), func)
        with threadpool_limits(limits=max(1, int(workers))):
            out = ("ok", fn(payload))
    except BaseException as exc:  # report every failure to the parent, never hang
        out = ("error", {"type": type(exc).__name__, "message": str(exc)[:1000], "code": getattr(exc, "code", None), "status": str(getattr(exc, "status", ""))})
    result_stream.write(pickle.dumps(out, protocol=pickle.HIGHEST_PROTOCOL))
    result_stream.flush()


if __name__ == "__main__":
    main()
