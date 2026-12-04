"""Short-lived computation worker. Input is JSON on stdin, never code."""

import base64
import json
import os
import sys


def cap_memory():
    size = 384 * 1024 * 1024
    if os.name == "nt":
        import ctypes as c
        from ctypes import wintypes as w

        class Basic(c.Structure):
            _fields_ = [
                ("process_time", c.c_longlong),
                ("job_time", c.c_longlong),
                ("flags", w.DWORD),
                ("min_ws", c.c_size_t),
                ("max_ws", c.c_size_t),
                ("active", w.DWORD),
                ("affinity", c.c_size_t),
                ("priority", w.DWORD),
                ("schedule", w.DWORD),
            ]

        class Extended(c.Structure):
            _fields_ = [
                ("basic", Basic),
                ("io", c.c_ulonglong * 6),
                ("process_memory", c.c_size_t),
                ("job_memory", c.c_size_t),
                ("peak_process", c.c_size_t),
                ("peak_job", c.c_size_t),
            ]

        kernel = c.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = w.HANDLE
        job = kernel.CreateJobObjectW(None, None)
        lim = Extended()
        lim.basic.flags = 0x100
        lim.process_memory = size
        if (
            not job
            or not kernel.SetInformationJobObject(w.HANDLE(job), 9, c.byref(lim), c.sizeof(lim))
            or not kernel.AssignProcessToJobObject(w.HANDLE(job), w.HANDLE(-1))
        ):
            raise RuntimeError("Cannot establish the symbolic worker memory limit.")
    else:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (size, size))


def main():
    try:
        cap_memory()
        from .registry import run_local

        data = json.loads(sys.stdin.buffer.read(9_000_000))
        files = {key: base64.b64decode(v, validate=True) for key, v in data.get("files", {}).items()}
        result = run_local(data["tool"], data["inputs"], files)
        output = {"ok": result}
    except (MemoryError, RuntimeError):
        output = {"limit": True}
    except Exception as exc:
        from .schemas import TaskError

        detail = (
            str(exc)[:320]
            if isinstance(exc, (ValueError, TaskError))
            else "Check the input format and supported operations."
        )
        output = {"error": detail or "Could not verify this input."}
    sys.stdout.buffer.write(json.dumps(output, allow_nan=False).encode())


if __name__ == "__main__":
    main()
