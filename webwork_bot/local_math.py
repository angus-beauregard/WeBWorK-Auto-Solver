"""Symbolic candidates for recognized WeBWorK calculus prompts."""
from __future__ import annotations

import re

import sympy as sp
from sympy.calculus.util import continuous_domain
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    rationalize,
    standard_transformations,
)

VARIABLES = {name: sp.Symbol(name, real=True) for name in "xyztabcdqhvwugmprnkN"}
FUNCTIONS = {name: getattr(sp, name) for name in (
    "sin", "cos", "tan", "sec", "csc", "cot", "exp", "sqrt", "asin", "acos", "atan", "factorial",
)}
NAMES = {**VARIABLES, **FUNCTIONS, "ln": sp.log, "log": sp.log, "abs": sp.Abs,
         "e": sp.E, "pi": sp.pi, "arcsin": sp.asin, "arccos": sp.acos, "arctan": sp.atan,
         "root": lambda order, value: sp.real_root(value, order),
         "lnbase": lambda base, value: sp.log(value, base)}
MATH_WORD = re.compile("|".join(sorted(NAMES, key=len, reverse=True)))
TRANSFORMS = standard_transformations + (rationalize, convert_xor, implicit_multiplication_application)
INTEGRAND = re.compile(r"\s*(.+?)\s*d([xyzt])(?=\s|[.,:]|$)")
DIFFERENTIAL = re.compile(r"\(d([yR])\)/\(dx\)")
ODE_PROMPT = re.compile(
    r"\bdifferential equation,?\s+(.+?)(?=\.\s|\s+Subject to|\s+which passes)",
    re.I,
)


def split_math_word(match: re.Match[str], pattern=MATH_WORD) -> str:
    word = match[0]
    tokens = pattern.findall(word)
    if "".join(tokens) != word:
        raise ValueError("unsupported math token")
    return " ".join(tokens)


def expression(source: str, symbols: dict | None = None) -> sp.Expr:
    source = re.sub(r"\blog_\(([^()]+)\)⁡\(", r"lnbase(\1,", source)
    source = re.sub(r"\b(sin|cos|tan)\^\(\s*-\s*1\s*\)(?=⁡?\()", r"arc\1", source)
    source = re.sub(r"\|([^|]+)\|", r"abs(\1)", source)
    source = re.sub(r"(\^\([^()]+\))⁡([a-z])(?!\s*\^)", r"\1(\2)", source)
    source = re.sub(r"⁡([a-z])(?!\s*\^)", r"(\1)", source)
    source = source.strip().translate(str.maketrans({"−": "-", "π": "pi", "⁡": " ", "·": "*", "⋅": "*",
                                                   "∗": "*", "×": "*"}))
    if len(source) > 250 or not re.fullmatch(r"[a-zN0-9.,()+*/^! \-]+", source):
        raise ValueError("unsupported math characters")
    if "**" in source or "//" in source:
        raise ValueError("unsupported math token")
    if re.search(r"(?<![0-9.])\d{7,}", source) or source.count("^") > 8:
        raise ValueError("expression exceeds solver limits")
    names = {**NAMES, **(symbols or {})}
    pattern = MATH_WORD if names.keys() == NAMES.keys() else re.compile("|".join(sorted(names, key=len, reverse=True)))
    value = parse_expr(
        re.sub(r"[a-zN]+", lambda m: split_math_word(m, pattern), source), local_dict=names,
        global_dict={"Integer": sp.Integer, "Rational": sp.Rational, "Symbol": sp.Symbol,
                     "Float": sp.Float, "__builtins__": {}},
        transformations=TRANSFORMS,
    )
    if not isinstance(value, sp.Expr) or value.has(sp.zoo, sp.nan, sp.oo, sp.I):
        raise ValueError("expression is not finite real math")
    return value


def webwork(value: sp.Expr) -> str:
    return (sp.sstr(value).replace("**", "^").replace("Abs(", "abs(")
            .replace("log(", "ln(").replace("atan(", "arctan(")
            .replace("asin(", "arcsin(").replace("acos(", "arccos("))


def bound(source: str, prefix: str) -> tuple[str, str]:
    if not source.startswith(prefix + "("):
        raise ValueError("missing integration bound")
    depth = 1
    for i, char in enumerate(source[2:], 2):
        depth += (char == "(") - (char == ")")
        if not depth:
            return source[2:i], source[i + 1:]
    raise ValueError("incomplete integration bound")


def integral_data(math: str):
    lower = upper = None
    if math.startswith("_"):
        lower, math = bound(math, "_")
        upper, math = bound(math, "^")
    match = INTEGRAND.match(math)
    if not match:
        return None
    source, variable = match.groups()
    return expression(source.replace("C", "c")), VARIABLES[variable], lower, upper, math[match.end():]


def real_bound(value: str) -> sp.Expr:
    tokens = re.sub(r"\s+", "", value)
    if tokens in {"∞", "+∞", "-∞"}:
        return -sp.oo if tokens.startswith("-") else sp.oo
    return expression(value)


def primitive_of(integrand, x):
    primitive = sp.integrate(integrand, x)
    if primitive.has(sp.Piecewise, sp.Integral, sp.RootSum):
        primitive = sp.integrate(integrand, x, manual=True)
    if primitive.has(sp.Integral, sp.Piecewise, sp.I) or sp.simplify(sp.diff(primitive, x) - integrand) != 0:
        return None
    return primitive


def definite_integral(integrand, x, lower, upper):
    a, b = real_bound(lower), real_bound(upper)
    if not (a < b) == True:
        return None
    interval = sp.Interval.open(a, b)
    if interval.is_subset(continuous_domain(integrand, x, interval)) is not True:
        return None
    primitive = primitive_of(integrand, x)
    if primitive is None:
        return None
    ends = (sp.limit(primitive, x, a, dir="+"), sp.limit(primitive, x, b, dir="-"))
    if all(end.is_finite is True and end.is_real is not False for end in ends):
        return sp.simplify(ends[1] - ends[0])
    if any(end in (sp.oo, -sp.oo) for end in ends):
        return sp.oo
    return None


def integrate(text: str) -> list[str] | None:
    instruction, *integrals = text.split("∫")
    if re.search(r"\bdo not evaluate\b", instruction, re.I):
        return None
    if not re.search(r"\b(?:evaluate|calculate|integrate|integrals?|find what value)\b", instruction, re.I):
        return None
    parsed = [integral_data(segment) for segment in integrals]
    if not parsed or any(not item for item in parsed):
        return None
    if len(parsed) > 1:
        if all(item[:4] == parsed[0][:4] for item in parsed[1:]):
            parsed = [parsed[-1]]
        elif "Evaluate the indefinite integrals" in instruction:
            results = [integrate("Evaluate ∫" + segment) for segment in integrals]
            return [result[0] for result in results] if all(result and len(result) == 1 for result in results) else None
        else:
            return None
    integrand, x, lower, upper, tail = parsed[0]
    if lower is not None:
        c = VARIABLES["c"]
        if integrand.free_symbols == {x, c} and "converges" in tail:
            constants = sp.solve(sp.limit(x * integrand, x, sp.oo), c)
            if len(constants) != 1:
                return None
            result = definite_integral(integrand.subs(c, constants[0]), x, lower, upper)
            return [webwork(constants[0]), webwork(result)] if result is not None and result.is_finite else None
        if integrand.free_symbols == {x, c} and (eq := re.match(r"\s*=\s*([^?]+)\?", tail)):
            base = definite_integral(integrand.subs(c, 1), x, lower, upper)
            return [webwork(expression(eq[1]) / base)] if base is not None and base.is_finite and base != 0 else None
        if integrand.free_symbols - {x}:
            return None
        result = definite_integral(integrand, x, lower, upper)
        if result is None:
            return None
        if result == sp.oo:
            label = re.search(r'(?:enter|answer as)\s+["\']?(divergent|diverges|div|DNC)\b', instruction)
            return [label[1]] if label else None
        return [webwork(result)]
    if integrand.free_symbols - {x}:
        return None
    primitive = primitive_of(integrand, x)
    if primitive is None:
        return None
    primitive = primitive.replace(
        lambda node: node.func == sp.log and node.args[0].is_positive is not True,
        lambda node: sp.log(sp.Abs(node.args[0])),
    )
    answer = webwork(primitive)
    if not re.match(r"\s*[.,]?\s*(?:Answer\s*[:=]|=)\s*\+\s*C\b", tail, re.I):
        answer += "+C"
    if "decomposes into the form:" not in tail:
        return [answer]
    parts = re.search(r"decomposes into the form:\s*(.+?)\s+Compute the coefficients:\s*a\s*=\s*b\s*=\s*c\s*=\s*d\s*=", tail)
    if not parts:
        return None
    coeffs = [VARIABLES[c] for c in "abcd"]
    numerator = sp.together(expression(parts[1]) - integrand).as_numer_denom()[0]
    solutions = sp.solve(sp.Poly(numerator, x).all_coeffs(), coeffs, dict=True)
    if len(solutions) != 1 or set(solutions[0]) != set(coeffs):
        return None
    values = solutions[0]
    return [*(webwork(values[c]) for c in coeffs), answer]


def limit(text: str) -> list[str] | None:
    match = re.search(r"\blim_\(([xyzt])→([^()]+)\)\s*(.+?)(?:\s+Answer:|$)", text)
    if not match or "evaluate" not in text.lower():
        return None
    var, point, src = match.groups()
    x = VARIABLES[var]
    value = expression(src.rstrip(". "))
    point = real_bound(point)
    right = sp.limit(value, x, point, dir="+")
    left = sp.limit(value, x, point, dir="-") if point.is_finite else right
    if right != left:
        return ["DNE"]
    if right in (sp.oo, -sp.oo):
        return ["INF" if right == sp.oo else "NINF"]
    return [webwork(right)] if right.is_finite else None


def limit_form(form: str) -> str:
    form = re.sub(r"\s+", "", form.strip("[] ")).replace("⋅", "*").replace("∗", "*")
    if fraction := re.fullmatch(r"\((.+)\)/\((.+)\)", form):
        op, a, b = "/", *fraction.groups()
    elif power := re.fullmatch(r"([^()]+)\^\((.+)\)", form):
        op, a, b = "^", *power.groups()
    elif binary := re.fullmatch(r"(-?[0-9∞]+)([+*-])(-?[0-9∞]+)", form):
        a, op, b = binary.groups()
    else:
        raise ValueError("unknown limit form")
    left, right = map(real_bound, (a, b))
    if op == "/":
        if left == right == 0 or (abs(left) == abs(right) == sp.oo):
            return "IND"
        if right == 0:
            return "DNE"
        result = left / right
    elif op == "^":
        if ((left in (0, sp.oo) and right == 0) or (left == 1 and abs(right) == sp.oo)):
            return "IND"
        if left == 0 and right < 0:
            return "INF"
        if left.is_finite and left.is_positive and abs(right) == sp.oo:
            return "INF" if (left > 1) == (right == sp.oo) else "0"
        result = left**right
    else:
        result = {"+": lambda: left + right, "-": lambda: left - right, "*": lambda: left * right}[op]()
    if result == sp.oo:
        return "INF"
    if result == -sp.oo:
        return "NINF"
    return webwork(result) if result.is_finite else "IND"


def indeterminate_forms(question):
    text, math = question["question_text"], question.get("math", [])
    count = len(question["fields"])
    if "Which of the following limits are indeterminate forms?" not in text or len(math) < count:
        return None
    if text.startswith("Given that") and math:
        premises = dict(re.findall(r"([a-z]\(x\))\s*=\s*([0-9∞]+)", math[0]))
        if not premises:
            return None
        def normal(form):
            src = re.sub(r"^lim_\([^)]*\)\s*", "", form).rstrip(" =")
            for call, value in premises.items():
                src = src.replace(call, value)
            return src
        return [limit_form(normal(form)) for form in math[-count:]]
    if text.startswith("Which of the following limits") and "For example" in text:
        return [limit_form(form) for form in math[-count:]]
    return None


def integration_methods(question):
    if "indicate whether integration by substitution or integration by parts" not in question["question_text"]:
        return None
    from sympy.integrals.manualintegrate import AlternativeRule, PartsRule, URule, integral_steps

    answers = []
    formulas = [src[1:] for src in question.get("math", []) if src.startswith("∫")]
    if len(formulas) != len(question["fields"]):
        return None
    for formula, field in zip(formulas, question["fields"]):
        integrand, x, _, _, _ = integral_data(formula)
        rule = integral_steps(integrand, x)
        alternatives = rule.alternatives if isinstance(rule, AlternativeRule) else [rule]
        if any(isinstance(step, URule) for step in alternatives):
            label = "substitution"
        elif any(isinstance(step, PartsRule) for step in alternatives):
            label = "integration by parts"
        else:
            return None
        selected = next((option for option, text in field.get("option_labels", {}).items()
                         if text.partition(". ")[-1].strip() == label), None)
        if selected is None:
            return None
        answers.append(selected)
    return answers


def derivative(text: str) -> list[str] | None:
    match = re.fullmatch(r"Find the derivative of f\(([xyzt])\)\s*=\s*(.+?)(?: at \1\s*=\s*(.+?))?\.?\s*(?:Enter a number\.)?", text, re.I)
    if not match:
        return None
    variable, source, point = match.groups()
    x = VARIABLES[variable]
    term = expression(source)
    if term.free_symbols - {x}:
        return None
    answer = sp.diff(term, x)
    if point is not None:
        at = expression(point)
        if at.is_number is not True:
            return None
        answer = answer.subs(x, at)
        if answer.is_finite is not True:
            return None
    return [webwork(answer)]


def separable_ode(text: str) -> list[str] | None:
    match = ODE_PROMPT.search(text)
    if not match:
        return None
    equation = match[1]
    notation = DIFFERENTIAL.search(equation)
    if not notation or equation.count("=") != 1:
        return None
    variable = notation[1]
    x, y, slope = (VARIABLES[v] for v in "xyq")
    left, right = DIFFERENTIAL.sub(" q ", equation).replace(variable, "y").split("=")
    rates = sp.solve(expression(left) - expression(right), slope)
    if len(rates) != 1 or rates[0].has(slope):
        return None
    rate = rates[0]
    factors = sp.separatevars(rate, symbols=(x, y), dict=True)
    if not factors or factors[y] == 0:
        return None
    y_integral = sp.integrate(1 / factors[y], y)
    x_integral = sp.integrate(factors["coeff"] * factors[x], x)
    if any(v.has(sp.Integral, sp.Piecewise, sp.I) for v in (y_integral, x_integral)):
        return None

    tail = text[match.end():]
    initial = (re.search(rf"{variable}\(([^()]+)\)\s*=\s*([^.;]+)", tail)
               or re.search(r"point\s*\(([^(),]+),\s*([^(),]+)\)", tail))
    log_form = re.search(r"express your answer as\s+ln[⁡ ]*y\s*=", tail, re.I)
    if initial:
        x0, y0 = map(expression, initial.groups())
        if not (x0.is_number and y0.is_number):
            return None
        constant = y_integral.subs(y, y0) - x_integral.subs(x, x0)
    elif re.search(r"\buse C\b", tail, re.I):
        constant = sp.Symbol("C", real=True)
    else:
        return None

    output = sp.Symbol("u", real=True) if log_form else y
    lhs = y_integral.subs(y, sp.exp(output)) if log_form else y_integral
    solutions = sp.solve(lhs - x_integral - constant, output)
    for candidate in solutions:
        actual = sp.exp(candidate) if log_form else candidate
        if initial and sp.simplify(actual.subs(x, x0) - y0) != 0:
            continue
        if not initial and len(solutions) != 1:
            return None
        if (not candidate.has(sp.I, sp.Piecewise, sp.zoo, sp.nan)
                and sp.simplify(sp.diff(actual, x) - rate.subs(y, actual)) == 0):
            return [webwork(candidate)]
    return None


class LocalMathSolver:
    review_only = True

    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None:
        from .applied_math import solve_applied
        from .differential_math import solve_differential
        from .graph_math import solve_graph
        from .series_math import solve_series

        fields = question["fields"]
        if angle or not fields:
            return None
        text = question["question_text"]
        symbolic = [lambda: integrate(text), lambda: integration_methods(question)] if "∫" in text else [
            lambda: indeterminate_forms(question), lambda: derivative(text), lambda: separable_ode(text),
        ]
        for solve in [lambda: solve_graph(question), *symbolic, lambda: solve_series(question), lambda: solve_differential(question),
                      lambda: solve_applied(question), lambda: limit(text)]:
            try:
                answers = solve()
            except (ValueError, TypeError, SyntaxError, NameError, IndexError, NotImplementedError, ZeroDivisionError,
                    AttributeError, StopIteration, sp.PolynomialError):
                continue
            if not answers or len(answers) != len(fields):
                continue
            if any(
                (field["kind"] == "checkbox" and (not isinstance(answer, list) or not set(answer) <= set(field["options"])))
                or (field["kind"] in {"radio", "select"} and answer not in field["options"])
                for field, answer in zip(fields, answers)
            ):
                continue
            return {"answers": dict(zip((f["name"] for f in fields), answers)), "model": "sympy"}
        return None
