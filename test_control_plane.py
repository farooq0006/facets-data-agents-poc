"""
Automated regression suite verifying all 5 synthetic scenarios, dry-run
immutability, idempotency, rejection safety, and audit lineage.
Run with either `pytest` or `python test_control_plane.py`.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from agents import ControlPlane
from db import PayerDB
from seed_synthetic import seed_database


def _fresh_cp() -> tuple[PayerDB, ControlPlane, Path]:
    p = Path(tempfile.mktemp(suffix=".db"))
    db = PayerDB(db_path=p)
    seed_database(db)
    return db, ControlPlane(db), p


def test_scen_01_auto_release():
    db, cp, p = _fresh_cp()
    try:
        res = cp.evaluate("CLM-2026-0001")
        assert res["policy_decision"] == "AUTO_RELEASED"
        assert res["llm_invoked"] is False
        assert res["db_mutated"] is True
        row = db.fetch_one("SELECT CLAIM_STATUS, PAYOUT_AMOUNT FROM CLAIM_HEADER WHERE CLAIM_ID='CLM-2026-0001'")
        assert row["CLAIM_STATUS"] == "READY_TO_PAY"
        assert float(row["PAYOUT_AMOUNT"]) == 420.00
    finally:
        db.close()
        p.unlink(missing_ok=True)


def test_scen_02_eligibility_lapse_blocked():
    db, cp, p = _fresh_cp()
    try:
        res = cp.evaluate("CLM-2026-0002")
        assert res["policy_decision"] == "BLOCKED_BY_SQL_GATE"
        assert "ELIGIBILITY_LAPSED_ON_DOS" in res["hard_fail_reasons"]
        assert res["llm_invoked"] is False
        assert res["db_mutated"] is False
    finally:
        db.close()
        p.unlink(missing_ok=True)


def test_scen_03_duplicate_blocked():
    db, cp, p = _fresh_cp()
    try:
        res = cp.evaluate("CLM-2026-0003")
        assert res["policy_decision"] == "BLOCKED_BY_SQL_GATE"
        assert any("DUPLICATE_OF_" in r for r in res["hard_fail_reasons"])
        assert res["llm_invoked"] is False
        assert res["db_mutated"] is False
    finally:
        db.close()
        p.unlink(missing_ok=True)


def test_scen_04_hero_dry_run_approve_and_idempotency():
    db, cp, p = _fresh_cp()
    try:
        sim = cp.evaluate("CLM-2026-0004")
        assert sim["policy_decision"] == "HOLD_FOR_SUPERVISOR_APPROVAL"
        assert sim["approval_id"] == "APR-104"
        assert sim["db_mutated"] is False

        # Core table must stay untouched prior to human sign-off
        before = db.fetch_one("SELECT CLAIM_STATUS, PAYOUT_AMOUNT FROM CLAIM_HEADER WHERE CLAIM_ID='CLM-2026-0004'")
        assert before["CLAIM_STATUS"] == "PEND"
        assert float(before["PAYOUT_AMOUNT"]) == 0.0

        # Supervisor approves -> atomic commit
        apr = cp.approve("APR-104", "SUP_01")
        assert apr["status"] == "APPROVED_AND_COMMITTED"
        assert apr["db_mutated"] is True

        # Idempotent re-approval -> safe no-op
        dup = cp.approve("APR-104", "SUP_01")
        assert dup["status"] == "ALREADY_APPROVED_IDEMPOTENT"
        assert dup["db_mutated"] is False

        # 4 chronological audit events recorded
        logs = cp.get_audit_log("CLM-2026-0004")
        assert len(logs) == 4
        assert logs[-1]["ACTION_TYPE"] == "APPROVED_AND_COMMITTED"
        assert logs[-1]["ACTOR_ID"] == "SUP_01"
    finally:
        db.close()
        p.unlink(missing_ok=True)


def test_scen_05_reject_retains_pend():
    db, cp, p = _fresh_cp()
    try:
        sim = cp.evaluate("CLM-2026-0005")
        assert sim["policy_decision"] == "HOLD_FOR_SUPERVISOR_APPROVAL"
        rej = cp.reject(sim["approval_id"], "SUP_01", "Missing surgical prior-auth")
        assert rej["status"] == "REJECTED_PEND_RETAINED"
        assert rej["db_mutated"] is False
        row = db.fetch_one("SELECT CLAIM_STATUS FROM CLAIM_HEADER WHERE CLAIM_ID='CLM-2026-0005'")
        assert row["CLAIM_STATUS"] == "PEND"
    finally:
        db.close()
        p.unlink(missing_ok=True)




def test_traceability_and_telemetry():
    db, cp, p = _fresh_cp()
    try:
        s1 = cp.evaluate("CLM-2026-0001")
        s2 = cp.evaluate("CLM-2026-0002")
        s3 = cp.evaluate("CLM-2026-0003")
        s4 = cp.evaluate("CLM-2026-0004")

        assert s1["trace_id"] and s4["trace_id"]
        trace_spans = cp.get_trace(s4["trace_id"])
        assert len(trace_spans) == 4  # root + ValidationAgent + OperationalAgent + AuthorizationAgent

        summary = cp.get_telemetry_summary()
        assert summary["total_evaluations"] == 4
        assert summary["sql_only_evaluations"] == 3
        assert summary["llm_evaluations"] == 1
        assert summary["sql_filter_ratio_pct"] == 75.0
        assert s2["token_usage"]["total_tokens"] == 0
        assert s3["token_usage"]["total_tokens"] == 0
    finally:
        db.close()
        p.unlink(missing_ok=True)


if __name__ == "__main__":
    tests = [
        test_scen_01_auto_release,
        test_scen_02_eligibility_lapse_blocked,
        test_scen_03_duplicate_blocked,
        test_scen_04_hero_dry_run_approve_and_idempotency,
        test_scen_05_reject_retains_pend,
        test_traceability_and_telemetry,
    ]
    for t in tests:
        t()
        print(f"PASS: {t.__name__}")
    print(f"\nAll {len(tests)} control-plane tests passed.")
