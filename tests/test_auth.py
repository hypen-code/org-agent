import pytest

from app.auth import AuthError, get_auth_provider
from app.rbac import PERM_ADMIN, Role


def test_authenticate_valid_tokens():
    p = get_auth_provider()
    assert p.authenticate("viewer").role == Role.VIEWER
    assert p.authenticate("analyst").role == Role.ANALYST
    admin = p.authenticate("admin")
    assert admin.role == Role.ADMINISTRATOR
    assert PERM_ADMIN in admin.permissions


def test_authenticate_invalid_token():
    with pytest.raises(AuthError):
        get_auth_provider().authenticate("nobody")


def test_access_level_ordering():
    p = get_auth_provider()
    assert p.authenticate("viewer").access_level < p.authenticate("admin").access_level
