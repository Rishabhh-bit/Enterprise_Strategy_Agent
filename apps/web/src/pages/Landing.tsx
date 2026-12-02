import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import type { Message } from '../../../../packages/schema/blocks.ts';
import EvidencePanel from '../components/EvidencePanel.tsx';
import Turn from '../components/blocks/Turn.tsx';
import fullMessageFixture from '../fixtures/full-message.json';
import { apiFetch } from '../lib/api.ts';
import { STATIC_PREVIEW } from '../lib/preview.ts';
import { useUiStore } from '../lib/uiStore.ts';

interface PlanSpec {
  id: string;
  name: string;
  price_monthly_usd: number;
  limits: {
    runs_per_day: number;
    llm_budget_usd_month: number;
    storage_gb: number;
    max_files: number;
    seats: number;
  };
  features: {
    watches: boolean;
    export_pdf: boolean;
    export_pptx: boolean;
    roles: boolean;
    audit_log: boolean;
  };
}

const Landing = () => {
  const navigate = useNavigate();
  const activeCitationId = useUiStore((s) => s.activeCitationId);
  const [startingDemo, setStartingDemo] = useState(false);

  const { data: plans = [] } = useQuery<PlanSpec[]>({
    queryKey: ['plans'],
    queryFn: () => apiFetch<PlanSpec[]>('/plans'),
  });

  const handleStartSample = async () => {
    setStartingDemo(true);
    try {
      await apiFetch('/demo/start', { method: 'POST', body: JSON.stringify({}) });
      navigate('/chat');
    } finally {
      setStartingDemo(false);
    }
  };

  return (
    <div style={{ background: 'var(--paper)', color: 'var(--ink)', minHeight: '100vh' }}>
      <header
        style={{
          borderBottom: '1px solid var(--rule)',
          padding: 'var(--s4) var(--s5)',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          maxWidth: '1080px',
          margin: '0 auto',
          gap: 'var(--s3)',
          flexWrap: 'wrap',
        }}
      >
        <Link
          to="/"
          style={{
            fontWeight: 600,
            letterSpacing: '0.08em',
            textDecoration: 'none',
            color: 'var(--ink)',
          }}
        >
          ESA
        </Link>
        <nav style={{ display: 'flex', gap: 'var(--s4)', alignItems: 'center', flexWrap: 'wrap' }}>
          <Link to="/demo" style={{ color: 'var(--ink-2)', textDecoration: 'none', fontSize: '14px' }}>
            See an example
          </Link>
          <Link to="/pricing" style={{ color: 'var(--ink-2)', textDecoration: 'none', fontSize: '14px' }}>
            Pricing
          </Link>
          <Link to="/security" style={{ color: 'var(--ink-2)', textDecoration: 'none', fontSize: '14px' }}>
            Security
          </Link>
          {!STATIC_PREVIEW && (
            <>
              <Link to="/login" style={{ color: 'var(--ink)', textDecoration: 'none', fontSize: '14px', fontWeight: 500 }}>
                Sign in
              </Link>
              <Link to="/signup" className="btn-primary" style={{ textDecoration: 'none', padding: '6px 12px' }}>
                Create account
              </Link>
            </>
          )}
        </nav>
      </header>

      <main
        style={{
          maxWidth: '1080px',
          margin: '0 auto',
          padding: 'var(--s6) var(--s5)',
          display: 'flex',
          flexDirection: 'column',
          gap: 'var(--s7)',
        }}
      >
        <section style={{ maxWidth: 'var(--col)' }}>
          <h1 style={{ fontSize: '32px', fontWeight: 600, lineHeight: 1.2, marginBottom: 'var(--s3)' }}>
            Strategy answers you can audit
          </h1>
          <p className="muted" style={{ fontSize: '16px', marginBottom: 'var(--s4)', fontFamily: 'var(--font-prose)' }}>
            Upload spreadsheets and policy documents, ask questions in plain English, and inspect every SQL query, chart, and cited passage behind each number.
          </p>
          <div style={{ display: 'flex', gap: 'var(--s3)', flexWrap: 'wrap' }}>
            {STATIC_PREVIEW ? (
              <Link to="/demo" className="btn-primary" style={{ textDecoration: 'none', padding: '8px 14px' }}>
                See an example
              </Link>
            ) : (
              <>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={startingDemo}
                  onClick={handleStartSample}
                >
                  {startingDemo ? 'Preparing sample workspace...' : 'Try with sample data'}
                </button>
                <Link to="/demo" className="btn-ghost" style={{ textDecoration: 'none', padding: '8px 14px' }}>
                  See an example
                </Link>
              </>
            )}
          </div>
        </section>

        <section aria-label="Product exhibit">
          <p className="muted" style={{ fontSize: '13px', marginBottom: 'var(--s2)' }}>
            Example output on sample data.
          </p>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: activeCitationId ? 'minmax(0, 1fr) 360px' : 'minmax(0, 1fr)',
              gap: 'var(--s5)',
              alignItems: 'start',
            }}
          >
            <div
              style={{
                border: '1px solid var(--rule)',
                background: 'var(--surface)',
                padding: 'var(--s5)',
                borderRadius: 'var(--radius)',
                maxWidth: 'var(--col)',
              }}
            >
              <Turn
                question="What drove Q3 churn?"
                timestamp="10:14"
                message={fullMessageFixture as unknown as Message}
              />
            </div>
            {activeCitationId && (
              <div
                style={{
                  border: '1px solid var(--rule)',
                  background: 'var(--surface)',
                  padding: 'var(--s4)',
                  borderRadius: 'var(--radius)',
                }}
              >
                <EvidencePanel />
              </div>
            )}
          </div>
        </section>

        <section style={{ maxWidth: 'var(--col)', borderTop: '1px solid var(--rule)', paddingTop: 'var(--s5)' }}>
          <h2 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s3)' }}>
            How trust works
          </h2>
          <p style={{ marginBottom: 'var(--s3)', fontFamily: 'var(--font-prose)' }}>
            The language model never writes numeric claims directly. It emits typed placeholders such as{' '}
            <code className="mono">{'{sql_1.q3_churn_pct}'}</code>, which are resolved against deterministic DuckDB query results before any answer is shown.
          </p>
          <p className="mono muted" style={{ fontSize: '13px' }}>
            Draft: &quot;Q3 churn reached {'{sql_1.q3_churn_pct}'}.&quot; -&gt; Verified: &quot;Q3 churn reached 4.2% [c1].&quot;
          </p>
        </section>

        <section style={{ maxWidth: 'var(--col)', borderTop: '1px solid var(--rule)', paddingTop: 'var(--s5)' }}>
          <h2 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s3)' }}>
            Pricing
          </h2>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Plan</th>
                  <th className="num">Price</th>
                  <th className="num">Runs / day</th>
                  <th className="num">Storage</th>
                  <th className="num">Seats</th>
                </tr>
              </thead>
              <tbody>
                {plans.map((p) => (
                  <tr key={p.id}>
                    <td style={{ fontWeight: 500 }}>{p.name}</td>
                    <td className="num mono">${p.price_monthly_usd}/mo</td>
                    <td className="num mono">{p.limits.runs_per_day}</td>
                    <td className="num mono">{p.limits.storage_gb} GB</td>
                    <td className="num mono">{p.limits.seats}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section style={{ maxWidth: 'var(--col)', borderTop: '1px solid var(--rule)', paddingTop: 'var(--s5)' }}>
          <h2 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s3)' }}>
            Questions
          </h2>
          <dl style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s3)' }}>
            <div>
              <dt style={{ fontWeight: 600 }}>How is tenant data isolated?</dt>
              <dd className="muted">
                PostgreSQL Row-Level Security policies enforce tenant isolation on every query under a non-superuser role, and uploaded files are stored under tenant-scoped prefixes.
              </dd>
            </div>
            <div>
              <dt style={{ fontWeight: 600 }}>What happens when a question cannot be answered from my files?</dt>
              <dd className="muted">
                ESA reports the missing columns or documents instead of guessing numbers, and links directly to Sources so you can add the missing data.
              </dd>
            </div>
          </dl>
        </section>
      </main>

      <footer
        style={{
          borderTop: '1px solid var(--rule)',
          padding: 'var(--s5)',
          maxWidth: '1080px',
          margin: '0 auto',
          display: 'flex',
          gap: 'var(--s4)',
          flexWrap: 'wrap',
          fontSize: '13px',
          color: 'var(--ink-2)',
        }}
      >
        <span>ESA</span>
        <Link to="/pricing" style={{ color: 'var(--ink-2)' }}>Pricing</Link>
        <Link to="/security" style={{ color: 'var(--ink-2)' }}>Security</Link>
        <Link to="/demo" style={{ color: 'var(--ink-2)' }}>Demo</Link>
        <Link to="/terms" style={{ color: 'var(--ink-2)' }}>Terms</Link>
        <Link to="/privacy" style={{ color: 'var(--ink-2)' }}>Privacy</Link>
      </footer>
    </div>
  );
};

export default Landing;
