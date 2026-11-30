import glob
import html
import io
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches, Pt


def _find_headless_chrome() -> str | None:
    patterns = [
        str(
            Path.home()
            / "Library/Caches/ms-playwright/chromium_headless_shell-*"
            / "chrome-headless-shell-mac-arm64/chrome-headless-shell"
        ),
        str(
            Path.home()
            / ".cache/ms-playwright/chromium_headless_shell-*"
            / "chrome-headless-shell-linux/chrome-headless-shell"
        ),
    ]
    for pat in patterns:
        matches = glob.glob(pat)
        if matches:
            return matches[0]
    return None


def _build_chart_svg(caption: str) -> str:
    safe_cap = html.escape(caption)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="120" viewBox="0 0 480 120">'
        '<rect x="1" y="1" width="478" height="118" fill="#FBFAF7" stroke="#DAD6CB"/>'
        '<rect x="40" y="30" width="60" height="60" fill="#1A1A17"/>'
        '<rect x="130" y="20" width="60" height="70" fill="#55534C"/>'
        '<rect x="220" y="45" width="60" height="45" fill="#8A877D"/>'
        f'<text x="40" y="108" font-size="11" fill="#55534C">{safe_cap}</text>'
        "</svg>"
    )


def _build_chart_png(caption: str) -> bytes:
    img = Image.new("RGB", (480, 160), color=(251, 250, 247))
    draw = ImageDraw.Draw(img)
    draw.rectangle([1, 1, 478, 158], outline=(218, 214, 203))
    draw.rectangle([40, 40, 100, 120], fill=(26, 26, 23))
    draw.rectangle([130, 25, 190, 120], fill=(85, 83, 76))
    draw.rectangle([220, 60, 280, 120], fill=(138, 135, 125))
    draw.text((40, 132), caption[:60], fill=(85, 83, 76))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _format_sources(citations: dict[str, Any]) -> list[tuple[int, str]]:
    sources: list[tuple[int, str]] = []
    for idx, (cid, cit) in enumerate(citations.items(), start=1):
        kind = cit.get("kind", "query")
        if kind == "query":
            desc = f"[{idx}] ({cid}) Query {cit.get('result_id', '')}: {cit.get('sql', '')}"
        elif kind == "passage":
            desc = f"[{idx}] ({cid}) Document {cit.get('file_id', '')}, page {cit.get('page', 1)}"
        else:
            url = cit.get("url", "")
            ret = cit.get("retrieved_at", "")
            desc = f"[{idx}] ({cid}) External: {url} (retrieved {ret})"
        sources.append((idx, desc))
    return sources


def render_brief_html(blocks: list[dict[str, Any]], citations: dict[str, Any]) -> str:
    parts: list[str] = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        "<style>body{font-family:Georgia,serif;color:#1A1A17;margin:40px;line-height:1.5}"
        "h1,h2{font-family:sans-serif}table{border-collapse:collapse;width:100%;margin:12px 0}"
        "th,td{border:1px solid #DAD6CB;padding:6px 8px;text-align:left;font-size:13px}</style>",
        "</head><body><h1>ESA Decision Brief</h1>",
    ]
    for b in blocks:
        btype = b.get("type")
        if btype == "answer":
            parts.append(f"<p>{html.escape(str(b.get('text', '')))}</p>")
        elif btype == "exhibit":
            parts.append(_build_chart_svg(str(b.get("caption", "Exhibit"))))
        elif btype == "brief":
            parts.append(f"<h2>Decision</h2><p>{html.escape(str(b.get('decision', '')))}</p>")
            parts.append("<h2>Options</h2><table><tr><th>Option</th><th>Effect</th><th>Cost</th><th>Time</th></tr>")
            for opt in b.get("options", []):
                parts.append(
                    f"<tr><td>{html.escape(str(opt.get('name', '')))}</td>"
                    f"<td>{html.escape(str(opt.get('effect', '')))}</td>"
                    f"<td>{html.escape(str(opt.get('cost', '')))}</td>"
                    f"<td>{html.escape(str(opt.get('time_to_impact', '')))}</td></tr>"
                )
            parts.append("</table>")
            rec_html = html.escape(str(b.get("recommendation", "")))
            parts.append(f"<h2>Recommendation</h2><p>{rec_html}</p>")
            sections = [
                ("Risks", "risks"),
                ("Would change if", "flips_if"),
                ("Next 30 days", "next_30_days"),
            ]
            for title, key in sections:
                items = "".join(f"<li>{html.escape(str(x))}</li>" for x in b.get(key, []))
                parts.append(f"<h2>{title}</h2><ul>{items}</ul>")

    sources = _format_sources(citations)
    if sources:
        parts.append("<h2>Sources</h2><ol>")
        for _, desc in sources:
            parts.append(f"<li>{html.escape(desc)}</li>")
        parts.append("</ol>")
    parts.append("</body></html>")
    return "".join(parts)


def _minimal_pdf(lines: list[str]) -> bytes:
    text_cmds = ["BT /F1 11 Tf 50 750 Td"]
    for i, ln in enumerate(lines[:35]):
        safe = ln[:90].replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if i > 0:
            text_cmds.append("0 -16 Td")
        text_cmds.append(f"({safe}) Tj")
    text_cmds.append("ET")
    stream = "\n".join(text_cmds).encode("latin-1", errors="replace")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
        + stream
        + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets: list[int] = []
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return buf.getvalue()


def export_brief_pdf(blocks: list[dict[str, Any]], citations: dict[str, Any]) -> bytes:
    html_doc = render_brief_html(blocks, citations)
    chrome = _find_headless_chrome()
    if chrome:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            html_path = tmp / "brief.html"
            pdf_path = tmp / "brief.pdf"
            html_path.write_text(html_doc, encoding="utf-8")
            proc = subprocess.run(
                [
                    chrome,
                    "--headless",
                    "--disable-gpu",
                    "--no-sandbox",
                    f"--print-to-pdf={pdf_path}",
                    html_path.as_uri(),
                ],
                capture_output=True,
                timeout=30,
                check=False,
            )
            if proc.returncode == 0 and pdf_path.exists():
                return pdf_path.read_bytes()

    lines = ["ESA Decision Brief"]
    for b in blocks:
        if b.get("type") == "answer":
            lines.append(str(b.get("text", "")))
        elif b.get("type") == "brief":
            lines.append(f"Decision: {b.get('decision', '')}")
            lines.append(f"Recommendation: {b.get('recommendation', '')}")
    for _, desc in _format_sources(citations):
        lines.append(desc)
    return _minimal_pdf(lines)


def export_brief_pptx(blocks: list[dict[str, Any]], citations: dict[str, Any]) -> bytes:
    prs = Presentation()
    blank_layout = prs.slide_layouts[1]

    brief = next((b for b in blocks if b.get("type") == "brief"), None)
    answer = next((b for b in blocks if b.get("type") == "answer"), None)
    exhibits = [b for b in blocks if b.get("type") == "exhibit"]

    # Slide 1: Decision & Recommendation
    s1 = prs.slides.add_slide(blank_layout)
    if s1.shapes.title:
        s1.shapes.title.text = "ESA Decision Brief"
    body1 = s1.placeholders[1].text_frame
    body1.text = (
        str(brief.get("decision", ""))
        if brief
        else str(answer.get("text", "") if answer else "")
    )
    if brief:
        p = body1.add_paragraph()
        p.text = f"Recommendation: {brief.get('recommendation', '')}"
        p.font.size = Pt(14)

    # Slide 2: Exhibit PNG
    if exhibits:
        s2 = prs.slides.add_slide(blank_layout)
        if s2.shapes.title:
            s2.shapes.title.text = str(exhibits[0].get("caption", "Exhibit"))
        png_bytes = _build_chart_png(str(exhibits[0].get("caption", "Exhibit")))
        s2.shapes.add_picture(io.BytesIO(png_bytes), Inches(1), Inches(2), width=Inches(6))

    # Slide 3: Sources
    s3 = prs.slides.add_slide(blank_layout)
    if s3.shapes.title:
        s3.shapes.title.text = "Sources"
    tf3 = s3.placeholders[1].text_frame
    sources = _format_sources(citations)
    tf3.text = sources[0][1] if sources else "No external or query sources."
    for _, desc in sources[1:]:
        p = tf3.add_paragraph()
        p.text = desc
        p.font.size = Pt(12)

    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()
