from __future__ import annotations

import uuid
from typing import Any

from arq.connections import RedisSettings, create_pool

from esa.config import get_settings
from esa.ingest.documents import ingest_document_file
from esa.ingest.tabular import ingest_tabular_file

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


class WorkerSettings:
    functions = [ingest_file_job]
    max_tries = 3
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
