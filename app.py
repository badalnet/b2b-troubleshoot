"""FastAPI backend for the B2B router-troubleshoot tool.

Two endpoints:
  * POST /api/resolve       ù CRM/OSS lookup (customer_id -> router info)
  * POST /api/troubleshoot  ù dispatch a CLI command via the SSH executor
                              and return parsed/tagged output

The single page UI is served as a static file at "/" so the operator
only needs one URL.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import crm_lookup
import parser
import ssh_executor

HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE / "static"

app = FastAPI(title="B2B Router Troubleshoot", version="0.1.0")

if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    """Serve the single-page UI."""
    html = STATIC_DIR / "index.html"
    if not html.is_file():
        raise HTTPException(status_code=404, detail="UI not built yet")
    return FileResponse(html)


class ResolveRequest(BaseModel):
    customer_id: str = Field(..., min_length=3, max_length=64)


class ResolveResponse(BaseModel):
    customer_id: str
    router_ip: str
    interface: str
    customer_name: str
    customer_ip: str = ""
    our_ip: str = ""
    router_port: int = 22
    router_user: str = ""


class TroubleshootRequest(BaseModel):
    customer_id: str = Field(..., min_length=3, max_length=64)
    action: str = "ping"
    target: str = ""


class TroubleshootResponse(BaseModel):
    customer_id: str
    action: str
    command: str
    lines: list[dict]   # [{"text": ..., "severity": "ok|warning|error"}, ...]
    summary: dict       # {ok, warning, error, total}


@app.post("/api/resolve", response_model=ResolveResponse)
def resolve(req: ResolveRequest):
    rec = crm_lookup.lookup(req.customer_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"customer {req.customer_id} not found")
    return ResolveResponse(**rec)


@app.post("/api/troubleshoot", response_model=TroubleshootResponse)
def troubleshoot(req: TroubleshootRequest):
    rec = crm_lookup.lookup(req.customer_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"customer {req.customer_id} not found")

    settings = ssh_executor.SshSettings(
        mock=(os.environ.get("MOCK_SSH") == "1"),
        router_user=rec.get("router_user", ""),
        router_port=int(rec.get("router_port", 22)),
    )
    try:
        raw = ssh_executor.run_on_router(
            req.action, rec["router_ip"], rec["interface"],
            req.target, settings,
            router_password=rec.get("router_password", ""),
        )
    except Exception as exc:                               # noqa: BLE001
        return TroubleshootResponse(
            customer_id=req.customer_id,
            action=req.action,
            command=ssh_executor._resolve_command(
                req.action, rec["router_ip"], rec["interface"], req.target,
            ),
            lines=[{"text": str(exc), "severity": "error"}],
            summary={"ok": 0, "warning": 0, "error": 1, "total": 1},
        )

    parsed = parser.parse(raw)
    return TroubleshootResponse(
        customer_id=req.customer_id,
        action=req.action,
        command=ssh_executor._resolve_command(
            req.action, rec["router_ip"], rec["interface"], req.target,
        ),
        lines=[{"text": p.text, "severity": p.severity} for p in parsed],
        summary=parser.summarize(parsed),
    )
