import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import type { Message } from '../../../../packages/schema/blocks.ts';
import EvidencePanel from '../components/EvidencePanel.tsx';
import Turn from '../components/blocks/Turn.tsx';
import fullMessageFixture from '../fixtures/full-message.json';
import { apiFetch } from '../lib/api.ts';
import { STATIC_PREVIEW } from '../lib/preview.ts';
import { useUiStore } from '../lib/uiStore.ts';

const Demo = () => {
  const navigate = useNavigate();
  const activeCitationId = useUiStore((s) => s.activeCitationId);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleTrySample = async () => {
    setError('');
    setLoading(true);
    try {
      await apiFetch('/demo/start', { method: 'POST', body: JSON.stringify({}) });
      navigate('/chat');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start demo workspace.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ background: 'var(--paper)', color: 'var(--ink)', minHeight: '100vh', padding: 'var(--s6) var(--s5)' }}>
      <div style={{ maxWidth: '1080px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 'var(--s5)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--s3)' }}>
          <div>
            <Link to="/" className="muted" style={{ fontSize: '13px', textDecoration: 'none' }}>
              ESA
            </Link>
            <h1 style={{ fontSize: '22px', fontWeight: 600 }}>Read-only example thread</h1>
            <p className="muted" style={{ fontSize: '13px' }}>
              Click any footnote [1] or [2] to inspect the SQL query and source rows behind the answer.
            </p>
          </div>
          {!STATIC_PREVIEW && (
            <button type="button" className="btn-primary" disabled={loading} onClick={handleTrySample}>
              {loading ? 'Creating workspace...' : 'Try with sample data'}
            </button>
          )}
        </div>

        {error && <p style={{ color: 'var(--down)', fontSize: '13px' }}>{error}</p>}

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
      </div>
    </div>
  );
};

export default Demo;
