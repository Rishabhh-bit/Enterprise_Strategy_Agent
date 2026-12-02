import json
import logging
import time
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from opentelemetry import trace

tracer = trace.get_tracer("esa.api")
logger = logging.getLogger("esa.api")

_request_counts: dict[tuple[str, str, int], int] = defaultdict(int)
_duration_ms_sum: float = 0.0
_duration_ms_count: int = 0


async def observability_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    global _duration_ms_sum, _duration_ms_count
    req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    t0 = time.perf_counter()

    with tracer.start_as_current_span(f"{request.method} {request.url.path}") as span:
        span.set_attribute("http.request_id", req_id)
        span.set_attribute("http.method", request.method)
        span.set_attribute("http.route", request.url.path)

        response = await call_next(request)
        ms = (time.perf_counter() - t0) * 1000.0
        span.set_attribute("http.status_code", response.status_code)

    _request_counts[(request.method, request.url.path, response.status_code)] += 1
    _duration_ms_sum += ms
    _duration_ms_count += 1

    tenant_id = getattr(request.state, "tenant_id", None)
    # Section 8: log IDs and timings only; never log document text, SQL results, or secrets
    logger.info(
        json.dumps(
            {
                "request_id": req_id,
                "tenant_id": str(tenant_id) if tenant_id else None,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round(ms, 2),
            }
        )
    )
    response.headers["X-Request-Id"] = req_id
    return response


def init_observability(sentry_dsn: str) -> bool:
    """Initialize optional Sentry error reporting when ESA_SENTRY_DSN is configured."""
    if not sentry_dsn:
        return False
    try:
        import sentry_sdk  # type: ignore[import-not-found]

        sentry_sdk.init(dsn=sentry_dsn, traces_sample_rate=0.1)
        return True
    except ImportError:
        logger.warning("ESA_SENTRY_DSN is set but sentry-sdk is not installed")
        return False


def render_prometheus_metrics() -> str:
    lines = [
        "# HELP esa_http_requests_total Total HTTP requests processed",
        "# TYPE esa_http_requests_total counter",
    ]
    for (method, path, status_code), count in sorted(_request_counts.items()):
        lines.append(
            f'esa_http_requests_total{{method="{method}",'
            f'path="{path}",status="{status_code}"}} {count}'
        )
    lines.extend(
        [
            "# HELP esa_http_request_duration_ms_sum Total request duration in ms",
            "# TYPE esa_http_request_duration_ms_sum counter",
            f"esa_http_request_duration_ms_sum {_duration_ms_sum:.2f}",
            "# HELP esa_http_request_duration_ms_count Request duration sample count",
            "# TYPE esa_http_request_duration_ms_count counter",
            f"esa_http_request_duration_ms_count {_duration_ms_count}",
        ]
    )
    return "\n".join(lines) + "\n"
