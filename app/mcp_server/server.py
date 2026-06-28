"""Dummy enterprise data exposed over MCP.

Three tools: employee_directory, service_catalog, incident_records. Data is static
and in-memory — this is a stand-in for real enterprise systems.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("org-enterprise-data", host="0.0.0.0", port=8001)

_EMPLOYEES = [
    {"id": "E001", "name": "Ada Lovelace", "department": "payments", "role": "Staff Engineer"},
    {"id": "E002", "name": "Alan Turing", "department": "infra", "role": "SRE Lead"},
    {"id": "E003", "name": "Grace Hopper", "department": "security", "role": "Security Architect"},
    {"id": "E004", "name": "Katherine Johnson", "department": "payments", "role": "Data Analyst"},
]
_SERVICES = [
    {"name": "checkout-api", "owner": "payments", "tier": "tier-1", "sla": "99.95%"},
    {"name": "payment-gateway", "owner": "payments", "tier": "tier-1", "sla": "99.99%"},
    {"name": "ledger-service", "owner": "payments", "tier": "tier-1", "sla": "99.9%"},
    {"name": "service-mesh", "owner": "infra", "tier": "tier-1", "sla": "99.95%"},
]
_INCIDENTS = [
    {"id": "INC-PAY-001", "service": "payment-gateway", "severity": "SEV2", "status": "resolved"},
    {"id": "INC-PAY-002", "service": "checkout-api", "severity": "SEV1", "status": "resolved"},
    {"id": "INC-INFRA-001", "service": "service-mesh", "severity": "SEV3", "status": "resolved"},
]


def _match(rows: list[dict], query: str) -> list[dict]:
    q = (query or "").strip().lower()
    if not q:
        return rows
    return [r for r in rows if any(q in str(v).lower() for v in r.values())] or rows


@mcp.tool()
def employee_directory(query: str = "") -> list[dict]:
    """Look up employees by name, department, or role."""
    return _match(_EMPLOYEES, query)


@mcp.tool()
def service_catalog(query: str = "") -> list[dict]:
    """Look up services by name, owning team, or tier."""
    return _match(_SERVICES, query)


@mcp.tool()
def incident_records(query: str = "") -> list[dict]:
    """Look up incident records by id, service, severity, or status."""
    return _match(_INCIDENTS, query)
