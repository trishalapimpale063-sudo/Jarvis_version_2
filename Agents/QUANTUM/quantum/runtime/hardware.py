"""Hardware and framework inspection. Read-only; never imports heavy optional frameworks.

GPU detection is deliberately conservative: QUANTUM reports a CUDA-capable GPU only when
``nvidia-smi`` exists and an installed framework could use it. Integrated graphics are not
treated as a compute device. Classical ML runs on the CPU by default.
"""

import importlib.metadata
import importlib.util
import os
import platform
import shutil
import sys
from pathlib import Path

OPTIONAL_FRAMEWORKS = ("torch", "tensorflow", "onnxruntime", "pyarrow", "matplotlib", "openpyxl", "psutil")
CORE = ("numpy", "pandas", "scipy", "scikit-learn", "jsonschema")


def _version(dist: str) -> str | None:
    try:
        return importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return None


def _memory() -> dict:
    try:
        import psutil

        vm = psutil.virtual_memory()
        return {"ram_total_mb": round(vm.total / 2**20), "ram_available_mb": round(vm.available / 2**20), "method": "psutil"}
    except ImportError:
        pass
    if sys.platform == "win32":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return {"ram_total_mb": round(status.ullTotalPhys / 2**20), "ram_available_mb": round(status.ullAvailPhys / 2**20), "method": "GlobalMemoryStatusEx"}
    try:
        pages, size = os.sysconf("SC_PHYS_PAGES"), os.sysconf("SC_PAGE_SIZE")
        return {"ram_total_mb": round(pages * size / 2**20), "ram_available_mb": None, "method": "sysconf"}
    except (ValueError, OSError, AttributeError):
        return {"ram_total_mb": None, "ram_available_mb": None, "method": "unavailable"}


def inspect(workspace: Path | None = None) -> dict:
    """Return a JSON-safe description of CPU, RAM, disk, GPU and installed frameworks."""
    try:
        import psutil

        physical = psutil.cpu_count(logical=False)
    except ImportError:
        physical = None
    target = Path(workspace) if workspace else Path.cwd()
    while not target.exists() and target != target.parent:
        target = target.parent
    disk = shutil.disk_usage(target)
    frameworks = {name: _version(name) for name in OPTIONAL_FRAMEWORKS}
    nvidia = shutil.which("nvidia-smi") is not None
    cuda_framework = any(frameworks.get(n) for n in ("torch", "tensorflow", "onnxruntime"))
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_logical": os.cpu_count(),
        "cpu_physical": physical,
        **_memory(),
        "disk_path": str(target),
        "disk_free_mb": round(disk.free / 2**20),
        "gpu": {
            "nvidia_smi_present": nvidia,
            "cuda_framework_installed": cuda_framework,
            "usable_for_training": nvidia and cuda_framework,
            "note": "Only NVIDIA CUDA through an installed framework counts; integrated graphics are not used for compute.",
        },
        "core_libraries": {name: _version(name) for name in CORE},
        "optional_frameworks": frameworks,
        "deep_learning_available": bool(frameworks.get("torch") or frameworks.get("tensorflow")),
        "import_spec_only": {name: importlib.util.find_spec(name) is not None for name in ("torch", "tensorflow")},
    }


def library_versions() -> dict:
    return {name: _version(name) for name in CORE} | {"python": sys.version.split()[0]}
