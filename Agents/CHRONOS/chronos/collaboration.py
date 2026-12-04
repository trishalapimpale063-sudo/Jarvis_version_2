"""Accept a host-routed peer receipt. Independent verification remains outstanding."""

from .workflow import require, string


def accept_result(repo, p, k, attempt, result, *, expected_task_id, artifact_ref):
    string(artifact_ref, "scoped artifact reference", 240)
    wire = result.to_dict() if hasattr(result, "to_dict") else result
    from .repository import spec

    with repo.tx(False) as db:
        w, _ = spec(db, p)
        require(k in w.by_id, "Unknown task.")
        require(
            type(wire) is dict
            and wire.get("protocol_version") == "1.0"
            and wire.get("agent_id") == w.by_id[k].specialist
            and wire.get("task_id") == expected_task_id
            and expected_task_id == attempt,
            "Peer result does not match the delegated attempt.",
        )
    if wire.get("status") == "completed":
        repo.report(p, k, attempt, artifact_ref, reporter=wire["agent_id"])
    elif wire.get("status") in {"failed", "cancelled", "partial", "blocked", "needs_clarification"}:
        repo.fail(p, k, attempt, "tool_failure", artifact_ref)
    else:
        raise ValueError("Unknown peer result status.")
