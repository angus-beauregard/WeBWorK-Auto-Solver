"""Formula-based related-rate and optimization models."""
from __future__ import annotations

import re

import sympy as sp

from .local_math import VARIABLES, expression, webwork

x, t = (VARIABLES[v] for v in "xt")
R = sp.Symbol("R", positive=True)
number = r"([-+]?\d+(?:\.\d+)?(?:/\d+)?)"


def quantities(text, *patterns):
    matches = [re.search(pattern.replace("#", number), text) for pattern in patterns]
    if any(match is None for match in matches):
        raise ValueError("missing model quantity")
    return [expression(match[1]) for match in matches]


def angle(math):
    return next(expression(src) for src in math if "π" in src and "=" not in src)


def related_rates(text, math):
    if "ladder is leaning against a wall" in text:
        length, fall, height = quantities(text, r"# foot ladder", r"at a rate of # ft/s", r"top is # feet")
        return [height * fall / sp.sqrt(length**2 - height**2)]
    if "rocket launching pad" in text and "rises vertically" in text:
        base, velocity, height = quantities(text, r"#\s*ft from the base", r"speed is #\s*ft/s", r"risen #\s*ft")
        return [velocity * height / sp.sqrt(base**2 + height**2), base * velocity / (base**2 + height**2)]
    if "hot air balloon rising vertically" in text:
        base, speed = quantities(text, r"located # miles", r"at a rate of # rad/min")
        return [base * speed / sp.cos(angle(math))**2]
    if "street light is at the top" in text and "tip of her shadow" in text:
        pole, person, speed = quantities(text, r"# foot tall pole", r"# foot tall woman", r"speed of # ft/sec")
        return [pole * speed / (pole - person)]
    if "right circular cone whose base diameter and height are always the same" in text:
        flow, height = quantities(text, r"rate of # ft", r"pile is # ft high")
        return [4 * flow / (sp.pi * height**2)]
    if "officer's radar gun indicates" in text and "straight-line distance" in text:
        south, east, speed, reading = quantities(text, r"# mile south", r"# mile east", r"intersection at # mph",
                                                  r"radar gun indicates # mph")
        relative = reading * sp.sqrt(south**2 + east**2)
        return [(speed * south + sign * relative) / east for sign in (1, -1)]
    if "spherical balloon" in text and "diameter of the balloon" in text:
        flow, diameter = quantities(text, r"rate of # ft", r"diameter is # feet")
        return [2 * flow / (sp.pi * diameter**2)]
    if "searchlight rotates at a rate" in text and "perpendicular to the wall" in text:
        turns, distance = quantities(text, r"rate of # revolutions", r"located # kilometers")
        angular_speed = turns * 2 * sp.pi
        return [angular_speed, 2 * sp.pi, 60 * distance * angular_speed / sp.cos(angle(math))**2]
    if "Boyle's Law" in text and "volume decreasing" in text:
        vol, pressure, rate = quantities(text, r"volume is #\s*cm", r"pressure is #\s*kPa", r"rate of #\s*kPa/min")
        return [vol * rate / pressure]
    if "a point is moving along the path" in text and "(dy)/(dt)" in text and "when x =" in text:
        const, rate, position = quantities(text, r"xy\s*=\s*# ", r"\(dy\)/\(dt\)\s*=\s*# ", r"when x\s*=\s*#")
        return [-rate * position**2 / const]
    if "kite " in text and "angle between the string and the horizontal" in text:
        height, velocity, length = quantities(text, r"kite #\s*ft above", r"speed of #\s*ft/s", r"when #\s*ft of string")
        return [height * velocity / length**2]
    if "spotlight on the ground" in text and "shadow on the building" in text:
        distance, height, speed, gap = quantities(text, r"wall #\s*m away", r"woman #\s*m tall", r"speed of #\s*m/s",
                                                   r"is #\s*m from the building")
        return [distance * height * speed / (distance - gap)**2]
    if "adiabatic expansion" in text and "at what rate is the pressure changing" in text:
        gamma, pressure, volume, rate = quantities(text, r"γ\s*=\s*#", r"P\s*=\s*# kPa",
                                                    r"V\s*=\s*# cm", r"rate of #\s*cm")
        return [gamma * pressure * rate / volume]
    if "ground radar station" in text and "climbs at an angle" in text:
        speed, altitude, degrees, time = quantities(text, r"speed of # km/min", r"altitude of # km",
                                                      r"angle of # degrees", r"increasing # minutes")
        sine = sp.sin(sp.pi * degrees / 180)
        return [speed * (speed * time + altitude * sine) /
                sp.sqrt((speed * time)**2 + altitude**2 + 2 * speed * time * altitude * sine)]
    if "resistances R_(1) and R_(2) are connected in parallel" in text:
        d1, d2, r1, r2 = quantities(text, r"rates of #\s*Ω/s", r"and #\s*Ω/s", r"R_\(1\)\s*=\s*#\s*Ω",
                                    r"R_\(2\)\s*=\s*#\s*Ω")
        return [(d1 * r2**2 + d2 * r1**2) / (r1 + r2)**2]
    return None


def optimizing(text, math):
    if "Find the point P on the graph" in text and "closest to the point" in text:
        curve = next(src.split("=")[1] for src in math if src.startswith("y = "))
        coords = next(src for src in math if src.startswith("(") and "," in src)
        a, b = map(expression, coords.strip("() ").split(","))
        fn = expression(curve)
        candidates = sp.solve(sp.diff((x - a)**2 + (fn - b)**2, x), x)
        if len(candidates) == 1 and b == 0 and fn == sp.sqrt(x) and candidates[0] >= 0:
            return [candidates[0]]
    if "A fence is to be built to enclose a rectangular area" in text and "fourth side costs" in text:
        area, cheap, dear = quantities(text, r"area of # square feet", r"costs # dollars per foot", r"fourth side costs # dollars")
        dim = sp.sqrt(2 * cheap * area / (dear + cheap))
        return sorted([dim, area / dim])
    if "rancher wants to fence in an area" in text and "divide it in half" in text:
        area, = quantities(text, r"area of # square meters")
        return [2 * sp.sqrt(6 * area)]
    if "along a perfectly straight shoreline" in text and "lay pipe in the water" in text:
        water, shore, price = quantities(text, r"lies exactly # miles", r"# miles down the shoreline", r"costs # times")
        return [min(water / sp.sqrt(price**2 - 1), shore)] if price > 1 else [shore]
    if "rectangle topped by a semicircle" in text and "perimeter p" in text:
        return [VARIABLES["p"] / (4 + sp.pi)]
    if "rectangle is inscribed with its base on the" in text and "greatest possible area" in text:
        curve = next(src.split("=")[1] for src in math if src.startswith("y = "))
        height = expression(curve).expand()
        a, b = height.subs(x, 0), -height.coeff(x, 2)
        if a > 0 and b > 0 and height == a - b*x**2:
            return [2 * sp.sqrt(a / (3*b)), 2*a/3]
    if "margins of a poster" in text and "smallest area" in text:
        vertical, horizontal, area = quantities(text, r"margins of a poster are # cm", r"side margins are each # cm",
                                                r"fixed at # square centimeters")
        width, height = sp.sqrt(area * horizontal / vertical), sp.sqrt(area * vertical / horizontal)
        return [webwork(width + 2 * horizontal) + " cm", webwork(height + 2 * vertical) + " cm"]
    if "piece of cardboard" in text and "cut out of each corner" in text:
        dimensions = re.search(r"(\d+) cm by (\d+) cm piece of cardboard", text)
        if dimensions:
            small, large = sorted(map(sp.Integer, dimensions.groups()))
            volume = x * (small - 2*x) * (large - 2*x)
            maximum = next(v for v in sp.solve(sp.diff(volume, x), x) if 0 < v < small/2)
            return [volume, f"[0,{webwork(small/2)}]", large - 2*maximum, small - 2*maximum,
                    maximum, volume.subs(x, maximum)]
    if "cylinder is inscribed in a sphere of radius R" in text and "largest possible volume" in text:
        return [R * sp.sqrt(sp.Rational(2, 3)), 2 * R/sp.sqrt(3)]
    if "cylinder is inscribed in a right circular cone" in text and "maximum volume" in text:
        height, radius = quantities(text, r"cone of height #", r"base\) equal to #")
        return [2*radius/3, height/3]
    if "cone-shaped drinking cup" in text and "maximum capacity" in text:
        return [2 * sp.pi * R**3 / (9 * sp.sqrt(3))]
    return None


def solve_applied(question):
    text, math = question["question_text"], question.get("math", [])
    results = related_rates(text, math) or optimizing(text, math) or exponential_models(text)
    return [value if isinstance(value, str) else webwork(value) for value in results] if results else None


def exponential_models(text):
    if "grows at a rate proportional to its size" in text and "Express the population" in text:
        initial, after, future, target, hours = quantities(
            text, r"starts with # bacteria", r"there will be # bacteria", r"population after # hours",
            r"population to reach #", r"After # hours",
        )
        factor = after / initial
        if factor > 0 and factor != 1 and initial > 0 and target > 0 and hours > 0:
            return [initial * factor**(t/hours), initial * factor**(future/hours),
                    hours * sp.log(target/initial) / sp.log(factor)]
    degree = r"\^\([o∘]\)C"
    if "Newton's Law of Cooling" in text and "the thermometer" in text:
        initial, ambient, measured, target, future = quantities(
            text, r"temperature is #" + degree + r" to the outdoors",
            r"outdoors, where the temperature is #" + degree, r"thermometer reads #" + degree,
            r"thermometer read #" + degree, r"that is, # minutes",
        )
        minute = re.search(r"After (one|\d+) minutes?", text)
        if minute and initial != ambient:
            elapsed = sp.Integer(1 if minute[1] == "one" else minute[1])
            factor = (measured - ambient) / (initial - ambient)
            if 0 < factor < 1 and (target - ambient) / (initial - ambient) > 0 and elapsed > 0:
                return [ambient + (initial - ambient) * factor**(future / elapsed),
                        elapsed * sp.log((target - ambient) / (initial - ambient)) / sp.log(factor)]
    if "same cooling occurs" in text and "temperature of the second bath" in text:
        ambient, initial, final, time1, time2 = quantities(
            text, r"whose temperature is #" + degree, r"it cools from #" + degree,
            r"to #" + degree + r" in", r"in #s", r"same cooling occurs in #s",
        )
        if initial != ambient and time1 > 0 and time2 > 0:
            factor = (final - ambient) / (initial - ambient)
            if 0 < factor < 1:
                factor **= time2 / time1
                return [(final - factor * initial) / (1 - factor)]
    return None
