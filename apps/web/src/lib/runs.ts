import type { Block, Citation, Message } from '../../../../packages/schema/blocks.ts';
import { apiFetch } from './api.ts';

export interface ThreadSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ThreadDetail extends ThreadSummary {
  active_run_id?: string | null;
  messages: Array<{
    id: string;
    thread_id: string;
    role: 'user' | 'assistant';
    blocks: Block[];
    citations: Record<string, Citation>;
    created_at: string;
  }>;
}

export interface StreamStep {
  agent: string;
  label: string;
  status: 'running' | 'done';
  ms?: number;
  detail?: string;
}

export async function listThreads(): Promise<ThreadSummary[]> {
  return apiFetch<ThreadSummary[]>('/threads');
}

export async function getThread(threadId: string): Promise<ThreadDetail> {
  return apiFetch<ThreadDetail>(`/threads/${threadId}`);
}

export async function renameThread(threadId: string, title: string): Promise<ThreadSummary> {
  return apiFetch<ThreadSummary>(`/threads/${threadId}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  });
}

export async function deleteThread(threadId: string): Promise<void> {
  await apiFetch<{ ok: boolean }>(`/threads/${threadId}`, { method: 'DELETE' });
}

export async function createThread(title: string): Promise<ThreadSummary> {
  return apiFetch<ThreadSummary>('/threads', {
    method: 'POST',
    body: JSON.stringify({ title }),
  });
}

export async function postMessage(
  threadId: string,
  text: string,
  fileIds: string[] = []
): Promise<{ run_id: string }> {
  return apiFetch<{ run_id: string }>(`/threads/${threadId}/messages`, {
    method: 'POST',
    body: JSON.stringify({ text, scope: { file_ids: fileIds } }),
  });
}

export async function cancelRun(runId: string): Promise<void> {
  await apiFetch<{ ok: boolean }>(`/runs/${runId}`, { method: 'DELETE' });
}

export interface StreamHandlers {
  onStepStart: (agent: string, label: string) => void;
  onStepDone: (agent: string, ms: number, detail: string) => void;
  onEvidence: (citation: Citation) => void;
  onBlock: (block: Block) => void;
  onDone: (messageId: string) => void;
  onError: (message: string) => void;
}

export function subscribeRunEvents(runId: string, handlers: StreamHandlers): () => void {
  const es = new EventSource(`/runs/${runId}/events`, { withCredentials: true });

  es.addEventListener('step_start', (ev) => {
    const data = JSON.parse((ev as MessageEvent).data) as { agent: string; label: string };
    handlers.onStepStart(data.agent, data.label);
  });

  es.addEventListener('step_done', (ev) => {
    const data = JSON.parse((ev as MessageEvent).data) as {
      agent: string;
      ms: number;
      detail: string;
    };
    handlers.onStepDone(data.agent, data.ms, data.detail);
  });

  es.addEventListener('evidence', (ev) => {
    const data = JSON.parse((ev as MessageEvent).data) as Citation;
    handlers.onEvidence(data);
  });

  es.addEventListener('block', (ev) => {
    const data = JSON.parse((ev as MessageEvent).data) as Block;
    handlers.onBlock(data);
  });

  es.addEventListener('done', (ev) => {
    const data = JSON.parse((ev as MessageEvent).data) as { message_id: string };
    es.close();
    handlers.onDone(data.message_id);
  });

  es.addEventListener('cancelled', (ev) => {
    const data =
      ev instanceof MessageEvent && ev.data
        ? (JSON.parse(ev.data) as { message?: string })
        : {};
    es.close();
    handlers.onError(data.message ?? 'Run cancelled.');
  });

  es.addEventListener('error', (ev) => {
    if (ev instanceof MessageEvent && ev.data) {
      const data = JSON.parse(ev.data) as { message?: string };
      es.close();
      handlers.onError(data.message ?? 'Run failed. Please retry.');
    } else if (es.readyState === EventSource.CLOSED) {
      handlers.onError('Connection closed. Please retry.');
    }
  });

  return () => es.close();
}

export function buildAssistantMessage(
  id: string,
  threadId: string,
  blocks: Block[],
  citations: Record<string, Citation>
): Message {
  return {
    id,
    thread_id: threadId,
    role: 'assistant',
    blocks,
    citations,
  };
}
