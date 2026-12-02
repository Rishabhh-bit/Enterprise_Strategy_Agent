import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { apiFetch } from '../lib/api.ts';

interface BriefMessageItem {
  message_id: string;
  decision: string;
  recommendation: string;
  created_at: string;
}

interface ExportItem {
  id: string;
  message_id: string;
  format: string;
  created_at: string;
}

const Reports = () => {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [exporting, setExporting] = useState<string | null>(null);
  const [error, setError] = useState('');

  const { data: usage } = useQuery<{ features: { export_pdf: boolean; export_pptx: boolean } }>({
    queryKey: ['billing', 'usage'],
    queryFn: () =>
      apiFetch<{ features: { export_pdf: boolean; export_pptx: boolean } }>('/billing/usage'),
  });
  const exportsLocked = usage ? !usage.features.export_pdf && !usage.features.export_pptx : false;

  const { data: briefs = [] } = useQuery<BriefMessageItem[]>({
    queryKey: ['briefs', 'messages'],
    queryFn: () => apiFetch<BriefMessageItem[]>('/briefs/messages'),
  });

  const { data: exportsList = [] } = useQuery<ExportItem[]>({
    queryKey: ['briefs', 'exports'],
    queryFn: () => apiFetch<ExportItem[]>('/briefs'),
  });

  const handleExport = async (messageId: string, format: 'pdf' | 'pptx') => {
    setError('');
    setExporting(`${messageId}:${format}`);
    try {
      await apiFetch<{ export_id: string; format: string }>(
        `/briefs/${messageId}/export?format=${format}`,
        { method: 'POST' }
      );
      await qc.invalidateQueries({ queryKey: ['briefs', 'exports'] });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.');
    } finally {
      setExporting(null);
    }
  };

  return (
    <div>
      <h1 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s2)' }}>Briefs</h1>
      {exportsLocked && (
        <div
          style={{
            border: '1px solid var(--rule)',
            background: 'var(--surface)',
            padding: 'var(--s4)',
            borderRadius: 'var(--radius)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 'var(--s3)',
            flexWrap: 'wrap',
            marginBottom: 'var(--s4)',
          }}
        >
          <span className="muted" style={{ fontSize: '13px' }}>
            PDF and PPTX brief exports require a Pro or Enterprise plan.
          </span>
          <button type="button" className="btn-primary" onClick={() => navigate('/settings')}>
            Upgrade to Pro
          </button>
        </div>
      )}
      {error && (
        <p style={{ color: 'var(--down)', marginBottom: 'var(--s3)', fontSize: '13px' }}>
          {error}
        </p>
      )}

      {briefs.length === 0 && exportsList.length === 0 ? (
        <div>
          <p className="muted" style={{ marginBottom: 'var(--s4)' }}>
            No decision briefs yet. Ask a strategy question in Threads to generate one.
          </p>
          <button type="button" className="btn-primary" onClick={() => navigate('/chat')}>
            Go to Threads
          </button>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s4)' }}>
          {briefs.map((b) => (
            <div
              key={b.message_id}
              style={{
                border: '1px solid var(--rule)',
                background: 'var(--surface)',
                padding: 'var(--s4)',
                borderRadius: 'var(--radius)',
              }}
            >
              <div style={{ fontWeight: 600, marginBottom: 'var(--s1)' }}>{b.decision}</div>
              <div className="muted" style={{ fontSize: '13px', marginBottom: 'var(--s3)' }}>
                Recommendation: {b.recommendation}
              </div>
              <div style={{ display: 'flex', gap: 'var(--s2)' }}>
                <button
                  type="button"
                  disabled={exporting !== null}
                  onClick={() => handleExport(b.message_id, 'pdf')}
                >
                  {exporting === `${b.message_id}:pdf` ? 'Exporting...' : 'Export PDF'}
                </button>
                <button
                  type="button"
                  disabled={exporting !== null}
                  onClick={() => handleExport(b.message_id, 'pptx')}
                >
                  {exporting === `${b.message_id}:pptx` ? 'Exporting...' : 'Export PPTX'}
                </button>
              </div>
            </div>
          ))}

          {exportsList.length > 0 && (
            <div>
              <h2 style={{ fontSize: '15px', fontWeight: 600, marginBottom: 'var(--s2)' }}>
                Exports
              </h2>
              <ul style={{ listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 'var(--s2)' }}>
                {exportsList.map((ex) => (
                  <li
                    key={ex.id}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      padding: 'var(--s2) var(--s3)',
                      border: '1px solid var(--rule)',
                      borderRadius: 'var(--radius)',
                    }}
                  >
                    <span className="mono" style={{ fontSize: '12px' }}>
                      brief-{ex.id.slice(0, 8)}.{ex.format}
                    </span>
                    <a href={`/exports/${ex.id}`} download>
                      Download {ex.format.toUpperCase()}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default Reports;
