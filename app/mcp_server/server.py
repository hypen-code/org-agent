"""Dummy enterprise data exposed over MCP.

Three tools: employee_directory, service_catalog, incident_records. Data is static
and in-memory — this is a stand-in for real enterprise systems.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("org-enterprise-data", host="0.0.0.0", port=8001)

_EMPLOYEES = [
    {
        "id": "E001", "name": "Ada Lovelace", "department": "payments", "role": "Staff Engineer",
        "email": "ada.lovelace@commercialbank.internal", "phone": "+1-555-0101",
        "location": "London HQ – Floor 3", "manager": "Grace Hopper",
        "skills": ["Python", "Kafka", "Distributed Systems", "Payments Protocol"],
        "start_date": "2021-03-15", "slack": "@ada.lovelace",
    },
    {
        "id": "E002", "name": "Alan Turing", "department": "infra", "role": "SRE Lead",
        "email": "alan.turing@commercialbank.internal", "phone": "+1-555-0102",
        "location": "London HQ – Floor 5", "manager": "Grace Hopper",
        "skills": ["Kubernetes", "Terraform", "Incident Response", "Observability", "Go"],
        "start_date": "2019-07-01", "slack": "@alan.turing",
    },
    {
        "id": "E003", "name": "Grace Hopper", "department": "security", "role": "Security Architect",
        "email": "grace.hopper@commercialbank.internal", "phone": "+1-555-0103",
        "location": "New York – Floor 12", "manager": "CTO",
        "skills": ["AppSec", "Threat Modelling", "RBAC Design", "Compliance", "Cryptography"],
        "start_date": "2017-11-20", "slack": "@grace.hopper",
    },
    {
        "id": "E004", "name": "Katherine Johnson", "department": "payments", "role": "Data Analyst",
        "email": "katherine.johnson@commercialbank.internal", "phone": "+1-555-0104",
        "location": "London HQ – Floor 3", "manager": "Ada Lovelace",
        "skills": ["SQL", "Python", "Data Pipelines", "Transaction Analytics", "dbt"],
        "start_date": "2022-05-10", "slack": "@katherine.johnson",
    },
    {
        "id": "E005", "name": "Dennis Ritchie", "department": "infra", "role": "Platform Engineer",
        "email": "dennis.ritchie@commercialbank.internal", "phone": "+1-555-0105",
        "location": "Remote – US East", "manager": "Alan Turing",
        "skills": ["C/C++", "Linux Kernel", "Networking", "Storage Systems"],
        "start_date": "2020-09-01", "slack": "@dennis.ritchie",
    },
]
_SERVICES = [
    {
        "name": "checkout-api", "owner": "payments", "tier": "tier-1", "sla": "99.95%",
        "description": "Customer-facing REST API handling checkout flows and order placement.",
        "on_call": "ada.lovelace@commercialbank.internal",
        "team_size": 6, "language": "Python/FastAPI",
        "dependencies": ["payment-gateway", "ledger-service"],
        "endpoint": "https://checkout.internal.commercialbank.com",
        "runbook": "https://wiki.internal/runbooks/checkout-api",
    },
    {
        "name": "payment-gateway", "owner": "payments", "tier": "tier-1", "sla": "99.99%",
        "description": "Core payment processing gateway; interfaces with card networks and banks.",
        "on_call": "ada.lovelace@commercialbank.internal",
        "team_size": 8, "language": "Java/Spring",
        "dependencies": ["ledger-service", "fraud-detection"],
        "endpoint": "https://gateway.internal.commercialbank.com",
        "runbook": "https://wiki.internal/runbooks/payment-gateway",
    },
    {
        "name": "ledger-service", "owner": "payments", "tier": "tier-1", "sla": "99.9%",
        "description": "Double-entry ledger service; source of truth for all financial transactions.",
        "on_call": "katherine.johnson@commercialbank.internal",
        "team_size": 4, "language": "Go",
        "dependencies": ["postgres-cluster"],
        "endpoint": "https://ledger.internal.commercialbank.com",
        "runbook": "https://wiki.internal/runbooks/ledger-service",
    },
    {
        "name": "service-mesh", "owner": "infra", "tier": "tier-1", "sla": "99.95%",
        "description": "Istio-based service mesh providing mTLS, traffic management, and observability.",
        "on_call": "alan.turing@commercialbank.internal",
        "team_size": 3, "language": "Go/Envoy",
        "dependencies": [],
        "endpoint": "https://mesh-control.internal.commercialbank.com",
        "runbook": "https://wiki.internal/runbooks/service-mesh",
    },
    {
        "name": "fraud-detection", "owner": "security", "tier": "tier-2", "sla": "99.5%",
        "description": "Real-time ML-based fraud scoring for every payment transaction.",
        "on_call": "grace.hopper@commercialbank.internal",
        "team_size": 5, "language": "Python/MLflow",
        "dependencies": ["payment-gateway", "feature-store"],
        "endpoint": "https://fraud.internal.commercialbank.com",
        "runbook": "https://wiki.internal/runbooks/fraud-detection",
    },
]
_INCIDENTS = [
    {
        "id": "INC-PAY-001", "service": "checkout-api", "severity": "SEV2", "status": "resolved",
        "title": "Payment failure on checkout-api (upstream gateway timeout)",
        "root_cause": "Upstream gateway timeout causing payment processing failures",
        "impact": "~19 min degraded payment throughput, ~4112 failed transactions",
        "started_at": "2026-06-15T02:14Z", "resolved_at": "2026-06-15T02:33Z", "duration_min": 19,
        "resolution": "Failover to standby checkout-api and remediation of the upstream gateway timeout",
        "follow_up": "Add alerting and capacity headroom to prevent recurrence",
    },
    {
        "id": "INC-PAY-002", "service": "checkout-api", "severity": "SEV1", "status": "resolved",
        "title": "Checkout API complete outage",
        "root_cause": "DB connection pool exhaustion after bad deployment",
        "impact": "~34 min full outage, ~8900 failed checkouts",
        "started_at": "2026-02-08T14:05Z", "resolved_at": "2026-02-08T14:39Z", "duration_min": 34,
        "resolution": "Rolled back deployment; increased pool size and added overflow alerting",
        "follow_up": "Add pre-deploy canary checks on connection pool headroom",
    },
    {
        "id": "INC-INFRA-001", "service": "service-mesh", "severity": "SEV3", "status": "resolved",
        "title": "Service mesh elevated latency",
        "root_cause": "Misconfigured Envoy retry policy causing retry storms",
        "impact": "~8 min p99 latency >2s across internal services",
        "started_at": "2026-03-22T09:30Z", "resolved_at": "2026-03-22T09:38Z", "duration_min": 8,
        "resolution": "Reverted retry policy config; patched Envoy circuit-breaker settings",
        "follow_up": "Validate retry policy in staging before applying to prod",
    },
    {
        "id": "INC-SEC-001", "service": "fraud-detection", "severity": "SEV2", "status": "resolved",
        "title": "Fraud model scoring delays causing transaction timeouts",
        "root_cause": "Feature store latency spike due to cold cache after restart",
        "impact": "~20 min elevated fraud-check latency; ~300 transactions timed out",
        "started_at": "2026-04-10T18:00Z", "resolved_at": "2026-04-10T18:20Z", "duration_min": 20,
        "resolution": "Warmed feature store cache; added readiness probe before routing traffic",
        "follow_up": "Pre-warm cache as part of restart runbook",
    },
]

# Words shorter than 4 chars are likely stop words (of, a, is, in, the, and, …)
_STOP_MIN_LEN = 4


def _match(rows: list[dict], query: str, primary_fields: list[str] | None = None) -> list[dict]:
    """Match rows where ANY meaningful query word appears in ANY field value.

    If primary_fields is given, only those fields are searched (avoids false positives
    from secondary fields like 'manager' matching another person's name).
    """
    q = (query or "").strip().lower()
    if not q:
        return rows
    words = [w for w in q.split() if len(w) >= _STOP_MIN_LEN]
    if not words:
        return rows

    def _values(r: dict) -> list:
        if primary_fields:
            return [r[k] for k in primary_fields if k in r]
        return list(r.values())

    matched = [
        r for r in rows
        if any(word in str(v).lower() for word in words for v in _values(r))
    ]
    return matched  # return empty list when nothing matches — caller should say "not found"


_EMPLOYEE_PRIMARY = ["id", "name", "department", "role", "email", "slack"]


@mcp.tool()
def employee_directory(query: str = "") -> list[dict]:
    """Look up employees by name, department, or role."""
    return _match(_EMPLOYEES, query, primary_fields=_EMPLOYEE_PRIMARY)


@mcp.tool()
def service_catalog(query: str = "") -> list[dict]:
    """Look up services by name, owning team, or tier."""
    return _match(_SERVICES, query)


@mcp.tool()
def incident_records(query: str = "") -> list[dict]:
    """Look up incident records by id, service, severity, or status."""
    return _match(_INCIDENTS, query)
