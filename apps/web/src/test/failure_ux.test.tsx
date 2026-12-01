import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as runsLib from '../lib/runs.ts';
import Chat from '../pages/Chat.tsx';

describe('Chat failure UX (P3.3)', () => {
  it('keeps partial results visible and shows Retry button on failure', async () => {
    vi.spyOn(runsLib, 'createThread').mockResolvedValue({
      id: 't-1',
      title: 'Test',
      created_at: '2026-12-01T00:00:00Z',
      updated_at: '2026-12-01T00:00:00Z',
    });
    const postSpy = vi.spyOn(runsLib, 'postMessage').mockResolvedValue({ run_id: 'r-1' });
    vi.spyOn(runsLib, 'subscribeRunEvents').mockImplementation((_runId, handlers) => {
      handlers.onBlock({
        type: 'answer',
        text: 'Partial revenue figure is 100.',
        cites: [],
      });
      handlers.onError('Model timed out. Please retry.');
      return () => {};
    });

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Chat />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'What is revenue?' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });

    await waitFor(() => {
      expect(screen.getByText('Partial revenue figure is 100.')).toBeTruthy();
      expect(screen.getByText('Model timed out. Please retry.')).toBeTruthy();
    });

    const retryBtn = screen.getByRole('button', { name: 'Retry' });
    expect(retryBtn).toBeTruthy();
    fireEvent.click(retryBtn);
    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledTimes(2);
    });
  });
});
