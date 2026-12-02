"""Read straight lines from the raster WeBWorK graphs with labeled unit grids."""
from __future__ import annotations

from fractions import Fraction
from io import BytesIO
from math import hypot, isfinite
from re import search
from statistics import median

from PIL import Image, UnidentifiedImageError


def graph_count(text: str) -> int:
    if search(r"estimate the value of f\^\(′\)\(", text):
        return 1
    if text.startswith("Order the following graphs by increasing slope of the line"):
        return 4
    if "Line A (in red) has equation" in text and "Line B (in blue) has equation" in text:
        return 1
    if text.startswith("The graph of a linear equation") and "Find the interval where f(x)" in text:
        return 1
    return 0


def grid_spacing(counts):
    threshold = max(counts, default=0) / 2
    lines = [i for i, count in enumerate(counts) if count > threshold and 0 < i < len(counts) - 1]
    gaps = [b - a for a, b in zip(lines, lines[1:])]
    if len(gaps) < 3 or (unit := min(gaps)) < 8:
        raise ValueError("missing regular grid")
    steps = [round(gap / unit) for gap in gaps]
    if any(abs(gap - unit * step) > 2 for gap, step in zip(gaps, steps)):
        raise ValueError("irregular grid")
    return sum(gaps) / sum(steps)


def axis_origin(counts, length):
    candidates = [i for i in range(2, len(counts) - 2) if counts[i] > 0.8 * length]
    if len(candidates) != 1:
        raise ValueError("ambiguous axis")
    return candidates[0]


def fit_line(points, width, height):
    points.sort()
    if len(points) < 20:
        raise ValueError("no visible line")
    sample = points[::max(1, len(points) // 64)]
    slopes = [(y2 - y1) / (x2 - x1) for i, (x1, y1) in enumerate(sample)
              for x2, y2 in sample[i + 1:] if x2 - x1 > width * 0.10]
    if not slopes:
        raise ValueError("no visible sloped line")
    slope = median(slopes)
    intercept = median(y - slope * x for x, y in points)
    limit = 2.5 * hypot(1, slope)
    inliers = [(x, y) for x, y in points if abs(y - slope * x - intercept) <= limit]
    if len(inliers) < 0.88 * len(points):
        raise ValueError("colored trace is not a line")
    span_x = max(x for x, _ in inliers) - min(x for x, _ in inliers)
    span_y = max(y for _, y in inliers) - min(y for _, y in inliers)
    if max(span_x / width, span_y / height) < 0.45:
        raise ValueError("line trace too short")
    mean_x = sum(x for x, _ in inliers) / len(inliers)
    mean_y = sum(y for _, y in inliers) / len(inliers)
    slope = (sum((x - mean_x) * (y - mean_y) for x, y in inliers)
             / sum((x - mean_x)**2 for x, _ in inliers))
    return slope, mean_y - slope * mean_x


def graph_lines(blob, colors, need_origin=False):
    with Image.open(BytesIO(blob), formats=["PNG", "GIF"]) as opened:
        if not 100 <= opened.width <= 1200 or not 100 <= opened.height <= 1200:
            raise ValueError("unsupported graph size")
        image = opened.convert("RGB")
    width, height = image.size
    gray_x, gray_y = [0] * width, [0] * height
    black_x, black_y = [0] * width, [0] * height
    points = {color: [] for color in colors}
    pixels = image.load()
    for y in range(height):
        for x in range(width):
            pixel = pixels[x, y]
            if pixel == (180, 180, 180):
                gray_x[x] += 1
                gray_y[y] += 1
            elif pixel == (0, 0, 0):
                black_x[x] += 1
                black_y[y] += 1
            elif pixel in points:
                points[pixel].append((x, y))
    dx, dy = grid_spacing(gray_x), grid_spacing(gray_y)
    origin_x, origin_y = (
        (axis_origin(black_x, height), axis_origin(black_y, width)) if need_origin else (0, 0)
    )
    lines = []
    for trace in points.values():
        slope, intercept = fit_line(trace, width, height)
        lines.append((-slope * dx / dy, (origin_y - slope * origin_x - intercept) / dy))
    return lines


def integer(value):
    if not isfinite(value) or abs(value - round(value)) > 0.10:
        raise ValueError("integer value is unclear from graph")
    return round(value)


def small_fraction(value):
    fraction = Fraction(value).limit_denominator(4)
    if abs(value - fraction) > 0.03:
        raise ValueError("graph coordinate is unclear")
    return fraction


def solve_graph(question):
    text = question["question_text"]
    count = graph_count(text)
    images = question.get("graph_images", [])
    if not count or len(images) != count:
        return None
    red, blue = (255, 0, 0), (0, 0, 255)
    try:
        if count == 4:
            slopes = sorted((graph_lines(blob, [red])[0][0], chr(ord("A") + i))
                            for i, blob in enumerate(images))
            if any(b[0] - a[0] < 0.07 for a, b in zip(slopes, slopes[1:])):
                return None
            return [label for _, label in slopes]
        if text.startswith("Find an equation") and len(question["fields"]) == 2:
            lines = graph_lines(images[0], [red, blue], need_origin=True)
            answers = []
            for slope, intercept in lines:
                m, b = integer(slope), integer(intercept)
                answers.append(f"{m}*x{b:+}" if b else f"{m}*x")
            return answers
        if search(r"estimate the value of f\^\(′\)\(", text):
            return [str(integer(graph_lines(images[0], [red])[0][0]))]
        relation = search(r"Find the interval where f\(x\)\s*([<>])\s*(-?\s*\d+)\s*\.", text)
        if relation:
            m, b = map(small_fraction, graph_lines(images[0], [blue], need_origin=True)[0])
            if m == 0:
                return None
            threshold = (int(relation[2].replace(" ", "")) - b) / m
            lower_bound = (relation[1] == ">") == (m > 0)
            return [f"({threshold},inf)" if lower_bound else f"(-inf,{threshold})"]
    except (ValueError, UnidentifiedImageError, OSError, ZeroDivisionError, Image.DecompressionBombError):
        return None
    return None
