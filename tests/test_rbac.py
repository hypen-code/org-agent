from app.rbac import (
    PERM_ADMIN,
    Role,
    allowed_tools,
    can_use_tool,
    has_permission,
    permissions_for,
)


def test_role_permissions():
    assert permissions_for(Role.VIEWER) == {"chat", "search"}
    assert "analytics" in permissions_for(Role.ANALYST)
    assert PERM_ADMIN in permissions_for(Role.ADMINISTRATOR)


def test_viewer_cannot_use_admin_or_analytics():
    perms = permissions_for(Role.VIEWER)
    assert can_use_tool(perms, "knowledge_search")
    assert not can_use_tool(perms, "python_analysis")
    assert not can_use_tool(perms, "admin_action")


def test_unknown_tool_is_denied_fail_closed():
    assert not can_use_tool(permissions_for(Role.ADMINISTRATOR), "nonexistent_tool")


def test_allowed_tools_grows_with_role():
    assert set(allowed_tools(permissions_for(Role.VIEWER))) <= set(
        allowed_tools(permissions_for(Role.ADMINISTRATOR))
    )
    assert "admin_action" in allowed_tools(permissions_for(Role.ADMINISTRATOR))


def test_has_permission():
    assert has_permission(["search"], "search")
    assert not has_permission(["search"], "admin")
