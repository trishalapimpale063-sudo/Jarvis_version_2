"""SI quantities with integer dimension exponents in mass, length, time and current."""

from dataclasses import dataclass
from decimal import Decimal as D

from .output import answer, source, verified


@dataclass(frozen=True)
class Quantity:
    value: D
    dim: tuple

    def __mul__(self, other):
        return Quantity(self.value * other.value, tuple(a + b for a, b in zip(self.dim, other.dim)))

    def __pow__(self, n):
        return Quantity(self.value**n, tuple(a * n for a in self.dim))

    def __add__(self, other):
        if self.dim != other.dim:
            raise ValueError("Only quantities with equal dimensions may be added.")
        return Quantity(self.value + other.value, self.dim)


U = {}


def unit(dim, **scales):
    for name, scale in scales.items():
        U[name] = Quantity(D(str(scale)), dim)


unit((0, 0, 0, 0), **{"1": 1, "rad": 1})
unit((1, 0, 0, 0), kg=1, g=".001")
unit((0, 1, 0, 0), m=1, cm=".01", km=1000, mm=".001")
unit((0, 0, 1, 0), s=1, min=60, h=3600)
unit((0, 1, -1, 0), **{"m/s": 1, "cm/s": ".01", "km/h": D(5) / 18})
unit((0, 1, -2, 0), **{"m/s^2": 1})
unit((0, 0, -1, 0), **{"rad/s": 1, "Hz": 1})
unit((0, 0, -2, 0), **{"rad/s^2": 1})
unit((1, 2, 0, 0), **{"kg*m^2": 1, "g*cm^2": "0.0000001"})
unit((1, 2, -1, 0), **{"kg*m^2/s": 1})
unit((1, 1, -2, 0), N=1)
unit((1, 2, -2, 0), **{"N*m": 1, "J": 1, "kJ": 1000})
unit((1, 2, -3, 0), W=1)
unit((0, 0, 0, 1), A=1, mA=".001")
unit((1, 2, -3, -1), V=1)
unit((1, 2, -3, -2), ohm=1)


def quantity(raw):
    if raw["unit"] not in U:
        raise ValueError("Unknown unit. Inspect the unit_conversion tool for available units.")
    u = U[raw["unit"]]
    return Quantity(D(str(raw["value"])) * u.value, u.dim)


def fmt(value):
    return f"{value:.12g}" if abs(value) > D("1e12") else format(value.normalize(), "f")


def convert(value, unit, target, dimensions_only=False):
    q = quantity({"value": value, "unit": unit})
    consistent = q.dim == U[target].dim
    if dimensions_only:
        return answer(
            "Dimensions agree." if consistent else "Different physical dimensions.",
            data={"consistent": consistent, "from": q.dim, "to": U[target].dim},
        )
    if not consistent:
        raise ValueError("The supplied units have different dimensions.")
    v = fmt(q.value / U[target].value)
    return answer(
        f"{v} {target}",
        data={"value": v, "unit": target},
        checks=[verified("Both units have the same SI dimension vector.")],
    )


# Each term is (coefficient, powers). Addition requires equal dimensions.
FORMULAS = {
    "angular_momentum": (
        "L = I*omega",
        "kg*m^2/s",
        {"I": "kg*m^2", "omega": "rad/s"},
        [(1, {"I": 1, "omega": 1})],
        "Rigid body rotating about a fixed principal axis.",
        "Swapping angular speed and angular acceleration.",
    ),
    "torque": (
        "tau = I*alpha",
        "N*m",
        {"I": "kg*m^2", "alpha": "rad/s^2"},
        [(1, {"I": 1, "alpha": 1})],
        "Net torque about a fixed axis with constant moment of inertia.",
        "Using a single applied torque when friction also acts.",
    ),
    "rotational_energy": (
        "K = I*omega^2/2",
        "J",
        {"I": "kg*m^2", "omega": "rad/s"},
        [(".5", {"I": 1, "omega": 2})],
        "Rigid body rotating about the specified axis.",
        "Omitting the square on angular speed.",
    ),
    "final_velocity": (
        "v = u + a*t",
        "m/s",
        {"u": "m/s", "a": "m/s^2", "t": "s"},
        [(1, {"u": 1}), (1, {"a": 1, "t": 1})],
        "Constant acceleration along one signed axis.",
        "Using speed where a signed velocity is needed.",
    ),
    "displacement": (
        "s = u*t + a*t^2/2",
        "m",
        {"u": "m/s", "a": "m/s^2", "t": "s"},
        [(1, {"u": 1, "t": 1}), (".5", {"a": 1, "t": 2})],
        "Constant acceleration along one signed axis.",
        "Confusing displacement with total distance.",
    ),
    "force": (
        "F = m*a",
        "N",
        {"m": "kg", "a": "m/s^2"},
        [(1, {"m": 1, "a": 1})],
        "Net force along the chosen axis in an inertial frame with constant mass.",
        "Adding force magnitudes without directions.",
    ),
    "kinetic_energy": (
        "K = m*v^2/2",
        "J",
        {"m": "kg", "v": "m/s"},
        [(".5", {"m": 1, "v": 2})],
        "Classical translational motion.",
        "Using an unsigned velocity in momentum calculations.",
    ),
    "ohm": (
        "V = i*R",
        "V",
        {"i": "A", "R": "ohm"},
        [(1, {"i": 1, "R": 1})],
        "Ideal ohmic resistor with passive sign convention.",
        "Assuming every electronic component is ohmic.",
    ),
    "power": (
        "P = W/t",
        "W",
        {"W": "J", "t": "s"},
        [(1, {"W": 1, "t": -1})],
        "Average power over a positive time interval.",
        "Confusing power with energy.",
    ),
}
NAMES = {
    "I": "moment of inertia",
    "omega": "angular velocity",
    "alpha": "angular acceleration",
    "m": "mass",
    "a": "acceleration",
    "v": "velocity",
    "u": "initial velocity",
    "t": "elapsed time",
    "i": "current",
    "R": "resistance",
    "W": "work",
}
UNITS_BY_KIND = {"omega": {"rad/s"}, "I": {"kg*m^2", "g*cm^2"}, "W": {"J", "kJ"}}


def formula_sheet(search=""):
    rows = []
    for name, (eq, out, variables, terms, condition, mistake) in FORMULAS.items():
        if (
            search.lower().replace(" ", "_") not in name
            and search.lower() not in (eq + " physics " + condition).lower()
        ):
            continue
        rows.append(
            {
                "name": name,
                "subject": "physics",
                "expression": eq,
                "output_unit": out,
                "conditions": condition,
                "variables": {k: {"meaning": NAMES[k], "unit": v} for k, v in variables.items()},
                "common_mistake": mistake,
                "related": [k for k, f in FORMULAS.items() if k != name and variables.keys() & f[2].keys()],
                "example_inputs": {k: {"value": 1, "unit": v} for k, v in variables.items()},
            }
        )
    return answer(
        "\n".join(row["expression"] for row in rows) or "No matching formula.", data={"formulas": rows}
    )


def calculate(formula, values):
    eq, out, expected, terms, condition, mistake = FORMULAS[formula]
    if set(values) != set(expected):
        raise ValueError("Required quantities: " + ", ".join(f"{k} ({u})" for k, u in expected.items()))
    q = {k: quantity(v) for k, v in values.items()}
    for name, target in expected.items():
        if q[name].dim != U[target].dim or values[name]["unit"] not in UNITS_BY_KIND.get(name, U):
            raise ValueError(f"{name} needs a quantity compatible with {target}.")
        if (
            name in ("m", "I", "R")
            and q[name].value <= 0
            or name == "t"
            and (q[name].value < 0 or formula == "power" and q[name].value == 0)
        ):
            raise ValueError(f"{name} is outside the conditions of this formula.")
    total = Quantity(D(0), U[out].dim)
    for factor, powers in terms:
        term = Quantity(D(str(factor)), (0, 0, 0, 0))
        for name, power in powers.items():
            term = term * q[name] ** power
        total = total + term
    v = fmt(total.value)
    return answer(
        f"{v} {out}",
        data={"value": v, "unit": out, "formula": eq, "SI_inputs": {k: fmt(t.value) for k, t in q.items()}},
        steps=[
            eq,
            "Convert to SI: " + ", ".join(f"{k} = {fmt(t.value)} {expected[k]}" for k, t in q.items()),
            f"Substitute to obtain {v} {out}.",
        ],
        checks=[verified(f"Every term has SI exponents {total.dim} in kg, m, s, A.")],
        assumptions=[condition],
    )


BIPM = source(
    "bipm-si",
    "BIPM defining constants, revised SI",
    "official_reference",
    "https://www.bipm.org/en/measurement-units/si-defining-constants",
    "2019-05-20",
    "Exact SI defining values, effective date shown.",
)
CONSTANTS = {
    "c": ("299792458", "m/s"),
    "h": ("6.62607015e-34", "J*s"),
    "e": ("1.602176634e-19", "C"),
    "k": ("1.380649e-23", "J/K"),
    "NA": ("6.02214076e23", "1/mol"),
}


def constant(symbol):
    value, unit = CONSTANTS[symbol]
    return answer(
        f"{symbol} = {value} {unit}",
        data={"value": value, "unit": unit, "exact": True, "edition": "SI 2019"},
        sources=[BIPM],
    )
