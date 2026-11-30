import { useEffect, useRef } from 'react';
import { useUiStore } from '../lib/uiStore.ts';
import { CloseIcon, ExternalIcon } from '../ui/icons.tsx';

const EvidencePanel = () => {
  const { evidenceOpen, activeCitationId, citations, closeEvidence } = useUiStore();
  const panelRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!evidenceOpen) return;
    panelRef.current?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        closeEvidence();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [evidenceOpen, closeEvidence]);

  if (!evidenceOpen) return null;

  const citation = activeCitationId ? citations[activeCitationId] : undefined;

  return (
    <aside
      ref={panelRef}
      className="ledger-evidence"
      aria-label="Evidence panel"
      tabIndex={-1}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 'var(--s4)',
          paddingBottom: 'var(--s2)',
          borderBottom: '1px solid var(--rule)',
        }}
      >
        <span className="mono" style={{ fontWeight: 600 }}>
          Evidence {activeCitationId ?? ''}
        </span>
        <button type="button" aria-label="Close evidence panel" onClick={closeEvidence}>
          <CloseIcon size={14} />
        </button>
      </div>

      {!citation ? (
        <p className="muted">No citation details available for {activeCitationId}.</p>
      ) : citation.kind === 'query' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s3)' }}>
          <div className="mono muted">
            Query result · {citation.result_id} · {citation.row_count ?? 0} rows
          </div>
          {citation.sql && (
            <pre
              className="mono"
              style={{
                background: 'var(--paper)',
                border: '1px solid var(--rule)',
                borderRadius: 'var(--radius)',
                padding: 'var(--s3)',
                overflowX: 'auto',
                whiteSpace: 'pre-wrap',
                fontSize: '12px',
              }}
            >
              {citation.sql}
            </pre>
          )}
        </div>
      ) : citation.kind === 'passage' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s2)' }}>
          <div className="mono muted">
            Document {citation.file_id} · Page {citation.page ?? 1}
          </div>
          {citation.span && (
            <div className="mono" style={{ fontSize: '12px' }}>
              Character span: {citation.span[0]}–{citation.span[1]}
            </div>
          )}
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s2)' }}>
          <div className="mono muted">
            Retrieved {citation.retrieved_at ?? 'unknown date'}
          </div>
          {citation.url && (
            <a
              href={citation.url}
              target="_blank"
              rel="noreferrer"
              style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}
            >
              {citation.url}
              <ExternalIcon size={12} />
            </a>
          )}
        </div>
      )}
    </aside>
  );
};

export default EvidencePanel;
