import { useState } from 'react';
import type { ExhibitBlock as ExhibitBlockType } from '../../../../../packages/schema/blocks.ts';

interface Props {
  block: ExhibitBlockType;
  rows?: Record<string, unknown>[];
}

const Exhibit = ({ block, rows = [] }: Props) => {
  const [showData, setShowData] = useState(block.kind === 'table');

  const cols = rows.length > 0 ? Object.keys(rows[0]) : Object.values(block.encoding).map(String);

  return (
    <figure className="ledger-exhibit">
      <div className="exhibit-header">
        <figcaption className="exhibit-caption">{block.caption}</figcaption>
        <div className="exhibit-actions">
          <button type="button" onClick={() => setShowData((v) => !v)}>
            {showData ? 'View chart' : 'View data'}
          </button>
        </div>
      </div>

      {showData || rows.length === 0 ? (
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
        <div className="exhibit-chart-slot muted mono">
          Chart ({block.kind}) for {block.result_id}
        </div>
      )}
    </figure>
  );
};

export default Exhibit;
