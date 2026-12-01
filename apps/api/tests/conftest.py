from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from botocore.exceptions import ClientError
from sqlalchemy import create_engine, text

API_DIR = Path(__file__).resolve().parents[1]
TEST_DB_NAME = "esa_test"
TEST_BUCKET = "esa-test"


def _admin_db_url() -> str:
    if explicit := os.environ.get("ESA_TEST_ADMIN_URL"):
        return explicit
    base = os.environ.get("DATABASE_URL", "postgresql+psycopg://esa:esa@localhost:5432/esa")
    prefix = base.rsplit("/", 1)[0]
    return f"{prefix}/postgres"


def _test_db_url() -> str:
    base = os.environ.get("DATABASE_URL", "postgresql+psycopg://esa:esa@localhost:5432/esa")
    prefix = base.rsplit("/", 1)[0]
    return f"{prefix}/{TEST_DB_NAME}"


# Configure test environment before any `esa` module is imported by tests.
os.environ["ESA_ENV"] = "test"
os.environ["DATABASE_URL"] = _test_db_url()
os.environ["S3_BUCKET"] = TEST_BUCKET


def _recreate_test_database(admin_url: str) -> None:
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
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
        admin_engine.dispose()


def _drop_test_database(admin_url: str) -> None:
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": TEST_DB_NAME},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
    finally:
        admin_engine.dispose()


def _delete_test_bucket(bucket: str) -> None:
    from esa.storage import get_s3_client

    client = get_s3_client()
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        return
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket):
        objs = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
        if objs:
            client.delete_objects(Bucket=bucket, Delete={"Objects": objs})
    client.delete_bucket(Bucket=bucket)


@pytest.fixture(scope="session", autouse=True)
def isolated_test_env() -> Generator[None, None, None]:
    from esa.config import get_settings
    from esa.db import engine
    from esa.storage import ensure_bucket

    get_settings.cache_clear()
    admin_url = _admin_db_url()
    _recreate_test_database(admin_url)

    alembic_cfg = Config(str(API_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(alembic_cfg, "head")

    ensure_bucket()
    try:
        yield
    finally:
        engine.dispose()
        _drop_test_database(admin_url)
        _delete_test_bucket(TEST_BUCKET)
