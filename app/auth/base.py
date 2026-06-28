"""Auth interface + User model.

`authenticate(token) -> User` is the only contract callers depend on, so the hardcoded
provider can be replaced by Keycloak/OIDC later (docs/decisions.md ADR-007).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.rbac import Role, permissions_for


class User(BaseModel):
    identity: str
    role: Role
    permissions: list[str]
    departments: list[str] = []
    access_level: int = 0  # 0=public 1=internal 2=confidential 3=restricted

    @classmethod
    def make(
        cls,
        identity: str,
        role: Role,
        departments: list[str] | None = None,
        access_level: int = 1,
    ) -> "User":
        return cls(
            identity=identity,
            role=role,
            permissions=sorted(permissions_for(role)),
            departments=departments or [],
            access_level=access_level,
        )


class AuthError(Exception):
    """Raised when a token cannot be authenticated."""


class AuthProvider(ABC):
    @abstractmethod
    def authenticate(self, token: str) -> User:
        """Return the User for a token or raise AuthError."""
