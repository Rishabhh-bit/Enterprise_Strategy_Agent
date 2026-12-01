import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '../lib/api.ts';
import { TrashIcon } from '../ui/icons.tsx';

interface DatasetRow {
  id: string;
  alias: string;
  display_name: string;
  current_file_id: string | null;
  row_count: number | null;
  col_count: number | null;
  page_count: number | null;
  bytes: number;
  status: string;
  ingest_stage: string | null;
  ingest_percent: number;
  error: string | null;
  version: number;
  source_kind: string;
  updated_at: string;
}

interface ColumnProfile {
  column_name: string;
  dtype: string;
  null_rate: number;
  distinct_count: number;
  min_value: string | null;
  max_value: string | null;
  is_pii: boolean;
  description: string | null;
}

interface FileDetail {
  id: string;
  name: string;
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

function formatShape(row: DatasetRow): string {
  if (row.row_count !== null && row.col_count !== null) {
    return `${row.row_count.toLocaleString()} x ${row.col_count}`;
  }
  if (row.page_count !== null) {
    return `${row.page_count} pages`;
  }
  return '-';
}

function formatUpdated(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().slice(0, 16).replace('T', ' ');
}

const Upload = () => {
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const replaceInputRef = useRef<HTMLInputElement>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadingName, setUploadingName] = useState<string | null>(null);
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);
  const [panelMode, setPanelMode] = useState<'preview' | 'describe'>('preview');
  const [descriptions, setDescriptions] = useState<Record<string, string>>({});
  const [saveNotice, setSaveNotice] = useState<string | null>(null);

  const { data: datasets = [] } = useQuery<DatasetRow[]>({
    queryKey: ['datasets'],
    queryFn: () => apiFetch<DatasetRow[]>('/datasets'),
    refetchInterval: (query) => {
      const list = query.state.data ?? [];
      return list.some(
        (d) => d.status === 'uploaded' || d.status === 'queued' || d.status === 'processing'
      )
        ? 400
        : false;
    },
  });

  const { data: detail } = useQuery<FileDetail>({
    queryKey: ['files', selectedFileId],
    queryFn: () => apiFetch<FileDetail>(`/files/${selectedFileId}`),
    enabled: selectedFileId !== null,
  });

  useEffect(() => {
    setSaveNotice(null);
  }, [selectedFileId]);

  useEffect(() => {
    if (!detail) return;
    const next: Record<string, string> = {};
    for (const col of detail.profile) {
      next[col.column_name] = col.description ?? '';
    }
    setDescriptions(next);
  }, [detail]);

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch<{ ok: boolean }>(`/files/${id}`, { method: 'DELETE' }),
    onSuccess: (_, id) => {
      if (selectedFileId === id) setSelectedFileId(null);
      qc.invalidateQueries({ queryKey: ['datasets'] });
      qc.invalidateQueries({ queryKey: ['files'] });
    },
  });

  const retryMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/files/${id}/retry`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['datasets'] });
    },
  });

  const saveDictionaryMutation = useMutation({
    mutationFn: ({ fileId, map }: { fileId: string; map: Record<string, string> }) =>
      apiFetch<{ updated: number }>(`/files/${fileId}/dictionary`, {
        method: 'PATCH',
        body: JSON.stringify({ descriptions: map }),
      }),
    onSuccess: (res) => {
      setSaveNotice(`Saved ${res.updated} column descriptions.`);
      qc.invalidateQueries({ queryKey: ['files', selectedFileId] });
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

        await qc.invalidateQueries({ queryKey: ['datasets'] });

        const formData = new FormData();
        for (const [k, v] of Object.entries(fields)) {
          formData.append(k, v);
        }
        formData.append('file', file);

        const s3Res = await fetch(url, { method: 'POST', body: formData });
        if (!s3Res.ok) {
          throw new Error(`Storage upload failed (${s3Res.status}).`);
        }

        await apiFetch(`/files/${file_id}/complete`, { method: 'POST' });
        await qc.invalidateQueries({ queryKey: ['datasets'] });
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
        <input
          ref={replaceInputRef}
          type="file"
          aria-label="Replace source file"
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

      {datasets.length === 0 ? (
        <p className="muted">No sources yet.</p>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Kind</th>
                <th className="num">Size</th>
                <th className="num">Shape</th>
                <th>Status</th>
                <th>Updated</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {datasets.map((d) => {
                const fileId = d.current_file_id;
                const isProcessing =
                  d.status === 'uploaded' || d.status === 'queued' || d.status === 'processing';
                const statusLabel =
                  isProcessing && d.ingest_stage
                    ? `${d.ingest_stage} (${d.ingest_percent}%)`
                    : d.status;
                return (
                  <tr key={d.id}>
                    <td>
                      <div style={{ fontWeight: 500 }}>{d.display_name}</div>
                      {d.alias && (
                        <div className="mono muted" style={{ fontSize: '11px' }}>
                          {d.alias} {d.version > 1 ? `v${d.version}` : ''}
                        </div>
                      )}
                      {d.error && (
                        <div style={{ color: 'var(--down)', fontSize: '12px', marginTop: '2px' }}>
                          {d.error}
                        </div>
                      )}
                    </td>
                    <td className="mono" style={{ fontSize: '12px' }}>
                      {d.source_kind}
                    </td>
                    <td className="num">{formatBytes(d.bytes)}</td>
                    <td className="num mono" style={{ fontSize: '12px' }}>
                      {formatShape(d)}
                    </td>
                    <td className="mono" style={{ fontSize: '12px' }}>
                      <span>{statusLabel}</span>
                      {d.status === 'error' && fileId && (
                        <button
                          type="button"
                          className="btn-ghost"
                          style={{ marginLeft: '8px', padding: '2px 6px', fontSize: '11px' }}
                          onClick={() => retryMutation.mutate(fileId)}
                        >
                          Retry
                        </button>
                      )}
                    </td>
                    <td className="mono muted" style={{ fontSize: '12px' }}>
                      {formatUpdated(d.updated_at)}
                    </td>
                    <td>
                      {fileId && (
                        <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                          <button
                            type="button"
                            className="btn-ghost"
                            style={{ padding: '2px 6px', fontSize: '12px' }}
                            onClick={() => {
                              setPanelMode('preview');
                              setSelectedFileId(
                                selectedFileId === fileId && panelMode === 'preview' ? null : fileId
                              );
                            }}
                          >
                            Preview
                          </button>
                          <button
                            type="button"
                            className="btn-ghost"
                            style={{ padding: '2px 6px', fontSize: '12px' }}
                            onClick={() => {
                              setPanelMode('describe');
                              setSelectedFileId(
                                selectedFileId === fileId && panelMode === 'describe'
                                  ? null
                                  : fileId
                              );
                            }}
                          >
                            Describe
                          </button>
                          <button
                            type="button"
                            className="btn-ghost"
                            style={{ padding: '2px 6px', fontSize: '12px' }}
                            onClick={() => replaceInputRef.current?.click()}
                          >
                            Replace
                          </button>
                          <button
                            type="button"
                            aria-label={`Delete ${d.display_name}`}
                            onClick={() => deleteMutation.mutate(fileId)}
                          >
                            <TrashIcon size={14} />
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {detail && panelMode === 'preview' && (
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
            <div style={{ overflowX: 'auto' }}>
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
            </div>
          )}
        </section>
      )}

      {detail && panelMode === 'describe' && (
        <section
          aria-label="Describe your data"
          style={{
            border: '1px solid var(--rule)',
            borderRadius: 'var(--radius)',
            background: 'var(--surface)',
            padding: 'var(--s4)',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: 'var(--s3)',
              gap: 'var(--s3)',
            }}
          >
            <h2 style={{ fontSize: '16px', fontWeight: 600 }}>
              Describe your data: {detail.name}
            </h2>
            <button
              type="button"
              className="btn-primary"
              disabled={saveDictionaryMutation.isPending}
              onClick={() =>
                saveDictionaryMutation.mutate({ fileId: detail.id, map: descriptions })
              }
            >
              {saveDictionaryMutation.isPending ? 'Saving...' : 'Save descriptions'}
            </button>
          </div>
          {saveNotice && (
            <p style={{ fontSize: '13px', color: 'var(--up)', marginBottom: 'var(--s3)' }}>
              {saveNotice}
            </p>
          )}
          {detail.profile.length === 0 ? (
            <p className="muted">No columns available to describe.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s3)' }}>
              {detail.profile.map((col) => (
                <label
                  key={col.column_name}
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                    gap: 'var(--s2)',
                    alignItems: 'center',
                  }}
                >
                  <span className="mono" style={{ fontSize: '13px' }}>
                    {col.column_name}{' '}
                    <span className="muted" style={{ fontSize: '11px' }}>
                      ({col.dtype})
                    </span>
                  </span>
                  <input
                    type="text"
                    style={{ width: '100%', minWidth: 0, boxSizing: 'border-box' }}
                    value={descriptions[col.column_name] ?? ''}
                    placeholder={`Describe ${col.column_name} in plain English`}
                    onChange={(e) =>
                      setDescriptions((prev) => ({
                        ...prev,
                        [col.column_name]: e.target.value,
                      }))
                    }
                  />
                </label>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
};

export default Upload;
