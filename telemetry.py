"""
Zero-PHI Traceability & AI FinOps Telemetry (Layer 3 / Cross-Cutting).
- Emits structured single-line JSON logs to stdout compatible with Google Cloud Logging
  and Cloud Trace (logging.googleapis.com/trace, spanId).
- Persists span records into AGENT_TELEMETRY_SPANS for instant querying via
  GET /telemetry and GET /traces/{trace_id} without requiring an external collector.
- Strictly logs synthetic IDs, boolean rule flags, timings, and token counts (Zero PHI).
"""
from __future__ import annotations

import json
import os
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Generator, Optional

from db import PayerDB

GCP_PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT", "mythical-rope-380721")

# Illustrative per-1M token rates (USD) for Gemini 2.5 Flash FinOps attribution
INPUT_COST_PER_1M = float(os.getenv("LLM_INPUT_COST_PER_1M", "0.30"))
OUTPUT_COST_PER_1M = float(os.getenv("LLM_OUTPUT_COST_PER_1M", "2.50"))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def new_trace_id() -> str:
    return uuid.uuid4().hex  # 32-char W3C / Cloud Trace hex ID


def new_span_id() -> str:
    return uuid.uuid4().hex[:16]  # 16-char W3C / Cloud Trace span ID


def estimate_llm_cost_usd(prompt_tokens: int, output_tokens: int) -> float:
    return round(
        (prompt_tokens / 1_000_000.0) * INPUT_COST_PER_1M
        + (output_tokens / 1_000_000.0) * OUTPUT_COST_PER_1M,
        8,
    )


def emit_cloud_log(
    *,
    severity: str,
    message: str,
    trace_id: str,
    span_id: str,
    parent_span_id: Optional[str] = None,
    attributes: Optional[Dict[str, Any]] = None,
) -> None:
    """Writes a single-line structured JSON log for Google Cloud Logging."""
    entry: Dict[str, Any] = {
        "severity": severity,
        "timestamp": utc_now(),
        "message": message,
        "logging.googleapis.com/trace": f"projects/{GCP_PROJECT_ID}/traces/{trace_id}",
        "logging.googleapis.com/spanId": span_id,
        "zero_phi_enforced": True,
    }
    if parent_span_id:
        entry["parent_span_id"] = parent_span_id
    if attributes:
        entry.update(attributes)
    sys.stdout.write(json.dumps(entry, default=str) + "\n")
    sys.stdout.flush()


def record_span(
    db: PayerDB,
    *,
    trace_id: str,
    span_id: str,
    parent_span_id: Optional[str],
    claim_id: Optional[str],
    scenario_id: Optional[str],
    agent_role: str,
    operation: str,
    status: str,
    latency_ms: float,
    llm_invoked: bool = False,
    model_name: Optional[str] = None,
    prompt_tokens: int = 0,
    output_tokens: int = 0,
    total_tokens: int = 0,
    estimated_cost_usd: float = 0.0,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    db.execute(
        """
        INSERT INTO AGENT_TELEMETRY_SPANS (
            SPAN_ID, TRACE_ID, PARENT_SPAN_ID, CLAIM_ID, SCENARIO_ID,
            AGENT_ROLE, OPERATION, STATUS, LATENCY_MS,
            LLM_INVOKED, MODEL_NAME, PROMPT_TOKENS, OUTPUT_TOKENS,
            TOTAL_TOKENS, ESTIMATED_COST_USD, METADATA_JSON, CREATED_UTC
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            span_id,
            trace_id,
            parent_span_id,
            claim_id,
            scenario_id,
            agent_role,
            operation,
            status,
            round(latency_ms, 3),
            1 if llm_invoked else 0,
            model_name,
            int(prompt_tokens),
            int(output_tokens),
            int(total_tokens),
            float(estimated_cost_usd),
            json.dumps(metadata) if metadata is not None else None,
            utc_now(),
        ),
    )
    emit_cloud_log(
        severity="INFO" if status == "OK" else "WARNING",
        message=f"{agent_role}.{operation} [{status}] ({latency_ms:.2f}ms)",
        trace_id=trace_id,
        span_id=span_id,
        parent_span_id=parent_span_id,
        attributes={
            "claim_id": claim_id,
            "scenario_id": scenario_id,
            "agent_role": agent_role,
            "operation": operation,
            "status": status,
            "latency_ms": round(latency_ms, 3),
            "llm_invoked": llm_invoked,
            "model_name": model_name,
            "prompt_tokens": prompt_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "estimated_cost_usd": estimated_cost_usd,
        },
    )


@contextmanager
def traced_span(
    db: PayerDB,
    *,
    trace_id: str,
    parent_span_id: Optional[str],
    claim_id: Optional[str],
    scenario_id: Optional[str],
    agent_role: str,
    operation: str,
) -> Generator[Dict[str, Any], None, None]:
    """Context manager that times a step, captures token/cost fields, and logs the span."""
    span_id = new_span_id()
    ctx: Dict[str, Any] = {
        "span_id": span_id,
        "status": "OK",
        "llm_invoked": False,
        "model_name": None,
        "prompt_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "estimated_cost_usd": 0.0,
        "metadata": {},
    }
    t0 = time.perf_counter()
    try:
        yield ctx
    except Exception as exc:
        ctx["status"] = "ERROR"
        ctx["metadata"]["error"] = type(exc).__name__
        raise
    finally:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        record_span(
            db,
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            claim_id=claim_id,
            scenario_id=scenario_id,
            agent_role=agent_role,
            operation=operation,
            status=ctx["status"],
            latency_ms=elapsed_ms,
            llm_invoked=ctx["llm_invoked"],
            model_name=ctx["model_name"],
            prompt_tokens=ctx["prompt_tokens"],
            output_tokens=ctx["output_tokens"],
            total_tokens=ctx["total_tokens"],
            estimated_cost_usd=ctx["estimated_cost_usd"],
            metadata=ctx["metadata"] or None,
        )
