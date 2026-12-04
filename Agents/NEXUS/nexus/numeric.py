"""Exact arithmetic helpers and a restricted expression evaluator.

All decision tools compute with ``fractions.Fraction`` so results are reproducible and
independently checkable; values are formatted as decimal strings only at the boundary.
The expression evaluator accepts arithmetic over named variables and nothing else: no
attribute access, no calls except min/max/abs, no comprehensions, no imports. It is the
only "formula" facility NEXUS exposes, and it never executes code.
"""

import ast
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from typing import Any

from .schemas import TaskError

LIMIT = Fraction(10**18)


def num(value: Any, name: str = "value") -> Fraction:
    """Convert a JSON number or numeric string to an exact Fraction."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Fraction, Decimal)):
        raise TaskError("invalid_inputs", f"{name} must be a number.")
    try:
        out = value if isinstance(value, Fraction) else Fraction(str(value).strip())
    except (ValueError, ZeroDivisionError) as exc:
        raise TaskError("invalid_inputs", f"{name} must be a finite number.") from exc
    if abs(out) > LIMIT:
        raise TaskError("invalid_inputs", f"{name} exceeds the supported magnitude (1e18).")
    return out


def fmt(value: Fraction, places: int = 6) -> str:
    """Round half-up to ``places`` decimals and strip trailing zeros."""
    with localcontext() as ctx:
        ctx.prec = 60
        d = (Decimal(value.numerator) / Decimal(value.denominator)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    text = format(d.normalize(), "f")
    return "0" if text in {"-0", "0"} else text


def pct(value: Fraction, places: int = 2) -> str:
    return fmt(value * 100, places) + "%"


def probability(value: Any, name: str) -> Fraction:
    p = num(value, name)
    if not 0 <= p <= 1:
        raise TaskError("invalid_probability", f"{name} must be between 0 and 1 (got {fmt(p)}).")
    return p


def check_distribution(probs: list[Fraction], where: str, tolerance: Fraction = Fraction(1, 10**9)) -> None:
    total = sum(probs, Fraction(0))
    if abs(total - 1) > tolerance:
        raise TaskError("invalid_probability", f"Probabilities at {where} sum to {fmt(total, 9)}, not 1.")


_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b}
_FUNCS = {"min": min, "max": max, "abs": abs}


class Expression:
    """A validated arithmetic expression over named variables."""

    def __init__(self, text: str, names: set[str]):
        if not isinstance(text, str) or not 0 < len(text) <= 500:
            raise TaskError("invalid_inputs", "An expression must be 1-500 characters.")
        try:
            self.tree = ast.parse(text, mode="eval")
        except SyntaxError as exc:
            raise TaskError("invalid_inputs", f"Expression is not valid arithmetic: {text[:80]}") from exc
        self.text = text
        self.names: set[str] = set()
        self._validate(self.tree.body, names, 0)

    def _validate(self, node: ast.AST, names: set[str], depth: int) -> None:
        if depth > 40:
            raise TaskError("invalid_inputs", "Expression nesting is too deep.")
        match node:
            case ast.Constant(value=v) if isinstance(v, (int, float)) and not isinstance(v, bool):
                return
            case ast.Name(id=n) if n in names:
                self.names.add(n)
                return
            case ast.Name(id=n):
                raise TaskError("invalid_inputs", f"Expression uses an undefined variable: {n}.")
            case ast.UnaryOp(op=ast.USub() | ast.UAdd(), operand=x):
                self._validate(x, names, depth + 1)
            case ast.BinOp(op=ast.Add() | ast.Sub() | ast.Mult() | ast.Div(), left=a, right=b):
                self._validate(a, names, depth + 1)
                self._validate(b, names, depth + 1)
            case ast.BinOp(op=ast.Pow(), left=a, right=ast.Constant(value=e)) if type(e) is int and abs(e) <= 10:
                self._validate(a, names, depth + 1)
            case ast.Call(func=ast.Name(id=f), args=args, keywords=[]) if f in _FUNCS and (len(args) == 1 if f == "abs" else 1 <= len(args) <= 10):
                for a in args:
                    self._validate(a, names, depth + 1)
            case _:
                raise TaskError("invalid_inputs", "Expressions may use numbers, variables, + - * / ** (integer), min, max and abs only.")

    def __call__(self, env: dict[str, Fraction]) -> Fraction:
        return self._eval(self.tree.body, env)

    def _eval(self, node: ast.AST, env: dict[str, Fraction]) -> Fraction:
        match node:
            case ast.Constant(value=v):
                return Fraction(str(v))
            case ast.Name(id=n):
                return env[n]
            case ast.UnaryOp(op=ast.USub(), operand=x):
                return -self._eval(x, env)
            case ast.UnaryOp(operand=x):
                return self._eval(x, env)
            case ast.BinOp(op=ast.Div(), left=a, right=b):
                den = self._eval(b, env)
                if den == 0:
                    raise TaskError("invalid_denominator", f"Division by zero in expression: {self.text[:80]}")
                return self._eval(a, env) / den
            case ast.BinOp(op=ast.Pow(), left=a, right=ast.Constant(value=e)):
                base = self._eval(a, env)
                if base == 0 and e < 0:
                    raise TaskError("invalid_denominator", f"Zero raised to a negative power in: {self.text[:80]}")
                return base**e
            case ast.BinOp(op=op, left=a, right=b):
                out = _BIN[type(op)](self._eval(a, env), self._eval(b, env))
                if abs(out) > LIMIT * LIMIT:
                    raise TaskError("invalid_inputs", "Expression result is out of range.")
                return out
            case ast.Call(func=ast.Name(id=f), args=args):
                vals = [self._eval(a, env) for a in args]
                return _FUNCS[f](*vals) if f != "abs" else abs(vals[0])
        raise TaskError("invalid_inputs", "Unsupported expression.")
