from __future__ import annotations

import uuid
from typing import Any

from arq.connections import RedisSettings, create_pool

from esa.config import get_settings
from esa.ingest.documents import ingest_document_file
from esa.ingest.tabular import ingest_tabular_file
from esa.runs import run_durable_execution

TABULAR_EXTENSIONS = {".csv", ".xlsx", ".json", ".parquet"}


async def ingest_file_job(
    _ctx: dict[str, Any],
    file_id_str: str,
    tenant_id_str: str,
    filename: str = "",
) -> None:
    fid = uuid.UUID(file_id_str)
    tid = uuid.UUID(tenant_id_str)
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext in TABULAR_EXTENSIONS or not filename:
        ingest_tabular_file(fid, tid)
    else:
        ingest_document_file(fid, tid)


async def enqueue_ingest_job(file_id: uuid.UUID, tenant_id: uuid.UUID, filename: str) -> None:
    pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    try:
        await pool.enqueue_job(
            "ingest_file_job",
            str(file_id),
            str(tenant_id),
            filename,
            _job_id=f"ingest:{file_id}",
        )
    finally:
        await pool.close()


async def execute_run_job(
    _ctx: dict[str, Any],
    run_id_str: str,
    tenant_id_str: str,
    user_id_str: str,
    user_email: str,
    user_role: str,
) -> None:
    await run_durable_execution(
        run_id=uuid.UUID(run_id_str),
        tenant_id=uuid.UUID(tenant_id_str),
        user_id=uuid.UUID(user_id_str),
        user_email=user_email,
        user_role=user_role,
    )


async def enqueue_run_job(
    run_id: uuid.UUID,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    user_email: str,
    user_role: str,
) -> None:
    pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    try:
        await pool.enqueue_job(
            "execute_run_job",
            str(run_id),
            str(tenant_id),
            str(user_id),
            user_email,
            user_role,
            _job_id=f"run:{run_id}",
        )
    finally:
        await pool.close()


class WorkerSettings:
    functions = [ingest_file_job, execute_run_job]
    max_tries = 3
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
