"""Evaluation harness for ESA golden question sets."""
import asyncio
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))

from esa.agents.analyst import AnalystAgent, ExecutedResult  # noqa: E402
from esa.agents.base import RunContext  # noqa: E402
from esa.demo_data import build_saas_tables, write_saas_parquets  # noqa: E402


async def run_eval_suite(golden_path: Path) -> dict[str, Any]:
    cases: list[dict[str, Any]] = yaml.safe_load(golden_path.read_text(encoding="utf-8"))
    agent = AnalystAgent()

    with tempfile.TemporaryDirectory() as tmpdir:
        tables = write_saas_parquets(Path(tmpdir))
        raw_tables = build_saas_tables()
        schemas = {
            name: [
                {"column_name": field.name, "dtype": str(field.type)}
                for field in tbl.schema
            ]
            for name, tbl in raw_tables.items()
        }

        passed = 0
        latencies_ms: list[float] = []
        valid_citations = 0

        for case in cases:
            t0 = time.perf_counter()
            ctx = RunContext(
                tenant_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                user_email="eval@esa.local",
                user_role="Analyst",
                thread_id=uuid.uuid4(),
                run_id=uuid.uuid4(),
                local_tables=tables,
            )
            out = await agent.run(ctx, {"question": case["question"], "schemas": schemas})
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

            results: dict[str, ExecutedResult] = out.data["results"]
            citations = out.data["citations"]

            all_scalars: dict[str, Any] = {}
            for r in results.values():
                all_scalars.update(r.scalars)

            expect = case.get("expect", {})
            tol = float(expect.get("tolerance", 0.01))
            expected_scalars: dict[str, float] = expect.get("scalars", {})

            case_ok = True
            for k, exp_val in expected_scalars.items():
                actual = all_scalars.get(k)
                if actual is None or abs(float(actual) - float(exp_val)) > tol:
                    case_ok = False
                    break

            must_cite = expect.get("must_cite")
            if must_cite and any(c.kind == must_cite for c in citations.values()):
                valid_citations += 1

            if case_ok:
                passed += 1

        latencies_ms.sort()
        n = len(cases)
        p50 = latencies_ms[n // 2] if n else 0.0
        p95 = latencies_ms[int(n * 0.95)] if n else 0.0

        return {
            "total": n,
            "passed": passed,
            "numeric_accuracy": passed / n if n else 0.0,
            "citation_validity": valid_citations / n if n else 0.0,
            "p50_ms": round(p50, 2),
            "p95_ms": round(p95, 2),
        }


def main() -> None:
    golden = ROOT / "evals" / "golden" / "sales_saas.yaml"
    report = asyncio.run(run_eval_suite(golden))
    print(report)
    if report["numeric_accuracy"] < 0.95:
        sys.exit(1)


if __name__ == "__main__":
    main()
