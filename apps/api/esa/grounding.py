import re
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Protocol

from esa.blocks import BriefOption, FigureItem, FiguresBlock

PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\.(\w+)(?:\|(\w+))?\}\}")
CITE_MARKER_RE = re.compile(r"\[[csr]\d+\]")
ALLOWED_PATTERNS = [
    re.compile(r"\b(?:19\d{2}|20\d{2}|2100)\b"),
    re.compile(r"(?m)^\s*\d+\."),
    re.compile(r"\bQ[1-4]\b"),
    re.compile(r"\bFY\d{2,4}\b"),
]


class GroundingError(Exception):
    """Raised when narrative contains ungrounded numbers or unknown placeholders."""


class HasScalars(Protocol):
    scalars: dict[str, Any]


def format_scalar(value: Any, fmt: str | None) -> str:
    if fmt is None or fmt == "text":
        return str(value)
    if fmt == "int":
        return f"{int(round(float(value))):,}"
    if fmt == "pct1":
        return f"{float(value):.1f}%"
    if fmt == "pct0":
        return f"{float(value):.0f}%"
    if fmt == "usd0":
        return f"${float(value):,.0f}"
    if fmt == "usd2":
        return f"${float(value):,.2f}"
    if fmt == "date":
        return str(value)[:10]
    raise GroundingError(f"Unknown format specifier: {fmt}")


def ground(text: str, results: Mapping[str, HasScalars]) -> str:
    matches = list(PLACEHOLDER_RE.finditer(text))
    for m in matches:
        result_id, field, fmt = m.group(1), m.group(2), m.group(3)
        if result_id not in results or field not in results[result_id].scalars:
            raise GroundingError(f"unknown placeholder: {m.group(0)}")
        if fmt is not None and fmt not in ("int", "pct1", "pct0", "usd0", "usd2", "date", "text"):
            raise GroundingError(f"unknown placeholder format: {fmt}")

    stripped = PLACEHOLDER_RE.sub("", text)
    stripped = CITE_MARKER_RE.sub("", stripped)
    for pat in ALLOWED_PATTERNS:
        stripped = pat.sub("", stripped)

    if re.search(r"\d", stripped):
        raise GroundingError("literal number in narrative")

    def _replace(m: re.Match[str]) -> str:
        result_id, field, fmt = m.group(1), m.group(2), m.group(3)
        val = results[result_id].scalars[field]
        return format_scalar(val, fmt)

    return PLACEHOLDER_RE.sub(_replace, text)


def build_fallback_figures(results: Mapping[str, HasScalars]) -> FiguresBlock | None:
    items: list[FigureItem] = []
    for res_id, res in results.items():
        for k, v in res.scalars.items():
            items.append(FigureItem(label=f"{res_id}.{k}", value=str(v)))
            if len(items) == 4:
                break
        if len(items) == 4:
            break
    if len(items) < 2:
        return None
    return FiguresBlock(items=items)


async def ground_with_retry(
    initial_text: str,
    results: Mapping[str, HasScalars],
    reprompt: Callable[[str], Awaitable[str]],
    on_failure: Callable[[str], None] | None = None,
) -> tuple[str | None, FiguresBlock | None, str | None]:
    """Try grounding; on failure re-prompt once; on second failure return fallback."""
    try:
        return ground(initial_text, results), None, None
    except GroundingError as err1:
        if on_failure is not None:
            on_failure(str(err1))
        retry_text = await reprompt(str(err1))
        try:
            return ground(retry_text, results), None, None
        except GroundingError as err2:
            if on_failure is not None:
                on_failure(str(err2))
            return (
                None,
                build_fallback_figures(results),
                "Narrative withheld: could not ground all figures.",
            )


def ground_brief_options(
    options: list[BriefOption], results: Mapping[str, HasScalars]
) -> list[BriefOption]:
    """Validate/ground BriefOption fields unless explicitly marked as a sourced assumption."""
    grounded: list[BriefOption] = []
    for opt in options:
        if opt.assumption:
            if not opt.basis or not opt.basis.strip():
                raise GroundingError(f"Assumption option '{opt.name}' is missing basis.")
            grounded.append(opt)
        else:
            grounded.append(
                BriefOption(
                    name=opt.name,
                    effect=ground(opt.effect, results),
                    cost=ground(opt.cost, results),
                    time_to_impact=ground(opt.time_to_impact, results),
                    assumption=False,
                    basis=opt.basis,
                )
            )
    return grounded


def audit_rendered_text_numbers(
    text: str,
    allowed_scalar_values: set[str],
) -> list[str]:
    """Return any numeric tokens in rendered text not backed by a scalar or allowed pattern."""
    cleaned = CITE_MARKER_RE.sub("", text)
    for pat in ALLOWED_PATTERNS:
        cleaned = pat.sub("", cleaned)
    for val in sorted(allowed_scalar_values, key=len, reverse=True):
        if val:
            cleaned = cleaned.replace(val, "")
    return re.findall(r"\d+(?:[.,]\d+)?", cleaned)
