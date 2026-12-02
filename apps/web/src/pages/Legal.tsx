import { Link } from 'react-router-dom';

interface LegalProps {
  kind: 'terms' | 'privacy';
}

const Legal = ({ kind }: LegalProps) => {
  const isTerms = kind === 'terms';
  return (
    <div style={{ background: 'var(--paper)', color: 'var(--ink)', minHeight: '100vh', padding: 'var(--s6) var(--s5)' }}>
      <div style={{ maxWidth: 'var(--col)', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 'var(--s4)' }}>
        <Link to="/" className="muted" style={{ fontSize: '13px', textDecoration: 'none' }}>ESA</Link>
        <p className="mono" style={{ fontSize: '12px', color: 'var(--down)' }}>
          DRAFT: needs legal review
        </p>
        <h1 style={{ fontSize: '26px', fontWeight: 600 }}>
          {isTerms ? 'Terms of Service' : 'Privacy Policy'}
        </h1>
        {isTerms ? (
          <p className="muted">
            These draft terms govern access to Enterprise Strategy Agent workspaces, subscription billing, acceptable use, and 7-day post-cancellation data retention.
          </p>
        ) : (
          <>
            <p className="muted">
              ESA uses essential session cookies only (no third-party advertising trackers). Uploaded files and query outputs are processed solely to serve your workspace.
            </p>
            <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Subprocessors</h2>
            <ul style={{ paddingLeft: 'var(--s5)' }}>
              <li>LLM inference provider (configured via ESA_LLM_PROVIDER)</li>
              <li>Stripe (subscription billing and invoicing)</li>
              <li>Transactional email provider (Resend, AWS SES, or SMTP)</li>
              <li>Cloud hosting and S3-compatible object storage</li>
            </ul>
          </>
        )}
      </div>
    </div>
  );
};

export default Legal;
