import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import type { Block, Citation, Message } from '../../../../packages/schema/blocks.ts';
import Composer from '../components/Composer.tsx';
import Turn, { Question } from '../components/blocks/Turn.tsx';
import fullMessageFixture from '../fixtures/full-message.json';
import { apiFetch } from '../lib/api.ts';
import {
  buildAssistantMessage,
  cancelRun,
  createThread,
  postMessage,
  subscribeRunEvents,
  type StreamStep,
} from '../lib/runs.ts';

interface SuggestionsResponse {
  sources: Array<{ id: string; name: string; row_count: number; updated_at: string }>;
  suggestions: string[];
}

interface TurnItem {
  id: string;
  question: string;
  timestamp: string;
  message: Message;
}

const Chat = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [threadId, setThreadId] = useState<string | null>(null);
  const [turns, setTurns] = useState<TurnItem[]>([]);
  const [activeQuestion, setActiveQuestion] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [steps, setSteps] = useState<StreamStep[]>([]);
  const [partialBlocks, setPartialBlocks] = useState<Block[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [prefill, setPrefill] = useState<string | undefined>(undefined);
  const unsubRef = useRef<(() => void) | null>(null);

  const { data: workspace } = useQuery<SuggestionsResponse>({
    queryKey: ['threads', 'suggestions'],
    queryFn: () => apiFetch<SuggestionsResponse>('/threads/suggestions'),
    retry: false,
  });

  useEffect(() => {
    return () => {
      unsubRef.current?.();
    };
  }, []);

  const isFixture = new URLSearchParams(location.search).get('fixture') === '1';
  if (isFixture) {
    return (
      <Turn
        question="What drove Q3 churn?"
        timestamp="10:14"
        message={fullMessageFixture as unknown as Message}
      />
    );
  }

  const handleSend = async (text: string) => {
    setErrorMsg(null);
    setActiveQuestion(text);
    setSteps([]);
    setPartialBlocks([]);

    try {
      let tid = threadId;
      if (!tid) {
        const created = await createThread(text.slice(0, 60));
        tid = created.id;
        setThreadId(tid);
      }

      const { run_id } = await postMessage(tid, text);
      setActiveRunId(run_id);

      const streamedBlocks: Block[] = [];
      const streamedCitations: Record<string, Citation> = {};

      unsubRef.current?.();
      unsubRef.current = subscribeRunEvents(run_id, {
        onStepStart: (agent, label) => {
          setSteps((prev) => [...prev, { agent, label, status: 'running' }]);
        },
        onStepDone: (agent, ms, detail) => {
          setSteps((prev) => {
            const next = [...prev];
            let idx = -1;
            for (let i = next.length - 1; i >= 0; i--) {
              if (next[i].agent === agent && next[i].status === 'running') {
                idx = i;
                break;
              }
            }
            if (idx >= 0) {
              next[idx] = { ...next[idx], status: 'done', ms, detail };
            } else {
              next.push({ agent, label: detail, status: 'done', ms, detail });
            }
            return next;
          });
        },
        onEvidence: (citation) => {
          streamedCitations[citation.id] = citation;
        },
        onBlock: (block) => {
          streamedBlocks.push(block);
          setPartialBlocks([...streamedBlocks]);
        },
        onDone: (messageId) => {
          const msg = buildAssistantMessage(messageId, tid, streamedBlocks, streamedCitations);
          const ts = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
          setTurns((prev) => [
            ...prev,
            { id: messageId, question: text, timestamp: ts, message: msg },
          ]);
          setActiveRunId(null);
          setActiveQuestion(null);
          setSteps([]);
          setPartialBlocks([]);
        },
        onError: (message) => {
          setErrorMsg(message);
          setActiveRunId(null);
        },
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Request failed.');
      setActiveRunId(null);
    }
  };

  const handleCancel = async () => {
    if (!activeRunId) return;
    unsubRef.current?.();
    await cancelRun(activeRunId);
    setActiveRunId(null);
    setErrorMsg('Run cancelled.');
  };

  return (
    <div className="ledger-thread">
      {turns.length === 0 && !activeQuestion && (
        <section style={{ paddingBottom: 'var(--s5)', borderBottom: '1px solid var(--rule)' }}>
          {workspace && workspace.sources.length > 0 ? (
            <>
              <h1 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s3)' }}>
                Workspace
              </h1>
              <ul
                style={{
                  listStyle: 'none',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 'var(--s1)',
                  marginBottom: 'var(--s4)',
                }}
              >
                {workspace.sources.map((src) => (
                  <li key={src.id} className="mono" style={{ fontSize: '13px' }}>
                    {src.name} · {src.row_count} rows · {src.updated_at}
                  </li>
                ))}
              </ul>
              {workspace.suggestions.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s2)' }}>
                  {workspace.suggestions.slice(0, 3).map((q, idx) => (
                    <button
                      key={idx}
                      type="button"
                      style={{ textAlign: 'left', maxWidth: 'var(--measure)' }}
                      onClick={() => setPrefill(q)}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <>
              <h1 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s2)' }}>
                Set up
              </h1>
              <ol
                style={{
                  paddingLeft: 'var(--s5)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 'var(--s2)',
                  marginBottom: 'var(--s4)',
                }}
              >
                <li>Add a source</li>
                <li>Wait for indexing</li>
                <li>Ask a question</li>
              </ol>
              <button
                type="button"
                className="btn-primary"
                onClick={() => navigate('/upload')}
              >
                Add a source
              </button>
            </>
          )}
        </section>
      )}

      {turns.map((t) => (
        <Turn key={t.id} question={t.question} timestamp={t.timestamp} message={t.message} />
      ))}

      {activeQuestion && (
        <div className="stream-trace" aria-live="polite">
          <Question text={activeQuestion} />
          {steps.map((step, i) => (
            <div key={i} className="stream-trace-line">
              <span>{step.agent}</span>
              <span>{step.detail ?? step.label}</span>
              <span className="stream-trace-ms">
                {step.ms !== undefined ? `${step.ms} ms` : 'running'}
              </span>
            </div>
          ))}
          {partialBlocks.length > 0 && (
            <Turn
              question=""
              timestamp=""
              allowPartial
              message={buildAssistantMessage('partial', threadId ?? 'partial', partialBlocks, {})}
            />
          )}
          {errorMsg && (
            <div
              role="alert"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 'var(--s3)',
                marginTop: 'var(--s2)',
              }}
            >
              <span className="muted" style={{ color: 'var(--down)' }}>
                {errorMsg}
              </span>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => handleSend(activeQuestion)}
              >
                Retry
              </button>
            </div>
          )}
        </div>
      )}

      <Composer
        isRunning={activeRunId !== null}
        onSend={handleSend}
        onCancel={handleCancel}
        sources={workspace?.sources.map((s) => ({ id: s.id, name: s.name })) ?? []}
        prefill={prefill}
      />
    </div>
  );
};

export default Chat;
