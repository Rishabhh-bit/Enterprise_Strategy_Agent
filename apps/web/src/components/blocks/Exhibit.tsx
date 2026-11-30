import { useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { ExhibitBlock as ExhibitBlockType } from '../../../../../packages/schema/blocks.ts';
import { apiFetch } from '../../lib/api.ts';
import PlotChart, { exportPlotPng, serializePlotSvg } from './PlotChart.tsx';

interface Props {
  block: ExhibitBlockType;
  rows?: Record<string, unknown>[];
}

interface ResultRowsResponse {
  result_id: string;
  sql: string;
  row_count: number;
  rows: Record<string, unknown>[];
}

function downloadBlob(content: string, mime: string, filename: string): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const Exhibit = ({ block, rows: propRows }: Props) => {
  const [showData, setShowData] = useState(block.kind === 'table');
  const svgRef = useRef<SVGSVGElement | null>(null);

  const shouldFetch = !propRows && UUID_RE.test(block.result_id);
  const { data: fetched } = useQuery<ResultRowsResponse>({
    queryKey: ['result-rows', block.result_id],
    queryFn: () => apiFetch<ResultRowsResponse>(`/results/${block.result_id}/rows?limit=100&offset=0`),
    enabled: shouldFetch,
    retry: false,
  });

  const rows = propRows ?? fetched?.rows ?? [];
  const cols = rows.length > 0 ? Object.keys(rows[0]) : Object.values(block.encoding).map(String);

  const handleExportSvg = () => {
    if (!svgRef.current) return;
    downloadBlob(
      serializePlotSvg(svgRef.current),
      'image/svg+xml;charset=utf-8',
      `${block.result_id}.svg`
    );
  };

  const handleExportPng = () => {
    if (!svgRef.current) return;
    exportPlotPng(svgRef.current, `${block.result_id}.png`);
  };

  return (
    <figure className="ledger-exhibit">
      <div className="exhibit-header">
        <figcaption className="exhibit-caption">{block.caption}</figcaption>
        <div className="exhibit-actions">
          {block.kind !== 'table' && (
            <>
              <button type="button" onClick={() => setShowData((v) => !v)}>
                {showData ? 'View chart' : 'View data'}
              </button>
              {!showData && rows.length > 0 && (
                <>
                  <button type="button" onClick={handleExportSvg}>
                    Export SVG
                  </button>
                  <button type="button" onClick={handleExportPng}>
                    Export PNG
                  </button>
                </>
              )}
            </>
          )}
        </div>
      </div>

      {showData || rows.length === 0 || block.kind === 'table' ? (
        <table>
          <thead>
            <tr>
              {cols.map((col) => (
                <th key={col}>{col}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={Math.max(1, cols.length)} className="muted">
                  Result {block.result_id} ({block.kind})
                </td>
              </tr>
            ) : (
              rows.map((row, idx) => (
                <tr key={idx}>
                  {cols.map((col) => {
                    const val = row[col];
                    const isNum = typeof val === 'number';
                    return (
                      <td key={col} className={isNum ? 'num' : undefined}>
                        {String(val ?? '')}
                      </td>
                    );
                  })}
                </tr>
              ))
            )}
          </tbody>
        </table>
      ) : (
        <PlotChart kind={block.kind} rows={rows} encoding={block.encoding} svgRef={svgRef} />
      )}
    </figure>
  );
};

export default Exhibit;
