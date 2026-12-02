import { Link } from 'react-router-dom';

const Security = () => (
  <div style={{ background: 'var(--paper)', color: 'var(--ink)', minHeight: '100vh', padding: 'var(--s6) var(--s5)' }}>
    <div style={{ maxWidth: 'var(--col)', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 'var(--s4)' }}>
      <Link to="/" className="muted" style={{ fontSize: '13px', textDecoration: 'none' }}>ESA</Link>
      <h1 style={{ fontSize: '26px', fontWeight: 600 }}>Security and Data Handling</h1>
      <p>
        Every workspace is isolated at the database layer using PostgreSQL Row-Level Security (RLS) under a non-superuser role without BYPASSRLS.
      </p>
      <h2 style={{ fontSize: '18px', fontWeight: 600 }}>SQL Sandbox</h2>
      <p className="muted">
        Generated SQL is parsed with sqlglot against an explicit SELECT allow-list and executed inside an ephemeral read-only DuckDB connection with bounded memory and timeout limits.
      </p>
      <h2 style={{ fontSize: '18px', fontWeight: 600 }}>LLM Data Handling</h2>
      <p className="muted">
        API requests to configured LLM providers use zero-retention/no-training API terms. Sample values and bounds from PII-flagged columns (email, phone, SSN, card numbers) are never sent in prompts. Workspaces can also disable external research in Settings.
      </p>
      <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Cookies and Trackers</h2>
      <p className="muted">
        ESA uses essential HttpOnly session cookies only and loads zero third-party analytics or advertising trackers.
      </p>
      <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Retention and Deletion</h2>
      <p className="muted">
        Workspace owners can export all data as a ZIP archive or trigger workspace deletion (7-day soft delete followed by full database and object-storage purge).
      </p>
    </div>
  </div>
);

export default Security;
