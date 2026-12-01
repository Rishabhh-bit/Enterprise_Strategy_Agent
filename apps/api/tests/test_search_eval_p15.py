# ruff: noqa: E501
from __future__ import annotations

import asyncio
import uuid

import httpx
import pytest
from esa.agents.search import hybrid_search
from esa.db import SessionLocal, set_tenant_context
from esa.embeddings import OpenAICompatibleEmbeddingProvider
from esa.models import Chunk, File, Tenant
from sqlalchemy import text


def _ollama_has_nomic() -> bool:
    try:
        r = httpx.get("http://localhost:11434/api/tags", timeout=2.0)
        if r.status_code != 200:
            return False
        models = [m.get("name", "") for m in r.json().get("models", [])]
        return any("nomic-embed-text" in m for m in models)
    except Exception:
        return False


_DOCS = [
    (
        "retention_policy.pdf",
        "Annual enterprise renewal discounts above 15% require VP Finance approval and a minimum 24-month commitment.",
    ),
    (
        "security_soc2.pdf",
        "All customer data is encrypted at rest with AES-256 and in transit via TLS 1.3 with annual SOC 2 Type II audits.",
    ),
    (
        "csm_playbook.pdf",
        "Mid-Market accounts with weekly active seats dropping below 40% trigger a mandatory executive business review.",
    ),
    (
        "sla_enterprise.pdf",
        "Enterprise tier guarantees 99.95% monthly uptime SLA with 15-minute P1 incident response.",
    ),
    (
        "data_retention.pdf",
        "Deleted workspaces enter a 7-day soft-delete grace period before permanent cryptographic purge of Postgres and S3.",
    ),
    (
        "board_memo_q3.pdf",
        "Q3 board priorities focus on reducing Mid-Market logo churn and expanding multi-year Enterprise contracts.",
    ),
    (
        "billing_terms.pdf",
        "Failed subscription invoices receive a 7-day dunning grace period before downgrading workspace limits to Free.",
    ),
    (
        "subprocessors.pdf",
        "Approved subprocessors include AWS S3 for object storage, Stripe for billing, and Resend for transactional email.",
    ),
    (
        "onboarding_guide.pdf",
        "New Enterprise deployments complete SSO setup, data dictionary tagging, and initial CSV ingestion within 10 business days.",
    ),
    (
        "pricing_2026.pdf",
        "Pro plan includes 10 seats and $250 monthly LLM budget; Enterprise includes custom seat pools and dedicated support.",
    ),
    (
        "privacy_notice.pdf",
        "PII columns such as email, phone, and national ID are masked in previews for non-Admin roles.",
    ),
    (
        "incident_runbook.pdf",
        "On 5xx error rate exceeding 2%, the on-call engineer checks Redis queue lag and database connection pool saturation.",
    ),
    (
        "partner_contract.pdf",
        "Reseller partners earn a 20% recurring referral fee for net-new annual contracts above $50,000 ARR.",
    ),
    (
        "api_rate_limits.pdf",
        "Default rate limits allow 30 analysis runs per user per hour and up to 2 concurrent runs.",
    ),
    (
        "procurement_faq.pdf",
        "Vendors must complete HECVAT and provide a signed Data Processing Addendum prior to production onboarding.",
    ),
    (
        "hr_remote_policy.pdf",
        "Full-time employees receive a $1,500 home-office stipend and flexible core collaboration hours.",
    ),
    (
        "sales_comp_plan.pdf",
        "Account Executives receive 10% accelerator commission above 110% of quarterly net-new ARR quota.",
    ),
    (
        "compliance_gdpr.pdf",
        "EU data subjects may request full workspace data export in ZIP format or erasure under GDPR Article 17.",
    ),
    (
        "disaster_recovery.pdf",
        "Nightly PostgreSQL pg_dump backups and S3 object versioning provide RPO of 24 hours and RTO of 2 hours.",
    ),
    (
        "product_roadmap.pdf",
        "Phase 2 delivers DuckDB streaming CSV ingestion up to 200 MB and automated column descriptions.",
    ),
]

# 60 questions (3 paraphrases per document)
_QUESTIONS = [
    ("What approval is needed for renewal discounts above 15%?", "retention_policy.pdf"),
    ("When is VP Finance sign-off required on enterprise renewals?", "retention_policy.pdf"),
    ("What commitment length is required for >15% annual discount?", "retention_policy.pdf"),
    ("How is customer data encrypted at rest and in transit?", "security_soc2.pdf"),
    ("What encryption standard and audit certification do we maintain?", "security_soc2.pdf"),
    ("Does ESA use AES-256 and TLS 1.3 with SOC 2 Type II?", "security_soc2.pdf"),
    ("When do Mid-Market accounts trigger an executive business review?", "csm_playbook.pdf"),
    ("What active seat threshold triggers a CSM EBR?", "csm_playbook.pdf"),
    ("What happens when Mid-Market weekly active seats fall below 40%?", "csm_playbook.pdf"),
    ("What uptime SLA is guaranteed for Enterprise tier?", "sla_enterprise.pdf"),
    ("How fast is P1 incident response for Enterprise customers?", "sla_enterprise.pdf"),
    ("What is our monthly uptime guarantee and P1 response time?", "sla_enterprise.pdf"),
    ("How long is the soft-delete grace period for deleted workspaces?", "data_retention.pdf"),
    ("When are Postgres and S3 permanently purged after deletion?", "data_retention.pdf"),
    ("How many days before deleted workspace data is purged?", "data_retention.pdf"),
    ("What were the Q3 board priorities?", "board_memo_q3.pdf"),
    ("What did the Q3 board memo say about Mid-Market logo churn?", "board_memo_q3.pdf"),
    ("Which contract type did the Q3 board prioritize expanding?", "board_memo_q3.pdf"),
    ("What happens when a subscription invoice payment fails?", "billing_terms.pdf"),
    ("How long is the dunning grace period before downgrading to Free?", "billing_terms.pdf"),
    ("Are workspaces downgraded to Free after a 7-day failed invoice?", "billing_terms.pdf"),
    ("Who are the approved subprocessors for storage, billing, and email?", "subprocessors.pdf"),
    ("Which vendors are on the subprocessor list?", "subprocessors.pdf"),
    ("Are AWS S3, Stripe, and Resend approved subprocessors?", "subprocessors.pdf"),
    ("How many business days does Enterprise onboarding take?", "onboarding_guide.pdf"),
    (
        "What steps are completed in the first 10 business days of Enterprise setup?",
        "onboarding_guide.pdf",
    ),
    ("What does the Enterprise onboarding guide cover?", "onboarding_guide.pdf"),
    ("How many seats are included in the Pro plan?", "pricing_2026.pdf"),
    ("What is the monthly LLM budget on the Pro plan?", "pricing_2026.pdf"),
    ("How do Pro and Enterprise plans differ on seats and support?", "pricing_2026.pdf"),
    ("How are PII columns handled for non-Admin users?", "privacy_notice.pdf"),
    ("Are email and phone columns masked in previews?", "privacy_notice.pdf"),
    ("Which roles see masked PII columns in previews?", "privacy_notice.pdf"),
    ("What triggers the 5xx incident runbook?", "incident_runbook.pdf"),
    ("What does on-call check when 5xx error rate exceeds 2%?", "incident_runbook.pdf"),
    ("How are Redis queue lag and DB pool saturation investigated?", "incident_runbook.pdf"),
    ("What referral fee do reseller partners earn?", "partner_contract.pdf"),
    ("What ARR threshold qualifies for the 20% partner referral fee?", "partner_contract.pdf"),
    ("How much commission do resellers get on $50,000+ ARR contracts?", "partner_contract.pdf"),
    ("How many analysis runs per hour are allowed per user?", "api_rate_limits.pdf"),
    ("What is the maximum number of concurrent runs per user?", "api_rate_limits.pdf"),
    ("What are the default API rate limits for runs?", "api_rate_limits.pdf"),
    ("What security questionnaire and agreement does procurement require?", "procurement_faq.pdf"),
    ("Do vendors need HECVAT and a signed DPA before onboarding?", "procurement_faq.pdf"),
    ("What documents are required prior to production procurement?", "procurement_faq.pdf"),
    ("What is the home-office stipend for full-time employees?", "hr_remote_policy.pdf"),
    ("How much is the remote work stipend in the HR policy?", "hr_remote_policy.pdf"),
    ("Does the HR remote policy offer flexible collaboration hours?", "hr_remote_policy.pdf"),
    ("What accelerator commission do Account Executives earn?", "sales_comp_plan.pdf"),
    ("At what quota attainment does the 10% AE accelerator start?", "sales_comp_plan.pdf"),
    ("What is the sales comp plan commission above 110% quota?", "sales_comp_plan.pdf"),
    ("In what format can EU data subjects export workspace data?", "compliance_gdpr.pdf"),
    ("How do we support GDPR Article 17 erasure and data export?", "compliance_gdpr.pdf"),
    ("Can users download a ZIP export under GDPR compliance?", "compliance_gdpr.pdf"),
    ("What are the RPO and RTO in the disaster recovery plan?", "disaster_recovery.pdf"),
    ("How often do PostgreSQL pg_dump backups run?", "disaster_recovery.pdf"),
    ("What backup strategy gives a 2-hour RTO and 24-hour RPO?", "disaster_recovery.pdf"),
    ("What CSV size limit is planned for Phase 2 DuckDB ingestion?", "product_roadmap.pdf"),
    ("When are automated column descriptions delivered on the roadmap?", "product_roadmap.pdf"),
    ("What does Phase 2 deliver for DuckDB ingestion up to 200 MB?", "product_roadmap.pdf"),
]


@pytest.mark.skipif(not _ollama_has_nomic(), reason="Ollama nomic-embed-text not available")
def test_real_embeddings_60_questions_recall_at_5() -> None:
    embedder = OpenAICompatibleEmbeddingProvider(
        api_key="ollama",
        model="nomic-embed-text",
        base_url="http://localhost:11434/v1",
        dim=1024,
    )
    tenant_id = uuid.uuid4()
    file_ids: dict[str, uuid.UUID] = {}

    vectors = asyncio.run(embedder.embed([body for _, body in _DOCS]))
    assert len(vectors) == 20

    with SessionLocal() as db:
        db.add(Tenant(id=tenant_id, name="RealEmbedEval"))
        db.flush()
        set_tenant_context(db, tenant_id)
        for (fname, body), vec in zip(_DOCS, vectors, strict=True):
            fid = uuid.uuid4()
            file_ids[fname] = fid
            db.add(
                File(
                    id=fid,
                    tenant_id=tenant_id,
                    name=fname,
                    mime="application/pdf",
                    bytes=len(body),
                    status="ready",
                    storage_path=f"{tenant_id}/uploads/{fid}/{fname}",
                )
            )
            db.flush()
            db.add(
                Chunk(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    file_id=fid,
                    page=1,
                    span_start=0,
                    span_end=len(body),
                    text=body,
                    embedding=vec,
                    embedding_model=embedder.model_name,
                    acl_groups=["all"],
                )
            )
        db.commit()

    try:
        hits = 0
        for q, expected_fname in _QUESTIONS:
            passages = asyncio.run(
                hybrid_search(
                    tenant_id=tenant_id,
                    query=q,
                    user_groups=["all"],
                    embedder=embedder,
                    top_k=5,
                )
            )
            expected_fid = str(file_ids[expected_fname])
            if any(p.file_id == expected_fid for p in passages):
                hits += 1
        recall_at_5 = hits / len(_QUESTIONS)
        assert recall_at_5 >= 0.85, f"Real embedding recall@5={recall_at_5:.2%} < 85%"
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
