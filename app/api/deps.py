"""FastAPI dependencies: authentication and per-user rate limiting.

Order at the route: auth -> rate limit -> validation -> input guardrail -> graph.
"""
from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Request

from app.auth import AuthError, User, get_auth_provider
from app.ratelimit import get_rate_limiter


def get_current_user(
    x_user_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> User:
    token = x_user_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    if not token:
        raise HTTPException(status_code=401, detail="missing auth token")
    try:
        return get_auth_provider().authenticate(token)
    except AuthError:
        raise HTTPException(status_code=401, detail="invalid auth token") from None


async def enforce_rate_limit(
    request: Request, user: User = Depends(get_current_user)
) -> User:
    result = await get_rate_limiter().consume(user.identity)
    request.state.ratelimit = result
    if not result.allowed:
        retry = "" if result.retry_after == float("inf") else str(round(result.retry_after, 2))
        raise HTTPException(
            status_code=429,
            detail="rate limit exceeded",
            headers={
                "Retry-After": retry,
                "X-RateLimit-Limit": str(result.capacity),
                "X-RateLimit-Remaining": str(int(result.remaining)),
            },
        )
    return user
