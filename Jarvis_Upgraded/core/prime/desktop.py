"""Adapter for an original typed question or this turn's microphone transcript."""
from .gateway import AutoLocalGateway, LocalGateway
from .router import Route, chosen, classify
from .runtime import coordinator
from .sdk import Limits
from .synthesis import answer


async def consult(text, cancel, *, agent=None, scope=None, desktop_checked=False, host=None):
    if not agent and not scope:
        from core.quick_answers import direct_study_answer
        direct = direct_study_answer(text)
        if direct:
            return direct
    if host is None:
        from .projects import command
        project = command(text, agent=agent, scope=scope)
        if project is not None:
            return project
    host = host or coordinator()
    if scope is not None and scope.online:
        from core import egress
        if egress.blocks_cloud():
            return "Local-only mode is on, so online research is switched off. Untick 'online' in the Command Center, or switch ai_mode to cloud."
    route = Route("C", (agent,), text) if agent else classify(text, desktop_checked=desktop_checked)
    if route.category == "clarify":
        return "What would you like " + (route.agents[0].upper() if route.agents else "JARVIS") + " to analyze?"
    if not route.agents:
        return None
    automatic = not agent and not scope and not chosen(text)     # the router chose, not the owner
    if automatic and all(host.registry.state(name) in {"UNAVAILABLE", "DISABLED"} for name in route.agents):
        return None
    gateways = {}
    for name in route.agents:
        model = host.registry.local_models.get(name)
        if model and not (scope and scope.files):
            gateways[name] = AutoLocalGateway(route.query, name) if model == AutoLocalGateway.assignment else LocalGateway(model)
    result = await host.run(route, scopes=[scope] if scope else (), limits=Limits(model_calls=2 if gateways else 0),
                            cancel=cancel, gateway=gateways)
    if automatic and hand_back(result, cancel):
        return None      # an automatic pick that could not answer: JARVIS answers itself (ADR-011, 9 Dec 2026)
    return answer(result)


# Codes that only say "this specialist cannot do this request" (no file or tool granted, input or topic missing,
# outside its field). Policy refusals (sensitive_input, deceptive_practice, unsafe_format, memory_denied …),
# integrity stops, confirmations and any code not listed keep the specialist's reply, as before ADR-011.
CAPABILITY_GAPS = frozenset({
    "permission_denied", "tool_denied", "no_workspace", "missing_inputs", "missing_topic", "missing_dataset",
    "invalid_inputs", "insufficient_data", "scope_unclear", "scope_incomplete", "specific_evidence", "out_of_scope",
    "empty_output", "model_missing", "model_unavailable"})


def answered(task) -> bool:
    return any(r.get("status") == "completed" for r in task.get("results", []))


def hand_back(task, cancel=None) -> bool:
    """True only when every specialist the router picked could not do the request (a capability gap), so JARVIS
    answers instead of template text such as "Task blocked. Missing task or host grant…"."""
    results = task.get("results", [])
    if (cancel is not None and cancel.is_set()) or task.get("status") == "cancelled" or not results or answered(task):
        return False
    if any(e.get("code") not in CAPABILITY_GAPS for e in task.get("errors", [])):
        return False
    for r in results:
        codes = {e.get("code") for e in r.get("errors", [])}
        if r.get("requires_confirmation") or not codes <= CAPABILITY_GAPS:
            return False
        if r.get("status") not in ("partial", "needs_clarification") and not codes:
            return False         # a refusal or failure that gives no reason is shown, never hidden
    return True
