"""Small exact exercises and reference checks that do not need a language model."""

import math
import statistics
from decimal import Decimal
from fractions import Fraction

from . import assessment, physics, teaching
from .output import answer


def stats(values):
    vals = [Fraction(str(v)) for v in values]
    mean = statistics.mean(vals)
    population = statistics.pvariance(vals)
    return answer(
        f"Mean {mean}, median {statistics.median(vals)}, population variance {population}.",
        data={
            "count": len(vals),
            "mean": str(mean),
            "median": str(statistics.median(vals)),
            "population_variance": str(population),
            "sample_variance": str(statistics.variance(vals)) if len(vals) > 1 else None,
        },
        steps=[
            "Divide the sum by the count for the mean.",
            "Average squared deviations for the population variance.",
        ],
    )


def combinatorics(n, r, ordered=False):
    if r > n:
        raise ValueError("Selection size cannot exceed population size.")
    value = math.perm(n, r) if ordered else math.comb(n, r)
    return answer(
        str(value),
        data={"value": str(value), "formula": "n!/(n-r)!" if ordered else "n!/[r!(n-r)!]"},
        assumptions=["Distinct items sampled without replacement."],
    )


def fact_check(symbol, value, unit):
    expected, expected_unit = physics.CONSTANTS[symbol]
    if unit != expected_unit:
        return answer(
            "Use the reference SI unit to compare this value.",
            data={"verdict": "unresolved", "expected_unit": expected_unit},
            sources=[physics.BIPM],
        )
    try:
        supplied = Decimal(str(value))
        if not supplied.is_finite():
            raise ValueError
    except ArithmeticError:
        raise ValueError("Use a finite decimal scientific value.") from None
    ok = supplied == Decimal(expected)
    verdict = "supported" if ok else "different from the exact definition"
    return answer(
        f"{symbol}: {verdict}.",
        data={"verdict": verdict, "reference": expected, "unit": unit},
        sources=[physics.BIPM],
        checks=[
            {
                "check": "Exact SI definition",
                "status": "passed" if ok else "failed",
                "detail": f"Compare {value} with {expected} {unit}. Rounded approximations can differ.",
            }
        ],
    )


def flashcard(topic, flip=False):
    c = teaching.CARDS[topic]
    prompt = f"Explain {topic} and give an example."
    return answer(
        c["principle"] if flip else prompt,
        data={
            "topic": topic,
            "side": "back" if flip else "front",
            "prompt": prompt,
            "example": c["example"] if flip else None,
        },
    )


def exam(topics, count=5, seed=1, difficulty="standard", minutes=15):
    items = []
    for i in range(count):
        topic = topics[i % len(topics)]
        q = assessment.question(topic, (seed + i) % 1000001, difficulty, "mcq")
        items.append({"number": i + 1, "prompt": q["answer"], **q["data"]})
    return answer(
        f"{count} generated practice questions. Suggested time {minutes} minutes.",
        data={
            "questions": items,
            "time_limit_minutes": minutes,
            "origin": "original practice",
            "marking": "One practice point per correct response.",
        },
    )


def bond_order(bonding, antibonding):
    value = Fraction(bonding - antibonding, 2)
    return answer(
        str(value),
        data={"value": str(value), "formula": "(bonding − antibonding electrons)/2"},
        assumptions=["Use occupancies from the same molecular-orbital model."],
        steps=[
            f"Subtract {antibonding} antibonding electrons from {bonding} bonding electrons, then divide by two."
        ],
    )
