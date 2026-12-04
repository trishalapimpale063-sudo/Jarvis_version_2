"""Use an explicitly configured endpoint for a bounded paired comparison."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oracle.evaluation import paired_baseline
from oracle.gateway import OpenAICompatibleGateway

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cases", type=int, default=5)
    p.add_argument("--allow-remote-model", action="store_true")
    args = p.parse_args()
    model = os.environ.get("ORACLE_OPENAI_MODEL")
    if not model or not os.environ.get("ORACLE_OPENAI_BASE_URL"):
        p.error("Configure ORACLE_OPENAI_MODEL and ORACLE_OPENAI_BASE_URL first.")
    gateway = OpenAICompatibleGateway(allow_remote=args.allow_remote_model)
    print(
        json.dumps(asyncio.run(paired_baseline(gateway, model, args.cases)), indent=2)
    )
