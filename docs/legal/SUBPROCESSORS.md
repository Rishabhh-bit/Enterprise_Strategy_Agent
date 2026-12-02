# Subprocessors

> **DRAFT: needs legal review**

| Subprocessor | Purpose | Data Processed |
| --- | --- | --- |
| Cloud Infrastructure / Postgres / S3 | Hosting, relational storage, object storage | Encrypted workspace files, metadata, query results |
| LLM Provider (Anthropic / OpenAI-compatible) | Routing, SQL synthesis, narrative drafting | Table schemas, non-PII summaries, retrieved chunks |
| Stripe | Subscription billing & invoices | Workspace billing email, customer ID, plan tier |
| Resend / SMTP / SES | Transactional email (verification, password reset, invites) | Recipient email address |
| Cloudflare Turnstile | Bot protection on public signup & demo endpoints | Request IP & challenge token |
