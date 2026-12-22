# Technical Architecture: Healthcare Payer Facets Data Agents POC

## Overview

This document outlines the technical flow, telemetry instrumentation, Maker-Checker controls, and infrastructure mapping for `facets-data-agents-poc`. The proof of concept pairs Salesforce Health Cloud engagement workflows with a TriZetto Facets canonical claims schema using FastAPI (`app.py`), DuckDB (with automatic SQLite fallback in `db.py`), and Gemini (`gemini-3.5-flash-lite`) for exception synthesis on 100% synthetic, zero-PHI data.

## 1. End-to-End Component and Data Flow

```mermaid
flowchart LR
    A["Client / Dashboard<br/>static/index.html"] --> B["FastAPI Server<br/>app.py"]
    B --> C["Database Adapter<br/>db.py (DuckDB / SQLite)"]
    B --> D["Deterministic SQL Gate<br/>sql_rules.py"]
    D -->|"Routine Pass / Block<br/>No LLM Call"| G["Audit and Response"]
    D -->|"Exception / High-Dollar"| E["ValidationAgent and OperationalAgent<br/>agents.py"]
    E -->|"Optional Exception Synthesis<br/>gemini-3.5-flash-lite"| F["Dry-Run Simulator<br/>db_mutated=False + SHA-256 Hash"]
    F --> H["Maker-Checker Gate<br/>POST /approve or POST /reject"]
    H --> G["AGENT_AUDIT_LOG and Telemetry<br/>telemetry.py + UTC Timestamp"]

  - **Request Intake (app.py, static/index.html)**: Exposes /health, /seed, /scenarios, /evaluate, /simulate, /approve, /reject, and /audit-log, with sequential execution for state-changing actions to avoid write contention on embedded local database files.

  - **Database Layer (db.py, seed_synthetic.py)**: Connects to DuckDB by default when available and falls back to SQLite otherwise. seed_synthetic.py populates synthetic zero-PHI tables (MEMBER, ELIGIBILITY, PROVIDER, CLAIM_HEADER, CLAIM_LINE, PENDING_APPROVALS, and AGENT_AUDIT_LOG) across scenarios SCEN-01 through SCEN-05.

  - **Deterministic SQL Gate (sql_rules.py)**: Evaluates eligibility on date of service, four-key duplicate detection, provider active and in-network checks, prior-auth reference validation, and the $5,000 auto-release cap before any LLM call occurs.

##  2. Telemetry, Dry-Run, and Maker-Checker SequencesequenceDiagram
    autonumber
    participant UI as Client / UI
    participant API as FastAPI (app.py)
    participant SQL as SQL Gate (sql_rules.py)
    participant AG as Agents (agents.py)
    participant TEL as Telemetry (telemetry.py)
    participant DB as DB and AGENT_AUDIT_LOG

    UI->>API: POST /evaluate (claim_id, source_console)
    API->>SQL: Run eligibility, duplicate, provider, PA, cap checks
    alt Routine rule resolves outcome
        SQL-->>API: Deterministic decision (no LLM call)
        API->>DB: Append audit entry (UTC timestamp)
        API-->>UI: Return deterministic result
    else Exception or high-dollar path
        SQL-->>API: Escalate to OperationalAgent
        API->>AG: Run ValidationAgent and Dry-Run preview
        AG-->>AG: Compute db_mutated=False and SHA-256 diff hash
        opt GEMINI_API_KEY configured
            AG->>TEL: Record token counts and cost estimate
        end
        API->>DB: Store pending approval and audit event
        UI->>API: POST /approve or POST /reject
        API->>DB: Record idempotent approval or safe rejection + UTC log
        API-->>UI: Return final status and audit trail
    end
