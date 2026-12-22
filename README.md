# Healthcare Payer Facets Data Agents POC (Zero-PHI)

Reference backend and control-plane implementation pairing **Salesforce Health Cloud** (engagement / examiner desktop) with **TriZetto Facets** (canonical adjudication schema) through a deterministic Maker-Checker AI control plane using **FastAPI**, **DuckDB** (with SQLite fallback), and **Gemini** (`gemini-3.5-flash-lite`). Built with 100% synthetic data and zero PHI.


## Walkthrough Video & Slides
* **14-Minute Walkthrough & Demo:** [Watch on LinkedIn](https://lnkd.in/p/dqGNFtMS)

## Architecture & Control Plane Flow

```mermaid
flowchart LR
    A["Intake: EDI / 837 / FHIR / Salesforce Health Cloud"] --> B["FastAPI Control Plane"]
    B --> C{"Deterministic SQL Gate<br/>DuckDB Read-Only"}
    C -->|Routine Checks| D["Auto-Release or Block<br/>Zero LLM Calls"]
    C -->|Exception / High-Dollar| E["OperationalAgent + Gemini<br/>Dry-Run Diff Preview"]
    E --> F["Human Supervisor Approval<br/>Approve / Reject"]
    F --> G["Append-Only Audit Log<br/>SHA-256 + Approval ID + UTC"]
```

1. **Intake & Validation:** Claims or prior authorization events enter via `POST /evaluate` and pass through `ValidationAgent` and schema checks.
2. **Deterministic SQL Gate:** `sql_rules.py` evaluates active eligibility on date of service, four-key duplicate checks, provider active/network checks, prior-auth references, and dollar caps without calling an LLM.
3. **Dry-Run Simulation & Exception Synthesis:** Exceptions or high-dollar claims generate a `db_mutated=False` preview with a SHA-256 diff hash, and `OperationalAgent` can synthesize context with `gemini-3.5-flash-lite` when `GEMINI_API_KEY` is set.
4. **Maker-Checker Decision:** Supervisors approve (`POST /approve` idempotently) or reject (`POST /reject`), while `AGENT_AUDIT_LOG` records each decision with a UTC timestamp.

## Files Included
* `db.py` — Database adapter supporting DuckDB (default when installed) with an automatic SQLite fallback for instant zero-dependency testing.
* `seed_synthetic.py` — Seeds 100% synthetic zero-PHI tables (`MEMBER`, `ELIGIBILITY`, `PROVIDER`, `CLAIM_HEADER`, `CLAIM_LINE`, `PENDING_APPROVALS`, `AGENT_AUDIT_LOG`) covering `SCEN-01` through `SCEN-05`.
* `sql_rules.py` — Deterministic SQL Gate (active eligibility on DOS, 4-key duplicate check, provider INN/active check, $5,000 auto-release cap, prior-auth reference check).
* `agents.py` — `ValidationAgent`, `OperationalAgent` (optional `gemini-3.5-flash-lite` synthesis when `GEMINI_API_KEY` is set), Dry-Run Simulator (`db_mutated=False` + SHA-256 diff hash), `AuthorizationAgent`, idempotent `approve()`, and safe `reject()`.
* `app.py` — FastAPI REST server exposing `/health`, `/seed`, `/scenarios`, `/evaluate`, `/simulate`, `/approve`, `/reject`, and `/audit-log`.
* `telemetry.py` — Token usage and cost telemetry helpers.
* `static/index.html` — Local dashboard UI for running scenarios and inspecting results.
* `run_demo.py` — Standalone CLI walkthrough of scenarios and `AGENT_AUDIT_LOG` timeline.
* `test_control_plane.py` — Automated regression tests runnable via `pytest` or `python test_control_plane.py`.
* `Dockerfile` and `requirements.txt` — Container build definition and Python dependencies.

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
