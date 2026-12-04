"""Particle counts, classroom equation balancing and approximate molar masses."""

import math
import re
from collections import Counter
from decimal import Decimal

from .output import answer, source, verified

WEIGHTS = dict(
    H="1.0080",
    C="12.011",
    N="14.007",
    O="15.999",
    Na="22.990",
    Mg="24.305",
    Al="26.982",
    Si="28.085",
    P="30.974",
    S="32.06",
    Cl="35.45",
    K="39.098",
    Ca="40.078",
    Fe="55.845",
    Cu="63.546",
    Zn="65.38",
    He="4.0026",
    F="18.998",
    B="10.81",
)
CIAAW = source(
    "ciaaw",
    "CIAAW abridged standard atomic weights, 2024",
    "official_reference",
    "https://ciaaw.org/abridged-atomic-weights.htm",
    limitation="Central abridged values for normal terrestrial materials; sample composition varies.",
)
# Bounded classroom vocabulary for equation and mole-ratio exercises.
SPECIES = set(
    "H2 O2 H2O CO2 C Fe Fe2O3 Mg MgO CaCO3 CaO NaHCO3 Na2CO3 H2CO3 Ca(OH)2 CaCl2 NaCl NaOH HCl Al Al2O3 Cu CuO N2 Na2SO4 CaSO4 Na2CO3 CaCO3 KCl K2CO3 MgCO3 Mg(OH)2".split()
)


def atoms(formula):
    tokens = re.findall(r"[A-Z][a-z]?|[1-9]\d?|[()]", formula)
    if not tokens or "".join(tokens) != formula or len(tokens) > 36:
        raise ValueError("Use a neutral molecular formula with small positive integer subscripts.")
    stack = [Counter()]
    i = 0
    while i < len(tokens):
        token = tokens[i]
        i += 1
        if token == "(":
            if len(stack) > 4:
                raise ValueError("Too many nested groups.")
            stack.append(Counter())
            continue
        if token == ")" and len(stack) > 1 and stack[-1]:
            group = stack.pop()
        elif token in WEIGHTS:
            group = {token: 1}
        else:
            raise ValueError("Unsupported element or misplaced subscript or parenthesis.")
        n = 1
        if i < len(tokens) and tokens[i].isdigit():
            n = int(tokens[i])
            i += 1
        stack[-1].update({e: k * n for e, k in group.items()})
    if len(stack) != 1 or not stack[0]:
        raise ValueError("Check the parentheses in the formula.")
    return stack[0]


def coefficients(equation):
    import sympy as sp

    sides = equation.replace("→", "->").split("->")
    if len(sides) != 2:
        raise ValueError("Separate the reactants and products with ->.")
    sides = [[s.strip() for s in side.split("+")] for side in sides]
    formulas = sum(sides, [])
    if len(formulas) > 8 or not set(formulas) <= SPECIES or len(set(formulas)) != len(formulas):
        raise ValueError(
            "Use distinct species from the classroom equation list, without leading coefficients."
        )
    counts = [atoms(f) for f in formulas]
    left = len(sides[0])
    signs = [1] * left + [-1] * len(sides[1])
    elements = sorted(set().union(*counts))
    matrix = sp.Matrix([[c[e] * s for c, s in zip(counts, signs)] for e in elements])
    basis = matrix.nullspace()
    if len(basis) != 1:
        raise ValueError("A unique positive balance is unavailable. Check the species.")
    vector = basis[0] * math.lcm(*(int(v.q) for v in basis[0]))
    nums = [int(v) for v in vector]
    if not all(v > 0 for v in nums):
        raise ValueError("These sides do not admit an all-positive balance.")
    if matrix * sp.Matrix(nums) != sp.zeros(len(elements), 1):
        raise ArithmeticError("Atom check failed.")
    totals = {e: sum(n * c[e] for n, c in zip(nums[:left], counts[:left])) for e in elements}
    return formulas, nums, left, totals


def balance(equation):
    formulas, nums, left, totals = coefficients(equation)
    terms = [(str(n) + " " if n != 1 else "") + f for n, f in zip(nums, formulas)]
    display = " + ".join(terms[:left]) + " -> " + " + ".join(terms[left:])
    return answer(
        display,
        data={"coefficients": nums, "species": formulas, "atoms_each_side": totals},
        steps=[
            "Count atoms of each element on both sides.",
            "Solve the conservation equations and reduce to the smallest positive whole numbers.",
        ],
        checks=[verified("Equal atom totals on each side: " + str(totals))],
        limitations=["Atom balance alone does not establish whether a reaction occurs."],
    )


def molecular_mass(formula, grams=None):
    counts = atoms(formula)
    mass = sum(Decimal(WEIGHTS[e]) * n for e, n in counts.items())
    if grams is None:
        value, unit = mass, "g/mol"
    else:
        value, unit = Decimal(str(grams)) / mass, "mol"
    return answer(
        f"{value:.8g} {unit}",
        data={"value": float(value), "unit": unit, "atoms": dict(counts), "molar_mass": str(mass)},
        steps=[" + ".join(f"{n}×{WEIGHTS[e]}" for e, n in counts.items()) + f" = {mass} g/mol"]
        + ([f"n = mass / molar mass = {grams} / {mass}."] if grams is not None else []),
        sources=[CIAAW],
    )


def stoichiometry(equation, given, target, moles):
    species, nums, left, totals = coefficients(equation)
    if given not in species[:left] or target not in species[left:]:
        raise ValueError("Name a reactant and product from the supplied equation.")
    a, b = nums[species.index(given)], nums[species.index(target)]
    v = Decimal(str(moles)) * b / a
    return answer(
        f"{v:.8g} mol {target}",
        data={"value": float(v), "unit": "mol", "ratio": [b, a]},
        steps=[f"For every {a} mol {given}, the equation gives {b} mol {target}."],
        assumptions=["Complete conversion of the specified reactant; other reactants are sufficient."],
        checks=[verified("Mole ratio comes from an atom-balanced equation.")],
    )
