import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import * as pdfjsLib from 'pdfjs-dist';
import pdfjsWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { apiFetch } from '../lib/api.ts';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfjsWorker;

interface PdfPageViewerProps {
  fileId: string;
  page: number;
  span?: [number, number] | null;
}

interface PassageResponse {
  file_id: string;
  page: number;
  text: string;
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const PdfPageViewer = ({ fileId, page, span }: PdfPageViewerProps) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [renderError, setRenderError] = useState<string | null>(null);
  const isUuid = UUID_RE.test(fileId);

  const { data: passage } = useQuery<PassageResponse>({
    queryKey: ['passage', fileId, page],
    queryFn: () => apiFetch<PassageResponse>(`/files/${fileId}/passage?page=${page}`),
    enabled: isUuid,
    retry: false,
  });

  useEffect(() => {
    if (!isUuid) return;
    let cancelled = false;

    async function renderPdfPage() {
      try {
        setRenderError(null);
        const res = await fetch(`/files/${fileId}/content`, { credentials: 'include' });
        if (!res.ok) throw new Error(`Failed to load document (${res.status}).`);
        const bytes = await res.arrayBuffer();
        const pdf = await pdfjsLib.getDocument({ data: bytes }).promise;
        const pdfPage = await pdf.getPage(Math.min(Math.max(1, page), pdf.numPages));
        if (cancelled) return;

        const viewport = pdfPage.getViewport({ scale: 0.75 });
        const canvas = canvasRef.current;
        if (!canvas) return;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        canvas.width = viewport.width;
        canvas.height = viewport.height;
        await pdfPage.render({ canvasContext: ctx, canvas, viewport }).promise;
      } catch (err) {
        if (!cancelled) {
          setRenderError(err instanceof Error ? err.message : 'Unable to render PDF.');
        }
      }
    }

    renderPdfPage();
    return () => {
      cancelled = true;
    };
  }, [fileId, page, isUuid]);

  const rawText = passage?.text || `Passage on page ${page} of ${fileId}`;
  const start = span ? Math.max(0, Math.min(span[0], rawText.length)) : 0;
  const end = span ? Math.max(start, Math.min(span[1], rawText.length)) : rawText.length;

  const before = rawText.slice(0, start);
  const highlighted = rawText.slice(start, end) || rawText;
  const after = rawText.slice(end);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s3)' }}>
      {isUuid && !renderError && (
        <canvas
          ref={canvasRef}
          aria-label={`PDF page ${page}`}
          style={{
            width: '100%',
            border: '1px solid var(--rule)',
            borderRadius: 'var(--radius)',
            background: '#FFFFFF',
          }}
        />
      )}
      {renderError && <p className="muted">{renderError}</p>}

      <div
        className="prose"
        style={{
          fontSize: '14px',
          background: 'var(--paper)',
          border: '1px solid var(--rule)',
          borderRadius: 'var(--radius)',
          padding: 'var(--s3)',
        }}
      >
        {before}
        <mark
          data-testid="passage-highlight"
          style={{
            backgroundColor: 'var(--highlight)',
            color: 'var(--ink)',
            padding: '0 2px',
          }}
        >
          {highlighted}
        </mark>
        {after}
      </div>
    </div>
  );
};

export default PdfPageViewer;
