import asyncio
from dataclasses import dataclass
from typing import Any

import pytest
from esa.grounding import GroundingError, ground, ground_with_retry


@dataclass
class _Res:
    scalars: dict[str, Any]


def test_ground_valid_placeholders_and_allowed_labels() -> None:
    results = {"m1": _Res(scalars={"churn_pct": 4.23, "mrr": 88000})}
    text = (
        "1. In Q3 2026 (FY26), churn was {{m1.churn_pct|pct1}} [c1] "
        "on {{m1.mrr|usd0}} MRR."
    )
    out = ground(text, results)
    assert out == "1. In Q3 2026 (FY26), churn was 4.2% [c1] on $88,000 MRR."


def test_ground_rejects_unknown_placeholder() -> None:
    results = {"m1": _Res(scalars={"churn_pct": 4.2})}
    with pytest.raises(GroundingError, match="unknown placeholder"):
        ground("Churn was {{m1.missing|pct1}}.", results)
    with pytest.raises(GroundingError, match="unknown placeholder"):
        ground("Churn was {{m2.churn_pct|pct1}}.", results)


def test_ground_rejects_literal_numbers() -> None:
    results = {"m1": _Res(scalars={"churn_pct": 4.2})}
    with pytest.raises(GroundingError, match="literal number"):
        ground("Churn rose to 4.2% in Q3 2026.", results)


def test_ground_retry_then_fallback() -> None:
    results = {"m1": _Res(scalars={"churn_pct": 4.2, "accounts": 100})}
    failures: list[str] = []

    async def bad_reprompt(err: str) -> str:
        return "Still has literal 99 in text."

    text, figs, caveat = asyncio.run(
        ground_with_retry(
            "Has literal 42.",
            results,
            bad_reprompt,
            on_failure=failures.append,
        )
    )
    assert len(failures) == 2
    assert text is None
    assert figs is not None
    assert len(figs.items) == 2
    assert caveat == "Narrative withheld: could not ground all figures."

    # Also verify retry succeeding on second attempt
    async def good_reprompt(err: str) -> str:
        return "Churn was {{m1.churn_pct|pct1}} [c1]."

    text2, figs2, caveat2 = asyncio.run(
        ground_with_retry("Has literal 42.", results, good_reprompt)
    )
    assert text2 == "Churn was 4.2% [c1]."
    assert figs2 is None
    assert caveat2 is None
