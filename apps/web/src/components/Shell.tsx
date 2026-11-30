import { Outlet } from 'react-router-dom';
import Rail from './Rail.tsx';
import EvidencePanel from './EvidencePanel.tsx';
import { useUiStore } from '../lib/uiStore.ts';
import './Shell.css';

const Shell = () => {
  const evidenceOpen = useUiStore((s) => s.evidenceOpen);

  return (
    <div className={`ledger-shell ${evidenceOpen ? 'evidence-open' : ''}`}>
      <Rail />
      <main className="ledger-main">
        <div className="ledger-content">
          <Outlet />
        </div>
      </main>
      <EvidencePanel />
    </div>
  );
};

export default Shell;
