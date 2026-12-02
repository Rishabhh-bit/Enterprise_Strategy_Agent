import { useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '../lib/api.ts';
import { getDemoResult } from '../lib/demoResults.ts';
import { useUiStore } from '../lib/uiStore.ts';
import { CloseIcon, ExternalIcon } from '../ui/icons.tsx';
import PdfPageViewer from './PdfPageViewer.tsx';

interface ResultRowsResponse {
  result_id: string;
  sql: string;
  row_count: number;
  rows: Record<string, unknown>[];
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const EvidencePanel = () => {
  const { evidenceOpen, activeCitationId, citations, closeEvidence } = useUiStore();
  const panelRef = useRef<HTMLElement>(null);

  const citation = activeCitationId ? citations[activeCitationId] : undefined;
  const resultId = citation?.kind === 'query' ? citation.result_id ?? null : null;

  const { data: fetchedData } = useQuery<ResultRowsResponse>({
    queryKey: ['evidence-rows', resultId],
    queryFn: () => apiFetch<ResultRowsResponse>(`/results/${resultId}/rows?limit=100&offset=0`),
    enabled: Boolean(evidenceOpen && resultId && UUID_RE.test(resultId)),
    retry: false,
  });

  const resultData = getDemoResult(resultId) ?? fetchedData;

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

  const previewRows = resultData?.rows ?? [];
  const previewCols = previewRows.length > 0 ? Object.keys(previewRows[0]) : [];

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
            Query result · {citation.result_id} · {resultData?.row_count ?? citation.row_count ?? 0} rows
          </div>
          {(resultData?.sql || citation.sql) && (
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
              {resultData?.sql ?? citation.sql}
            </pre>
          )}
          {previewRows.length > 0 && (
            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    {previewCols.map((col) => (
                      <th key={col}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {previewRows.slice(0, 20).map((row, i) => (
                    <tr key={i}>
                      {previewCols.map((col) => {
                        const val = row[col];
                        const isNum = typeof val === 'number';
                        return (
                          <td key={col} className={isNum ? 'num' : undefined}>
                            {String(val ?? '')}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : citation.kind === 'passage' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s2)' }}>
          <div className="mono muted">
            Document {citation.file_id} · Page {citation.page ?? 1}
          </div>
          {citation.file_id && (
            <PdfPageViewer
              fileId={citation.file_id}
              page={citation.page ?? 1}
              span={citation.span}
            />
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
