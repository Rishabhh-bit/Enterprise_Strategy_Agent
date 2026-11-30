from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from esa.sandbox import MAX_PREVIEW_ROWS, SandboxError, execute_sandboxed_sql, validate_sql


def _make_parquet(tmp_path: Path, name: str = "sales") -> Path:
    tbl = pa.table(
        {
            "month": ["2026-07", "2026-08", "2026-09"],
            "segment": ["Enterprise", "Mid-Market", "SMB"],
            "mrr": [12000, 8500, 3200],
        }
    )
    p = tmp_path / f"{name}.parquet"
    pq.write_table(tbl, p)
    return p


@pytest.mark.parametrize(
    "attack_sql",
    [
        "COPY (SELECT 1) TO '/tmp/evil.csv'",
        "ATTACH '/tmp/evil.db' AS evil",
        "INSTALL httpfs",
        "LOAD httpfs",
        "PRAGMA table_info('sales')",
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "SELECT * FROM read_parquet('/tmp/secret.parquet')",
        "SELECT * FROM parquet_scan('/tmp/secret.parquet')",
        "SELECT 1; DROP TABLE sales;",
        "SELECT 1; SELECT 2;",
        "DELETE FROM sales",
        "UPDATE sales SET mrr = 0",
        "CREATE TABLE hack (x INT)",
        "SELECT * FROM unauthorized_table",
    ],
)
def test_attack_corpus_rejected(tmp_path: Path, attack_sql: str) -> None:
    p = _make_parquet(tmp_path)
    with pytest.raises(SandboxError):
        execute_sandboxed_sql(attack_sql, {"sales": p})


def test_legitimate_select_and_with_pass(tmp_path: Path) -> None:
    p = _make_parquet(tmp_path)
    res = execute_sandboxed_sql(
        "WITH agg AS (SELECT segment, SUM(mrr) AS total_mrr FROM sales GROUP BY segment) "
        "SELECT segment, total_mrr FROM agg ORDER BY total_mrr DESC",
        {"sales": p},
    )
    assert res.row_count == 3
    assert res.columns == ["segment", "total_mrr"]
    assert res.rows[0] == {"segment": "Enterprise", "total_mrr": 12000}


def test_preview_capped_at_100(tmp_path: Path) -> None:
    tbl = pa.table({"id": list(range(250))})
    p = tmp_path / "big.parquet"
    pq.write_table(tbl, p)
    res = execute_sandboxed_sql("SELECT id FROM big", {"big": p})
    assert res.row_count == 250
    assert len(res.preview) == MAX_PREVIEW_ROWS


def test_validate_sql_empty() -> None:
    with pytest.raises(SandboxError):
        validate_sql("   ")
