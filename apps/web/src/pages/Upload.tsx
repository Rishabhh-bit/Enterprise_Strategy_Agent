import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '../lib/api.ts';
import { TrashIcon } from '../ui/icons.tsx';

interface FileSummary {
  id: string;
  name: string;
  mime: string;
  bytes: number;
  status: 'uploaded' | 'processing' | 'ready' | 'error';
  error: string | null;
  created_at: string;
}

interface ColumnProfile {
  column_name: string;
  dtype: string;
  null_rate: number;
  distinct_count: number;
  min_value: string | null;
  max_value: string | null;
  is_pii: boolean;
}

interface FileDetail extends FileSummary {
  profile: ColumnProfile[];
}

interface UploadUrlResponse {
  file_id: string;
  url: string;
  fields: Record<string, string>;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const Upload = () => {
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadingName, setUploadingName] = useState<string | null>(null);
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);

  const { data: files = [] } = useQuery<FileSummary[]>({
    queryKey: ['files'],
    queryFn: () => apiFetch<FileSummary[]>('/files'),
    refetchInterval: (query) => {
      const list = query.state.data ?? [];
      return list.some((f) => f.status === 'uploaded' || f.status === 'processing') ? 400 : false;
    },
  });

  const { data: detail } = useQuery<FileDetail>({
    queryKey: ['files', selectedFileId],
    queryFn: () => apiFetch<FileDetail>(`/files/${selectedFileId}`),
    enabled: selectedFileId !== null,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch<{ ok: boolean }>(`/files/${id}`, { method: 'DELETE' }),
    onSuccess: (_, id) => {
      if (selectedFileId === id) setSelectedFileId(null);
      qc.invalidateQueries({ queryKey: ['files'] });
    },
  });

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setUploadError(null);

    for (const file of Array.from(fileList)) {
      setUploadingName(file.name);
      try {
        const mime = file.type || 'text/csv';
        const { file_id, url, fields } = await apiFetch<UploadUrlResponse>('/files/upload-url', {
          method: 'POST',
          body: JSON.stringify({ name: file.name, mime, bytes: file.size }),
        });

        await qc.invalidateQueries({ queryKey: ['files'] });

        const formData = new FormData();
        for (const [k, v] of Object.entries(fields)) {
          formData.append(k, v);
        }
        formData.append('file', file);

        const s3Res = await fetch(url, { method: 'POST', body: formData });
        if (!s3Res.ok) {
          throw new Error(`Storage upload failed (${s3Res.status}).`);
        }

        await apiFetch<FileSummary>(`/files/${file_id}/complete`, { method: 'POST' });
        await qc.invalidateQueries({ queryKey: ['files'] });
      } catch (err) {
        setUploadError(err instanceof Error ? err.message : `Failed to upload ${file.name}.`);
      } finally {
        setUploadingName(null);
      }
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s5)' }}>
      <div>
        <h1 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s1)' }}>Sources</h1>
        <p className="muted">Upload CSV, Excel, JSON, Parquet, PDF, DOCX, PPTX, or TXT files.</p>
      </div>

      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          handleFiles(e.dataTransfer.files);
        }}
        style={{
          border: '1px solid var(--rule)',
          borderRadius: 'var(--radius)',
          background: 'var(--surface)',
          padding: 'var(--s5)',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'flex-start',
          gap: 'var(--s3)',
        }}
      >
        <input
          ref={inputRef}
          type="file"
          aria-label="Choose source file"
          style={{ display: 'none' }}
          onChange={(e) => handleFiles(e.target.files)}
        />
        <button
          type="button"
          className="btn-primary"
          disabled={uploadingName !== null}
          onClick={() => inputRef.current?.click()}
        >
          {uploadingName ? `Uploading ${uploadingName}...` : 'Add source'}
        </button>
        <span className="muted" style={{ fontSize: '13px' }}>
          Or drop files here. Maximum 200 MB per file.
        </span>
        {uploadError && (
          <p style={{ color: 'var(--down)', fontSize: '13px' }}>{uploadError}</p>
        )}
      </div>

      {files.length === 0 ? (
        <p className="muted">No sources yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th className="num">Size</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {files.map((f) => (
              <tr key={f.id}>
                <td>
                  <button
                    type="button"
                    className="btn-ghost"
                    style={{ padding: 0, textDecoration: 'underline' }}
                    onClick={() => setSelectedFileId(selectedFileId === f.id ? null : f.id)}
                  >
                    {f.name}
                  </button>
                  {f.error && (
                    <div style={{ color: 'var(--down)', fontSize: '12px', marginTop: '2px' }}>
                      {f.error}
                    </div>
                  )}
                </td>
                <td className="num">{formatBytes(f.bytes)}</td>
                <td className="mono" style={{ fontSize: '12px' }}>
                  {f.status}
                </td>
                <td>
                  <button
                    type="button"
                    aria-label={`Delete ${f.name}`}
                    onClick={() => deleteMutation.mutate(f.id)}
                  >
                    <TrashIcon size={14} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {detail && (
        <section
          aria-label="Source profile"
          style={{
            border: '1px solid var(--rule)',
            borderRadius: 'var(--radius)',
            background: 'var(--surface)',
            padding: 'var(--s4)',
          }}
        >
          <h2 style={{ fontSize: '16px', fontWeight: 600, marginBottom: 'var(--s3)' }}>
            Profile: {detail.name}
          </h2>
          {detail.profile.length === 0 ? (
            <p className="muted">No column profile available.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Column</th>
                  <th>Type</th>
                  <th className="num">Null rate</th>
                  <th className="num">Distinct</th>
                  <th>Min</th>
                  <th>Max</th>
                </tr>
              </thead>
              <tbody>
                {detail.profile.map((col) => (
                  <tr key={col.column_name}>
                    <td className="mono">{col.column_name}</td>
                    <td className="mono">{col.dtype}</td>
                    <td className="num">{(col.null_rate * 100).toFixed(1)}%</td>
                    <td className="num">{col.distinct_count}</td>
                    <td className="mono">{col.min_value ?? ''}</td>
                    <td className="mono">{col.max_value ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </div>
  );
};

export default Upload;
