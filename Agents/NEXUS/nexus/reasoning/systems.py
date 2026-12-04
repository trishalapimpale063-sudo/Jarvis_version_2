"""Systems thinking: dependency graphs, feedback loops, bottlenecks, failure propagation,
leverage points and change propagation.

Edges have explicit semantics. ``A depends_on B`` / ``A calls B``: a failure of B reaches
A. ``A feeds B``: A supplies B, so a failure of A reaches B. ``A increases/decreases/causes
B``: causal influence with polarity. Every edge is ``confirmed`` or ``hypothesized``;
conclusions that use a hypothesized edge are labelled as hypotheses. The graph is exported
as plain nodes/edges for the JARVIS Visual Hub.
"""

from collections import deque
from fractions import Fraction

from ..contracts import ID, NOTE, NUM, STR, arr, bundle, calc, check, enum, finding, obj
from ..numeric import fmt, num
from ..schemas import TaskError

INPUT = obj(
    {
        "components": arr(obj({"id": ID, "name": STR, "kind": STR, "capacity": NUM, "load": NUM}, ["id"]), 80, 1),
        "relationships": arr(
            obj({"from": ID, "to": ID, "kind": enum("depends_on", "calls", "feeds", "causes", "increases", "decreases"), "status": enum("confirmed", "hypothesized"), "evidence": NOTE, "delay": {"type": "boolean"}}, ["from", "to", "kind"]),
            200,
            0,
        ),
        "failures": arr(ID, 10, 0),
        "change": obj({"component": ID, "direction": enum("increase", "decrease")}),
    },
    ["components"],
)
CAUSAL = {"causes": 1, "increases": 1, "decreases": -1}
MAX_LOOPS = 30


def analyze(inputs: dict) -> dict:
    comps = {c["id"]: c for c in inputs["components"]}
    if len(comps) != len(inputs["components"]):
        raise TaskError("invalid_inputs", "Component IDs must be unique.")
    name = {k: c.get("name", k) for k, c in comps.items()}
    rels = inputs.get("relationships", [])
    for r in rels:
        for end in (r["from"], r["to"]):
            if end not in comps:
                raise TaskError("invalid_inputs", f"Relationship refers to unknown component {end}.")
    impact: dict[str, set[str]] = {k: set() for k in comps}  # who is affected directly if k fails
    causal: dict[str, list[tuple[str, int, dict]]] = {k: [] for k in comps}
    deps: dict[str, set[str]] = {k: set() for k in comps}
    for r in rels:
        if r["kind"] in {"depends_on", "calls"}:
            impact[r["to"]].add(r["from"])
            deps[r["from"]].add(r["to"])
        elif r["kind"] == "feeds":
            impact[r["from"]].add(r["to"])
        else:
            causal[r["from"]].append((r["to"], CAUSAL[r["kind"]], r))

    def closure(start: str) -> set[str]:
        seen, q = set(), deque([start])
        while q:
            for n in impact[q.popleft()]:
                if n not in seen and n != start:
                    seen.add(n)
                    q.append(n)
        return seen

    out = bundle()
    reach = {k: closure(k) for k in comps}
    hyp = [r for r in rels if r.get("status", "hypothesized") == "hypothesized"]
    # Dependency cycles.
    color: dict[str, int] = {}
    dep_cycle: list[str] | None = None

    def visit(n: str, stack: list[str]) -> None:
        nonlocal dep_cycle
        color[n] = 1
        for m in deps[n]:
            if dep_cycle:
                return
            if color.get(m) == 1:
                dep_cycle = stack[stack.index(m) :] + [m] if m in stack else [n, m]
            elif not color.get(m):
                visit(m, [*stack, m])
        color[n] = 2

    for n in comps:
        if not color.get(n) and not dep_cycle:
            visit(n, [n])
    if dep_cycle:
        out["findings"].append(finding("issue", f"Circular dependency: {' → '.join(name[x] for x in dep_cycle)}. Startup order, testing and failure isolation become hard; break the cycle with an interface or event.", ["task-input", "nexus-method"]))
    # Single points of failure.
    spof = sorted((k for k in comps if len(reach[k]) >= 2), key=lambda k: -len(reach[k]))
    for k in spof[:5]:
        out["findings"].append(finding("analysis", f"{name[k]} is a single point of failure: if it fails, {len(reach[k])} component(s) are affected ({', '.join(name[x] for x in sorted(reach[k]))}).", ["task-input", "nexus-method"]))
    # Bottlenecks.
    for k, c in comps.items():
        if "capacity" in c and "load" in c:
            cap, load = num(c["capacity"], f"{k}.capacity"), num(c["load"], f"{k}.load")
            if cap <= 0:
                raise TaskError("invalid_denominator", f"Capacity of {k} must be positive.")
            u = load / cap
            out["calculations"].append(calc(f"utilisation:{k}", fmt(u, 4), "ratio", "load / capacity", {"load": fmt(load), "capacity": fmt(cap)}, "user_supplied", ["task-input", "nexus-method"]))
            if u >= Fraction(4, 5):
                out["findings"].append(finding("calculated", f"{name[k]} runs at {fmt(u * 100, 1)}% of capacity — a bottleneck; queues and latency grow sharply near 100%.", ["task-input", "nexus-method"]))
    fan_in = sorted(comps, key=lambda k: -len(impact[k]))
    if fan_in and len(impact[fan_in[0]]) >= 3:
        k = fan_in[0]
        out["findings"].append(finding("analysis", f"{name[k]} has the most direct dependents ({len(impact[k])}); it is a structural bottleneck candidate for load and change.", ["task-input", "nexus-method"]))
    # Feedback loops (elementary cycles in the causal graph).
    loops: list[tuple[list[str], int, bool, bool]] = []
    order = list(comps)

    def search(start: str, node: str, path: list[str], sign: int, hyp_edge: bool, delay: bool) -> None:
        if len(loops) >= MAX_LOOPS or len(path) > 8:
            return
        for nxt, s, r in causal[node]:
            h = hyp_edge or r.get("status", "hypothesized") == "hypothesized"
            d = delay or bool(r.get("delay"))
            if nxt == start:
                loops.append((list(path), sign * s, h, d))
            elif nxt not in path and order.index(nxt) > order.index(start):
                search(start, nxt, [*path, nxt], sign * s, h, d)

    for s in order:
        search(s, s, [s], 1, False, False)
    for path, sign, h, d in loops:
        kind = "reinforcing" if sign > 0 else "balancing"
        text = f"{kind.title()} feedback loop: {' → '.join(name[x] for x in path)} → {name[path[0]]}."
        text += " A reinforcing loop amplifies change in either direction." if sign > 0 else " A balancing loop resists change and can oscillate."
        if d:
            text += " It contains a delay, so effects show up late and invite over-correction."
        out["findings"].append(finding("hypothesis" if h else "analysis", text + (" At least one link is hypothesized." if h else ""), ["task-input", "nexus-method"]))
    # Leverage candidates: widest causal reach.
    def causal_reach(start: str) -> set[str]:
        seen, q = set(), deque([start])
        while q:
            for nxt, _, _ in causal[q.popleft()]:
                if nxt not in seen and nxt != start:
                    seen.add(nxt)
                    q.append(nxt)
        return seen

    creach = {k: causal_reach(k) for k in comps}
    lev = [k for k in sorted(comps, key=lambda k: -len(creach[k])) if len(creach[k]) >= 2][:3]
    if lev:
        out["findings"].append(finding("hypothesis", "Candidate leverage points (widest downstream influence in the stated graph): " + ", ".join(f"{name[k]} ({len(creach[k])} downstream)" for k in lev) + ". Structural reach is not proof of influence strength.", ["task-input", "nexus-method"]))
    for f in inputs.get("failures", []):
        if f not in comps:
            raise TaskError("invalid_inputs", f"Unknown component in failures: {f}.")
        hit = reach[f]
        out["findings"].append(finding("analysis", f"If {name[f]} fails: {', '.join(name[x] for x in sorted(hit)) or 'no other component'} affected through stated dependencies.", ["task-input", "nexus-method"]))
    ch = inputs.get("change")
    if ch:
        if ch["component"] not in comps:
            raise TaskError("invalid_inputs", f"Unknown component in change: {ch['component']}.")
        start_sign = 1 if ch["direction"] == "increase" else -1
        level: dict[str, tuple[int, int, bool]] = {}
        q = deque([(ch["component"], start_sign, 0, False)])
        while q:
            node, s, depth, h = q.popleft()
            if depth >= 2:
                continue
            for nxt, es, r in causal[node]:
                hh = h or r.get("status", "hypothesized") == "hypothesized"
                if nxt not in level and nxt != ch["component"]:
                    level[nxt] = (s * es, depth + 1, hh)
                    q.append((nxt, s * es, depth + 1, hh))
        for order_n in (1, 2):
            row = [f"{name[k]} {'rises' if s > 0 else 'falls'}{' (hypothesized link)' if h else ''}" for k, (s, d, h) in level.items() if d == order_n]
            if row:
                out["findings"].append(finding("hypothesis" if any(level[k][2] for k in level if level[k][1] == order_n) else "analysis", f"{'First' if order_n == 1 else 'Second'}-order effect of {ch['direction']} in {name[ch['component']]}: {'; '.join(row)}.", ["task-input", "nexus-method"]))
    nodes = [{"id": k, "label": name[k], "kind": c.get("kind", "component")} for k, c in comps.items()]
    edges = [{"from": r["from"], "to": r["to"], "kind": r["kind"], "status": r.get("status", "hypothesized"), "delay": bool(r.get("delay"))} for r in rels]
    out["calculations"].append(
        calc(
            "system_graph",
            f"{len(nodes)} nodes, {len(edges)} edges, {len(loops)} loops",
            "graph summary",
            "Visual Hub export: inputs.nodes / inputs.edges (edge kinds: depends_on, calls, feeds, causes, increases, decreases)",
            {"nodes": nodes, "edges": edges, "loops": [{"path": p, "type": "reinforcing" if s > 0 else "balancing", "hypothesized": h} for p, s, h, _ in loops]},
            "user_supplied",
            ["task-input", "nexus-method"],
        )
    )
    if hyp:
        out["limitations"].append(f"{len(hyp)} of {len(rels)} relationships are hypothesized (or unlabelled, which NEXUS treats as hypothesized); conclusions that use them are hypotheses.")
    out["verification"].append(check("relationship_evidence", "passed" if rels and not hyp else "qualified", f"{len(rels) - len(hyp)} confirmed, {len(hyp)} hypothesized relationship(s)."))
    out["meta"] = {"spof": spof, "loops": loops, "dep_cycle": dep_cycle, "leverage": lev}
    return out
