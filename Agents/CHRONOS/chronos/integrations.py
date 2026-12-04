"""Data-only handoffs to the existing host task engine."""

from .workflow import identifier, require, string

SERVICES = {
    "calendar": {"list_events": "read", "propose_event": "draft"},
    "mail": {"prepare_message": "draft", "send_message": "external_action"},
    "github": {"read_issue": "read", "propose_change": "draft"},
    "files": {"review_inventory": "read", "propose_revision": "draft"},
    "project_tracker": {"read_milestone": "read", "propose_update": "draft"},
}


def service_proposal(service, operation, target, objective):
    require(service in SERVICES and operation in SERVICES[service], "Unsupported service operation.")
    string(target, "approved target reference", 240)
    string(objective, "delegated objective")
    effect = SERVICES[service][operation]
    return {
        "service": service,
        "operation": operation,
        "target": target,
        "objective": objective,
        "effect": effect,
        "required_permission": f"{service}.{operation}",
        "requires_confirmation": effect == "external_action",
        "status": "proposed",
    }


def host_plan(w):
    """Neutral mapping for a TaskStep-aware host. Resolve trusted tool names at dispatch."""
    ids = {k: i + 1 for i, k in enumerate(w.order())}
    return {
        "workflow_id": w.id,
        "revision": w.version,
        "dispatch_owner": "jarvis",
        "steps": [
            {
                "step_id": ids[k],
                "description": w.by_id[k].title,
                "specialist": w.by_id[k].specialist,
                "depends_on": [ids[p] for p in w.by_id[k].predecessors],
                "workflow_task_id": k,
                "optional_dependencies": w.by_id[k].optional,
                "condition": w.by_id[k].when,
                "permissions": sorted(w.by_id[k].grants),
                "acceptance_criteria": w.by_id[k].criteria,
            }
            for k in ids
        ],
    }


def native_steps(w, bindings, step_factory):
    """Build native step records for the unconditional subset after trusted tool resolution.
    This adapter constructs records only. The host enforces live resource admission.
    """
    from .workflow import EFFECTFUL, fingerprint

    require(
        type(bindings) is dict and set(bindings) == set(w.by_id),
        "Bind every task in the selected workflow.",
    )
    result = []
    for descriptor in host_plan(w)["steps"]:
        t = w.by_id[descriptor["workflow_task_id"]]
        require(
            not t.optional and not t.when,
            "Conditional and optional edges require a host policy adapter.",
        )
        binding = bindings[t.id]
        require(
            isinstance(binding, dict)
            and set(binding) == {"tool", "target", "arguments", "effect"}
            and type(binding["arguments"]) is dict,
            "Invalid host tool binding.",
        )
        identifier(binding["tool"])
        require(
            binding["effect"] in {"read", "draft", "local_update", "external_action"},
            "Unclassified host tool.",
        )
        if binding["effect"] in EFFECTFUL or t.operation in EFFECTFUL:
            require(
                binding["effect"] == t.operation,
                "Workflow disagrees with the trusted tool classification.",
            )
        if t.operation in EFFECTFUL:
            require(
                t.action
                == {
                    "tool": binding["tool"],
                    "target": binding["target"],
                    "arguments_sha256": fingerprint(binding["arguments"]),
                },
                "Mismatched effect binding.",
            )
        result.append(
            step_factory(
                step_id=descriptor["step_id"],
                description=t.title,
                tool_name=binding["tool"],
                parameters=binding["arguments"],
                depends_on=descriptor["depends_on"],
                requires_confirmation=t.operation in EFFECTFUL | {"approval"},
                on_failure="stop",
                retries=0,
                timeout=t.timeout_seconds,
            )
        )
    return result
