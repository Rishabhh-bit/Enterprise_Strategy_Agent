import uuid
from typing import Any

from arq.connections import RedisSettings

from esa.config import get_settings
from esa.ingest.tabular import ingest_tabular_file


async def ingest_tabular_job(
    ctx: dict[str, Any], file_id_str: str, tenant_id_str: str
) -> None:
    ingest_tabular_file(uuid.UUID(file_id_str), uuid.UUID(tenant_id_str))


class WorkerSettings:
    functions = [ingest_tabular_job]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
