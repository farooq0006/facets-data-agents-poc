"""
FastAPI Control Plane API (Layer 4 Bridge for Salesforce Health Cloud LWC / Apex).
Includes Zero-PHI trace propagation middleware and AI FinOps telemetry endpoints.
"""
from __future__ import annotations
from fastapi.responses import FileResponse

import time
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

from agents import ControlPlane
from db import PayerDB
from seed_synthetic import seed_database
from telemetry import new_trace_id

app = FastAPI(
    title="Healthcare Payer Governed Data Agents Control Plane",
    version="1.1.0",
    description="Zero-PHI Maker-Checker firewall with full traceability & AI FinOps telemetry.",
)


def _table_exists(database: PayerDB, table_name: str) -> bool:
    if database.backend == "sqlite":
        row = database.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        )
        return row is not None
    row = database.fetch_one(
        "SELECT table_name FROM information_schema.tables WHERE table_name = ?",
        (table_name,),
    )
    return row is not None


db = PayerDB()
if not _table_exists(db, "CLAIM_HEADER") or not _table_exists(db, "AGENT_TELEMETRY_SPANS"):
    seed_database(db)
plane = ControlPlane(db)


@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    incoming_trace = request.headers.get("X-Trace-ID") or request.headers.get("X-Correlation-ID")
    trace_id = incoming_trace.strip() if incoming_trace else new_trace_id()
    request.state.trace_id = trace_id
    t0 = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    response.headers["X-Trace-ID"] = trace_id
    response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.2f}"
    return response


class EvaluateRequest(BaseModel):
    claim_id: str
    source_console: str = "Salesforce_Health_Cloud"


class ApproveRequest(BaseModel):
    approval_id: str
    approver_id: str = "SUP_01"


class RejectRequest(BaseModel):
    approval_id: str
    approver_id: str = "SUP_01"
    reason: str = "Missing prior authorization documentation"


@app.get("/health")
def health():
    return {
        "status": "ok",
        "backend": db.backend,
        "zero_phi_synthetic": True,
        "telemetry_enabled": True,
    }


@app.post("/seed")
def reseed():
    seed_database(db)
    return {"status": "seeded", "zero_phi_synthetic": True}


@app.get("/scenarios")
def list_scenarios():
    return db.fetch_all(
        "SELECT CLAIM_ID, SCENARIO_ID, MEMBER_ID, TOTAL_BILLED, PAYOUT_AMOUNT, CLAIM_STATUS, PEND_REASON_CD "
        "FROM CLAIM_HEADER WHERE SCENARIO_ID LIKE 'SCEN-0%' ORDER BY CLAIM_ID"
    )


@app.post("/evaluate")
def evaluate_claim(req: EvaluateRequest, request: Request):
    try:
        return plane.evaluate(
            req.claim_id,
            source_console=req.source_console,
            trace_id=getattr(request.state, "trace_id", None),
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/simulate")
def simulate_claim(req: EvaluateRequest, request: Request):
    return evaluate_claim(req, request)


@app.post("/approve")
def approve_diff(req: ApproveRequest, request: Request):
    try:
        return plane.approve(
            req.approval_id,
            req.approver_id,
            trace_id=getattr(request.state, "trace_id", None),
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/reject")
def reject_diff(req: RejectRequest, request: Request):
    try:
        return plane.reject(
            req.approval_id,
            req.approver_id,
            req.reason,
            trace_id=getattr(request.state, "trace_id", None),
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/audit-log")
def audit_log(claim_id: Optional[str] = Query(default=None)):
    return plane.get_audit_log(claim_id=claim_id)


@app.get("/telemetry")
def telemetry_summary():
    return plane.get_telemetry_summary()


@app.get("/traces/{trace_id}")
def get_trace(trace_id: str):
    spans = plane.get_trace(trace_id)
    if not spans:
        raise HTTPException(status_code=404, detail=f"Trace not found: {trace_id}")
    return {"trace_id": trace_id, "span_count": len(spans), "spans": spans}


@app.get("/", include_in_schema=False)
def serve_dashboard():
    return FileResponse("static/index.html")
