from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from esa.config import get_settings
from esa.db import verify_non_superuser_db_role
from esa.observability import observability_middleware, render_prometheus_metrics
from esa.routers.admin import router as admin_router
from esa.routers.auth import router as auth_router
from esa.routers.billing import router as billing_router
from esa.routers.briefs import router as briefs_router
from esa.routers.demo import router as demo_router
from esa.routers.files import router as files_router
from esa.routers.results import router as results_router
from esa.routers.threads import router as threads_router
from esa.routers.watches import router as watches_router
from esa.security import csrf_origin_middleware


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    verify_non_superuser_db_role()
    yield


app = FastAPI(title="Enterprise Strategy Agent API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.middleware("http")(observability_middleware)
app.middleware("http")(csrf_origin_middleware)

app.include_router(admin_router)
app.include_router(auth_router)
app.include_router(billing_router)
app.include_router(briefs_router)
app.include_router(demo_router)
app.include_router(files_router)
app.include_router(results_router)
app.include_router(threads_router)
app.include_router(watches_router)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=render_prometheus_metrics(), media_type="text/plain; version=0.0.4")
