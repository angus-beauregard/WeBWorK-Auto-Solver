"""Rules for algebra, limits, and differentiation in calculus practice."""
from __future__ import annotations

import re

import sympy as sp
from sympy.calculus.util import continuous_domain

from .local_math import VARIABLES, bound, expression, real_bound, webwork

x, h, t = (VARIABLES[v] for v in "xht")


def clean_math(src):
    return src.strip().rstrip("=,. ").replace("θ", "t").replace("Δx", "h")


def split_tuple(src):
    text = src.strip().rstrip(".")
    if not (text.startswith("(") and text.endswith(")")):
        raise ValueError("expected coordinate pair")
    a, b = text[1:-1].split(",", 1)
    return expression(a), expression(b)


def definition(math, function="f", variable="x"):
    for formula in math:
        if m := re.fullmatch(rf"{function}\({variable}\)\s*=\s*(.+)", clean_math(formula)):
            return expression(m[1])
    return None


def tangent(fn, variable, point):
    return sp.expand(fn.subs(variable, point) + sp.diff(fn, variable).subs(variable, point) * (variable - point))


def real_limit(value, variable, point, side=""):
    if point.is_finite:
        try:
            domain = continuous_domain(value, variable, sp.S.Reals)
        except (ValueError, NotImplementedError):
            domain = sp.S.Reals
        directions = (side,) if side else ("-", "+")
        values = []
        for direction in directions:
            interval = sp.Interval.open(-sp.oo, point) if direction == "-" else sp.Interval.open(point, sp.oo)
            try:
                unavailable = domain.intersect(interval).closure.contains(point) == sp.S.false
            except NotImplementedError:
                unavailable = False
            if unavailable:
                values.append(sp.nan)
            else:
                values.append(sp.limit(value, variable, point, dir=direction))
        if len(values) > 1 and values[0] != values[1]:
            return sp.nan
        return values[0]
    return sp.limit(value, variable, point)


def limit_notation(formula):
    normalized = clean_math(formula)
    spec, source = bound(normalized[3:], "_")
    symbol, point = spec.split("→", 1)
    direction = re.search(r"\^\(\s*([+-])\s*\)$", point)
    return VARIABLES[symbol.strip()], real_bound(point[:direction.start()] if direction else point), (
        direction[1] if direction else ""), source


def format_limit(value, text):
    if value == sp.oo or value == -sp.oo:
        token = "INF"
        if "enter INFINITY" in text:
            token = "INFINITY"
        elif 'Enter I for' in text:
            token = "I"
        elif "Enter inf for" in text:
            token = "inf"
        if value == -sp.oo and "NINF" in text:
            return "NINF"
        return token if value == sp.oo else "-" + token
    if value.is_finite is not True or value.is_real is False or isinstance(value, sp.AccumBounds):
        return "DNE"
    return webwork(value)


def calculus_limits(text, math, count):
    if "long run behavior" in text:
        values = []
        for approach, fn in zip(math[2::2], math[3::2]):
            var, point = approach.split("⟶")
            values.append(real_limit(expression(fn.rstrip("⟶")), VARIABLES[var], real_bound(point)))
        return [format_limit(value, text) for value in values]
    if ("limit" not in text.lower() and "lim_(" not in text) or (
        "derivative" in text.lower() and not text.startswith("Find lim_")
    ):
        return None
    formulas = [formula for formula in math if formula.startswith("lim_(")]
    if not formulas:
        return None
    if text.startswith("Given that"):
        premises = {}
        queries = []
        for formula in formulas:
            var, point, side, source = limit_notation(formula)
            if match := re.fullmatch(r"([fgh]\(x\))\s*=\s*(.+)", source):
                premises[match[1]] = expression(match[2])
            else:
                queries.append((var, point, side, source))
        values = []
        for var, point, side, source in queries:
            for call, value in premises.items():
                source = source.replace(call, "(" + webwork(value) + ")")
            values.append(real_limit(expression(source.strip("[] ")), var, point, side))
        return [format_limit(value, text) for value in values]
    if len(formulas) not in {count, count - 1}:
        return None
    fn = definition(math) if any("f(x)" in formula for formula in formulas) else None
    answers = []
    if "Identifying vertical asymptotes" in text and len(formulas) == count - 1:
        parsed = definition(math)
        roots = sp.solve(sp.cancel(parsed).as_numer_denom()[1], x)
        answers.append(",".join(webwork(value) for value in sorted(roots)))
    positive_param = None
    if "in terms of the constant a" in text and any("sqrt" in formula for formula in formulas):
        positive_param = sp.Symbol("a", positive=True)
    for formula in formulas:
        var, point, side, source = limit_notation(formula)
        if not source:
            return None
        value = fn if source == "f(x)" else expression(source)
        if value is None:
            return None
        if positive_param is not None:
            value = value.subs(VARIABLES["a"], positive_param)
            point = point.subs(VARIABLES["a"], positive_param)
        answers.append(format_limit(real_limit(value, var, point, side), text))
    return answers


def algebra(text, math, count):
    if text.startswith(("Solve the equation", "Solve ", "The equation", "(a) Factor the expression")):
        eq = next((re.fullmatch(r"(.+?)\s*=\s*([^=]+)", clean_math(src)) for src in math
                   if re.fullmatch(r"(.+?)\s*=\s*([^=]+)", clean_math(src))), None)
        if eq:
            lhs, rhs = (expression(part) for part in eq.groups())
            fn = lhs - rhs
            if len(fn.free_symbols) != 1:
                return None
            variable = next(iter(fn.free_symbols))
            if "[0, 2 π" in text:
                interval = sp.Interval(0, 2 * sp.pi)
                trig = sp.sin(variable)
                z = sp.Dummy("z", real=True)
                polynomial = fn.subs(trig, z)
                if fn.has(trig) and not polynomial.has(variable) and polynomial.is_polynomial(z):
                    values = sp.solveset(polynomial, z, domain=sp.Interval(-1, 1))
                    if not isinstance(values, sp.FiniteSet):
                        return None
                    roots = sp.Union(*(sp.solveset(trig - value, variable, domain=interval) for value in values))
                else:
                    roots = sp.solveset(fn, variable, domain=interval)
                if not isinstance(roots, sp.FiniteSet):
                    return None
                if "π is already included" in text:
                    roots = sp.FiniteSet(*(value / sp.pi for value in roots))
            else:
                roots = sp.solveset(fn, variable, domain=sp.S.Reals)
                if not isinstance(roots, sp.FiniteSet):
                    return None
            values = [webwork(value) for value in sorted(roots, key=float)]
            if text.startswith("(a) Factor"):
                return [webwork(sp.factor(lhs)), ",".join(values)]
            return [",".join(values)] if count == 1 else values
    if text.startswith("Simplify the rational expression"):
        return [webwork(sp.cancel(expression(clean_math(math[0]))))]
    if text.startswith("Write the following as one fraction and simplify"):
        num, den = sp.cancel(expression(clean_math(math[0]))).as_numer_denom()
        return [webwork(num), webwork(den)]
    if text.startswith("Simplify the following quantities") or "exact value of each without using a calculator" in text:
        return [webwork(expression(clean_math(src))) for src in math]
    if text.startswith("Use the Laws of logarithms"):
        a, b, c = sp.symbols("A B C")
        source, target = math[1].split("=")
        lhs = sp.expand_log(expression(source), force=True)
        pieces = re.findall(r"([ABC])ln⁡(x|\([^()]+\))", target)
        if len(pieces) == 3:
            return [webwork(lhs.coeff(sp.log(expression(argument)))) for _, argument in pieces]
    if text.startswith("Determine whether the given points"):
        fn = expression(math[0].split("=")[1])
        values = [split_tuple(src) for src in math[1:]]
        return ["Yes" if fn.subs(x, a) == b else "No" for a, b in values]
    if text.startswith("Find the value of") and "is parallel" in text:
        p1, p2, q1, q2 = (split_tuple(src) for src in math if src.startswith("("))
        unknown, = p2[1].free_symbols
        roots = sp.solve((p2[1] - p1[1]) / (p2[0] - p1[0]) - (q2[1] - q1[1]) / (q2[0] - q1[0]), unknown)
        return [webwork(roots[0])] if len(roots) == 1 else None
    return None


def functions_and_trig(text, math):
    if text.startswith("Suppose f(x) =") and "f(f(x))" in text:
        fn = definition(math)
        values = []
        for formula in math[1:]:
            arg = formula[2:-1]
            value = fn if arg == "f(x)" else expression(arg)
            values.append(webwork(fn.subs(x, value)))
        return values
    if "decompositions of f(x)" in text:
        fn = definition(math)
        choices = [expr.split("=", 1)[1] for expr in math if re.match(r"[pq]\(x\)\s*=", expr)]
        values = []
        for i, (outer, inner) in enumerate(zip(choices[::2], choices[1::2])):
            if sp.simplify(expression(outer).subs(x, expression(inner)) - fn) == 0:
                values.append(chr(ord("A") + i))
        return [values] if values else None
    if "intersects the unit circle at the point" in text:
        point = next(src for src in math if src.startswith("(") and "," in src)
        c, s = split_tuple(point)
        return [webwork(value) for value in (c, s, s / c)]
    if "quadrant" in text or "acute angle" in text:
        known = next((src for src in math if re.match(r"(?:sin|cos).+?=\s*\S", src)), "")
        if known:
            source, value = known.split("=", 1)
            value = expression(value)
            second = "second quadrant" in text
            if source.startswith("sin"):
                s, c = value, sp.sqrt(1 - value**2) * (-1 if second else 1)
            else:
                c, s = value, sp.sqrt(1 - value**2)
            values = dict(cos=c, sin=s, tan=s / c, cot=c / s, sec=1 / c, csc=1 / s)
            outputs = [src[:3] for src in math if src != known and src[:3] in values]
            return [webwork(values[name]) for name in outputs] if outputs else None
    return None


def branch_data(formula):
    label, raw = formula.split("= {", 1)
    name, variable = re.fullmatch(r"([fg])\(([xa])\)\s*", label).groups()
    variable = VARIABLES[variable]
    cases = []
    for clause in raw.split(";"):
        left, right = re.split(r"\s*\|\s*|\s*,\s*if\s*", clause, maxsplit=1)
        condition = re.sub(r"\s+|^if", "", right).strip(",.}")
        condition = condition.removeprefix("if")
        if condition == "otherwise":
            previous = sp.Union(*(predicate if isinstance(predicate, sp.Set) else predicate.as_set()
                                  for _, predicate in cases))
            predicate = sp.S.Reals - previous
        elif "∈" in condition:
            interval = condition.split("∈", 1)[1]
            a, b = map(real_bound, interval[1:-1].split(","))
            predicate = sp.Interval(a, b, left_open=interval[0] == "(", right_open=interval[-1] == ")")
        else:
            pieces = re.split(r"(≤|≥|<|>|=)", condition)
            sides = {"≤": sp.Le, "≥": sp.Ge, "<": sp.Lt, ">": sp.Gt, "=": sp.Eq}
            predicates = [sides[pieces[i]](expression(pieces[i - 1]), expression(pieces[i + 1]))
                          for i in range(1, len(pieces), 2)]
            predicate = sp.And(*predicates)
        cases.append((expression(left.strip(", .")), predicate))
    return name, variable, cases


def branch_at(cases, variable, point, side="", formula=False):
    for fn, predicate in cases:
        domain = predicate if isinstance(predicate, sp.Set) else predicate.as_set()
        if side:
            interval = sp.Interval.open(-sp.oo, point) if side == "-" else sp.Interval.open(point, sp.oo)
            if domain.intersect(interval).closure.contains(point) == sp.S.true:
                return fn if formula else real_limit(fn, variable, point, side)
        elif domain.contains(point) == sp.S.true:
            return fn.subs(variable, point)
    return sp.nan


def continuity_kind(cases, var, point):
    left, right = (branch_at(cases, var, point, side) for side in ("-", "+"))
    if sp.oo in (abs(left), abs(right)):
        return "infinite"
    if left.is_finite and right.is_finite and left != right:
        return "jump"
    if left == right and left.is_finite:
        return "continuous" if branch_at(cases, var, point) == left else "removable"
    return None


def match_option(field, answer):
    if field["kind"] not in {"radio", "select"}:
        return answer
    for option in field["options"]:
        label = field.get("option_labels", {}).get(option, option)
        if label.lower().strip(".") == answer.lower():
            return option
        if answer in {"removable", "infinite", "jump"} and label.lower().startswith(answer):
            return option
    return answer


def continuity(text, math, fields):
    if not ("continui" in text.lower() or "continuous" in text.lower()):
        return None
    raw = next((formula for formula in math if " = {" in formula), "")
    if not raw:
        fn = definition(math)
        if fn is None:
            return None
        domain = continuous_domain(fn, x, sp.S.Reals)
        if "discontinuous and state the type" in text:
            missing = sp.S.Reals - domain
            if isinstance(missing, sp.FiniteSet) and len(missing) == 1:
                point = next(iter(missing))
                sides = [real_limit(fn, x, point, side) for side in ("-", "+")]
                kind = "infinite" if any(abs(v) == sp.oo for v in sides) else "removable"
                return [webwork(point), match_option(fields[-1], kind)]
        if "interval" in text.lower():
            parts = domain.args if isinstance(domain, sp.Union) else [domain]
            intervals = []
            for item in parts:
                if not isinstance(item, sp.Interval):
                    return None
                a = "-inf" if item.start == -sp.oo else webwork(item.start)
                b = "inf" if item.end == sp.oo else webwork(item.end)
                intervals.append(f"{'(' if item.left_open else '['}{a},{b}{')' if item.right_open else ']'}")
            return [" U ".join(intervals)]
        return None
    _, var, cases = branch_data(raw)
    if ("value of the constant" in text or "two values" in text or "Find a value of the constant" in text) and len(cases) == 2:
        branches = []
        for fn, cond in cases:
            if isinstance(cond, sp.Interval):
                edge = cond.start if cond.end == sp.oo else cond.end
            else:
                left, right = cond.args
                edge = right if left == var else left
            branches.append((fn, edge))
        if branches[0][1] == branches[1][1]:
            point = branches[0][1]
            left, right = (fn.subs(var, point) for fn, _ in branches)
            target, = (left - right).free_symbols
            solutions = sorted(sp.solve(left - right, target))
            negative = "negative" in text
            if solutions and "greater absolute value" in text:
                answers = [max(solutions, key=abs)]
            elif solutions and "smaller absolute value" in text:
                answers = [min(solutions, key=abs)]
            elif len(solutions) > 1 and ("positive" in text or negative):
                answers = [r for r in solutions if (r < 0 if negative else r > 0)]
            else:
                answers = solutions
            return [",".join(webwork(r) for r in answers)] if answers else None
    if "Why is the following function discontinuous" in text:
        point = next((expression(src.split("=", 1)[1]) for src in math if src.startswith("x = ")), sp.S.Zero)
        if continuity_kind(cases, var, point) == "jump":
            selected = re.search(r"\(([a-z])\) lim_\(x→[^)]+\)f\(x\) does not exist", text)
            if selected:
                return [selected[1].upper()]
    if "type of discontinuity at each" in text:
        points = [expression(src.split("=", 1)[1]) for src in math if src.startswith("x = ")]
        kinds = [continuity_kind(cases, var, point) for point in points]
        if kinds and all(kinds):
            return [match_option(field, kind) for field, kind in zip(fields, kinds)]
    if "Evaluate the following expressions" in text and len(fields) == 4:
        limits = [limit_notation(src) for src in math if src.startswith("lim_(")]
        if len(limits) == 2:
            _, point, _, _ = limits[0]
            values = [branch_at(cases, var, point, side) for side in ("-", "+", "")]
            return [*(format_limit(v, text) for v in values), match_option(fields[-1], "Yes" if
                     continuity_kind(cases, var, point) == "continuous" else "No")]
    if "Show that f(x)" in text and "removable discontinuity" in text and len(fields) == 7:
        left_limit = next(src for src in math if src.startswith("lim_"))
        _, point, _, _ = limit_notation(left_limit)
        left, right = (branch_at(cases, var, point, side, formula=True) for side in ("-", "+"))
        value = branch_at(cases, var, point)
        if continuity_kind(cases, var, point) == "removable":
            return [webwork(left), webwork(left.subs(var, point)), webwork(right),
                    webwork(right.subs(var, point)), webwork(value), "not continuous", webwork(left.subs(var, point))]
    return None


def piecewise_limits(text, math):
    raw = next((formula for formula in math if " = {" in formula), "")
    if not raw:
        return None
    label, var, cases = branch_data(raw)
    if "Sketch the graph of this function and find" in text or "by calculating the limits from the left and right" in text:
        answers = []
        for formula in math:
            if not formula.startswith("lim_("):
                continue
            _, point, side, _ = limit_notation(formula)
            if not point.is_number:
                continue
            if side:
                value = branch_at(cases, var, point, side)
            else:
                left, right = (branch_at(cases, var, point, d) for d in ("-", "+"))
                value = left if left == right else sp.nan
            answers.append(format_limit(value, text))
        return answers
    if "find the following" in text.lower() and "f(g(" in text and label == "g":
        f = definition(math)
        calls = [re.fullmatch(r"([fg])\(([fg])\(([^()]+)\)\)\s*=", src) for src in math]
        outputs = []
        for call in filter(None, calls):
            outer, inner, arg = call.groups()
            value = expression(arg)
            for fn in (inner, outer):
                value = f.subs(x, value) if fn == "f" else branch_at(cases, var, value)
            outputs.append(webwork(value))
        return outputs or None
    return None


def derivative_cases(text, math, fields):
    count = len(fields)
    if count == 1 and (text.startswith(("Differentiate", "Find (dy)/(dx) when", "Let y =", "If f(x) =",
                                        "Suppose y =", "For x >")) and "horizontal" not in text):
        formulas = [src for src in math if re.match(r"(?:y|f\([a-z]\))\s*=\s*\S", src)]
        if formulas:
            head, source = formulas[0].split("=", 1)
            match = re.search(r"with respect to ([a-z])|f\(([a-z])\)", text)
            variable = VARIABLES[next((g for g in match.groups() if g), "x")] if match else x
            return [webwork(sp.simplify(sp.diff(expression(clean_math(source)), variable)))]
    if "f(x + h) - f(x) =" in text:
        source = next((src.split("=", 1)[1] for src in math if src.startswith("f(x + h) - f(x) = ") and src.rstrip()[-1] != "="), "")
        if source and count == 1:
            return [webwork(sp.limit(expression(clean_math(source)) / h, h, 0))]
        if count == 5 and "Find the following" in text:
            fn = definition(math)
            shifted = fn.subs(x, x + h)
            return [webwork(expr) for expr in (shifted, shifted - fn, sp.cancel((shifted - fn) / h), sp.diff(fn, x), sp.diff(fn, x, 2))]
    if "find f^(′)(x) using the definition" in text and count == 2:
        fn = definition(math)
        point = next(expression(src.split("=")[1]) for src in math if re.fullmatch(r"x\s*=\s*-?\s*\d+", src))
        return [webwork(sp.diff(fn, x)), webwork(tangent(fn, x, point))]
    if text.startswith("Use the definition of the derivative") and count == 2:
        fn = definition(math)
        point = next(split_tuple(src)[0] for src in math if src.startswith("(") and "," in src)
        return [webwork(sp.diff(fn, x)), webwork(tangent(fn, x, point))]
    if "using the alternate definition of derivative" in text and count == 3:
        fn = definition(math)
        calculation = next(re.fullmatch(r"f\^\(′\)\(([^()]+)\)", src) for src in math if re.fullmatch(r"f\^\(′\)\(([^()]+)\)", src))
        point = expression(calculation[1])
        return [webwork(point), webwork((fn.subs(x, t) - fn.subs(x, point)) / (t - point)),
                webwork(sp.diff(fn, x).subs(x, point))]
    if text.startswith("The tangent line to the graph") and count == 2:
        line = next(src for src in math if src.startswith("y = ") and src != "y = f(x)")
        slope = webwork(sp.diff(expression(line.split("=")[1]), x))
        return [slope, slope]
    if text.startswith("Let f(") and "the equation of the tangent line" in text and count == 1:
        point, value = re.fullmatch(r"f\(([^()]+)\)\s*=\s*(.+)", math[0]).groups()
        slope = expression(math[1].split("=")[1])
        return [webwork(sp.expand(expression(value) + slope * (x - expression(point))))]
    if text.startswith("The tangent line to y = f(x) at") and count == 2:
        a, b = map(split_tuple, [src for src in math if "," in src][:2])
        slope = (b[1] - a[1]) / (b[0] - a[0])
        return [webwork(a[1]), webwork(slope)]
    if text.startswith("For what values of x is the tangent line") and "parallel" in text:
        fn = definition(math)
        line = next(src.split("=")[1] for src in math if src.startswith("y = "))
        roots = sp.solve(sp.diff(fn - expression(line), x), x)
        return [",".join(webwork(r) for r in sorted(roots))]
    if text.startswith("Find the two x values") and "perpendicular" in text:
        formulas = [expression(src.split("=")[1]) for src in math if src.startswith("y = ")]
        roots = sp.solve(sp.diff(formulas[0], x) + 1 / sp.diff(formulas[1], x), x)
        return [webwork(root) for root in sorted(roots)]
    if "the tangent line is horizontal" in text:
        src = next(src for src in math if src.startswith("f(x) = "))
        fn = expression(src.split("=", 1)[1].split(",")[0])
        roots = sp.solveset(sp.diff(fn, x), x, domain=sp.Interval.Ropen(0, 2 * sp.pi))
        if isinstance(roots, sp.FiniteSet):
            return [",".join(webwork(root) for root in sorted(roots, key=float))]
    return None


def solve_differential(question):
    text = question["question_text"]
    math = question.get("math", [])
    fields = question["fields"]
    if not math:
        return None
    for handler in (lambda: algebra(text, math, len(fields)), lambda: functions_and_trig(text, math),
                    lambda: continuity(text, math, fields), lambda: piecewise_limits(text, math),
                    lambda: derivative_cases(text, math, fields), lambda: calculus_limits(text, math, len(fields)),
                    lambda: secants_and_velocity(text, math, len(fields)),
                    lambda: derivative_from_definition(text, math, len(fields)),
                    lambda: tangent_exercises(text, math, len(fields)),
                    lambda: derivative_with_data(text, math, len(fields))):
        try:
            result = handler()
        except (ValueError, TypeError, SyntaxError, NameError, IndexError, AttributeError, StopIteration, NotImplementedError):
            continue
        if result and len(result) == len(fields):
            return result
    return None


def secants_and_velocity(text, math, count):
    if text.startswith("The point P(") and "slope of the secant line" in text:
        anchor, ordinate = split_tuple(next(src[1:] for src in math if src.startswith("P(")))
        fn = expression(next(src.split("=", 1)[1] for src in math if src.startswith("y = ")))
        if fn.subs(x, anchor) != ordinate:
            roots = [value for value in sp.solve(fn - ordinate, x) if abs(value - anchor) < sp.Rational(1, 10**10)]
            if len(roots) != 1:
                return None
            anchor = roots[0]
        if "four decimal places" in text:
            values = re.findall(r"\(\d+\)\s*((?:\d+)?\.\d+)", text)
        else:
            values = [src.split("=", 1)[1] for src in math if src.startswith("x = ")]
        requested = [expression(value) for value in values]
        slopes = [(fn.subs(x, q) - ordinate) / (q - anchor) for q in requested]
        results = [f"{float(value):.4f}" if "four decimal places" in text else str(sp.N(value, 12))
                   for value in slopes]
        results.append(webwork(sp.diff(fn, x).subs(x, anchor)))
        if "find the equation of the tangent line" in text and len(results) == count - 1:
            results.append(webwork(tangent(fn, x, anchor)))
        return results
    if "A ball is dropped from a state of rest" in text and "Compute the average velocity" in text:
        fn = definition(math, "s", "t")
        a, b = map(expression, next(src for src in math if src.startswith("[")).strip("[]").split(","))
        delta = fn.subs(t, b) - fn.subs(t, a)
        return [webwork(delta), webwork(delta / (b - a)), webwork(sp.diff(fn, t).subs(t, a))]
    if "its height in feet after t seconds" in text and "lasting" in text:
        fn = expression(next(src.split("=")[1] for src in math if src.startswith("y =")))
        begin = expression(next(src.split("=")[1] for src in math if src.startswith("t =")))
        deltas = [expression(value) for value in re.findall(r"lasting (\d+(?:\.\d+)?) seconds", text)]
        values = [(fn.subs(t, begin + dt) - fn.subs(t, begin)) / dt for dt in deltas]
        return [webwork(value) for value in [*values, sp.diff(fn, t).subs(t, begin)]]
    if text.startswith("Approximate the limit of the function") and "four decimal places" in text:
        fn = definition(math)
        values = [expression(src) for src in math if re.fullmatch(r"[+-]?\s*0\.\d+", src)]
        return [str(sp.N(fn.subs(x, value), 12)) for value in values] + [str(sp.N(real_limit(fn, x, 0 + sp.S.Zero), 12))]
    return None


def derivative_from_definition(text, math, count):
    if text.startswith("Part 1: The derivative at a specific point") and count == 7:
        fn = definition(math)
        points = [expression(src.split("=")[1]) for src in math if re.fullmatch(r"x\s*=\s*-?\s*\d+", src)]
        a, b = points[0], points[-1]
        diff = sp.diff(fn, x)
        quotient = sp.cancel((fn.subs(x, x + h) - fn) / h)
        return [webwork(v) for v in (quotient.subs(x, a), diff.subs(x, a), quotient, diff, diff.subs(x, b))] + [
            f"({webwork(b)},{webwork(fn.subs(x, b))})", webwork(tangent(fn, x, b))]
    if "difference of cubes formula" in text and "alternate definition of derivative" in text and count == 4:
        fn = definition(math)
        a, b = t**sp.Rational(1, 3), x**sp.Rational(1, 3)
        outputs = [(fn.subs(x, t) - fn) / (t - x), a-b, a*a+a*b+b*b, sp.diff(fn, x)]
        return list(map(webwork, outputs))
    if "Assume that f(x) is everywhere continuous" in text and "tangent line" in text:
        source = next(src for src in math if src.startswith("lim_"))
        _, a, _, remaining = limit_notation(source)
        quotient, slope = remaining.split("=")
        constant = expression(quotient.split("f(x)")[1].split(")")[0])
        fn = expression(slope) * (x-a) - constant
        return [webwork(sp.expand(fn)), webwork(a), webwork(-constant)]
    if "represents" in text and ("Find f(x) and a" in text or "Find f :" in text):
        results = []
        for source in [src for src in math if src.startswith("lim_")]:
            var, _, _, quotient = limit_notation(source)
            numerator, denominator = bound("_" + quotient, "_")
            if expression(denominator.lstrip("/")) != var:
                return None
            depth = 0
            varying = ""
            for i, char in enumerate(numerator):
                if depth == 0 and char == "-" and numerator[:i].strip():
                    varying = numerator[:i]
                    break
                depth += (char == "(") - (char == ")")
            shift = re.search(rf"(\([^()]+\)/\([^()]+\)|\d+)\s*\+\s*{var}", varying)
            if not shift:
                return None
            point = expression(shift[1])
            results += [webwork(expression(varying[:shift.start()] + "x" + varying[shift.end():])), webwork(point)]
        return results or None
    if "Suppose f is a function which satisfies the properties" in text and count == 1:
        relation = next(src for src in math if src.startswith("f(x + y) = f(x) + f(y)"))
        polynomial = expression(relation.split("f(y) +", 1)[1])
        query = next(src for src in math if src.startswith("lim_(x→0)(f(x))/(x) ="))
        rate = expression(query.split("=")[1])
        return [webwork(rate + sp.diff(polynomial, VARIABLES["y"]).subs(VARIABLES["y"], 0))]
    if "not differentiable at" in text and len(math) >= 3 and count == 2:
        fn = definition(math)
        answers = []
        for source in math:
            if not source.startswith("lim_"):
                continue
            var, point, side, _ = limit_notation(source)
            answers.append(format_limit(real_limit((fn - fn.subs(x, point)) / (x-point), var, point, side), text))
        return answers
    return None


def tangent_exercises(text, math, count):
    if "An equation for the normal lines" in text and count == 8:
        fn = definition(math)
        diff = sp.diff(fn, x)
        points = list(dict.fromkeys(expression(src.split("=")[1]) for src in math if src.startswith("x = ")))
        slopes = [diff.subs(x, a) for a in points]
        lines = [tangent(fn, x, a) for a in points]
        normals = [sp.expand(fn.subs(x, a) - (x-a)/slope) for a, slope in zip(points, slopes)]
        horizontal = ",".join(webwork(root) for root in sorted(sp.solve(diff, x)))
        return [*(webwork(v) for v in (diff, *slopes, *lines, *normals)), horizontal]
    if "For what values a and b is the line" in text and count == 4:
        y = VARIABLES["y"]
        line_src = next(src for src in math if src.endswith(" = b"))
        line = sp.solve(expression(line_src.split("=")[0]) - VARIABLES["b"], y)[0]
        fn = expression(next(src.split("=")[1] for src in math if src.startswith("y = ")))
        point = expression(next(src.split("=")[1] for src in math if src.startswith("x = ")))
        m, q = sp.diff(fn, x).subs(x, point), sp.diff(line, x)
        a = sp.solve(m-q, VARIABLES["a"])[0]
        b = sp.solve(fn.subs({x: point, VARIABLES["a"]: a}) - line.subs(x, point), VARIABLES["b"])[0]
        return list(map(webwork, (m,q,a,b)))
    if "At which points" in text and "go through the point" in text and count in (9, 11):
        fn = expression(next(src.rsplit("=", 1)[1] for src in math if src.startswith("y = f(x) =")))
        a, b = split_tuple(next(src for src in math if re.fullmatch(r"\(\s*-?\s*\d+\s*,\s*-?\s*\d+\s*\)", src)))
        slope, secant = sp.diff(fn, x), (fn-b)/(x-a)
        roots = [root for root in sorted(sp.solve(slope-secant, x)) if root != a]
        points = [v for root in roots for v in (root, fn.subs(x, root))]
        lines = [tangent(fn, x, root) for root in roots] if count == 11 else []
        return list(map(webwork, (slope, fn, secant, *roots, *points, *lines)))
    if "Compute the derivative of the given function in two different ways" in text and count == 7:
        fn = definition(math, "f", "t")
        numerator, denominator = fn.as_numer_denom()
        if numerator.is_polynomial(t) and denominator.is_polynomial(t):
            diff = sp.diff(sp.cancel(fn), t)
            return list(map(webwork, (sp.diff(numerator,t), denominator, numerator, sp.diff(denominator,t),
                                      denominator**2, diff, diff)))
    return None


def derivative_with_data(text, math, count):
    from sympy.core.function import AppliedUndef

    noted = {}
    for src in math:
        for item in src.split(","):
            if m := re.fullmatch(r"([fghkFG])(?:\^\((′)\))?\(([^()]+)\)\s*=\s*([^=]+)", clean_math(item)):
                name, derivative, source, value = m.groups()
                if source.strip() != "x":
                    noted[(name.lower(), bool(derivative), expression(source))] = expression(value)
    if not noted or not any(d for _, d, _ in noted):
        return None
    functions = {name: sp.Function(name) for name, _, _ in noted}
    roots = list(dict.fromkeys(point for _, _, point in noted))
    request = re.search(r"H\((\d+)\)", text) or re.search(r"[fghkFGH]\^?\(?′?\)?\((\d+)\)", text)
    point = expression(request[1]) if request else roots[0]

    def resolve(tree):
        if isinstance(tree, sp.Subs) and isinstance(tree.expr, sp.Derivative):
            call = tree.expr.expr
            if isinstance(call, AppliedUndef):
                return noted.get((str(call.func), True, resolve(tree.point[0])), sp.nan)
        if isinstance(tree, sp.Derivative) and isinstance(tree.expr, AppliedUndef):
            call = tree.expr
            return noted.get((str(call.func), True, resolve(call.args[0])), sp.nan)
        if isinstance(tree, AppliedUndef):
            return noted.get((str(tree.func), False, resolve(tree.args[0])), sp.nan)
        if not tree.args:
            return tree
        return tree.func(*map(resolve, tree.args))

    formulas = [src.split("=", 1)[1].strip() for src in math if re.match(r"[fghH]\(x\)\s*=\s*\S", src)]
    if not formulas:
        return None
    results = []
    for i, src in enumerate(formulas):
        fn = expression(clean_math(src).lower(), functions)
        value = resolve(fn.subs(x, point))
        derivative = resolve(sp.diff(fn, x).subs(x, point))
        if count == 4 and "equation of the tangent line" in text:
            results += [webwork(derivative), webwork(sp.expand(value + derivative * (x-point)))]
        elif "H(4)" in text and "H^(′)(4)" in text:
            query = value if i in (0, 2) else derivative
            results.append("dne" if query == sp.nan else webwork(query))
        elif count == 1 or count == 2:
            results.append("dne" if derivative == sp.nan else webwork(derivative))
    return results or None
