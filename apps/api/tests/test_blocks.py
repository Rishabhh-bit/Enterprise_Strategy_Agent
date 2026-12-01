import pytest
from esa.blocks import (
    AnswerBlock,
    CaveatsBlock,
    ExhibitBlock,
    FigureItem,
    FiguresBlock,
    Message,
    TraceBlock,
    TraceStep,
    validate_block_order,
)


def test_valid_block_order() -> None:
    blocks = [
        AnswerBlock(text="Churn rose to 4.2% [c1].", cites=["c1"]),
        FiguresBlock(
            items=[
                FigureItem(label="Q3 Churn", value="4.2%", delta="+0.4pp"),
                FigureItem(label="Accounts", value="1,240"),
            ]
        ),
        ExhibitBlock(
            kind="bar",
            result_id="r1",
            encoding={"x": "month", "y": "churn_pct"},
            caption="Exhibit 1. Monthly churn rate.",
        ),
        CaveatsBlock(items=["Excludes trial accounts."]),
        TraceBlock(
            steps=[TraceStep(agent="analyst", ms=120, detail="1 query")],
            total_ms=120,
            cost_usd=0.001,
        ),
    ]
    validate_block_order(blocks)
    msg = Message(id="m1", thread_id="t1", role="assistant", blocks=blocks)
    assert len(msg.blocks) == 5


def test_invalid_block_order_rejected() -> None:
    blocks = [
        CaveatsBlock(items=["Only caveats"]),
        AnswerBlock(text="Out of order"),
    ]
    with pytest.raises(ValueError):
        validate_block_order(blocks)
