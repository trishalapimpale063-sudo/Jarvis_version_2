"""Data-only charts and bounded analytical simulations for a host renderer."""

import math
import random

from .output import answer, verified


def chart(kind, params):
    def setting(key, default, low, high):
        v = params.get(key, default)
        if key in ("trials", "seed") and type(v) is not int:
            raise ValueError(f"{key} must be an integer.")
        if type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= high:
            raise ValueError(f"{key} must be between {low} and {high}.")
        controls.append({"name": key, "value": v, "min": low, "max": high})
        return v

    controls = []
    n = 80

    axes = ["x", "y"]
    units = ["1", "1"]
    check = []
    assumption = "Coordinate model with a finite display resolution."
    if kind in ("ellipse", "circle"):
        a = setting("a", 5, 0.05, 100)
        b = setting("b", 3, 0.05, 100) if kind == "ellipse" else a
        eq = "x=a*cos(t), y=b*sin(t)"
        points = [
            [a * math.cos(2 * math.pi * i / n), b * math.sin(2 * math.pi * i / n)] for i in range(n + 1)
        ]
        residual = max(abs((x / a) ** 2 + (y / b) ** 2 - 1) for x, y in points)
        check = [verified(f"Maximum absolute residual in x²/a²+y²/b²=1 is {residual:.3g}.")]
    elif kind == "function":
        import sympy as sp
        from .mathematics import parse, VARIABLES

        raw = params.get("expression", "x**2")
        expr = parse(raw)
        x = VARIABLES["x"]
        if expr.value.free_symbols - {x}:
            raise ValueError("Use x as the independent variable.")
        lo = setting("min", -5, -100, 100)
        hi = setting("max", 5, -100, 100)
        if hi <= lo:
            raise ValueError("The upper bound must exceed the lower bound.")
        domain = sp.calculus.util.continuous_domain(expr.value, x, sp.S.Reals).intersect(expr.domain(x))
        points = []
        prev = None
        for i in range(n + 1):
            t = sp.Rational(str(lo)) + (sp.Rational(str(hi)) - sp.Rational(str(lo))) * i / n
            if domain.contains(t) != sp.true:
                if points and points[-1] is not None:
                    points.append(None)
                prev = None
                continue
            if prev is not None and sp.Interval(prev, t).is_subset(domain) is not True:
                points.append(None)
            y = float(expr.value.subs(x, t))
            if not math.isfinite(y):
                raise ValueError("A plotted value is outside the finite display range.")
            points.append([float(t), y])
            prev = t
        eq = f"y = {expr.value}"
        check = [verified("Every plotted ordinate was computed from the expression on its real domain.")]
    elif kind in ("motion", "oscillation", "waves", "circuit"):
        duration = setting("duration", 4, 0.1, 20)
        axes = ["time", "position"]
        units = ["s", "m"]
        if kind == "motion":
            u = setting("velocity", 1, -10, 10)
            acc = setting("acceleration", 0.5, -5, 5)
            eq = "x(t)=u*t+a*t²/2"
            f = lambda t: u * t + acc * t * t / 2
            assumption = "One dimension, initial position zero, constant acceleration."
        elif kind == "oscillation":
            amp = setting("amplitude", 1, 0.01, 5)
            w = setting("omega", 2, 0.1, 5)
            eq = "x(t)=A*cos(omega*t)"
            f = lambda t: amp * math.cos(w * t)
            assumption = "Ideal harmonic oscillator starting at maximum displacement, zero initial velocity, no damping."
        elif kind == "waves":
            w = setting("omega", 2, 0.1, 5)
            phase = setting("phase", 0, -math.pi, math.pi)
            eq = "y(t)=sin(omega*t)+sin(omega*t+phase)"
            f = lambda t: math.sin(w * t) + math.sin(w * t + phase)
            assumption = "Displacement at one location; linear medium, equal 1 m amplitudes."
            axes[1] = "displacement"
        else:
            voltage = setting("voltage", 1, -5, 5)
            resistance = setting("resistance", 10, 1, 100)
            eq = "i(t)=V/R"
            f = lambda t: voltage / resistance
            assumption = "Virtual steady-state ideal resistor with a constant potential difference."
            axes[1] = "current"
            units[1] = "A"
        points = [[t := duration * i / n, f(t)] for i in range(n + 1)]
        check = [
            verified(
                "Frames are direct evaluations of the analytical equation, including both time boundaries."
            )
        ]
    elif kind == "ball":
        height = setting("height", 0.5, 0.1, 1)
        speed = setting("speed", 0.5, 0, 1)
        g = 9.81
        duration = math.sqrt(2 * height / g)
        points = []
        for i in range(n + 1):
            t = duration * i / n
            points.append([speed * t, max(0, height - g * t * t / 2)])
        axes, units = ["horizontal displacement", "height"], ["m", "m"]
        eq = "x=u*t, y=h−g*t²/2"
        assumption = (
            "Horizontal release of a classroom ball, no drag or bounce, approximate local g=9.81 m/s²."
        )
        check = [
            verified(
                f"At the final frame the floor-height residual is {abs(height - g * duration**2 / 2):.3g} m."
            )
        ]
    elif kind == "vectors":
        x = setting("x", 2, -5, 5)
        y = setting("y", 1, -5, 5)
        dx = setting("dx", -1, -5, 5)
        dy = setting("dy", 2, -5, 5)
        points = [[0, 0], [x, y], [x + dx, y + dy]]
        eq = "resultant = (x+dx, y+dy)"
        assumption = "Two-dimensional vectors drawn head to tail in a common basis."
    elif kind == "electric_field":
        strength = setting("relative_charge", 1, -2, 2)
        points = []
        for x in range(-2, 3):
            for y in range(-2, 3):
                r = math.hypot(x, y)
                if r:
                    points.append([x, y, strength * x / r**3, strength * y / r**3])
        axes, units = ["x", "y", "field x", "field y"], ["relative"] * 4
        eq = "E = q*r/|r|³ in normalized units"
        assumption = "Ideal point charge at the origin in a uniform medium. The singular origin is excluded."
    elif kind == "orbital":
        points = [[i / 10, math.exp(-2 * i / 10)] for i in range(81)]
        eq = "density(r)/density(0)=exp(−2r/a₀)"
        axes, units = ["distance from nucleus", "relative local probability density"], ["Bohr radii", "1"]
        assumption = "Hydrogen ground-state 1s orbital. A radial shell probability also includes the shell volume factor."
    elif kind == "tetrahedron":
        r = 1 / math.sqrt(3)
        points = [[r * x, r * y, r * z] for x, y, z in [(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)]]
        eq = "unit directions with pairwise dot products −1/3"
        axes, units = ["x", "y", "z"], ["1"] * 3
        check = [
            verified(
                f"Maximum dot-product residual {max(abs(sum(a * b for a, b in zip(p, q)) + 1 / 3) for i, p in enumerate(points) for q in points[i + 1 :]):.3g}."
            )
        ]
        assumption = "Ideal tetrahedral bond directions about the origin; lengths normalized."
    elif kind == "probability":
        trials = int(setting("trials", 60, 1, 1000))
        seed = int(setting("seed", 1, 0, 100000))
        rng = random.Random(seed)
        heads = 0
        points = []
        for i in range(1, trials + 1):
            heads += rng.randrange(2)
            points.append([i, heads / i])
        axes, units = ["trials", "observed fraction"], ["count", "1"]
        eq = "observed fraction = cumulative heads / trials"
        assumption = "Pseudorandom independent fair-coin model; finite samples fluctuate."
    elif kind == "neuron":
        weight = setting("weight", 1, -5, 5)
        bias = setting("bias", 0, -5, 5)
        eq = "y=max(0,w*x+b)"
        points = [[x := -4 + 8 * i / n, max(0, weight * x + bias)] for i in range(n + 1)]
        assumption = "One fixed ReLU neuron, without training."
    else:
        raise ValueError("Unsupported visualization.")
    allowed = {c["name"] for c in controls} | ({"expression"} if kind == "function" else set())
    if set(params) - allowed:
        raise ValueError("Unexpected control for this visualization.")
    return answer(
        eq,
        data={
            "version": "1.0",
            "type": kind,
            "equation": eq,
            "axes": axes,
            "units": units,
            "points": points,
            "connections": [] if kind != "tetrahedron" else [[[0, 0, 0], p] for p in points],
            "controls": controls,
            "recompute": {"tool": "visualization", "kind": kind, "params": params},
            "sampling": "Direct analytical frames; null separates disconnected graph segments.",
            "objective": f"Explore how the {kind} model responds to its controls.",
        },
        checks=check,
        assumptions=[assumption],
    )
