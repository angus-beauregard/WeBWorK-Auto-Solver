"""Tiny stdlib HTTPS JSON helper (injectable so tests never touch the network)."""
from __future__ import annotations
import json
import urllib.request


def post_json(url: str, payload: dict, headers: dict | None = None, timeout: float = 60) -> dict:
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"content-type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec - fixed https endpoints
        return json.loads(r.read())
