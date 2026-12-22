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
```

* **Request Intake (`app.py`, `static/index.html`):** Exposes `/health`, `/seed`, `/scenarios`, `/evaluate`, `/simulate`, `/approve`, `/reject`, and `/audit-log`, with sequential execution for state-changing actions to avoid write contention on embedded local database files.
* **Database Layer (`db.py`, `seed_synthetic.py`):** Connects to DuckDB by default when available and falls back to SQLite otherwise. `seed_synthetic.py` populates synthetic zero-PHI tables (`MEMBER`, `ELIGIBILITY`, `PROVIDER`, `CLAIM_HEADER`, `CLAIM_LINE`, `PENDING_APPROVALS`, and `AGENT_AUDIT_LOG`) across scenarios `SCEN-01` through `SCEN-05`.
* **Deterministic SQL Gate (`sql_rules.py`):** Evaluates eligibility on date of service, four-key duplicate detection, provider active and in-network checks, prior-auth reference validation, and the $5,000 auto-release cap before any LLM call occurs.

## 2. Telemetry, Dry-Run, and Maker-Checker Sequence

```mermaid
sequenceDiagram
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
```

* **Dry-Run Simulation (`agents.py`):** Computes a non-destructive preview (`db_mutated=False`) with a SHA-256 diff hash so reviewers can inspect proposed changes before state transitions.
* **Token and Cost Telemetry (`telemetry.py`):** Captures token usage metadata and estimates LLM spend using `LLM_INPUT_COST_PER_1M` and `LLM_OUTPUT_COST_PER_1M` from environment configuration.
* **Append-Only Audit Log (`AGENT_AUDIT_LOG`):** Records claim evaluations, SQL gate results, dry-run hashes, approval IDs, supervisor actions (`approve()` idempotent on retry; `reject()` retaining safe state without silent mutation), and UTC timestamps.

## 3. POC Runtime vs. Target Enterprise Infrastructure

```mermaid
flowchart TB
    subgraph POC["Current POC Runtime (Local / Container)"]
        direction LR
        P1["app.py + static/index.html<br/>(Dockerfile)"] --> P2["sql_rules.py + agents.py + telemetry.py"]
        P2 --> P3["db.py (DuckDB / SQLite)<br/>+ AGENT_AUDIT_LOG"]
    end

    subgraph ENT["Target Enterprise Payer Mapping"]
        direction LR
        E1["Engagement / Examiner Ingress<br/>(Salesforce Health Cloud)"] --> E2["Segregated Control Plane<br/>Private Network + Managed Secrets"]
        E2 --> E3["Core Adjudication and Audit Store<br/>(TriZetto Facets + Append-Only Log)"]
    end

    POC -. "Architectural Pattern Mapping" .-> ENT
```

## 4. Configuration and Security Boundaries

* **Environment Variables (`.env.example`):** `GEMINI_API_KEY`, `GEMINI_MODEL`, `DB_BACKEND`, `GOOGLE_CLOUD_PROJECT`, `LLM_INPUT_COST_PER_1M`, and `LLM_OUTPUT_COST_PER_1M`.
* **Repository Exclusions (`.gitignore`):** Keeps `.env`, DuckDB/SQLite database files, virtual environments, and Python cache artifacts out of source control.
* **Enterprise Hardening Path:** In a production payer environment, move API keys to a managed secret store, isolate engagement ingress from core adjudication over private networking with TLS and least-privilege service identities, and persist `AGENT_AUDIT_LOG` to append-only storage with strict PHI boundaries.
