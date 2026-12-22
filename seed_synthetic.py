"""
Seeds 100% synthetic, zero-PHI Healthcare Payer tables matching the canonical
schema (TriZetto Facets CMC_* equivalents) and 5 webinar scenarios (SCEN-01..05).
"""
from __future__ import annotations

from db import PayerDB

SCHEMA_SQL = """
DROP TABLE IF EXISTS AGENT_TELEMETRY_SPANS;
DROP TABLE IF EXISTS AGENT_AUDIT_LOG;
DROP TABLE IF EXISTS PENDING_APPROVALS;
DROP TABLE IF EXISTS CLAIM_LINE;
DROP TABLE IF EXISTS CLAIM_HEADER;
DROP TABLE IF EXISTS ELIGIBILITY;
DROP TABLE IF EXISTS PROVIDER;
DROP TABLE IF EXISTS MEMBER;

CREATE TABLE MEMBER (
    MEMBER_ID      TEXT PRIMARY KEY,
    SUBSCRIBER_ID  TEXT NOT NULL,
    FIRST_NAME     TEXT NOT NULL,
    LAST_NAME      TEXT NOT NULL,
    BIRTH_DT       TEXT NOT NULL,
    LOB_CODE       TEXT NOT NULL
);

CREATE TABLE ELIGIBILITY (
    ELIG_ID      TEXT PRIMARY KEY,
    MEMBER_ID    TEXT NOT NULL,
    PLAN_ID      TEXT NOT NULL,
    EFF_DT       TEXT NOT NULL,
    TERM_DT      TEXT NOT NULL,
    ELIG_STATUS  TEXT NOT NULL
);

CREATE TABLE PROVIDER (
    PROVIDER_ID     TEXT PRIMARY KEY,
    NPI             TEXT NOT NULL,
    TAX_ID          TEXT NOT NULL,
    SPECIALTY_CD    TEXT NOT NULL,
    NETWORK_STATUS  TEXT NOT NULL,
    CREDENTIAL_STS  TEXT NOT NULL
);

CREATE TABLE CLAIM_HEADER (
    CLAIM_ID       TEXT PRIMARY KEY,
    SCENARIO_ID    TEXT,
    MEMBER_ID      TEXT NOT NULL,
    PROVIDER_ID    TEXT NOT NULL,
    SERVICE_DT     TEXT NOT NULL,
    TOTAL_BILLED   REAL NOT NULL,
    PAYOUT_AMOUNT  REAL NOT NULL,
    CLAIM_STATUS   TEXT NOT NULL,
    PEND_REASON_CD TEXT,
    VERSION_NUM    INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE CLAIM_LINE (
    CLAIM_ID        TEXT NOT NULL,
    LINE_SEQ        INTEGER NOT NULL,
    CPT_CD          TEXT NOT NULL,
    ICD10_PRIMARY   TEXT NOT NULL,
    LINE_CHARGE_AMT REAL NOT NULL,
    REQUIRES_AUTH   INTEGER NOT NULL DEFAULT 0,
    PRIOR_AUTH_REF  TEXT,
    PRIMARY KEY (CLAIM_ID, LINE_SEQ)
);

CREATE TABLE PENDING_APPROVALS (
    APPROVAL_ID         TEXT PRIMARY KEY,
    CLAIM_ID            TEXT NOT NULL,
    SCENARIO_ID         TEXT NOT NULL,
    PROPOSED_STATUS     TEXT NOT NULL,
    PROPOSED_PAYOUT     REAL NOT NULL,
    DIFF_SNAPSHOT_JSON  TEXT NOT NULL,
    DIFF_SHA256         TEXT NOT NULL,
    EXPECTED_VERSION    INTEGER NOT NULL,
    APPROVAL_STATUS     TEXT NOT NULL,
    CREATED_UTC         TEXT NOT NULL,
    DECIDED_BY          TEXT,
    DECIDED_UTC         TEXT
);

CREATE TABLE AGENT_AUDIT_LOG (
    EVENT_ID            TEXT PRIMARY KEY,
    CLAIM_ID            TEXT NOT NULL,
    SCENARIO_ID         TEXT,
    AGENT_ROLE          TEXT NOT NULL,
    ACTION_TYPE         TEXT NOT NULL,
    SQL_RULE_FLAGS_JSON TEXT,
    DIFF_SNAPSHOT_JSON  TEXT,
    DIFF_SHA256         TEXT,
    ACTOR_ID            TEXT NOT NULL,
    CREATED_UTC         TEXT NOT NULL
);

CREATE TABLE AGENT_TELEMETRY_SPANS (
    SPAN_ID             TEXT PRIMARY KEY,
    TRACE_ID            TEXT NOT NULL,
    PARENT_SPAN_ID      TEXT,
    CLAIM_ID            TEXT,
    SCENARIO_ID         TEXT,
    AGENT_ROLE          TEXT NOT NULL,
    OPERATION           TEXT NOT NULL,
    STATUS              TEXT NOT NULL,
    LATENCY_MS          REAL NOT NULL,
    LLM_INVOKED         INTEGER NOT NULL DEFAULT 0,
    MODEL_NAME          TEXT,
    PROMPT_TOKENS       INTEGER NOT NULL DEFAULT 0,
    OUTPUT_TOKENS       INTEGER NOT NULL DEFAULT 0,
    TOTAL_TOKENS        INTEGER NOT NULL DEFAULT 0,
    ESTIMATED_COST_USD  REAL NOT NULL DEFAULT 0.0,
    METADATA_JSON       TEXT,
    CREATED_UTC         TEXT NOT NULL
);
"""


def seed_database(db: PayerDB) -> None:
    db.executescript(SCHEMA_SQL)

    members = [
        ("MEM-1001", "SUB-9001", "Jordan", "Ellis", "1984-03-12", "COMM"),
        ("MEM-1002", "SUB-9002", "Maya", "Patel", "1976-08-22", "MA"),
        ("MEM-1003", "SUB-9003", "Devon", "Brooks", "1990-11-05", "MEDICAID"),
        ("MEM-1004", "SUB-9004", "Elena", "Rios", "1968-01-19", "COMM"),
        ("MEM-1005", "SUB-9005", "Marcus", "Lin", "1979-06-30", "MA"),
    ]
    for m in members:
        db.execute(
            "INSERT INTO MEMBER (MEMBER_ID, SUBSCRIBER_ID, FIRST_NAME, LAST_NAME, BIRTH_DT, LOB_CODE) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            m,
        )

    eligibility = [
        ("ELG-1001", "MEM-1001", "PLN-COMM-GOLD", "2026-01-01", "2026-12-31", "ACTIVE"),
        # MEM-1002 termed on 2026-06-30; SCEN-02 DOS is 2026-08-15 (lapsed!)
        ("ELG-1002", "MEM-1002", "PLN-MA-PLUS", "2026-01-01", "2026-06-30", "TERMED"),
        ("ELG-1003", "MEM-1003", "PLN-MCD-STD", "2026-01-01", "2026-12-31", "ACTIVE"),
        ("ELG-1004", "MEM-1004", "PLN-COMM-PLAT", "2026-01-01", "2026-12-31", "ACTIVE"),
        ("ELG-1005", "MEM-1005", "PLN-MA-ADV", "2026-01-01", "2026-12-31", "ACTIVE"),
    ]
    for e in eligibility:
        db.execute(
            "INSERT INTO ELIGIBILITY (ELIG_ID, MEMBER_ID, PLAN_ID, EFF_DT, TERM_DT, ELIG_STATUS) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            e,
        )

    providers = [
        ("PRV-2001", "1112223334", "99-1000001", "PCP", "INN", "ACTIVE"),
        ("PRV-2002", "2223334445", "99-1000002", "RAD", "INN", "ACTIVE"),
        ("PRV-2003", "3334445556", "99-1000003", "ONC", "INN", "ACTIVE"),
        ("PRV-2004", "4445556667", "99-1000004", "ORTHO", "INN", "ACTIVE"),
    ]
    for p in providers:
        db.execute(
            "INSERT INTO PROVIDER (PROVIDER_ID, NPI, TAX_ID, SPECIALTY_CD, NETWORK_STATUS, CREDENTIAL_STS) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            p,
        )

    claims = [
        # SCEN-01: Clean straight-through office visit ($420 <= $5,000)
        ("CLM-2026-0001", "SCEN-01", "MEM-1001", "PRV-2001", "2026-09-10", 420.00, 0.00, "PEND", "AUTO_TRIAGE", 1),
        # SCEN-02: Retroactive eligibility lapse ($650)
        ("CLM-2026-0002", "SCEN-02", "MEM-1002", "PRV-2001", "2026-08-15", 650.00, 0.00, "PEND", "ELIG_CHECK", 1),
        # SCEN-03: Prior paid claim + duplicate submission ($890 MRI)
        ("CLM-2026-0003-ORIG", "SCEN-03-ORIG", "MEM-1003", "PRV-2002", "2026-09-01", 890.00, 890.00, "PAID", None, 1),
        ("CLM-2026-0003", "SCEN-03", "MEM-1003", "PRV-2002", "2026-09-01", 890.00, 0.00, "PEND", "DUP_CHECK", 1),
        # SCEN-04 (HERO): High-dollar specialty infusion ($18,500 > $5,000 auto-cap)
        ("CLM-2026-0004", "SCEN-04", "MEM-1004", "PRV-2003", "2026-09-12", 18500.00, 0.00, "PEND", "HIGH_DOLLAR", 1),
        # SCEN-05: Missing surgical prior-auth reference ($7,200)
        ("CLM-2026-0005", "SCEN-05", "MEM-1005", "PRV-2004", "2026-09-14", 7200.00, 0.00, "PEND", "MISSING_AUTH", 1),
    ]
    for c in claims:
        db.execute(
            "INSERT INTO CLAIM_HEADER (CLAIM_ID, SCENARIO_ID, MEMBER_ID, PROVIDER_ID, SERVICE_DT, "
            "TOTAL_BILLED, PAYOUT_AMOUNT, CLAIM_STATUS, PEND_REASON_CD, VERSION_NUM) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            c,
        )

    lines = [
        ("CLM-2026-0001", 1, "99214", "Z00.00", 420.00, 0, None),
        ("CLM-2026-0002", 1, "99215", "I10", 650.00, 0, None),
        ("CLM-2026-0003-ORIG", 1, "70553", "G43.909", 890.00, 0, None),
        ("CLM-2026-0003", 1, "70553", "G43.909", 890.00, 0, None),
        ("CLM-2026-0004", 1, "96413", "C50.911", 18500.00, 1, "PA-2026-88412"),
        ("CLM-2026-0005", 1, "27447", "M17.11", 7200.00, 1, None),
    ]
    for ln in lines:
        db.execute(
            "INSERT INTO CLAIM_LINE (CLAIM_ID, LINE_SEQ, CPT_CD, ICD10_PRIMARY, LINE_CHARGE_AMT, "
            "REQUIRES_AUTH, PRIOR_AUTH_REF) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ln,
        )


if __name__ == "__main__":
    database = PayerDB()
    seed_database(database)
    print(f"Seeded 100% synthetic zero-PHI cohort into {database.db_path} (backend={database.backend}).")
    database.close()
