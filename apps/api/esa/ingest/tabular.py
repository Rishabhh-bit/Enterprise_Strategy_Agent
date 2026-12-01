import hashlib
import json
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

import duckdb
import openpyxl
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from sqlalchemy import delete, select

from esa.config import get_settings
from esa.datasets import (
    detect_candidate_join_keys,
    generate_dataset_suggestions,
    register_dataset_for_file,
    sanitize_alias,
)
from esa.db import SessionLocal, set_tenant_context
from esa.models import Dataset, File, TableProfile
from esa.storage import get_s3_client

PII_COL_RE = re.compile(
    r"(email|e_mail|phone|mobile|tel|ssn|national_id|passport|card_number|credit_card|iban)",
    re.IGNORECASE,
)
EMAIL_VAL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_VAL_RE = re.compile(r"^\+?\d[\d\s\-()]{7,15}\d$")
SSN_VAL_RE = re.compile(r"^\d{3}-\d{2}-\d{4}$")
CARD_VAL_RE = re.compile(r"^(?:\d[ -]*?){13,16}$")


class IngestionError(Exception):
    """Human-readable ingestion error with file/line/sheet context."""


def detect_pii(column_name: str, sample_values: list[str]) -> bool:
    if PII_COL_RE.search(column_name):
        return True
    non_empty = [v.strip() for v in sample_values if v and v.strip()][:200]
    if not non_empty:
        return False
    hits = 0
    for val in non_empty:
        if (
            EMAIL_VAL_RE.match(val)
            or PHONE_VAL_RE.match(val)
            or SSN_VAL_RE.match(val)
            or CARD_VAL_RE.match(val)
        ):
            hits += 1
    return (hits / len(non_empty)) >= 0.5


def _read_json_to_table(local_path: Path, original_name: str) -> pa.Table:
    raw = local_path.read_text(encoding="utf-8")
    stripped = raw.lstrip()
    if not stripped:
        raise IngestionError(f"Could not parse {original_name}: file is empty.")

    if stripped.startswith("["):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise IngestionError(
                f"Could not parse {original_name}: line {exc.lineno} is not valid JSON ({exc.msg})."
            ) from exc
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise IngestionError(
                f"Could not parse {original_name}: expected a JSON array of objects."
            )
        return pa.Table.from_pylist(data)

    rows: list[dict[str, Any]] = []
    for lineno, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise IngestionError(
                f"Could not parse {original_name}: line {lineno} is not valid JSON ({exc.msg})."
            ) from exc
        if not isinstance(obj, dict):
            raise IngestionError(
                f"Could not parse {original_name}: line {lineno} is not a JSON object."
            )
        rows.append(obj)
    return pa.Table.from_pylist(rows)


def _read_xlsx_to_table(local_path: Path, original_name: str) -> pa.Table:
    try:
        wb = openpyxl.load_workbook(local_path, read_only=True, data_only=True)
    except Exception as exc:
        raise IngestionError(f"Could not open {original_name}: {exc}") from exc

    sheet_name = wb.sheetnames[0] if wb.sheetnames else "Sheet1"
    ws = wb[sheet_name]
    rows_iter = ws.iter_rows(values_only=True)
    try:
        headers_raw = next(rows_iter)
    except StopIteration as exc:
        raise IngestionError(
            f"Could not parse {original_name}: sheet '{sheet_name}' has no header row."
        ) from exc

    headers = [str(h) if h is not None else f"col_{i}" for i, h in enumerate(headers_raw)]
    columns: dict[str, list[Any]] = {h: [] for h in headers}
    for row_idx, row in enumerate(rows_iter, start=2):
        if len(row) < len(headers):
            row = tuple(row) + (None,) * (len(headers) - len(row))
        try:
            for i, h in enumerate(headers):
                columns[h].append(row[i])
        except Exception as exc:
            raise IngestionError(
                f"Could not parse {original_name}: sheet '{sheet_name}' row {row_idx}: {exc}"
            ) from exc
    wb.close()
    return pa.Table.from_pydict(columns)


def read_tabular_to_arrow(local_path: Path, original_name: str) -> pa.Table:
    ext = Path(original_name).suffix.lower()
    if ext == ".csv":
        try:
            return pacsv.read_csv(local_path)
        except Exception as exc:
            raise IngestionError(f"Could not parse {original_name}: {exc}") from exc
    if ext == ".parquet":
        try:
            return pq.read_table(local_path)
        except Exception as exc:
            raise IngestionError(f"Could not parse {original_name}: {exc}") from exc
    if ext == ".json":
        return _read_json_to_table(local_path, original_name)
    if ext == ".xlsx":
        return _read_xlsx_to_table(local_path, original_name)
    raise IngestionError(f"Unsupported tabular format: {ext}")


def profile_arrow_table(table: pa.Table) -> list[dict[str, Any]]:
    num_rows = table.num_rows
    profiles: list[dict[str, Any]] = []

    for name in table.column_names:
        col = table[name]
        null_count = col.null_count
        null_rate = float(null_count / num_rows) if num_rows > 0 else 0.0

        try:
            distinct_count = int(pc.count_distinct(col).as_py() or 0)
        except Exception:
            distinct_count = 0

        min_val: str | None = None
        max_val: str | None = None
        try:
            mm = pc.min_max(col).as_py()
            if isinstance(mm, dict):
                if mm.get("min") is not None:
                    min_val = str(mm["min"])
                if mm.get("max") is not None:
                    max_val = str(mm["max"])
        except Exception:
            pass

        sample_slice = col.slice(0, 200).to_pylist()
        sample_strs = [str(v) for v in sample_slice if v is not None]
        is_pii = detect_pii(name, sample_strs)

        profiles.append(
            {
                "column_name": name,
                "dtype": str(col.type),
                "null_rate": null_rate,
                "distinct_count": distinct_count,
                "min_value": min_val,
                "max_value": max_val,
                "is_pii": is_pii,
            }
        )

    return profiles


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def convert_csv_to_parquet_duckdb(raw_path: Path, parquet_path: Path) -> tuple[int, int]:
    """Stream CSV to Parquet using bounded DuckDB memory; return (row_count, col_count)."""
    con = duckdb.connect(":memory:")
    try:
        con.execute("SET memory_limit='512MB'")
        con.execute("SET threads=2")
        src = str(raw_path).replace("'", "''")
        dst = str(parquet_path).replace("'", "''")
        con.execute(
            f"COPY (SELECT * FROM read_csv_auto('{src}', sample_size=20480)) "
            f"TO '{dst}' (FORMAT parquet, COMPRESSION snappy)"
        )
        meta = pq.read_metadata(parquet_path)
        return int(meta.num_rows), int(meta.num_columns)
    finally:
        con.close()


def profile_parquet_duckdb(parquet_path: Path) -> list[dict[str, Any]]:
    """Compute column profiles over Parquet via DuckDB without loading all rows into Python."""
    con = duckdb.connect(":memory:")
    try:
        con.execute("SET memory_limit='512MB'")
        src = str(parquet_path).replace("'", "''")
        schema = pq.read_schema(parquet_path)
        total_rows = int(pq.read_metadata(parquet_path).num_rows)
        profiles: list[dict[str, Any]] = []
        for field in schema:
            cname = field.name
            qcol = '"' + cname.replace('"', '""') + '"'
            if total_rows == 0:
                profiles.append(
                    {
                        "column_name": cname,
                        "dtype": str(field.type),
                        "null_rate": 0.0,
                        "distinct_count": 0,
                        "min_value": None,
                        "max_value": None,
                        "is_pii": detect_pii(cname, []),
                    }
                )
                continue
            stats = con.execute(
                f"SELECT COUNT(*) - COUNT({qcol}) AS nulls, "
                f"COUNT(DISTINCT {qcol}) AS dist, "
                f"CAST(MIN({qcol}) AS VARCHAR), "
                f"CAST(MAX({qcol}) AS VARCHAR) "
                f"FROM read_parquet('{src}')"
            ).fetchone()
            nulls = int(stats[0]) if stats else 0
            dist = int(stats[1]) if stats else 0
            min_v = stats[2] if stats else None
            max_v = stats[3] if stats else None
            sample_rows = con.execute(
                f"SELECT CAST({qcol} AS VARCHAR) FROM read_parquet('{src}') "
                f"WHERE {qcol} IS NOT NULL LIMIT 25"
            ).fetchall()
            samples = [str(r[0]) for r in sample_rows]
            profiles.append(
                {
                    "column_name": cname,
                    "dtype": str(field.type),
                    "null_rate": round(nulls / total_rows, 4),
                    "distinct_count": dist,
                    "min_value": min_v,
                    "max_value": max_v,
                    "is_pii": detect_pii(cname, samples),
                }
            )
        return profiles
    finally:
        con.close()


def ingest_tabular_file(file_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
    settings = get_settings()
    s3 = get_s3_client()

    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        f = db.scalars(select(File).where(File.id == file_id)).first()
        if f is None:
            return
        storage_path = f.storage_path
        original_name = f.name

    try:
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            if f is not None:
                f.status = "processing"
                f.ingest_stage = "converting"
                f.ingest_percent = 25
                db.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            raw_path = tmp / Path(original_name).name
            s3.download_file(settings.s3_bucket, storage_path, str(raw_path))
            sha256 = _sha256_file(raw_path)

            parquet_local = tmp / f"{file_id}.parquet"
            if original_name.lower().endswith(".csv"):
                num_rows, num_cols = convert_csv_to_parquet_duckdb(raw_path, parquet_local)
                profiles = profile_parquet_duckdb(parquet_local)
            else:
                table = read_tabular_to_arrow(raw_path, original_name)
                profiles = profile_arrow_table(table)
                pq.write_table(table, parquet_local, compression="snappy")
                num_rows = int(table.num_rows)
                num_cols = int(table.num_columns)

            parquet_key = f"{tenant_id}/parquet/{file_id}.parquet"
            s3.upload_file(str(parquet_local), settings.s3_bucket, parquet_key)
            suggestions = generate_dataset_suggestions(
                parquet_local, sanitize_alias(original_name), profiles
            )

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            if f is None:
                return
            db.execute(delete(TableProfile).where(TableProfile.file_id == file_id))
            for prof in profiles:
                db.add(
                    TableProfile(
                        file_id=file_id,
                        tenant_id=tenant_id,
                        column_name=prof["column_name"],
                        dtype=prof["dtype"],
                        null_rate=prof["null_rate"],
                        distinct_count=prof["distinct_count"],
                        min_value=prof["min_value"],
                        max_value=prof["max_value"],
                        is_pii=prof["is_pii"],
                    )
                )
            f.parquet_path = parquet_key
            f.row_count = num_rows
            f.col_count = num_cols
            f.content_sha256 = sha256
            f.source_kind = "tabular"
            f.status = "ready"
            f.ingest_stage = "ready"
            f.ingest_percent = 100
            f.error = None
            reg = register_dataset_for_file(db, tenant_id, f)
            if reg.get("duplicate"):
                f.status = "duplicate"
                f.error = str(reg["message"])
            elif reg.get("dataset_id"):
                ds_id = uuid.UUID(str(reg["dataset_id"]))
                ds = db.scalars(select(Dataset).where(Dataset.id == ds_id)).first()
                if ds is not None:
                    ds.suggestions = suggestions
                    ds.join_keys = detect_candidate_join_keys(db, tenant_id, file_id, profiles)
            db.commit()
    except Exception as exc:
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            if f is not None:
                f.status = "error"
                f.error = str(exc)
                db.commit()
