from io import BytesIO

from PIL import Image, ImageDraw

from webwork_bot.graph_math import solve_graph


def test_estimate_tangent_slope_from_a_rectangular_grid():
    image = Image.new("RGB", (151, 151), "white")
    draw = ImageDraw.Draw(image)
    for x in range(15, 150, 15):
        draw.line((x, 1, x, 149), fill=(180, 180, 180))
    for y in range(20, 150, 20):
        draw.line((1, y, 149, y), fill=(180, 180, 180))
    draw.line((15, 130, 60, 10), fill=(255, 0, 0))
    data = BytesIO()
    image.save(data, format="PNG")
    question = {"question_text": "Use the graph to estimate the value of f^(′)(2).",
                "fields": [{"name": "AnSwEr0001", "kind": "text"}], "graph_images": [data.getvalue()]}
    assert solve_graph(question) == ["2"]
    question["graph_images"] = [b"unreadable"]
    assert solve_graph(question) is None
