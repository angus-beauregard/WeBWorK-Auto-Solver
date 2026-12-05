"""Optional HTTP MCP endpoint. The URL path is a shared credential."""
import base64
import hmac
import io
import json
import logging
import os
import threading
import secrets

from PIL import Image
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .mcp_data import DATA_NAMES, DATA_TOOLS, DataUnavailable

log = logging.getLogger(__name__)

TOOLS = [
    {"name": "start_homework", "description": "Queue a background solver run for open WeBWorK assignments.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "homework_status", "description": "Get the latest run state. If waiting_for_answer, solve the problem and call answer_homework. "
     "If queued or running, check again until completed or failed.",
     "inputSchema": {"type": "object", "properties": {"wait": {"type": "boolean",
                     "description": "Wait up to 15 seconds if queued or running."}}, "additionalProperties": False}},
    {"name": "answer_homework", "description": "Return answers for the current problem so the Pi can preview and submit them.",
     "inputSchema": {"type": "object", "properties": {"problem_id": {"type": "string"},
                     "answers": {"type": "object", "additionalProperties": {"type": "string"}}},
                     "required": ["problem_id", "answers"], "additionalProperties": False}},
]


class HomeworkJobs:
    def __init__(self, available):
        self.available = available
        self.lock = threading.Condition()
        self.answer = None
        self.graphs = []
        self.status = {"state": "idle"}

    def start(self):
        with self.lock:
            if not self.available():
                return {"state": "unavailable", "reason": "Solver paused or submission settings missing"}
            if self.status["state"] not in {"queued", "running", "waiting_for_answer"}:
                self.status = {"state": "queued"}
            return self.status

    def take(self):
        with self.lock:
            if self.status["state"] != "queued":
                return False
            self.status = {"state": "running"}
            return True

    def get_status(self, wait=False):
        with self.lock:
            if wait:
                self.lock.wait_for(lambda: self.status["state"] not in ("queued", "running"), timeout=15)
            return self.status, self.graphs

    def solve(self, question, feedback=""):
        fields = [{key: value for key, value in field.items() if key != "value" and value}
                  for field in question["fields"]]
        graphs = graph_content(question.get("graph_images", []))
        with self.lock:
            self.answer = None
            self.graphs = graphs
            self.status = {"state": "waiting_for_answer", "problem_id": secrets.token_urlsafe(16),
                           "question": question["question_text"], "fields": fields, "feedback": feedback,
                           "previous_answers": question.get("previous_answers", {})}
            self.lock.notify_all()
            # Wake periodically so the existing stop flag remains responsive.
            for _ in range(120):
                if self.answer is not None or not self.available():
                    break
                self.lock.wait(5)
            answers = self.answer
            self.answer = None
            self.graphs = []
            self.status = {"state": "running"}
        return {"answers": answers} if answers else None

    def answer_problem(self, arguments):
        with self.lock:
            if (self.status["state"] != "waiting_for_answer" or self.answer is not None
                    or arguments.get("problem_id") != self.status["problem_id"]):
                return {"state": "stale_problem"}
            answers = arguments.get("answers")
            fields = {field["name"] for field in self.status["fields"]}
            if (not isinstance(answers, dict) or set(answers) != fields
                    or not all(isinstance(value, str) and value.strip() for value in answers.values())):
                return {"state": "invalid_answers", "fields": sorted(fields)}
            self.answer = answers
            self.lock.notify_all()
            return {"state": "received"}

    def finish(self, result=None):
        with self.lock:
            self.status = {"state": "failed"} if result is None else {"state": "completed", **result}
            self.lock.notify_all()


def graph_content(images):
    graphs = []
    for blob in images:
        try:
            with Image.open(io.BytesIO(blob)) as graph:
                graph.thumbnail((768, 768))
                encoded = io.BytesIO()
                graph.convert("RGB").save(encoded, format="PNG")
        except (OSError, ValueError):
            continue
        graphs.append({"type": "image", "mimeType": "image/png",
                       "data": base64.b64encode(encoded.getvalue()).decode()})
    return graphs


def start_server(jobs, token, coursework=None):
    if len(token) < 43 or not token.isascii() or not all(c.isalnum() or c in "_-" for c in token):
        raise ValueError("MCP token must be URL-safe and at least 43 characters")
    tools = (TOOLS if jobs else []) + (DATA_TOOLS if coursework else [])
    instructions = "Use list_courses and the read-only data tools for assignments, studying and grades."
    if jobs:
        instructions += (" For solving, start with start_homework. Use homework_status with wait=true "
                         "until it returns a problem or a terminal state. For each problem, send the exact "
                         "field names and answer strings through answer_homework, then keep checking until finished.")
    endpoint = f"/mcp/{token}".encode()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *args):
            pass  # The request path contains the credential.

        def reply(self, status, payload=None):
            body = b"" if payload is None else json.dumps(payload).encode()
            self.send_response(status)
            if payload is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def check_endpoint(self):
            if not hmac.compare_digest(self.path.encode(), endpoint):
                self.reply(404)
                return False
            if self.headers.get("Origin"):
                self.reply(403)
                return False
            return True

        def do_GET(self):
            if self.check_endpoint():
                self.reply(405)

        def do_POST(self):
            if not self.check_endpoint():
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16384:
                    self.reply(413)
                    return
                request = json.loads(self.rfile.read(size))
                method = request["method"]
                if request.get("jsonrpc") != "2.0" or not isinstance(method, str):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                self.reply(400)
                return
            if "id" not in request:
                self.reply(202)
                return
            response = {"jsonrpc": "2.0", "id": request["id"]}
            params = request.get("params") or {}
            if not isinstance(params, dict):
                response["error"] = {"code": -32602, "message": "Invalid params"}
            elif method == "initialize":
                version = params.get("protocolVersion")
                if version not in ("2025-03-26", "2025-06-18", "2025-11-25"):
                    version = "2025-11-25"
                response["result"] = {"protocolVersion": version, "capabilities": {"tools": {}},
                                      "serverInfo": {"name": "webwork", "version": "1.0"},
                                      "instructions": instructions}
            elif method == "ping":
                response["result"] = {}
            elif method == "tools/list":
                response["result"] = {"tools": tools}
            elif method == "tools/call" and coursework and params.get("name") in DATA_NAMES:
                try:
                    result = coursework.read(params["name"], params.get("arguments", {}))
                    images = result.get("problem", {}).pop("graph_images", [])
                    response["result"] = {"content": [
                        {"type": "text", "text": json.dumps(result, separators=(",", ":"))},
                        *graph_content(images),
                    ]}
                except DataUnavailable as error:
                    response["result"] = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
                except Exception as error:
                    log.warning("Coursework read failed (%s)", type(error).__name__)
                    response["result"] = {"isError": True, "content": [
                        {"type": "text", "text": "WeBWorK could not be read. Check the course login or try again later."},
                    ]}
            elif method == "tools/call" and jobs and params.get("name") in ("start_homework", "homework_status", "answer_homework"):
                name = params["name"]
                graphs = []
                if name == "start_homework":
                    result = jobs.start()
                elif name == "answer_homework":
                    arguments = params.get("arguments")
                    result = jobs.answer_problem(arguments) if isinstance(arguments, dict) else {"state": "invalid_arguments"}
                else:
                    arguments = params.get("arguments")
                    wait = isinstance(arguments, dict) and arguments.get("wait") is True
                    result, graphs = jobs.get_status(wait)
                response["result"] = {"content": [{"type": "text", "text": json.dumps(result, separators=(",", ":"))}, *graphs]}
            else:
                response["error"] = {"code": -32601, "message": "Unknown method or tool"}
            self.reply(200, response)

    host = os.environ.get("WEBWORK_MCP_HOST", "127.0.0.1")
    port = int(os.environ.get("WEBWORK_MCP_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
