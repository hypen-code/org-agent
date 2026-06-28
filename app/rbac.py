"""Role-based access control.

Authorization is enforced in code at the tool boundary, never by the LLM
(docs/decisions.md ADR-006). This module is the single source of truth for which
permission each role holds and which permission each tool requires.
"""
from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    VIEWER = "Viewer"
    ANALYST = "Analyst"
    ADMINISTRATOR = "Administrator"


# Permission tokens used by tools.
PERM_CHAT = "chat"
PERM_SEARCH = "search"
PERM_ANALYTICS = "analytics"  # Python Analysis tool
PERM_MCP = "mcp"
PERM_ADMIN = "admin"  # administrative / sensitive actions

_ROLE_PERMISSIONS: dict[Role, set[str]] = {
    Role.VIEWER: {PERM_CHAT, PERM_SEARCH},
    Role.ANALYST: {PERM_CHAT, PERM_SEARCH, PERM_ANALYTICS, PERM_MCP},
    Role.ADMINISTRATOR: {PERM_CHAT, PERM_SEARCH, PERM_ANALYTICS, PERM_MCP, PERM_ADMIN},
}

# tool name -> required permission
TOOL_PERMISSIONS: dict[str, str] = {
    "knowledge_search": PERM_SEARCH,
    "python_analysis": PERM_ANALYTICS,
    "mcp_employee_directory": PERM_MCP,
    "mcp_service_catalog": PERM_MCP,
    "mcp_incident_records": PERM_MCP,
    "admin_action": PERM_ADMIN,
}


def permissions_for(role: Role) -> set[str]:
    return set(_ROLE_PERMISSIONS.get(role, set()))


def has_permission(permissions: list[str] | set[str], permission: str) -> bool:
    return permission in set(permissions)


def can_use_tool(permissions: list[str] | set[str], tool_name: str) -> bool:
    required = TOOL_PERMISSIONS.get(tool_name)
    # Unknown tools are denied by default (fail closed).
    if required is None:
        return False
    return has_permission(permissions, required)


def allowed_tools(permissions: list[str] | set[str]) -> list[str]:
    """Tools this permission set may bind to the agent (defense layer 1)."""
    return [t for t in TOOL_PERMISSIONS if can_use_tool(permissions, t)]
