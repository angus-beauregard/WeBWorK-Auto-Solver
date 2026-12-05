import json
from contextlib import contextmanager
from types import SimpleNamespace
from urllib.request import Request, urlopen

import pytest

from webwork_bot.mcp_data import CourseworkData, DataUnavailable, gradebook
from webwork_bot.mcp_server import start_server


def test_course_registry_routes_only_configured_courses(tmp_path):
    default_url = "https://school.example/webwork2/current"
    previous_url = "https://school.example/webwork2/previous"
    courses_path = tmp_path / "courses.json"
    opened = []

    @contextmanager
    def open_nav(url):
        opened.append(url)
        yield SimpleNamespace(base=url + "/", list_assignments=lambda: [])

    coursework = CourseworkData(open_nav, default_url, "America/Montreal", courses_path)
    assert len(coursework.read("list_courses", {})["items"]) == 1

    courses_path.write_text(json.dumps({"previous": previous_url + "/"}))
    courses = coursework.read("list_courses", {})["items"]
    assert {course["course_id"] for course in courses} == {"current", "previous"}
    assert coursework.read("list_assignments", {"course_id": "previous"})["course_url"] == previous_url
    assert coursework.read("list_assignments", {})["course_url"] == default_url

    with pytest.raises(DataUnavailable):
        coursework.read("list_assignments", {"course_id": "https://other.example/course"})
    assert opened == [previous_url, default_url]


def test_grades_align_problem_columns_and_total_row():
    grades = gradebook("""
        <table id="grades_table">
        <tr><th rowspan="2">Set</th><th rowspan="2">Score</th><th colspan="2">Problems</th></tr>
        <tr><th class="problem-data">1</th><th class="problem-data">2</th></tr>
        <tr><th>Set A</th><td>1.5</td><td>100%</td><td>50%</td></tr>
        <tr><th>Total</th><td>1.5</td><td colspan="2"></td></tr>
        </table>
    """, {"offset": 1, "limit": 1})

    assert grades["columns"] == ["Set", "Score", "Problem 1", "Problem 2"]
    assert grades["items"] == [["Total", "1.5", "", None]]
    assert grades["total"] == 2


def test_data_only_connector_does_not_dispatch_solve_tools(monkeypatch):
    monkeypatch.setenv("WEBWORK_MCP_PORT", "0")
    monkeypatch.setenv("WEBWORK_MCP_HOST", "127.0.0.1")
    token = "x" * 43
    server = start_server(None, token, SimpleNamespace())

    def call(method, params):
        request = Request(
            f"http://127.0.0.1:{server.server_port}/mcp/{token}",
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=3) as response:
            return json.load(response)

    try:
        result = call("tools/list", {})["result"]
        assert {tool["name"] for tool in result["tools"]} == {
            "list_courses", "list_assignments", "list_problems", "get_problem", "get_grades",
        }
        assert call("tools/call", {"name": "start_homework"})["error"]["code"] == -32601
    finally:
        server.shutdown()
        server.server_close()
