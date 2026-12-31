"""Exact reviewed mappings for this fixed exercise only."""

CATALOG = [
    {
        "id": "IAC-001",
        "owner": "SRE",
        "objective": "Approve changes",
        "framework": "NIST SP 800-53 Rev. 5 CM-3 Configuration Change Control",
        "implementation": "protected review",
        "evidence": "ticket and revision",
        "frequency": "each change",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to SRE",
        "risk": "high",
        "exception_process": "independent risk review",
    },
    {
        "id": "IAC-002",
        "owner": "Security",
        "objective": "Limit privileges",
        "framework": "NIST SP 800-53 Rev. 5 AC-6 Least Privilege",
        "implementation": "scoped deployment role",
        "evidence": "access decision log",
        "frequency": "each change",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to Security",
        "risk": "high",
        "exception_process": "independent risk review",
    },
    {
        "id": "IAC-003",
        "owner": "DBRE",
        "objective": "Encrypt stored data",
        "framework": "NIST SP 800-53 Rev. 5 SC-28 Protection of Information at Rest",
        "implementation": "encrypted backend",
        "evidence": "key and encryption inventory",
        "frequency": "daily",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to DBRE",
        "risk": "high",
        "exception_process": "independent risk review",
    },
    {
        "id": "IAC-004",
        "owner": "SRE",
        "objective": "Enforce configuration",
        "framework": "NIST SP 800-53 Rev. 5 CM-6 Configuration Settings",
        "implementation": "plan policy gate",
        "evidence": "denied test and active policy version",
        "frequency": "each change",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to SRE",
        "risk": "high",
        "exception_process": "independent risk review",
    },
    {
        "id": "IAC-005",
        "owner": "Security",
        "objective": "Protect audit records",
        "framework": "NIST SP 800-53 Rev. 5 AU-9 Protection of Audit Information",
        "implementation": "restricted archive",
        "evidence": "access and retention test",
        "frequency": "daily",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to Security",
        "risk": "high",
        "exception_process": "independent risk review",
    },
    {
        "id": "IAC-006",
        "owner": "DBRE",
        "objective": "Recover service",
        "framework": "NIST SP 800-53 Rev. 5 CP-10 System Recovery and Reconstitution",
        "implementation": "isolated recovery workflow",
        "evidence": "restore timeline and reconciliation",
        "frequency": "quarterly",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to DBRE",
        "risk": "high",
        "exception_process": "independent risk review",
    },
    {
        "id": "IAC-007",
        "owner": "SRE",
        "objective": "Monitor drift",
        "framework": "NIST SP 800-53 Rev. 5 CA-7 Continuous Monitoring",
        "implementation": "inventory comparison",
        "evidence": "coverage and drift report",
        "frequency": "daily",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to SRE",
        "risk": "high",
        "exception_process": "independent risk review",
    },
    {
        "id": "IAC-008",
        "owner": "Security",
        "objective": "Review risk response",
        "framework": "NIST SP 800-53 Rev. 5 RA-7 Risk Response",
        "implementation": "exception registry",
        "evidence": "approval and expiration review",
        "frequency": "daily",
        "scope": "test/account-001",
        "retention": "lab-archive",
        "failure_response": "hold and escalate to Security",
        "risk": "high",
        "exception_process": "independent risk review",
    },
]
REQUIRED = [r["id"] for r in CATALOG]


def assess(items):
    if not isinstance(items, list) or len(items) != len(CATALOG):
        return ["catalog size invalid"]
    if any(not isinstance(r, dict) or not isinstance(r.get("id"), str) for r in items):
        return ["catalog row invalid"]
    return (
        []
        if sorted(items, key=lambda r: r["id"]) == CATALOG
        else ["unreviewed control mapping"]
    )
