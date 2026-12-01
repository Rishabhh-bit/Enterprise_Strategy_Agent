import asyncio
from pathlib import Path

from esa.analytics import (
    anomalies,
    cohort_retention,
    describe,
    linear_regression,
    time_series_trend,
)


def test_analytics_helpers() -> None:
    d = describe([10.0, 20.0, 30.0])
    assert d["mean"] == 20.0
    assert d["min"] == 10.0
    assert d["max"] == 30.0

    reg = linear_regression([1.0, 2.0, 3.0], [2.0, 4.0, 6.0])
    assert abs(reg["slope"] - 2.0) < 1e-6
    assert abs(reg["r_squared"] - 1.0) < 1e-6

    trend = time_series_trend([100.0, 110.0, 120.0])
    assert abs(trend["pct_change"] - 20.0) < 1e-6

    assert cohort_retention([100, 50], [80, 25]) == [80.0, 50.0]

    anoms = anomalies([10.0, 11.0, 10.5, 10.2, 50.0])
    assert len(anoms) == 1
    assert anoms[0]["index"] == 4


def test_golden_sales_saas_evals() -> None:
    import sys

    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root))
    from evals.run import run_eval_suite

    golden = root / "evals" / "golden" / "sales_saas.yaml"
    report = asyncio.run(run_eval_suite(golden))
    assert report["total"] >= 30
    assert report["numeric_accuracy"] >= 0.95
    assert report["citation_validity"] >= 0.90
