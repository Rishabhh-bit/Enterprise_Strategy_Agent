#!/usr/bin/env python3
"""Generate realistic SaaS sample datasets (2,000 accounts, 48k usage rows, 6 PDFs)."""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path


def _write_csv(path: Path, headers: list[str], rows: list[list[object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _write_multipage_pdf(path: Path, title: str, sections: list[tuple[str, list[str]]]) -> None:
    """Write a valid multi-page PDF with searchable text streams."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    assert catalog_id == 1
    pages_id = add_obj(b"")  # placeholder
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids: list[int] = []
    for page_idx, (heading, paragraphs) in enumerate(sections, start=1):
        lines = [f"{title} - {heading}", ""]
        for para in paragraphs:
            words = para.split()
            cur = ""
            for word in words:
                cand = f"{cur} {word}".strip()
                if len(cand) > 88:
                    lines.append(cur)
                    cur = word
                else:
                    cur = cand
            if cur:
                lines.append(cur)
            lines.append("")
        lines.append(f"Page {page_idx} of {len(sections)}")

        stream_cmds = ["BT", "/F1 10 Tf", "54 740 Td"]
        for line in lines:
            stream_cmds.append(f"({_pdf_escape(line)}) Tj")
            stream_cmds.append("0 -14 Td")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode(
                "ascii"
            )
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode(
        "ascii"
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(bytes(out))


def generate_sample_data(out_dir: Path, seed: int = 42) -> dict[str, int]:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    segments = ["Enterprise", "Mid-Market", "SMB"]
    plans = ["Enterprise", "Pro", "Starter"]
    countries = ["US", "UK", "DE", "CA", "AU", "FR"]
    reasons = ["Price", "Missing feature", "Champion left", "Low adoption", "Competitor"]
    ticket_cats = ["Billing", "SSO", "SQL timeout", "Onboarding", "API limits"]

    accounts_rows: list[list[object]] = []
    usage_rows: list[list[object]] = []
    churn_rows: list[list[object]] = []
    ticket_rows: list[list[object]] = []
    nps_rows: list[list[object]] = []

    base_start = date(2024, 1, 1)
    months = [f"{2024 + m // 12}-{(m % 12) + 1:02d}" for m in range(24)]

    for i in range(1, 2001):
        acct_id = f"acct_{i:04d}"
        seg = rng.choices(segments, weights=[0.18, 0.34, 0.48])[0]
        plan = "Enterprise" if seg == "Enterprise" else ("Pro" if seg == "Mid-Market" else "Starter")
        mrr = (
            rng.randint(1800, 6500)
            if seg == "Enterprise"
            else (rng.randint(400, 1600) if seg == "Mid-Market" else rng.randint(49, 299))
        )
        seats = rng.randint(25, 180) if seg == "Enterprise" else (rng.randint(6, 30) if seg == "Mid-Market" else rng.randint(1, 8))
        created = base_start + timedelta(days=rng.randint(0, 365))
        churned = rng.random() < (0.06 if seg == "Enterprise" else (0.11 if seg == "Mid-Market" else 0.19))
        status = "churned" if churned else "active"
        accounts_rows.append(
            [acct_id, f"Company {i:04d}", seg, plan, mrr, seats, rng.choice(countries), created.isoformat(), status]
        )

        for m in months:
            usage_rows.append(
                [acct_id, m, rng.randint(1, seats), rng.randint(50, 25000), round(rng.uniform(0.2, 45.0), 2)]
            )

        if churned:
            cdate = date(2025, rng.randint(1, 12), rng.randint(1, 28))
            churn_rows.append(
                [f"ch_{len(churn_rows) + 1:04d}", acct_id, cdate.isoformat(), rng.choice(reasons), mrr * 12]
            )

    for t_idx in range(1, 1201):
        acct_id = f"acct_{rng.randint(1, 2000):04d}"
        tdate = date(2025, rng.randint(1, 12), rng.randint(1, 28))
        ticket_rows.append(
            [
                f"tkt_{t_idx:04d}",
                acct_id,
                tdate.isoformat(),
                rng.choice(["low", "medium", "high", "urgent"]),
                rng.choice(ticket_cats),
                round(rng.uniform(0.5, 72.0), 1),
            ]
        )

    for n_idx in range(1, 801):
        acct_id = f"acct_{rng.randint(1, 2000):04d}"
        ndate = date(2025, rng.randint(1, 12), rng.randint(1, 28))
        score = rng.randint(1, 10)
        comment = (
            "Fast SQL answers with clear citations."
            if score >= 8
            else ("Charts help in board reviews." if score >= 6 else "Need faster onboarding for analysts.")
        )
        nps_rows.append([f"nps_{n_idx:04d}", acct_id, ndate.isoformat(), score, comment])

    pricing_rows = [
        ["Starter", 49, 20, 10, "Email support"],
        ["Pro", 199, 250, 50, "Priority support and watches"],
        ["Enterprise", 799, 2500, 250, "Dedicated SLA and audit exports"],
    ]

    _write_csv(
        out_dir / "accounts.csv",
        ["account_id", "company_name", "segment", "plan", "mrr", "seats", "country", "created_at", "status"],
        accounts_rows,
    )
    _write_csv(
        out_dir / "usage_monthly.csv",
        ["account_id", "month", "active_users", "api_calls", "storage_gb"],
        usage_rows,
    )
    _write_csv(
        out_dir / "churn_events.csv",
        ["event_id", "account_id", "churn_date", "reason", "arr_lost"],
        churn_rows,
    )
    _write_csv(
        out_dir / "support_tickets.csv",
        ["ticket_id", "account_id", "created_at", "priority", "category", "resolution_hours"],
        ticket_rows,
    )
    _write_csv(
        out_dir / "nps_responses.csv",
        ["response_id", "account_id", "submitted_at", "score", "comment"],
        nps_rows,
    )
    _write_csv(
        out_dir / "pricing.csv",
        ["plan", "price_monthly_usd", "included_runs_day", "included_seats", "support_tier"],
        pricing_rows,
    )

    pdf_specs = [
        ("enterprise_sla.pdf", "Enterprise Service Level Agreement"),
        ("refund_policy.pdf", "Billing and Refund Policy"),
        ("security_whitepaper.pdf", "Security and Isolation Architecture"),
        ("dpa_standard.pdf", "Data Processing Addendum"),
        ("retention_schedule.pdf", "Data Retention and Purge Schedule"),
        ("partner_terms.pdf", "Partner and Reseller Terms"),
    ]
    for fname, title in pdf_specs:
        sections = [
            (
                f"Section {p}: Operational Standards",
                [
                    (
                        f"This document defines {title.lower()} obligations for Enterprise Strategy Agent "
                        f"workspaces. Paragraph {p}.1 establishes tenant isolation boundaries, encryption in "
                        "transit and at rest, and deterministic query auditing for all customer records."
                    ),
                    (
                        f"Paragraph {p}.2 specifies response targets: Enterprise accounts receive 99.9% "
                        "availability guarantees, 4-hour urgent incident response, and automated nightly "
                        "backups with point-in-time recovery."
                    ),
                    (
                        f"Paragraph {p}.3 governs retention: active workspace datasets remain queryable "
                        "throughout the subscription term and are purged within 7 days of confirmed deletion."
                    ),
                ],
            )
            for p in range(1, 5)
        ]
        _write_multipage_pdf(out_dir / fname, title, sections)

    return {
        "accounts": len(accounts_rows),
        "usage_monthly": len(usage_rows),
        "churn_events": len(churn_rows),
        "support_tickets": len(ticket_rows),
        "nps_responses": len(nps_rows),
        "pricing": len(pricing_rows),
        "pdfs": len(pdf_specs),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate realistic ESA sample datasets.")
    parser.add_argument("--out", default="samples", help="Output directory")
    args = parser.parse_args()
    counts = generate_sample_data(Path(args.out))
    print("Generated sample data:", counts)


if __name__ == "__main__":
    main()
