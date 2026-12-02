import json
from pathlib import Path

from esa.plans import PLANS


def test_web_preview_plans_match_catalog() -> None:
    """The GitHub Pages preview ships a copy of the plan catalog; it must not drift."""
    fixture = (
        Path(__file__).resolve().parents[3]
        / "apps"
        / "web"
        / "src"
        / "fixtures"
        / "preview-plans.json"
    )
    expected = [PLANS[pid].model_dump() for pid in ("free", "pro", "enterprise")]
    assert json.loads(fixture.read_text(encoding="utf-8")) == expected
