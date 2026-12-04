"""Content-addressed artifact store in the host-approved workspace.

Only inert text formats are written or read: JSON, CSV, SVG, Markdown. No pickle, joblib,
ONNX or other executable/serialized model formats. Artifact IDs are SHA-256 based, so the
same content is stored once. Writes require the ``artifact_write`` grant (checked by the
caller) and respect the budget's disk limit.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from ..schemas import ResourceBudget, Status, TaskError

KINDS = {"json": ".json", "csv": ".csv", "svg": ".svg", "markdown": ".md"}


class ArtifactStore:
    def __init__(self, workspace: Path, budget: ResourceBudget):
        self.root = (Path(workspace) / "artifacts").resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.budget = budget

    def used_mb(self) -> float:
        return sum(p.stat().st_size for p in self.root.glob("*") if p.is_file()) / 2**20

    def put(self, data: bytes | str, kind: str, label: str, task_written_mb: float = 0.0) -> dict:
        if kind not in KINDS:
            raise TaskError("unsafe_format", f"Artifacts may only be {', '.join(KINDS)}.", Status.BLOCKED)
        raw = data.encode("utf-8") if isinstance(data, str) else data
        mb = len(raw) / 2**20
        if task_written_mb + mb > self.budget.max_disk_mb:
            raise TaskError("resource_budget", f"Writing {mb:.2f} MB would exceed the authorised {self.budget.max_disk_mb} MB of artifacts for this task.", Status.BLOCKED)
        digest = hashlib.sha256(raw).hexdigest()
        art_id = f"art-{digest[:20]}"
        path = self.root / f"{art_id}{KINDS[kind]}"
        if not path.exists():
            path.write_bytes(raw)
        meta = {"id": art_id, "kind": kind, "label": label[:200], "sha256": digest, "bytes": len(raw), "created": datetime.now(UTC).isoformat()}
        (self.root / f"{art_id}.meta.json").write_text(json.dumps(meta), encoding="utf8")
        return {**meta, "path": str(path)}

    def get(self, art_id: str) -> tuple[bytes, dict]:
        if not art_id.startswith("art-") or not all(c in "0123456789abcdef" for c in art_id[4:]) or len(art_id) != 24:
            raise TaskError("invalid_inputs", "Malformed artifact id.")
        meta_path = self.root / f"{art_id}.meta.json"
        if not meta_path.is_file():
            raise TaskError("unknown_artifact", f"No artifact {art_id}.")
        meta = json.loads(meta_path.read_text(encoding="utf8"))
        path = (self.root / f"{art_id}{KINDS[meta['kind']]}").resolve()
        if path.parent != self.root:
            raise TaskError("invalid_inputs", "Artifact path escaped the store.", Status.BLOCKED)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
            raise TaskError("artifact_integrity", f"Artifact {art_id} does not match its recorded hash; it may have been modified.", Status.BLOCKED)
        return raw, meta
