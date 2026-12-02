from webwork_bot.local_math import LocalMathSolver
from webwork_bot.selectors import parse_problem


def solve(text, math, count=1):
    fields = [{"name": f"AnSwEr{i:04d}", "kind": "text"} for i in range(1, count + 1)]
    result = LocalMathSolver().solve({"question_text": text, "math": math, "fields": fields})
    return list(result["answers"].values()) if result else None


def test_closed_review_excludes_previous_answer_and_solution():
    problem = parse_problem("""
        <div id="problem_body">
          Evaluate the integral
          <mjx-container><math><mo>∫</mo><mi>x</mi><mi>d</mi><mi>x</mi></math></mjx-container>
          <input name="AnSwEr0001" value="old">
          <input name="MuLtIaNsWeR_AnSwEr0001_1" value="another old answer">
          <span class="mq-editable-field">Displayed old answer</span>
          <div class="knowl-output">Solution: revealed answer</div>
        </div>
    """)
    assert problem["question_text"] == "Evaluate the integral ∫xdx"
    assert problem["math"] == ["∫xdx"]
    assert len(problem["fields"]) == 2


def test_real_one_sided_limit_checks_domain():
    math = ["lim_(x→4^( - ))sqrt(4 - x)", "lim_(x→4^( + ))sqrt(4 - x)"]
    assert solve("Evaluate the following limits.", math, 2) == ["0", "DNE"]


def test_improper_integral_treats_tail_limits_separately():
    assert solve("Evaluate the improper integral and enter divergent if it diverges. ∫_(-∞)^(∞)xdx", []) == [
        "divergent"
    ]


def test_power_series_checks_endpoints():
    math = ["∑_(n = 1)^(∞)((3x)^(n))/(n)"]
    assert solve("Find the interval of convergence of this power series.", math) == ["[-1/3,1/3)"]


def test_trig_equation_returns_all_angles_in_requested_units():
    text = "Solve the following equation in the interval [0, 2 π ]. The π is already included."
    math = ["2(sin⁡(t))^(2) - sin⁡(t) - 1 = 0"]
    assert solve(text, math) == ["1/2,7/6,11/6"]


def test_related_rates_uses_given_dimensions():
    text = ("A 5 foot ladder is leaning against a wall. If the top slips down the wall at a rate of 2 ft/s, "
            "how fast is the foot moving when the top is 4 feet above the ground?")
    assert solve(text, []) == ["8/3"]
