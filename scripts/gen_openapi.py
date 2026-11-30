"""Generate OpenAPI JSON and Markdown API reference from esa.main:app."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))

from esa.main import app  # noqa: E402


def main() -> None:
    spec = app.openapi()
    docs_dir = ROOT / "docs"
    (docs_dir / "openapi.json").write_text(
        json.dumps(spec, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    lines = [
        f"# {spec.get('info', {}).get('title', 'ESA API')} Reference",
        "",
        f"Version: `{spec.get('info', {}).get('version', '0.1.0')}`",
        "",
        "Generated from FastAPI OpenAPI schema (`docs/openapi.json`).",
        "",
        "## Endpoints",
        "",
        "| Method | Path | Summary |",
        "|---|---|---|",
    ]
    for path, methods in sorted(spec.get("paths", {}).items()):
        for method, meta in sorted(methods.items()):
            summary = str(meta.get("summary", "")).replace("|", "\\|")
            lines.append(f"| `{method.upper()}` | `{path}` | {summary} |")

    (docs_dir / "API_REFERENCE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
