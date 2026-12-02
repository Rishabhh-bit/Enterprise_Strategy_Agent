import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { apiFetch } from '../lib/api.ts';
import { TrashIcon } from '../ui/icons.tsx';

interface WatchItem {
  id: string;
  question: string;
  schedule: string;
  threshold: Record<string, unknown>;
  last_value: Record<string, unknown> | null;
  active: boolean;
}

const Watches = () => {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [question, setQuestion] = useState(() => searchParams.get('question') || '');
  const [field, setField] = useState('overall_churn_pct');
  const [value, setValue] = useState('5.0');

  const { data: usage } = useQuery<{ features: { watches: boolean } }>({
    queryKey: ['billing', 'usage'],
    queryFn: () => apiFetch<{ features: { watches: boolean } }>('/billing/usage'),
  });
  const watchesLocked = usage ? !usage.features.watches : false;

  const { data: watches = [] } = useQuery<WatchItem[]>({
    queryKey: ['watches'],
    queryFn: () => apiFetch<WatchItem[]>('/watches'),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<WatchItem>('/watches', {
        method: 'POST',
        body: JSON.stringify({
          question,
          schedule: '0 9 * * *',
          threshold: { field, op: 'gt', value: Number(value) },
        }),
      }),
    onSuccess: () => {
      setQuestion('');
      qc.invalidateQueries({ queryKey: ['watches'] });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (w: WatchItem) =>
      apiFetch<WatchItem>(`/watches/${w.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ active: !w.active }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['watches'] }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch<{ ok: boolean }>(`/watches/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['watches'] }),
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s5)' }}>
      <div>
        <h1 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s1)' }}>Watches</h1>
        <p className="muted">Scheduled metric checks with threshold alerts.</p>
      </div>

      {watchesLocked && (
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
          }}
        >
          <span className="muted" style={{ fontSize: '13px' }}>
            Scheduled watches require a Pro or Enterprise plan.
          </span>
          <button type="button" className="btn-primary" onClick={() => navigate('/settings')}>
            Upgrade to Pro
          </button>
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (question.trim()) createMutation.mutate();
        }}
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 'var(--s2)',
          alignItems: 'center',
          maxWidth: 'var(--wide)',
        }}
      >
        <input
          type="text"
          placeholder="Question to monitor"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          style={{ flex: '2 1 260px' }}
        />
        <input
          type="text"
          placeholder="Scalar field"
          value={field}
          onChange={(e) => setField(e.target.value)}
          style={{ width: '160px' }}
        />
        <input
          type="number"
          step="0.1"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          style={{ width: '90px' }}
        />
        <button type="submit" className="btn-primary" disabled={!question.trim()}>
          Add watch
        </button>
      </form>

      {watches.length === 0 ? (
        <p className="muted">No scheduled watches yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Question</th>
              <th>Schedule</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {watches.map((w) => (
              <tr key={w.id}>
                <td>{w.question}</td>
                <td className="mono">{w.schedule}</td>
                <td className="mono">{w.active ? 'active' : 'paused'}</td>
                <td style={{ display: 'flex', gap: 'var(--s2)' }}>
                  <button type="button" onClick={() => toggleMutation.mutate(w)}>
                    {w.active ? 'Pause' : 'Resume'}
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete watch ${w.question}`}
                    onClick={() => deleteMutation.mutate(w.id)}
                  >
                    <TrashIcon size={14} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
};

export default Watches;
