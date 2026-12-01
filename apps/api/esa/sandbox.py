import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import pyarrow.parquet as pq
import sqlglot
from sqlglot import exp

MAX_RESULT_ROWS = 10_000
MAX_PREVIEW_ROWS = 100
STATEMENT_TIMEOUT_S = 20.0

FORBIDDEN_FUNCTIONS = {
    "read_csv",
    "read_csv_auto",
    "read_parquet",
    "parquet_scan",
    "csv_scan",
    "read_json",
    "read_json_auto",
    "read_ndjson",
    "read_text",
    "read_blob",
    "glob",
    "http_get",
    "iceberg_scan",
    "delta_scan",
    "postgres_scan",
    "sqlite_scan",
    "duckdb_secrets",
    "duckdb_settings",
    "current_setting",
}

FORBIDDEN_KEYWORDS_RE_TOKENS = ("COPY", "ATTACH", "DETACH", "INSTALL", "LOAD", "PRAGMA", "CALL")


class SandboxError(Exception):
    """Raised when SQL violates sandbox rules or times out."""


@dataclass(frozen=True)
class SandboxResult:
    columns: list[str]
    rows: list[dict[str, Any]]
    preview: list[dict[str, Any]]
    row_count: int


def validate_sql(sql: str, allowed_tables: set[str] | None = None) -> str:
    """Parse SQL with sqlglot and enforce SELECT/WITH-only allow-list."""
    stripped = sql.strip()
    if not stripped:
        raise SandboxError("Empty SQL query")

    try:
        statements = sqlglot.parse(stripped, read="duckdb")
    except sqlglot.errors.ParseError as exc:
        raise SandboxError(f"SQL parse error: {exc}") from exc

    if len(statements) != 1 or statements[0] is None:
        raise SandboxError("Only a single SELECT/WITH statement is permitted")

    stmt = statements[0]
    if not isinstance(stmt, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise SandboxError(f"Disallowed SQL statement type: {type(stmt).__name__}")

    # Collect CTE names so they are not flagged as unknown tables
    cte_names: set[str] = set()
    for cte in stmt.find_all(exp.CTE):
        alias = cte.alias_or_name
        if alias:
            cte_names.add(alias.lower())

    for node in stmt.walk():
        if isinstance(node, (exp.Command, exp.Pragma, exp.Copy, exp.Attach, exp.Detach)):
            raise SandboxError(f"Disallowed SQL node: {type(node).__name__}")
        if isinstance(node, exp.Anonymous):
            fn_name = node.name.lower()
            if fn_name in FORBIDDEN_FUNCTIONS:
                raise SandboxError(f"Disallowed function: {fn_name}")
        if isinstance(node, exp.Func):
            sql_fn = node.sql_name().lower()
            if sql_fn in FORBIDDEN_FUNCTIONS:
                raise SandboxError(f"Disallowed function: {sql_fn}")
        if isinstance(node, exp.Table):
            tbl_name = node.name.lower()
            if not tbl_name:
                continue
            if tbl_name in cte_names:
                continue
            if allowed_tables is not None and tbl_name not in allowed_tables:
                raise SandboxError(f"Table '{node.name}' is not in scope")

    return stmt.sql(dialect="duckdb")


def execute_sandboxed_sql(
    sql: str,
    tables: dict[str, Path],
    timeout_s: float = STATEMENT_TIMEOUT_S,
) -> SandboxResult:
    """Execute validated SQL in an isolated DuckDB instance with external access disabled."""
    allowed = {k.lower() for k in tables}
    clean_sql = validate_sql(sql, allowed_tables=allowed)

    conn = duckdb.connect(":memory:")
    timer: threading.Timer | None = None
    timed_out = False

    def _interrupt() -> None:
        nonlocal timed_out
        timed_out = True
        conn.interrupt()

    try:
        for view_name, parquet_path in tables.items():
            arrow_tbl = pq.read_table(parquet_path)
            conn.register(f"_raw_{view_name}", arrow_tbl)
            conn.execute(f'CREATE VIEW "{view_name}" AS SELECT * FROM "_raw_{view_name}"')

        conn.execute("SET enable_external_access = false")
        conn.execute("SET lock_configuration = true")

        timer = threading.Timer(timeout_s, _interrupt)
        timer.start()

        cursor = conn.execute(clean_sql)
        cols = [desc[0] for desc in (cursor.description or [])]
        raw_rows = cursor.fetchmany(MAX_RESULT_ROWS)
    except SandboxError:
        raise
    except Exception as exc:
        if timed_out:
            raise SandboxError(f"Query exceeded {timeout_s}s timeout") from exc
        raise SandboxError(f"SQL execution failed: {exc}") from exc
    finally:
        if timer is not None:
            timer.cancel()
        conn.close()

    rows = [dict(zip(cols, r, strict=False)) for r in raw_rows]
    return SandboxResult(
        columns=cols,
        rows=rows,
        preview=rows[:MAX_PREVIEW_ROWS],
        row_count=len(rows),
    )


def execute_s3_parquet_sql(
    sql: str,
    s3_parquet_keys: dict[str, str],
    s3_client: Any,
    bucket: str,
    timeout_s: float = STATEMENT_TIMEOUT_S,
) -> SandboxResult:
    """Download tenant Parquet files to a temp dir and execute sandboxed SQL."""
    with tempfile.TemporaryDirectory() as tmpdir:
        local_tables: dict[str, Path] = {}
        tmp = Path(tmpdir)
        for name, key in s3_parquet_keys.items():
            dest = tmp / f"{name}.parquet"
            s3_client.download_file(bucket, key, str(dest))
            local_tables[name] = dest
        return execute_sandboxed_sql(sql, local_tables, timeout_s=timeout_s)
