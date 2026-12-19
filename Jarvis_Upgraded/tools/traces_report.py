"""Print how JARVIS's AI model calls went: python tools/traces_report.py [hours]  (default 24)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import traces  # noqa: E402

if __name__ == "__main__":
    print(traces.report(float(sys.argv[1]) if len(sys.argv) > 1 else 24.0))
