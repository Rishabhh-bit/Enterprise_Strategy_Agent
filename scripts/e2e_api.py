from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "apps" / "api"
sys.path.insert(0, str(API_DIR))

TEST_DB_NAME = "esa_test"
TEST_BUCKET = "esa-test"

MIGRATOR_ADMIN_URL = os.environ.get(
    "ESA_TEST_ADMIN_URL", "postgresql+psycopg://esa_migrator:esa_migrator@localhost:5432/postgres"
)
MIGRATOR_DB_URL = os.environ.get(
    "ESA_TEST_MIGRATOR_URL", f"postgresql+psycopg://esa_migrator:esa_migrator@localhost:5432/{TEST_DB_NAME}"
)
APP_DB_URL = f"postgresql+psycopg://esa_app:esa_app@localhost:5432/{TEST_DB_NAME}"

os.environ["ESA_ENV"] = "test"
os.environ["DATABASE_URL"] = APP_DB_URL
os.environ["S3_BUCKET"] = TEST_BUCKET
os.environ["ESA_CORS_ORIGINS"] = "http://localhost:5174"
os.environ["ESA_E2E_AUTO_VERIFY"] = "1"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
import uvicorn  # noqa: E402

from esa.config import get_settings  # noqa: E402
from esa.storage import ensure_bucket, get_s3_client  # noqa: E402

admin_url = MIGRATOR_ADMIN_URL


def _recreate_db() -> None:
    eng = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with eng.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": TEST_DB_NAME},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
            conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    finally:
        eng.dispose()


def _cleanup() -> None:
    eng = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with eng.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": TEST_DB_NAME},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
    finally:
        eng.dispose()

    client = get_s3_client()
    try:
        client.head_bucket(Bucket=TEST_BUCKET)
    except ClientError:
        return
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=TEST_BUCKET):
        objs = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
        if objs:
            client.delete_objects(Bucket=TEST_BUCKET, Delete={"Objects": objs})
    client.delete_bucket(Bucket=TEST_BUCKET)


def main() -> None:
    _recreate_db()
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    os.environ["DATABASE_URL"] = MIGRATOR_DB_URL
    get_settings.cache_clear()
    cfg.set_main_option("sqlalchemy.url", MIGRATOR_DB_URL)
    command.upgrade(cfg, "head")
    os.environ["DATABASE_URL"] = APP_DB_URL
    get_settings.cache_clear()
    ensure_bucket()

    sys.path.insert(0, str(ROOT / "scripts"))
    from seed_demo import seed_demo  # noqa: E402
    from esa.embeddings import set_test_embedding_provider  # noqa: E402
    from esa.llm import set_test_llm_client  # noqa: E402
    from tests.support.fake_embeddings import FakeEmbeddingProvider  # noqa: E402
    from tests.support.fake_llm import FakeLLMClient  # noqa: E402

    set_test_llm_client(FakeLLMClient())
    set_test_embedding_provider(FakeEmbeddingProvider(1024))
    seed_demo()

    def _handle_sig(signum: int, _frame: object) -> None:
        _cleanup()
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)
    try:
        uvicorn.run("esa.main:app", host="127.0.0.1", port=8001, log_level="warning")
    finally:
        _cleanup()


if __name__ == "__main__":
    main()
