"""Hardcoded demo auth provider. DEMO ONLY — tokens are the usernames.

Replaceable by Keycloak/OIDC behind the AuthProvider interface.
"""
from __future__ import annotations

from functools import lru_cache

from app.auth.base import AuthError, AuthProvider, User
from app.rbac import Role

# token -> User. access_level: 0 public, 1 internal, 2 confidential, 3 restricted.
_USERS: dict[str, User] = {
    "viewer": User.make("viewer", Role.VIEWER, departments=["payments"], access_level=1),
    "analyst": User.make(
        "analyst", Role.ANALYST, departments=["payments", "infra"], access_level=2
    ),
    "admin": User.make(
        "admin",
        Role.ADMINISTRATOR,
        departments=["payments", "infra", "security"],
        access_level=3,
    ),
}


class HardcodedAuthProvider(AuthProvider):
    def authenticate(self, token: str) -> User:
        user = _USERS.get((token or "").strip().lower())
        if user is None:
            raise AuthError("invalid token")
        return user.model_copy(deep=True)

    @staticmethod
    def demo_tokens() -> list[str]:
        return list(_USERS)


@lru_cache
def get_auth_provider() -> AuthProvider:
    return HardcodedAuthProvider()
