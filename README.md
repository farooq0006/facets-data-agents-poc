# Healthcare Payer Facets Data Agents POC (Zero-PHI)

![Synthetic Data](https://img.shields.io/badge/data-100%25_synthetic_zero_PHI-brightgreen)
![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688)
![DuckDB](https://img.shields.io/badge/database-DuckDB_%7C_SQLite_fallback-FFF000)
![Gemini](https://img.shields.io/badge/LLM-gemini--3.5--flash--lite-4285F4)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

Reference backend and control-plane implementation pairing **Salesforce Health Cloud** (engagement / examiner desktop) with **TriZetto Facets** (canonical adjudication schema) through a deterministic Maker-Checker AI control plane using **FastAPI**, **DuckDB** (with automatic SQLite fallback), and **Gemini** (`gemini-3.5-flash-lite`).

## Walkthrough Video & Slides
* **14-Minute Walkthrough & Demo:** [Watch on LinkedIn](https://lnkd.in/p/dqGNFtMS)
* **Technical Architecture & Diagrams:** [Read `docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)

## Problem Context
Regulated healthcare payer workflows require deterministic adjudication guardrails, clear human accountability, and full auditability—especially under strict turnaround expectations (such as CMS-0057 prior-authorization timelines). Sending every routine claim straight to an LLM adds unnecessary latency, token cost, and non-deterministic risk.

This POC separates **deterministic SQL rules** (routine pass/block checks with zero LLM calls) from **exception synthesis** (invoking Gemini only when a case requires human review or escalation), protected by a dry-run diff preview (`db_mutated=False`), Maker-Checker approval, and an append-only audit log.

## Architecture & Control Plane Flow

```mermaid
flowchart LR
    A["Client / Dashboard<br/>static/index.html"] --> B["FastAPI Control Plane<br/>app.py"]
    B --> C["db.py Adapter<br/>DuckDB (SQLite fallback)"]
    B --> D["Deterministic SQL Gate<br/>sql_rules.py"]
    D -->|"Routine Pass / Block<br/>No LLM Call"| G["AGENT_AUDIT_LOG<br/>UTC + Diff Hash"]
    D -->|"Exception / High-Dollar"| E["OperationalAgent<br/>agents.py"]
    E -->|"Optional Synthesis<br/>GEMINI_API_KEY"| F["Google Cloud / Gemini API<br/>gemini-3.5-flash-lite"]
    F --> H["Dry-Run Preview + Telemetry<br/>telemetry.py"]
    H --> I["Maker-Checker Gate<br/>POST /approve or /reject"]
    I --> G
```

1. **Intake & Validation:** Claims or prior authorization events enter via `POST /evaluate` and pass through `ValidationAgent` and schema checks.
2. **Deterministic SQL Gate:** `sql_rules.py` evaluates active eligibility on date of service, four-key duplicate checks, provider active/in-network status, prior-auth references, and the $5,000 auto-release cap without calling an LLM.
3. **Dry-Run Simulation & Exception Synthesis:** Exceptions or high-dollar claims generate a `db_mutated=False` preview with a SHA-256 diff hash. When `GEMINI_API_KEY` is configured, `OperationalAgent` invokes `gemini-3.5-flash-lite` to synthesize readable exception context.
4. **Telemetry & Maker-Checker Decision:** `telemetry.py` tracks token counts and estimated costs. Supervisors approve (`POST /approve`, idempotent on retry) or reject (`POST /reject`), while `AGENT_AUDIT_LOG` records every event with a UTC timestamp.

## Files Included
* `app.py` — FastAPI REST server exposing `/health`, `/seed`, `/scenarios`, `/evaluate`, `/simulate`, `/approve`, `/reject`, and `/audit-log`.
* `db.py` — Database adapter supporting DuckDB (default when installed) with an automatic SQLite fallback for instant zero-dependency testing.
* `seed_synthetic.py` — Seeds synthetic zero-PHI tables (`MEMBER`, `ELIGIBILITY`, `PROVIDER`, `CLAIM_HEADER`, `CLAIM_LINE`, `PENDING_APPROVALS`, `AGENT_AUDIT_LOG`) covering `SCEN-01` through `SCEN-05`.
* `sql_rules.py` — Deterministic SQL Gate (active eligibility on DOS, 4-key duplicate check, provider INN/active check, $5,000 auto-release cap, prior-auth reference check).
* `agents.py` — `ValidationAgent`, `OperationalAgent` (optional `gemini-3.5-flash-lite` synthesis when `GEMINI_API_KEY` is set), Dry-Run Simulator (`db_mutated=False` + SHA-256 diff hash), `AuthorizationAgent`, idempotent `approve()`, and safe `reject()`.
* `telemetry.py` — Token usage and cost telemetry helpers using configured input/output rates.
* `static/index.html` — Local dashboard UI for running scenarios and inspecting results.
* `run_demo.py` — Standalone CLI walkthrough of scenarios and the `AGENT_AUDIT_LOG` timeline.
* `test_control_plane.py` — Automated regression tests runnable via `pytest` or `python test_control_plane.py`.
* `Dockerfile`, `requirements.txt`, `.env.example` — Container build definition, Python dependencies, and environment variable template.

## Quick Start (Windows PowerShell / VS Code)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. Seed synthetic database
python seed_synthetic.py

# 2. Run the automated regression suite
pytest -v

# 3. Run the end-to-end CLI demo
python run_demo.py

# 4. Start the FastAPI server
uvicorn app:app --reload --port 8080
```

### Optional: Enable Live Gemini LLM Synthesis on Exceptions
```powershell
pip install google-genai
$env:GEMINI_API_KEY="your-key-here"
$env:GEMINI_MODEL="gemini-3.5-flash-lite"
python run_demo.py
```
Deterministic SQL rules on routine checks never call the LLM.

## Key API Payloads
* `POST /evaluate` -> `{"claim_id": "CLM-2026-0004", "source_console": "Salesforce_Health_Cloud"}`
* `POST /approve` -> `{"approval_id": "APR-104", "approver_id": "SUP_01"}`
* `POST /reject` -> `{"approval_id": "APR-005", "approver_id": "SUP_01", "reason": "Missing prior-auth"}`
* `GET /audit-log?claim_id=CLM-2026-0004`

## Infrastructure & Deployment Overview
* **Current POC Runtime (Local / Container):** FastAPI service (`app.py`) serving REST endpoints and `static/index.html`, packaged via `Dockerfile`, backed by embedded DuckDB/SQLite (`db.py`), and calling Gemini over HTTPS when `GEMINI_API_KEY` is provided.
* **Target Enterprise Payer Mapping (Not Yet Provisioned in POC):** Private network boundaries separating engagement consoles (Salesforce Health Cloud) from core adjudication data stores (TriZetto Facets), managed secret stores for API credentials, least-privilege service identities, and append-only audit storage with regulated PHI isolation.

See [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) for sequence diagrams, telemetry flow, and audit log details.

## License
Released under the [MIT License](./LICENSE).
