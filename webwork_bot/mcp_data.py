"""Read-only MCP access to the configured WeBWorK course."""
from datetime import datetime, timezone
import json
from urllib.parse import unquote, urlsplit

from .selectors import soup

COURSE = {"course_id": {"type": "string",
                        "description": "Course key returned by list_courses. Omit for the default course."}}
PAGING = {"offset": {"type": "integer", "minimum": 0, "default": 0},
          "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 25}}
ASSIGNMENT = {"assignment_url": {"type": "string", "description": "URL returned by list_assignments."}}
DATA_TOOLS = [
    {"name": "list_courses", "description": "List the configured WeBWorK classes and their links.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "list_assignments", "description": "Read live WeBWorK assignments, deadlines and availability.",
     "inputSchema": {"type": "object", "properties": {**COURSE, **PAGING, "status": {
         "enum": ["open", "closed", "upcoming", "unknown"]}}, "additionalProperties": False}},
    {"name": "list_problems", "description": "Read an assignment's problem list, recorded scores and attempt counts.",
     "inputSchema": {"type": "object", "properties": {**COURSE, **ASSIGNMENT, **PAGING},
                     "required": ["assignment_url"], "additionalProperties": False}},
    {"name": "get_problem", "description": "Read one problem's text, math, answer fields, graphs and recorded progress.",
     "inputSchema": {"type": "object", "properties": {**COURSE, **ASSIGNMENT, "problem_url": {
         "type": "string", "description": "URL returned by list_problems."}},
         "required": ["assignment_url", "problem_url"], "additionalProperties": False}},
    {"name": "get_grades", "description": "Read the official WeBWorK Grades page, including points and percentages as displayed. "
     "Use syllabus and other connectors separately for projections.",
     "inputSchema": {"type": "object", "properties": {**COURSE, **PAGING}, "additionalProperties": False}},
]
for tool in DATA_TOOLS:
    tool["annotations"] = {"readOnlyHint": True, "openWorldHint": True}
DATA_NAMES = tuple(tool["name"] for tool in DATA_TOOLS)


class DataUnavailable(Exception):
    pass


def read_courses(path, default_url):
    default = default_url.rstrip("/")
    courses = {default.rsplit("/", 1)[-1]: default}
    try:
        extra = json.loads(path.read_text())
    except FileNotFoundError:
        return courses
    except (ValueError, OSError) as error:
        raise DataUnavailable("The configured courses.json file could not be read.") from error
    if not isinstance(extra, dict):
        raise DataUnavailable("courses.json must map course keys to HTTPS course links.")
    for key, value in extra.items():
        if (not key.strip() or not isinstance(value, str) or unsafe_course_url(value)):
            raise DataUnavailable("courses.json must map course keys to HTTPS course links.")
        url = value.rstrip("/")
        if key in courses and courses[key] != url:
            raise DataUnavailable("Use a unique name for each configured course.")
        courses[key] = url
    return courses


def unsafe_course_url(url):
    if any(char.isspace() or ord(char) < 32 for char in url) or "\\" in url:
        return True
    try:
        link = urlsplit(url)
        return (link.scheme != "https" or not link.hostname or link.username is not None
                or link.query or link.fragment or not link.path.strip("/")
                or any(part in (".", "..") for part in unquote(link.path).split("/")))
    except ValueError:
        return True

def course_link(base, url, segments):
    """Only accept course links listed by WeBWorK, with a confined path shape."""
    if not isinstance(url, str):
        return False
    course = urlsplit(base)
    link = urlsplit(url)
    path = unquote(link.path).rstrip("/")
    prefix = unquote(course.path).rstrip("/") + "/"
    if (link.scheme != course.scheme or link.netloc != course.netloc or link.query
            or link.fragment or not path.startswith(prefix)):
        return False
    parts = path[len(prefix):].split("/")
    return len(parts) == segments and all(part and part not in (".", "..") and "\\" not in part for part in parts)


def page(rows, args):
    offset, limit = args.get("offset", 0), args.get("limit", 25)
    if type(offset) is not int or type(limit) is not int or offset < 0 or not 1 <= limit <= 50:
        raise DataUnavailable("Use a nonnegative offset and a limit from 1 to 50.")
    return {"items": rows[offset:offset + limit], "total": len(rows),
            "next_offset": offset + limit if offset + limit < len(rows) else None}


def gradebook(html, args):
    table = soup(html).select_one("#grades_table")
    if table is None:
        raise DataUnavailable("WeBWorK did not show a Grades table.")
    header = table.select_one("thead tr") or table.select_one("tr")
    if header is None:
        raise DataUnavailable("WeBWorK showed an empty Grades table.")
    columns = [cell.get_text(" ", strip=True) for cell in header.find_all(["th", "td"], recursive=False)]
    problem_headers = table.select("th.problem-data")
    if columns and columns[-1].casefold() == "problems" and problem_headers:
        columns[-1:] = [f"Problem {cell.get_text(' ', strip=True)}" for cell in problem_headers]

    rows = []
    for row in table.select("tr"):
        if row is header or not row.find("td", recursive=False):
            continue
        values = []
        for cell in row.find_all(["th", "td"], recursive=False):
            values.append(cell.get_text(" ", strip=True))
            span = cell.get("colspan", "1")
            if span.isdecimal():
                values.extend([None] * (min(int(span), len(columns)) - 1))
        rows.append(values)
    return {"columns": columns, **page(rows, args)}


class CourseworkData:
    def __init__(self, open_nav, default_url, timezone, courses_path):
        self.open_nav = open_nav
        self.default_url = default_url
        self.timezone = timezone
        self.courses_path = courses_path

    def read(self, name, args):
        if not isinstance(args, dict):
            raise DataUnavailable("Expected an object for tool arguments.")
        courses = read_courses(self.courses_path, self.default_url)
        if name == "list_courses":
            return {"items": [{"course_id": key, "course_url": url, "default": url == self.default_url}
                              for key, url in courses.items()]}
        key = args.get("course_id", next(iter(courses)))
        if not isinstance(key, str) or key not in courses:
            raise DataUnavailable("Choose a configured course from list_courses.")
        url = courses[key]
        with self.open_nav(url) as nav:
            result = self.fetch(nav, name, args)
        return {"source": "WeBWorK", "course_id": key, "course_url": url,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "course_timezone": self.timezone, **result}

    def fetch(self, nav, name, args):
        if name == "get_grades":
            url = nav.base + "grades/"
            return {"url": url, **gradebook(nav.s.goto(url), args)}
        assignments = [item for item in nav.list_assignments()
                       if course_link(nav.base, item["url"], 1)]
        if name == "list_assignments":
            status = args.get("status")
            return page([item for item in assignments if status is None or item["status"] == status], args)
        url = args.get("assignment_url")
        assignment = next((item for item in assignments if item["url"] == url), None)
        if assignment is None:
            raise DataUnavailable("Use an assignment URL from list_assignments.")
        problems = [item for item in nav.open_assignment(url)
                    if course_link(nav.base, item["url"], 2)
                    and item["url"].startswith(url.rstrip("/") + "/")]
        if name == "list_problems":
            return {"assignment": assignment, **page(problems, args)}
        problem = next((item for item in problems if item["url"] == args.get("problem_url")), None)
        if problem is None:
            raise DataUnavailable("Use a problem URL from list_problems.")
        if assignment["status"] not in ("open", "closed"):
            raise DataUnavailable("WeBWorK has not made this assignment available.")
        detail = nav.read_problem(problem["url"])
        return {"assignment": assignment, "problem": {**problem, **detail}}
