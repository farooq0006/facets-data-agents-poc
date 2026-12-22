"""
Standalone CLI Walkthrough for the 5 Canonical Synthetic Scenarios (SCEN-01..05).
Works immediately with DuckDB or built-in SQLite fallback.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from agents import ControlPlane
from db import PayerDB
from seed_synthetic import seed_database


def main() -> None:
    tmp_db = Path(tempfile.gettempdir()) / "facets_demo_run.db"
    if tmp_db.exists():
        tmp_db.unlink()

    db = PayerDB(db_path=tmp_db)
    seed_database(db)
    cp = ControlPlane(db)

    print(f"=== Healthcare Payer Control Plane POC Demo (backend={db.backend}) ===\n")

    for cid in ["CLM-2026-0001", "CLM-2026-0002", "CLM-2026-0003"]:
        res = cp.evaluate(cid)
        print(f"[{res['scenario_id']}] {cid} -> {res['policy_decision']} | llm_invoked={res['llm_invoked']} | db_mutated={res['db_mutated']}")

    print("\n--- HERO SCENARIO: SCEN-04 (Dry-Run Diff Output) ---")
    s4 = cp.evaluate("CLM-2026-0004")
    print(json.dumps(s4, indent=2))

    print("\n--- Supervisor Approves APR-104 as SUP_01 ---")
    apr_res = cp.approve("APR-104", "SUP_01")
    print(json.dumps(apr_res, indent=2))

    print("\n--- Idempotency Check (Re-clicking Approve) ---")
    apr_dup = cp.approve("APR-104", "SUP_01")
    print(json.dumps(apr_dup, indent=2))

    print("\n--- SCEN-05: Supervisor Rejection Test (Pend Retained) ---")
    s5 = cp.evaluate("CLM-2026-0005")
    rej_res = cp.reject(s5["approval_id"], "SUP_01", "Missing surgical prior-auth reference")
    print(json.dumps(rej_res, indent=2))

    print("\n--- Immutable AGENT_AUDIT_LOG for CLM-2026-0004 ---")
    for evt in cp.get_audit_log("CLM-2026-0004"):
        print(f"  {evt['EVENT_ID']} | {evt['AGENT_ROLE']:<18} | {evt['ACTION_TYPE']:<22} | actor={evt['ACTOR_ID']}")

    db.close()
    if tmp_db.exists():
        tmp_db.unlink()


if __name__ == "__main__":
    main()
