"""Tiny stdlib HTTPS JSON helper (injectable so tests never touch the network)."""
from __future__ import annotations
import json
import ssl
import urllib.request
import truststore


def post_json(url: str, payload: dict, headers: dict | None = None, timeout: float = 60) -> dict:
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"content-type": "application/json", **(headers or {})})
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    with urllib.request.urlopen(req, timeout=timeout, context=context) as r:
        return json.loads(r.read())
