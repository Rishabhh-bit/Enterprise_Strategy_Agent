from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any, Literal

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session

from esa.models import Dataset, File, TableProfile


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def generate_dataset_suggestions(
    parquet_path: Path,
    table_alias: str,
    profiles: list[dict[str, Any]],
    max_suggestions: int = 6,
) -> list[str]:
    """Propose schema-grounded questions and keep only those returning rows in DuckDB."""
    numeric_types = ("int", "float", "double", "decimal", "numeric", "real")
    date_types = ("date", "time", "timestamp")
    text_types = ("varchar", "str", "string", "text", "utf8", "large_utf8")

    num_cols: list[str] = []
    cat_cols: list[str] = []
    date_cols: list[str] = []
    for p in profiles:
        cname = str(p["column_name"])
        dtype = str(p.get("dtype", "")).lower()
        distinct = int(p.get("distinct_count") or 0)
        if any(t in dtype for t in date_types):
            date_cols.append(cname)
        elif any(t in dtype for t in numeric_types) and not cname.lower().endswith("_id"):
            num_cols.append(cname)
        elif any(t in dtype for t in text_types) and 1 <= distinct <= 50:
            cat_cols.append(cname)

    qtable = _quote_ident(table_alias)
    candidates: list[tuple[str, str]] = []
    if num_cols and cat_cols:
        nc, cc = num_cols[0], cat_cols[0]
        candidates.append(
            (
                f"What is total {nc} by {cc} in {table_alias}?",
                f"SELECT {_quote_ident(cc)}, SUM({_quote_ident(nc)}) AS total_val "
                f"FROM {qtable} GROUP BY {_quote_ident(cc)} ORDER BY total_val DESC LIMIT 10",
            )
        )
    for nc in num_cols[:2]:
        candidates.append(
            (
                f"What are the total and average {nc} values in {table_alias}?",
                f"SELECT SUM({_quote_ident(nc)}) AS total_val, AVG({_quote_ident(nc)}) AS avg_val "
                f"FROM {qtable} WHERE {_quote_ident(nc)} IS NOT NULL",
            )
        )
    for cc in cat_cols[:2]:
        candidates.append(
            (
                f"How are records distributed by {cc} in {table_alias}?",
                f"SELECT {_quote_ident(cc)}, COUNT(*) AS row_count "
                f"FROM {qtable} GROUP BY {_quote_ident(cc)} ORDER BY row_count DESC LIMIT 10",
            )
        )
    for dc in date_cols[:1]:
        candidates.append(
            (
                f"What is the date range of {dc} in {table_alias}?",
                f"SELECT MIN({_quote_ident(dc)}) AS min_dt, MAX({_quote_ident(dc)}) AS max_dt, "
                f"COUNT(*) AS row_count FROM {qtable}",
            )
        )
    candidates.append(
        (
            f"How many total rows are in {table_alias}?",
            f"SELECT COUNT(*) AS row_count FROM {qtable}",
        )
    )

    verified: list[str] = []
    src = str(parquet_path).replace("'", "''")
    con = duckdb.connect(":memory:")
    try:
        con.execute(f"CREATE VIEW {qtable} AS SELECT * FROM read_parquet('{src}')")
        for question, sql in candidates:
            if len(verified) >= max_suggestions:
                break
            try:
                rows = con.execute(sql).fetchall()
                if rows and any(val is not None for val in rows[0]):
                    verified.append(question)
            except Exception:
                continue
    finally:
        con.close()
    return verified


def detect_candidate_join_keys(
    db: Session,
    tenant_id: uuid.UUID,
    file_id: uuid.UUID,
    profiles: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Find candidate join keys by matching column names across tenant datasets."""
    col_names = {str(p["column_name"]).lower(): str(p["column_name"]) for p in profiles}
    other_profs = db.scalars(
        select(TableProfile).where(
            TableProfile.tenant_id == tenant_id,
            TableProfile.file_id != file_id,
        )
    ).all()
    candidates: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for op in other_profs:
        low = op.column_name.lower()
        if low in col_names and (low.endswith("_id") or low in ("id", "email", "segment", "plan")):
            key = (col_names[low], str(op.file_id))
            if key not in seen:
                seen.add(key)
                candidates.append(
                    {
                        "column": col_names[low],
                        "target_file_id": str(op.file_id),
                        "target_column": op.column_name,
                    }
                )
    return candidates[:10]


def sanitize_alias(filename: str) -> str:
    stem = Path(filename).stem.lower()
    alias = re.sub(r"[^a-z0-9_]", "_", stem)
    if not alias or alias[0].isdigit():
        alias = f"t_{alias}"
    return alias[:64]


def _next_unique_alias(db: Session, tenant_id: uuid.UUID, base_alias: str) -> str:
    existing = set(
        db.scalars(select(Dataset.alias).where(Dataset.tenant_id == tenant_id)).all()
    )
    if base_alias not in existing:
        return base_alias
    idx = 2
    while f"{base_alias}_{idx}" in existing:
        idx += 1
    return f"{base_alias}_{idx}"


def register_dataset_for_file(
    db: Session,
    tenant_id: uuid.UUID,
    file_obj: File,
    resolution: Literal["auto", "replace", "keep_both"] = "auto",
) -> dict[str, str | bool | None]:
    """Deduplicate by SHA-256 and manage dataset alias/versioning per tenant."""
    if file_obj.content_sha256:
        dup = db.scalars(
            select(File)
            .where(
                File.tenant_id == tenant_id,
                File.content_sha256 == file_obj.content_sha256,
                File.id != file_obj.id,
                File.status == "ready",
            )
            .limit(1)
        ).first()
        if dup is not None:
            ds = db.scalars(
                select(Dataset).where(
                    Dataset.tenant_id == tenant_id,
                    Dataset.current_file_id == dup.id,
                )
            ).first()
            return {
                "duplicate": True,
                "message": (
                    f"Already uploaded as {dup.name} on {dup.created_at.strftime('%Y-%m-%d')}"
                ),
                "existing_file_id": str(dup.id),
                "dataset_id": str(ds.id) if ds else None,
                "alias": ds.alias if ds else None,
            }

    same_name_ds = db.scalars(
        select(Dataset).where(
            Dataset.tenant_id == tenant_id,
            Dataset.display_name == file_obj.name,
        )
    ).first()

    if same_name_ds is not None and resolution == "replace":
        prev = (
            db.scalars(select(File).where(File.id == same_name_ds.current_file_id)).first()
            if same_name_ds.current_file_id
            else None
        )
        file_obj.version = (prev.version + 1) if prev is not None else 2
        same_name_ds.current_file_id = file_obj.id
        return {
            "duplicate": False,
            "message": None,
            "existing_file_id": None,
            "dataset_id": str(same_name_ds.id),
            "alias": same_name_ds.alias,
        }

    base_alias = sanitize_alias(file_obj.name)
    alias = _next_unique_alias(db, tenant_id, base_alias)
    display_name = file_obj.name
    if same_name_ds is not None:
        p = Path(file_obj.name)
        suffix_num = alias.rsplit("_", 1)[-1] if "_" in alias else "2"
        display_name = f"{p.stem} ({suffix_num}){p.suffix}"

    ds = Dataset(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        alias=alias,
        display_name=display_name,
        current_file_id=file_obj.id,
    )
    db.add(ds)
    db.flush()
    return {
        "duplicate": False,
        "message": None,
        "existing_file_id": None,
        "dataset_id": str(ds.id),
        "alias": ds.alias,
    }
