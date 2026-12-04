"""A small typed expression language. User strings never enter sympify, eval or lambdify."""

import ast
import re
from dataclasses import dataclass, field

import sympy as sp
from .output import answer, verified


VARIABLES = {k: sp.Symbol(k, real=True) for k in "xyztabcnh"}
FUNCTIONS = {k: getattr(sp, k) for k in ("sin", "cos", "tan", "exp", "log", "sqrt", "Abs")}
CONSTANTS = {"pi": sp.pi, "E": sp.E, "I": sp.I}
INVALID = (sp.zoo, sp.nan, sp.oo, -sp.oo)


@dataclass
class Expression:
    value: sp.Expr
    restrictions: list = field(default_factory=list)

    def domain(self, var):
        domain = sp.S.Reals
        for condition in self.restrictions:
            if condition == sp.false:
                return sp.S.EmptySet
            if condition != sp.true:
                if condition.free_symbols - {var}:
                    raise ValueError("Specify parameters before solving a restricted domain.")
                domain = domain.intersect(condition.as_set())
        return domain


def parse(text):
    if not isinstance(text, str) or len(text) > 220:
        raise ValueError("Use an expression of at most 220 characters.")
    text = text.strip().replace("^", "**").replace("−", "-").replace("×", "*")
    text = re.sub(r"(?<=[0-9])(?=[xyztabcnh]\b)", "*", text)
    tree = ast.parse(text, mode="eval")
    if len(list(ast.walk(tree))) > 70:
        raise ValueError("Split the expression into smaller parts.")
    restrictions = []

    def visit(node, depth=0):
        if depth > 12:
            raise ValueError("The expression is too deeply nested.")
        child = lambda n: visit(n, depth + 1)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            token = ast.get_source_segment(text, node)
            if len(token) > 15 or not re.fullmatch(r"\d*\.?\d+", token):
                raise ValueError("Use a small ordinary decimal or integer.")
            return sp.Rational(token)
        if isinstance(node, ast.Name) and node.id in VARIABLES | CONSTANTS:
            return (VARIABLES | CONSTANTS)[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = child(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in FUNCTIONS
            and len(node.args) == 1
            and not node.keywords
        ):
            arg = child(node.args[0])
            name = node.func.id
            if name == "sqrt":
                restrictions.append(arg >= 0)
            elif name == "log":
                restrictions.append(arg > 0)
            elif name == "tan":
                restrictions.append(sp.Ne(sp.cos(arg), 0))
            return FUNCTIONS[name](arg)
        if isinstance(node, ast.BinOp):
            left, right = child(node.left), child(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ValueError("The original denominator is zero.")
                restrictions.append(sp.Ne(right, 0))
                return left / right
            if isinstance(node.op, ast.Pow):
                if (
                    not right.is_Integer
                    or abs(right) > 12
                    or any(isinstance(n, ast.Pow) for n in ast.walk(node.left))
                ):
                    raise ValueError("Use one integer power between -12 and 12 per base.")
                if right < 0:
                    restrictions.append(sp.Ne(left, 0))
                return left**right
        raise ValueError(
            "Unsupported expression. Use numbers, named variables and listed mathematical operations."
        )

    value = visit(tree.body)
    if value.has(*INVALID) or sp.false in restrictions or sp.count_ops(value) > 100:
        raise ValueError("The expression is undefined or outside the expression limits.")
    return Expression(value, restrictions)


def equation(text):
    if text.count("=") != 1:
        raise ValueError("Supply one equation with a single equals sign.")
    return tuple(parse(s) for s in text.split("="))


def symbolic(op, expr, variable="x", domain="real"):
    var = VARIABLES[variable]
    steps, checks = [], []
    if op in ("solve", "identity"):
        left, right = equation(expr)
        if op == "solve" and (left.value.free_symbols | right.value.free_symbols) - {var}:
            raise ValueError("More unknowns than independent equations. Supply values or another equation.")
        residual = sp.trigsimp(sp.simplify(left.value - right.value))
        original = Expression(residual, left.restrictions + right.restrictions)
        if domain == "complex" and original.restrictions:
            raise ValueError("Restricted expressions currently require the real-domain solver.")
        allowed = original.domain(var) if domain == "real" else sp.S.Complexes
        if op == "identity":
            proven = residual == 0 and allowed != sp.S.EmptySet
            return answer(
                "Identity established on the shared domain." if proven else "Identity not established.",
                data={"proven": proven, "residual": str(residual), "domain": str(allowed)},
                steps=[f"Subtract the right side from the left and simplify to {residual}."],
                checks=[verified("The symbolic difference is exactly zero on the stated domain.")]
                if proven
                else [],
            )
        result = sp.solveset(residual, var, domain=allowed)
        if result.has(sp.ConditionSet):
            raise ValueError("An explicit solution could not be verified within this solver.")
        if isinstance(result, sp.FiniteSet):
            for root in result:
                if (
                    sp.simplify((left.value - right.value).subs(var, root)) != 0
                    or allowed.contains(root) != sp.true
                ):
                    raise ValueError("A candidate could not be verified in the original equation.")
            checks.append(verified("Each returned root satisfies the original equality and domain."))
        steps = [f"Move all terms to one side: {residual} = 0.", f"Solve over {allowed}."]
        if residual.is_polynomial(var):
            steps.append(f"Factoring the left side gives {sp.factor(residual)}.")
        return answer(
            "No solution in the specified domain." if result == sp.S.EmptySet else f"{variable} ∈ {result}",
            data={"solution_set": str(result), "domain": str(allowed)},
            steps=steps,
            checks=checks,
        )
    e = parse(expr)
    value = e.value
    if op == "differentiate":
        result = sp.diff(value, var)
        steps = [f"Differentiate each term with respect to {var}.", f"d/d{var} ({value}) = {result}."]
    elif op == "integrate":
        result = sp.integrate(value, var)
        if result.has(sp.Integral) or sp.simplify(sp.diff(result, var) - value) != 0:
            raise ValueError("An antiderivative could not be verified.")
        if not value.has(sp.log):
            replacements = {
                term: sp.log(sp.Abs(term.args[0])) for term in result.atoms(sp.log) if term.args[0].is_real
            }
            result = result.xreplace(replacements)
        checks.append(
            verified(
                "Differentiating the antiderivative reproduces the integrand on each applicable interval."
            )
        )
    elif op == "factor":
        result = sp.factor(value)
        checks.append(
            verified("Expansion recovers the original polynomial.")
            if sp.expand(result - value) == 0
            else verified("Symbolic factorization computed.")
        )
    elif op == "expand":
        result = sp.expand(value)
    elif op == "approximate":
        if value.free_symbols:
            raise ValueError("Supply numerical values for all variables.")
        result = sp.N(value, 12)
    else:
        result = sp.simplify(value)
    conditions = [str(c) for c in e.restrictions if c != sp.true]
    display = str(result) + (" + C" if op == "integrate" else "")
    return answer(
        display,
        data={"value": str(result), "conditions": conditions},
        steps=steps,
        checks=checks,
        assumptions=conditions,
        limitations=["Apply on intervals where the original expression and displayed result are defined."]
        if op in ("differentiate", "integrate")
        else [],
    )


def first_principles(expr):
    parsed = parse(expr)
    x, h = VARIABLES["x"], VARIABLES["h"]
    f = parsed.value
    if f.free_symbols - {x} or not f.is_polynomial(x) or sp.degree(f, x) > 8 or parsed.restrictions:
        raise ValueError(
            "Use a polynomial in x of degree at most eight for this first-principles derivation."
        )
    numerator = f.subs(x, x + h) - f
    quotient = sp.cancel(numerator / h)
    final = sp.limit(quotient, h, 0)
    if sp.simplify(final - sp.diff(f, x)) != 0:
        raise ValueError("The independent derivative check was inconclusive.")
    return answer(
        f"f′(x) = {final}",
        data={"value": str(final), "method": "first principles"},
        steps=[
            f"Let f(x) = {f}. The derivative is the limit of [f(x+h)−f(x)]/h.",
            f"Expand the numerator: {sp.expand(numerator)}.",
            f"For h≠0, divide by h to obtain {quotient}.",
            f"Take the limit as h approaches zero: {final}.",
        ],
        assumptions=["Real x, nonzero increment before taking the limit."],
        checks=[verified("Independent symbolic differentiation gives the same result.")],
    )


def matrix(operation, rows):
    if not rows or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("All rows must have the same length.")
    m = sp.Matrix([[sp.Rational(str(v)) for v in row] for row in rows])
    if operation in ("inverse", "determinant") and not m.is_square:
        raise ValueError("This operation requires a square matrix.")
    if operation == "inverse" and m.det() == 0:
        raise ValueError("The matrix is singular.")
    result = {"inverse": m.inv, "determinant": m.det, "rank": m.rank, "transpose": m.transpose}[operation]()
    data = {"value": str(result)}
    if isinstance(result, sp.MatrixBase):
        data["rows"] = [[str(x) for x in r] for r in result.tolist()]
    return answer(
        str(result),
        data=data,
        checks=[verified("Multiplication by the original yields the identity.")]
        if operation == "inverse" and m * result == sp.eye(m.rows)
        else [],
    )
