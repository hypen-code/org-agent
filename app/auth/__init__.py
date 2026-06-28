"""Authentication package. Swap the provider to Keycloak later without touching callers."""
from app.auth.base import AuthError, AuthProvider, User
from app.auth.hardcoded import HardcodedAuthProvider, get_auth_provider

__all__ = ["AuthError", "AuthProvider", "User", "HardcodedAuthProvider", "get_auth_provider"]
