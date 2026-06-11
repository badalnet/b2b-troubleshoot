"""Smoke test for the B2B Troubleshoot API. Run while uvicorn is up."""
import json
import sys
import urllib.error
import urllib.request


def call(path, body):
    req = urllib.request.Request(
        "http://127.0.0.1:8000" + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as f:
            return f.status, f.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


cases = [
    ("/api/resolve",       {"customer_id": "cust-1001"},                "resolve OK"),
    ("/api/troubleshoot",  {"customer_id": "cust-1001", "action": "ping", "target": "8.8.8.8"},   "ping mock"),
    ("/api/troubleshoot",  {"customer_id": "cust-1002", "action": "interface_status", "target": ""}, "interface mock"),
    ("/api/troubleshoot",  {"customer_id": "cust-1003", "action": "traceroute", "target": "1.1.1.1"},   "traceroute mock"),
    ("/api/resolve",       {"customer_id": "cust-9999"},                "resolve 404"),
]

for path, body, label in cases:
    status, text = call(path, body)
    sys.stdout.write(f"=== {label} :: {path} :: HTTP {status}\n")
    sys.stdout.write(text)
    sys.stdout.write("\n\n")
    sys.stdout.flush()
