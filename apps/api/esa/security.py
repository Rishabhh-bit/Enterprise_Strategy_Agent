from __future__ import annotations

import time
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException, Request, Response, status
from fastapi.responses import JSONResponse

from esa.config import get_settings

_memory_windows: dict[str, list[float]] = defaultdict(list)


def clear_memory_rate_limits() -> None:
    _memory_windows.clear()


def check_auth_rate_limit(
    scope: str,
    key: str,
    limit: int = 5,
    window_seconds: int = 900,
) -> None:
    """Redis sliding-window rate limiter with in-memory fallback."""
    now = time.time()
    cutoff = now - window_seconds
    full_key = f"ratelimit:{scope}:{key}"

    try:
        import redis

        r = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=1.0)
        pipe = r.pipeline()
        pipe.zremrangebyscore(full_key, "-inf", cutoff)
        pipe.zcard(full_key)
        pipe.zadd(full_key, {f"{now}:{uuid.uuid4().hex[:8]}": now})
        pipe.expire(full_key, window_seconds)
        _, count, _, _ = pipe.execute()
        r.close()
        if int(count) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Please try again later.",
                headers={"Retry-After": str(window_seconds)},
            )
        return
    except HTTPException:
        raise
    except Exception:
        pass

    entries = [ts for ts in _memory_windows[full_key] if ts > cutoff]
    if len(entries) >= limit:
        _memory_windows[full_key] = entries
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Please try again later.",
            headers={"Retry-After": str(window_seconds)},
        )
    entries.append(now)
    _memory_windows[full_key] = entries


def verify_turnstile_token(token: str | None, remote_ip: str = "") -> None:
    secret = get_settings().esa_turnstile_secret
    if not secret:
        return
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Captcha verification required",
        )
    resp = httpx.post(
        "https://challenges.cloudflare.com/turnstile/v0/siteverify",
        data={"secret": secret, "response": token, "remoteip": remote_ip},
        timeout=5.0,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Captcha verification failed",
        )


def _extract_origin(request: Request) -> str | None:
    origin = request.headers.get("origin")
    if origin:
        return origin.rstrip("/")
    referer = request.headers.get("referer")
    if referer:
        parsed = urlparse(referer)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}"
    return None


async def csrf_origin_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        settings = get_settings()
        origin = _extract_origin(request)
        allowed = {o.rstrip("/") for o in settings.allowed_cors_origins()}
        host = request.headers.get("host")
        if host:
            allowed.add(f"{request.url.scheme}://{host}")
        if origin is not None and origin not in allowed:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "CSRF origin mismatch"},
            )
        if (
            settings.esa_env == "prod"
            and origin is None
            and not request.url.path.startswith("/stripe/webhook")
        ):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Missing Origin header"},
            )
    return await call_next(request)
