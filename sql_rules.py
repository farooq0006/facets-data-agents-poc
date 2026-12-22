"""
Deterministic SQL Rule Gate (Layer 2).
Evaluates identically every run at near-zero token cost (~$0 LLM).
"""
from __future__ import annotations

from typing import Any, Dict

from db import PayerDB

AUTO_RELEASE_CAP = 5000.00


def run_deterministic_sql_gate(db: PayerDB, claim_id: str) -> Dict[str, Any]:
    claim = db.fetch_one(
        """
        SELECT h.CLAIM_ID, h.SCENARIO_ID, h.MEMBER_ID, h.PROVIDER_ID,
               h.SERVICE_DT, h.TOTAL_BILLED, h.PAYOUT_AMOUNT, h.CLAIM_STATUS,
               h.PEND_REASON_CD, h.VERSION_NUM,
               l.CPT_CD, l.REQUIRES_AUTH, l.PRIOR_AUTH_REF,
               p.NETWORK_STATUS, p.CREDENTIAL_STS
        FROM CLAIM_HEADER h
        JOIN CLAIM_LINE l ON h.CLAIM_ID = l.CLAIM_ID AND l.LINE_SEQ = 1
        JOIN PROVIDER p ON h.PROVIDER_ID = p.PROVIDER_ID
        WHERE h.CLAIM_ID = ?
        """,
        (claim_id,),
    )
    if not claim:
        raise ValueError(f"Claim not found: {claim_id}")

    # Rule 1: Active Eligibility on Date of Service (DOS)
    elig = db.fetch_one(
        """
        SELECT ELIG_ID, PLAN_ID, ELIG_STATUS
        FROM ELIGIBILITY
        WHERE MEMBER_ID = ?
          AND ELIG_STATUS = 'ACTIVE'
          AND ? BETWEEN EFF_DT AND TERM_DT
        """,
        (claim["MEMBER_ID"], claim["SERVICE_DT"]),
    )
    eligibility_active = elig is not None

    # Rule 2: 4-Key Exact Duplicate Check (Member + Provider + DOS + CPT)
    dup = db.fetch_one(
        """
        SELECT h.CLAIM_ID
        FROM CLAIM_HEADER h
        JOIN CLAIM_LINE l ON h.CLAIM_ID = l.CLAIM_ID
        WHERE h.MEMBER_ID = ?
          AND h.PROVIDER_ID = ?
          AND h.SERVICE_DT = ?
          AND l.CPT_CD = ?
          AND h.CLAIM_ID != ?
          AND h.CLAIM_STATUS IN ('PAID', 'READY_TO_PAY')
        """,
        (claim["MEMBER_ID"], claim["PROVIDER_ID"], claim["SERVICE_DT"], claim["CPT_CD"], claim_id),
    )
    duplicate_detected = dup is not None

    # Rule 3: Provider Active & In-Network
    provider_valid = (claim["NETWORK_STATUS"] == "INN" and claim["CREDENTIAL_STS"] == "ACTIVE")

    # Rule 4: High-Dollar Auto-Release Threshold ($5,000)
    exceeds_auto_threshold = float(claim["TOTAL_BILLED"]) > AUTO_RELEASE_CAP

    # Rule 5: Prior Auth Reference Present When Required
    missing_prior_auth = bool(claim["REQUIRES_AUTH"]) and not bool(claim["PRIOR_AUTH_REF"])

    hard_fail_reasons = []
    if not eligibility_active:
        hard_fail_reasons.append("ELIGIBILITY_LAPSED_ON_DOS")
    if duplicate_detected:
        hard_fail_reasons.append(f"DUPLICATE_OF_{dup['CLAIM_ID']}")
    if not provider_valid:
        hard_fail_reasons.append("PROVIDER_INACTIVE_OR_OON")

    return {
        "claim": claim,
        "sql_checks": {
            "eligibility_active_on_dos": eligibility_active,
            "duplicate_claim_detected": duplicate_detected,
            "provider_valid_inn": provider_valid,
            "exceeds_auto_threshold": exceeds_auto_threshold,
            "missing_prior_auth_ref": missing_prior_auth,
        },
        "hard_fail_reasons": hard_fail_reasons,
        "llm_invoked": False,
    }
