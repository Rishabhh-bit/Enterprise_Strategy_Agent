from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from esa.models import Dataset, File, TableProfile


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
    return {
        "duplicate": False,
        "message": None,
        "existing_file_id": None,
        "dataset_id": str(ds.id),
        "alias": ds.alias,
    }
