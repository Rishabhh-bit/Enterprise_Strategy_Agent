import { Outlet } from 'react-router-dom';
import Rail from './Rail.tsx';
import { useUiStore } from '../lib/uiStore.ts';
import './Shell.css';

const Shell = () => {
  const { evidenceOpen, activeCitationId, closeEvidence } = useUiStore();

  return (
    <div className={`ledger-shell ${evidenceOpen ? 'evidence-open' : ''}`}>
      <Rail />
      <main className="ledger-main">
        <div className="ledger-content">
          <Outlet />
        </div>
      </main>
      {evidenceOpen && (
        <aside className="ledger-evidence" aria-label="Evidence panel">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
            <span className="mono">Evidence {activeCitationId ?? ''}</span>
            <button type="button" onClick={closeEvidence}>Close</button>
          </div>
          <p className="muted">Select a citation to inspect its underlying query or passage.</p>
        </aside>
      )}
    </div>
  );
};

export default Shell;
