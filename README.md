# Healthcare Payer Governed Data Agents POC (Zero-PHI)

Reference backend implementation pairing **Salesforce Health Cloud** (engagement / examiner desktop) with **TriZetto Facets** (canonical adjudication schema) through a deterministic **Maker-Checker AI Control Plane**.

## Files Included
- `db.py` — Database adapter supporting **DuckDB** (default when installed) with an automatic **SQLite** fallback for instant zero-dependency testing.
- `seed_synthetic.py` — Seeds 100% synthetic zero-PHI tables (`MEMBER`, `ELIGIBILITY`, `PROVIDER`, `CLAIM_HEADER`, `CLAIM_LINE`, `PENDING_APPROVALS`, `AGENT_AUDIT_LOG`) covering `SCEN-01` through `SCEN-05`.
- `sql_rules.py` — Deterministic SQL Gate (active eligibility on DOS, 4-key duplicate check, provider INN/active check, $5,000 auto-release cap, prior-auth reference check).
- `agents.py` — `ValidationAgent`, `OperationalAgent` (optional Gemini 2.5 Flash synthesis when `GEMINI_API_KEY` is set), Dry-Run Simulator (`db_mutated=False` + SHA-256 diff hash), `AuthorizationAgent`, idempotent `approve()`, and safe `reject()`.
- `app.py` — FastAPI REST server exposing `/health`, `/seed`, `/scenarios`, `/evaluate`, `/simulate`, `/approve`, `/reject`, and `/audit-log`.
- `run_demo.py` — Standalone CLI walkthrough of all 5 scenarios + 4-event `AGENT_AUDIT_LOG` timeline.
- `test_control_plane.py` — Automated regression tests runnable via `pytest` or `python test_control_plane.py`.

## Quick Start (Windows PowerShell / VS Code)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. Seed DuckDB synthetic database
python seed_synthetic.py

# 2. Run the automated regression suite
pytest -v

# 3. Run the end-to-end CLI demo
python run_demo.py

# 4. Start the FastAPI server (Swagger UI at http://localhost:8000/docs)
uvicorn app:app --reload --port 8000
```

## Optional: Enable Live Gemini LLM Synthesis on Exceptions (SCEN-04 / SCEN-05)
```powershell
pip install google-genai
$env:GEMINI_API_KEY="your-key-here"
python run_demo.py
```
Deterministic SQL rules (`SCEN-01`, `SCEN-02`, `SCEN-03`) never call the LLM.

## Key API Payloads
- `POST /evaluate` -> `{"claim_id": "CLM-2026-0004", "source_console": "Salesforce_Health_Cloud"}`
- `POST /approve`  -> `{"approval_id": "APR-104", "approver_id": "SUP_01"}`
- `POST /reject`   -> `{"approval_id": "APR-005", "approver_id": "SUP_01", "reason": "Missing prior-auth"}`
- `GET  /audit-log?claim_id=CLM-2026-0004`

## Walkthrough Video & Slides
* **14-Minute Walkthrough & Demo:** [Watch on LinkedIn](https://lnkd.in/p/dqGNFtMS)
