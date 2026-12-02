"""Sequence and series rules for structured calculus prompts."""
from __future__ import annotations

import re

import sympy as sp

from .local_math import VARIABLES, bound, expression as parse_expression, webwork

INDICES = {name: sp.Symbol(name, integer=True, positive=True) for name in "nkN"}
n, k, N = (INDICES[v] for v in "nkN")
x = VARIABLES["x"]


def expression(source):
    return parse_expression(source, INDICES)


def numeric(value, positive="inf", negative="-inf", unknown="DNE"):
    if value == sp.oo:
        return positive
    if value == -sp.oo:
        return negative
    if value.is_finite is True:
        return webwork(value)
    return unknown


def series_terms(math):
    """Yield (index, lower bound, summand) from complete infinite sums."""
    for formula in math:
        for raw in formula.split("∑")[1:]:
            if not raw.startswith("_("):
                continue
            lower, tail = bound(raw, "_")
            upper, term = bound(tail, "^")
            if upper != "∞" or not (start := re.fullmatch(r"([nk])\s*=\s*(\d+)", lower)):
                continue
            try:
                value = expression(term.split("=")[0].strip().rstrip("., "))
            except (ValueError, TypeError, SyntaxError, NameError, IndexError):
                continue
            yield INDICES[start[1]], int(start[2]), value


def ratio(term, index):
    return sp.factor(sp.simplify(term.subs(index, index + 1) / term))


def convergence(term, index, start):
    try:
        result = sp.Sum(term, (index, start, sp.oo)).is_convergent()
        if result in (sp.S.true, sp.S.false):
            return bool(result)
    except (ValueError, NotImplementedError, TypeError):
        pass
    magnitude = sp.limit(sp.Abs(ratio(term, index)), index, sp.oo)
    if (magnitude < 1) == True:
        return True
    if (magnitude > 1) == True:
        return False
    return None


def interval_string(lower, upper, left, right):
    return f"{'[' if left else '('}{webwork(lower)},{webwork(upper)}{']' if right else ')'}"


def series_interval(index, start, term):
    quotient = sp.simplify(ratio(term, index))
    limit_ratio = sp.limit(quotient, index, sp.oo)
    if not limit_ratio.has(x):
        return None
    interior = sp.solve_univariate_inequality(sp.Abs(limit_ratio) < 1, x, relational=False)
    if not isinstance(interior, sp.Interval) or not (interior.start.is_finite and interior.end.is_finite):
        return None
    lower, upper = interior.start, interior.end
    return lower, upper, convergence(term.subs(x, lower), index, start), convergence(term.subs(x, upper), index, start)


def integrate_choice(text, math, fields):
    if len(fields) != 1 or fields[0]["kind"] != "radio":
        return None
    if not re.search(r"^The improper integral ∫_\(\s*-\s*∞\)\^\(∞\)xdx is", text):
        return None
    options = re.findall(r"([A-Z])\.\s+(.+?)(?=\s+[A-Z]\.\s+|$)", text)
    for label, description in options:
        if description.startswith("divergent since both integrals"):
            return [label]
    return None


def sequence_questions(text, math):
    if "Find the limit of the sequence" in text:
        source = next((m.split("=", 1)[1] for m in math if m.startswith("a_(n) =")), "")
        if source:
            return [numeric(sp.limit(expression(source.rstrip(".")), n, sp.oo))]
    if text.startswith("Determine whether the sequence") and "lim_(n→∞)" in text:
        source = next((m.split("lim_(n→∞)", 1)[1] for m in math if m.startswith("lim_(n→∞)")), "")
        if not source:
            return None
        value = expression(source)
        if value.has((-1)**n):
            magnitude = sp.limit(value / ((-1)**n), n, sp.oo)
            return ["0" if magnitude == 0 else "div"]
        return [numeric(sp.limit(value, n, sp.oo), unknown="div")]
    return None


def taylor_questions(text, math):
    if text.startswith("Write out the first four terms of the Maclaurin series"):
        derivatives = re.findall(r"(?:f|f\^\([′″‴]\))\(0\)\s*=\s*([+\-\s]*\d+)", text)
        if len(derivatives) == 4:
            return [webwork(sum(expression(v) * x**i / sp.factorial(i) for i, v in enumerate(derivatives)))]
    if (request := re.search(r"Find the first (\d+) nonzero terms in the series", text)) and "Maclaurin" in text:
        formula = next((m.split("=", 1)[1] for m in math if m.startswith("f(x) =")), "")
        if formula and (count := int(request[1])) <= 8:
            polynomial = expression(formula).series(x, 0, 2 * count + 3).removeO()
            terms = sorted(sp.Poly(polynomial, x).terms(), key=lambda term: term[0])
            if len(terms) >= count:
                return [webwork(sum(coef * x**i for (i,), coef in terms[:count]))]
    if text.startswith("Use sigma notation to write the Maclaurin series"):
        formula = next((m for m in math if m.startswith("e^")), "")
        if formula:
            linear = expression(formula).args[0]
            if linear == linear.coeff(x) * x:
                return [webwork((linear**k) / sp.factorial(k))]
    return None


def sums_and_partial_sums(text, math, sums):
    if not sums:
        return None
    index, start, term = sums[0]
    if "compute the partial sums:" in text:
        ends = re.findall(r"s_\((\d+)\)\s*=", text)
        if ends and all(start <= int(end) <= 100 for end in ends):
            return [webwork(sum(term.subs(index, i) for i in range(start, int(end) + 1))) for end in ends]
    if "find the sum" in text.lower() and "partial sums" in text and "telescoping" in text and term.func == sp.log:
        factors = sp.factor(term.args[0])
        a = sp.Wild("a", exclude=[index])
        if (m := factors.match((index + a) / index)) and m[a] == 1:
            partial = sp.log((N + 1) / start)
            return [webwork(partial), numeric(sp.limit(partial, N, sp.oo))]
    if text.startswith(("Determine the sum of the following series.", "Use the formula for the sum of a geometric series")):
        result = sp.summation(term, (index, start, sp.oo))
        if result.is_finite:
            return [webwork(result)]
        if result in (sp.oo, -sp.oo) and "DIV" in text:
            return ["DIV"]
    return None


def power_series(text, math, sums):
    if text.startswith("Represent the function") and "radius of convergence" in text:
        formula = math[0]
        fn = expression(formula)
        num, den = sp.cancel(fn).as_numer_denom()
        if not num.has(x) and sp.degree(den, x) == 1 and den.subs(x, 0) != 0:
            radius = sp.Abs(den.subs(x, 0) / den.coeff(x))
            indices = re.findall(r"c_\((\d+)\)\s*=", text)
            values = [webwork(sp.diff(fn, x, int(i)).subs(x, 0) / sp.factorial(int(i))) for i in indices]
            return values + [webwork(radius)]
    if text.startswith("If y = ∑") and "then y^(′) =" in text and sums:
        return [webwork(sp.diff(sums[0][2], x))]
    power_prompt = ("interval of convergence" in text or "values of x such that the given series would converge" in text)
    if not power_prompt or not sums:
        return None
    limits = series_interval(*sums[0])
    if limits is None or None in limits:
        return None
    lower, upper, left, right = limits
    if "left end included" in text:
        return [webwork(lower), "Y" if left else "N", webwork(upper), "Y" if right else "N"]
    return [interval_string(lower, upper, left, right)]


def series_tests(text, sums, fields):
    if not sums:
        return None
    if "apply the divergence test" in text:
        answers = []
        for index, _, term in sums:
            value = sp.limit(term, index, sp.oo)
            answers += [numeric(value), "inconclusive" if value == 0 else "diverges",
                        "= 0" if value == 0 else "= L ≠ 0" if value.is_finite else "does not exist"]
        return answers
    if "Identify whether it is a geometric series or a p-series" in text:
        answers = []
        for index, start, term in sums:
            r = ratio(term, index)
            if r.is_number:
                converges = sp.Abs(r) < 1
                total = webwork(term.subs(index, start) / (1 - r)) if converges else "NA"
                answers += ["geometric series", "r =", webwork(r), "converges" if converges else "diverges",
                            "|r| < 1" if converges else "|r| >= 1", total]
            else:
                p = -term.as_powers_dict().get(index, sp.S.Zero)
                if term != index**(-p):
                    return None
                answers += ["p-series", "p =", webwork(p), "converges" if p > 1 else "diverges",
                            "p > 1" if p > 1 else "p <= 1", "NA"]
        return answers
    if text.startswith(("Use any method to determine", "Determine whether the following alternating series")):
        results = [convergence(term, index, start) for index, start, term in sums]
        if all(result is not None for result in results):
            return ["Converges" if result else "Diverges" for result in results]
    if "Carefully determine the convergence of the series" in text:
        answers = []
        for index, start, term in sums:
            absolute = convergence(sp.Abs(term), index, start)
            ordinary = convergence(term, index, start)
            if absolute is None or ordinary is None:
                return None
            answers.append("A" if absolute else "B" if ordinary else "C")
        return answers
    if "Part 3 Using the alternating series test" in text and len(fields) == 6:
        index, start, term = sums[0]
        size = sp.simplify(sp.Abs(term))
        if size == 1 / index and start >= 1 and sp.simplify(term / size).has((-1)**index):
            choices = fields[1].get("option_labels", {})
            use_alternating = next((value for value, label in choices.items()
                                    if label.startswith("We should now use the alternating series test")), None)
            if use_alternating is not None:
                return ["Diverges.", use_alternating, "true", "0", "Converges.", "Converges conditionally."]
    if text.startswith("Use the root test") and len(sums) == 1:
        index, _, term = sums[0]
        root = sp.powdenest(sp.Abs(term)**(1 / index), force=True)
        value = sp.limit(root, index, sp.oo)
        if value.is_number:
            relation = "less than 1" if value < 1 else "greater than 1" if value > 1 else "equal to 1"
            verdict = "converges" if value < 1 else "diverges" if value > 1 else "may converge or diverge"
            return [webwork(root), numeric(value), relation, verdict]
    return None


def solve_series(question):
    text = question["question_text"]
    math = question.get("math", [])
    fields = question["fields"]
    result = (sequence_questions(text, math) or sequence_patterns(text, math)
              or taylor_questions(text, math) or integrate_choice(text, math, fields) or series_concepts(text))
    if result:
        return result
    sums = list(series_terms(math))
    return (power_series(text, math, sums)
            or series_tests(text, sums, fields)
            or sums_and_partial_sums(text, math, sums)
            or multi_part_sums(text, math, sums)
            or geometric_patterns(text, math, sums)
            or taylor_values(text, math, sums))


def listed_terms(formula):
    formula = re.split(r"(?:⋯|…|\.\.\.)", formula, maxsplit=1)[0]
    chunks, start, depth = [], 0, 0
    for i, char in enumerate(formula):
        if i > start and depth == 0 and char in "+-":
            chunks.append(formula[start:i])
            start = i
        depth += (char == "(") - (char == ")")
    if formula[start:].strip().strip("+-").strip():
        chunks.append(formula[start:])
    return [expression(chunk) for chunk in chunks]


def known_general_term(terms):
    if len(terms) < 4 or not terms[0]:
        return None
    r = sp.cancel(terms[1] / terms[0])
    if all(sp.simplify(b - r * a) == 0 for a, b in zip(terms, terms[1:])):
        return terms[0] * r**(n - 1)
    complements = [1 - value for value in terms]
    if complements[0] and all(complements[i] == complements[0]**(i + 1) for i in range(len(terms))):
        return 1 - complements[0]**n
    return None


def infer_sequence(terms):
    if len(terms) < 4:
        return None
    simple = known_general_term(terms)
    if simple is not None:
        return simple
    for base in (sp.pi,):
        scaled = [sp.simplify(term * base**sp.Rational(1, i)) for i, term in enumerate(terms, 1)]
        if scaled == [(i - 1)**2 for i in range(1, len(terms) + 1)]:
            return (n - 1)**2 / base**(1 / n)
    if len(terms) >= 5 and all(term.is_Rational for term in terms):
        for degree in (1, 2):
            points = list(enumerate(terms, 1))
            result = sp.rational_interpolate(points[:degree + 3], degree, n)
            if all(result.subs(n, i) == term for i, term in points):
                return sp.factor(result)
    return None


def sequence_patterns(text, math):
    if text.startswith("Sequences:"):
        listed = next((m for m in math if m.endswith("…") and m.startswith("(")), "")
        targets = [m.split("=", 1)[1] for m in math if m.startswith("a_(n) = ")][-3:]
        explicit = next((m.split("=", 1)[1] for m in math if m == "a_(n) = n^(n)"), "")
        seed = next((m for m in math if m.startswith("a_(1) = a_(2) =")), "")
        if listed and explicit and seed and len(targets) == 3:
            terms = [expression(piece) for piece in listed.split(",")[:-1]]
            result = infer_sequence(terms)
            if result is not None:
                fn = expression(explicit)
                return [webwork(result), *(webwork(fn.subs(n, i)) for i in range(1, 4)),
                        *(webwork(sp.fibonacci(i)) for i in range(3, 6)),
                        *(numeric(sp.limit(expression(term), n, sp.oo), "D", "D", "D") for term in targets)]
    if text.startswith("In each part, find a formula for the general term"):
        patterns = [m for m in math if m.endswith("...") and "," in m]
        values = []
        for pattern in patterns:
            normalized = re.sub(r"root\((\d+),\s*π\)", r"(pi^(1/\1))", pattern)
            result = infer_sequence([expression(piece) for piece in normalized.split(",")[:-1]])
            if result is None:
                return None
            values.append(webwork(result))
        return values or None
    if text.startswith("Suppose a_(1)") and "Find an explicit formula" in text:
        terms = [expression(part.split("=", 1)[1].rstrip(". ")) for part in math[0].split(",")]
        fn = infer_sequence(terms)
        if fn is not None:
            value = sp.limit(fn, n, sp.oo)
            if value.is_finite:
                return [webwork(fn), "convergent", webwork(value)]
    return None


def geometric_patterns(text, math, sums):
    if text.startswith("Find the sum of the following infinite series.") and not sums:
        terms = listed_terms(next((formula for formula in math if "⋯" in formula), ""))
        term = known_general_term(terms)
        if term is not None:
            r = ratio(term, n)
            return [webwork(terms[0] / (1 - r)) if sp.Abs(r) < 1 else "D"]
    if text.startswith("For each of the following, decide if the given series is a geometric series."):
        answers = []
        for formula in math:
            if "⋯" not in formula:
                continue
            terms = listed_terms(formula)
            r = sp.cancel(terms[1] / terms[0])
            is_geometric = all(sp.simplify(b - r * a) == 0 for a, b in zip(terms, terms[1:]))
            if not is_geometric:
                answers.extend(["B", "na", "na", "na"])
            else:
                total = "na" if r.is_number and sp.Abs(r) >= 1 else webwork(terms[0] / (1 - r))
                answers.extend(["A", webwork(terms[0]), webwork(r), total])
        return answers or None
    if text.startswith("Consider the following geometric series.") and sums:
        index, start, term = sums[0]
        r = ratio(term, index)
        limits = series_interval(index, start, term)
        if limits and None not in limits:
            return [webwork(r), interval_string(*limits), webwork(term.subs(index, start) / (1 - r))]
    if text.startswith("Solve for x : ∑") and sums:
        index, start, term = sums[0]
        target = next((m.rsplit("=", 1)[1] for m in math if m.startswith("∑") and m.count("=") == 2), "")
        if target:
            r = ratio(term, index)
            roots = sp.solve(term.subs(index, start) / (1 - r) - expression(target), x)
            roots = [root for root in roots if root.is_real and sp.Abs(r.subs(x, root)) < 1]
            if len(roots) == 1:
                return [webwork(roots[0])]
    if text.startswith("Write the infinite series using sigma notation."):
        formula = next((m for m in math if "⋯" in m), "")
        raw = re.findall(r"\((\d+)\)/\((\d+)\)", formula)
        first = re.match(r"\d+", formula)
        if first and len(raw) >= 3:
            nums = [int(first[0])] + [int(num) for num, _ in raw]
            base = int(raw[0][1])
            step = nums[1] - nums[0]
            if all(int(den) == base**i and int(num) == nums[0] + i * step for i, (num, den) in enumerate(raw, 1)):
                return ["inf", "0", webwork((nums[0] + step * n) / base**n)]
    if "Tortoise are setting up for a race" in text:
        speeds = re.findall(r"can run up to (\d+) m/s", text)
        distance = re.search(r"begin the race a full (\d+) meters ahead", text)
        if len(speeds) == 2 and distance:
            fast, slow = map(sp.Integer, speeds)
            if fast > slow > 0:
                first, r = sp.Integer(distance[1]) / fast, slow / fast
                return [webwork(value) for value in (first, first * slow, first * r, first * r**(n - 1),
                                                     first, r, first / (1 - r))]
    if "first four values are given" in text and "geometric series in sigma notation" in text:
        dose = re.search(r"(\d+) mg dose each day", text)
        retains = re.search(r"(\d+)% of the drug remains", text)
        if dose and retains:
            qty, r = sp.Integer(dose[1]), sp.Rational(retains[1], 100)
            if 0 < r < 1:
                return [webwork(value) for value in (qty * r * (1 - r**5) / (1 - r), qty * r**n, qty * r / (1 - r))]
    return None


def lettered_options(text):
    return re.findall(r"([A-Z])\.\s+(.+?)(?=\s+[A-Z]\.\s+|$)", text)


def series_concepts(text):
    if not (text.startswith("Let {a_(n)} be a sequence") and "what can be concluded?" in text):
        return None
    premise, _, options = text.partition("what can be concluded?")
    if re.search(r"Given that (?:∑_\(.*?a_\(n\) converges|lim_\(N→∞\)s_\(N\) = S)", premise):
        facts = {"term zero", "sum converges", "partial converges"}
    elif re.search(r"Given that (?:∑_\(.*?a_\(n\) diverges|s_\(N\) diverges)", premise):
        facts = {"sum diverges", "partial diverges", "term unknown"}
    elif "Given that lim_(n→∞)a_(n) = L for some L ≠ 0" in premise or "{a_(n)} diverges," in premise:
        facts = {"sum diverges", "partial diverges"}
    elif "Given that lim_(n→∞)a_(n) = 0" in premise or "{a_(n)} converges (without specifying" in premise:
        facts = {"sum unknown", "partial unknown"}
    else:
        return None
    answers = []
    for label, statement in lettered_options(options):
        if "Nothing can be concluded about" in statement:
            if "∑" in statement:
                key = "sum unknown"
            else:
                key = "partial unknown" if "s_(N)" in statement else "term unknown"
        elif statement.startswith("∑"):
            if "diverges" in statement:
                key = "sum diverges"
            else:
                key = "sum converges"
        elif statement.startswith(("s_(N)", "lim_(N→∞)s_(N)")):
            key = "partial diverges" if "diverges" in statement else "partial converges"
        elif statement.startswith("lim_(n→∞)a_(n) = 0"):
            key = "term zero"
        else:
            continue
        if key in facts:
            answers.append(label)
    return [answers] if answers else None


def multi_part_sums(text, math, sums):
    if text.startswith("Let S = ∑") and "such that S_(N) =" in text:
        source = next((m.split("=", 1)[1] for m in math if m.startswith("S_(N) = ")), "")
        intervals = re.findall(r"∑_\(n\s*=\s*(\d+)\)\^\((\d+)\)a_\(n\)", text)
        nth = re.search(r"What is the value of a_\((\d+)\)", text)
        if source and len(intervals) >= 2 and nth:
            partial = expression(source)
            term = partial - partial.subs(N, N - 1)
            values = [partial.subs(N, int(end)) - (partial.subs(N, int(start) - 1) if start != "1" else 0)
                      for start, end in intervals[:2]]
            return [*(webwork(value) for value in values), webwork(term.subs(N, int(nth[1]))),
                    webwork(term.subs(N, n)), webwork(sp.limit(partial, N, sp.oo))]
    if not sums:
        return None
    index, start, term = sums[0]
    if text.startswith("Consider the series") and "Select all true statements" in text:
        opts = lettered_options(text)
        r = ratio(term, index)
        s = sp.summation(term, (index, start, N))
        if s.has(sp.Sum, sp.Piecewise):
            return None
        value = sp.limit(s, N, sp.oo)
        if r.is_number and "general formula for the n th partial sum" in text and value.is_finite:
            answers = [label for label, desc in opts if desc.rstrip(".") in {
                "The series is a geometric series", "The series converges",
            }]
            f = webwork(s.subs(N, n))
            return [f, f, webwork(value), answers] if answers else None
        if "first five terms" in text and value.is_finite:
            base = sp.apart(term, index)
            pieces = base.as_ordered_terms()
            if len(pieces) != 2:
                return None
            a, b = pieces
            if not any(sp.factor(a + b.subs(index, index + shift)) == 0 for shift in (-1, 1)):
                return None
            answers = []
            for label, desc in opts:
                desc = desc.rstrip(". ")
                if desc.startswith("The series converges to"):
                    true = expression(desc.rsplit(" ", 1)[1]) == value
                elif desc.startswith("The sequence {a_(n)} converges to"):
                    true = expression(desc.rsplit(" ", 1)[1]) == sp.limit(term, index, sp.oo)
                else:
                    true = desc.startswith(("The series is a telescoping series", "Most of the terms"))
                if true:
                    answers.append(label)
            terms = ",".join(webwork(term.subs(index, i)) for i in range(start, start + 5))
            partials = ",".join(webwork(s.subs(N, i)) for i in range(start, start + 5))
            return [webwork(term), terms, partials, webwork(s), webwork(s), webwork(value), answers]
    if text.startswith("Use the limit comparison test") and "fully simplified fraction" in text:
        leading = term.subs(index, 1 / x).as_leading_term(x)
        p = leading.as_powers_dict().get(x)
        if p is None:
            return None
        quotient = sp.cancel(term * index**p)
        numerator, denominator = quotient.as_numer_denom()
        value = sp.limit(quotient, index, sp.oo)
        if value.is_positive and value.is_finite:
            return [webwork(numerator), webwork(denominator), webwork(value), "Converges" if p > 1 else "Diverges"]
    return None


def taylor_values(text, math, sums):
    if text.startswith("By recognizing each series below"):
        values = []
        for formula in math:
            parts = formula.split("⋯")
            if len(parts) == 3:
                term = expression(parts[1].strip().lstrip("+").rstrip(" +"))
                values.append(sp.summation(term, (n, 0, sp.oo)))
        if values and all(value.is_finite for value in values):
            return [webwork(value) for value in values]
    if text.startswith("Match the series with the right expression") and sums:
        expressions = [formula for formula in math if not formula.startswith("∑")]
        if len(expressions) != len(sums):
            return None
        options = list(map(expression, expressions))
        labels = [label for label, _ in lettered_options(text)]
        answers = []
        for index, start, term in sums:
            value = sp.summation(term, (index, start, sp.oo))
            matches = [i for i, candidate in enumerate(options) if sp.simplify(value - candidate) == 0]
            if len(matches) != 1 or len(labels) != len(options):
                return None
            answers.append(labels[matches[0]])
        return answers
    return None
