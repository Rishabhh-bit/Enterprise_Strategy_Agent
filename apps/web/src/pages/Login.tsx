import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLogin } from '../lib/auth.ts';
import './Login.css';

const Login = () => {
  const navigate = useNavigate();
  const login = useLogin();
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [workspace, setWorkspace] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError('Enter email and password.');
      return;
    }
    if (!email.includes('@')) {
      setError('Enter a valid email address.');
      return;
    }
    setError('');
    try {
      await login.mutateAsync({
        email: email.trim(),
        password,
        tenant_name: mode === 'signup' && workspace.trim() ? workspace.trim() : undefined,
        mode,
      });
      navigate('/chat');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    }
  };

  const handleDemoLogin = async () => {
    setError('');
    try {
      await login.mutateAsync({
        email: 'demo@esa.local',
        password: 'demo-password-123',
      });
      navigate('/chat');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo workspace unavailable.');
    }
  };

  return (
    <div className="landing-page">
      <header className="landing-nav">
        <span className="landing-brand">ESA</span>
        <nav className="landing-links" aria-label="Landing navigation">
          <a href="#how-it-works">How it works</a>
          <a href="#plans">Plans</a>
          <button
            type="button"
            className="btn-ghost"
            onClick={() => {
              setMode('signin');
              setError('');
            }}
          >
            Log in
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              setMode('signup');
              setError('');
            }}
          >
            Get started
          </button>
        </nav>
      </header>

      <section className="landing-hero">
        <div className="hero-copy">
          <p className="hero-kicker mono">Enterprise Strategy Agent</p>
          <h1>Strategy answers you can audit</h1>
          <p className="hero-sub">
            Connect spreadsheets, databases, and policy documents. Ask questions in plain
            language and inspect every SQL query, citation, and assumption.
          </p>
        </div>

        <div className="login-card">
          <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'signin'}
              className={`auth-tab ${mode === 'signin' ? 'active' : ''}`}
              onClick={() => {
                setMode('signin');
                setError('');
              }}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'signup'}
              className={`auth-tab ${mode === 'signup' ? 'active' : ''}`}
              onClick={() => {
                setMode('signup');
                setError('');
              }}
            >
              Create account
            </button>
          </div>

          <form className="login-form" onSubmit={handleSubmit}>
            {mode === 'signup' && (
              <div className="form-group">
                <label htmlFor="workspace">Workspace name</label>
                <input
                  type="text"
                  id="workspace"
                  placeholder="Acme Corp"
                  value={workspace}
                  onChange={(e) => setWorkspace(e.target.value)}
                />
              </div>
            )}

            <div className="form-group">
              <label htmlFor="email">Email</label>
              <input
                type="email"
                id="email"
                placeholder="name@company.com"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setError('');
                }}
              />
            </div>

            <div className="form-group">
              <label htmlFor="password">Password</label>
              <input
                type="password"
                id="password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setError('');
                }}
              />
            </div>

            {error && <p className="login-error">{error}</p>}

            <button type="submit" className="btn-primary full-width" disabled={login.isPending}>
              {login.isPending
                ? mode === 'signup'
                  ? 'Creating account...'
                  : 'Signing in...'
                : mode === 'signup'
                  ? 'Create account'
                  : 'Sign in'}
            </button>

            <button
              type="button"
              className="full-width"
              disabled={login.isPending}
              onClick={handleDemoLogin}
            >
              Try demo workspace
            </button>
          </form>
        </div>
      </section>

      <section id="how-it-works" className="landing-section">
        <h2>How it works</h2>
        <div className="steps-grid">
          <div className="step-card">
            <span className="step-num mono">01</span>
            <h3>Connect your data</h3>
            <p>Upload CSV, Excel, JSON, Parquet, PDF, DOCX, or PPTX sources into your tenant.</p>
          </div>
          <div className="step-card">
            <span className="step-num mono">02</span>
            <h3>Sandboxed computation</h3>
            <p>SQL queries run in read-only DuckDB and document search filters by ACL before ranking.</p>
          </div>
          <div className="step-card">
            <span className="step-num mono">03</span>
            <h3>Auditable decision briefs</h3>
            <p>Every figure links to SQL rows or a highlighted passage and exports to PDF or PPTX.</p>
          </div>
        </div>
      </section>

      <section id="plans" className="landing-section">
        <h2>Plans that grow with you</h2>
        <div className="plans-grid">
          <div className="plan-card">
            <div className="plan-name">Free</div>
            <div className="plan-price num">$1.00 / day</div>
            <ul className="plan-features">
              <li>Up to 30 runs per hour</li>
              <li>CSV, Excel, PDF ingestion</li>
              <li>Full evidence panel</li>
            </ul>
          </div>
          <div className="plan-card featured">
            <div className="plan-name">Pro</div>
            <div className="plan-price num">$25.00 / day</div>
            <ul className="plan-features">
              <li>All Free features</li>
              <li>Scheduled metric watches</li>
              <li>PDF and PPTX brief exports</li>
            </ul>
          </div>
          <div className="plan-card">
            <div className="plan-name">Enterprise</div>
            <div className="plan-price num">$250.00 / day</div>
            <ul className="plan-features">
              <li>All Pro features</li>
              <li>Role-based access and audit log</li>
              <li>Dedicated connectors</li>
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
};

export default Login;
