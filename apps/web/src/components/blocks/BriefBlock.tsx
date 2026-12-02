import type { BriefBlock as BriefBlockType } from '../../../../../packages/schema/blocks.ts';

interface Props {
  block: BriefBlockType;
}

const BriefBlock = ({ block }: Props) => (
  <section className="ledger-brief" aria-label="Decision brief">
    <div>
      <div className="brief-section-title">Decision</div>
      <div className="brief-decision">{block.decision}</div>
    </div>

    <div>
      <div className="brief-section-title">Options</div>
      <div style={{ overflowX: 'auto' }}>
      <table>
        <thead>
          <tr>
            <th>Option</th>
            <th>Effect</th>
            <th className="num">Cost</th>
            <th>Time to impact</th>
          </tr>
        </thead>
        <tbody>
          {block.options.map((opt, i) => (
            <tr key={i}>
              <td>
                {opt.name}
                {opt.assumption && (
                  <span
                    className="mono"
                    title={opt.basis || 'Assumed estimate'}
                    style={{
                      marginLeft: 'var(--s2)',
                      fontSize: '11px',
                      border: '1px solid var(--rule)',
                      padding: '1px 4px',
                      color: 'var(--ink-2)',
                    }}
                  >
                    Assumption
                  </span>
                )}
              </td>
              <td>{opt.effect}</td>
              <td className="num">{opt.cost}</td>
              <td>{opt.time_to_impact}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </div>

    <div>
      <div className="brief-section-title">Recommendation</div>
      <p className="brief-recommendation">{block.recommendation}</p>
      {block.reasoning.length > 0 && (
        <ul className="brief-list">
          {block.reasoning.map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
      )}
    </div>

    <div>
      <div className="brief-section-title">Risks</div>
      <ul className="brief-list">
        {block.risks.map((r, i) => (
          <li key={i}>{r}</li>
        ))}
      </ul>
    </div>

    <div>
      <div className="brief-section-title">Would change if</div>
      <ul className="brief-list">
        {block.flips_if.map((f, i) => (
          <li key={i} style={{ display: 'flex', justifyContent: 'space-between', gap: 'var(--s2)', alignItems: 'center' }}>
            <span>{f}</span>
            <a
              href={`/watches?question=${encodeURIComponent(f)}`}
              className="mono"
              style={{ fontSize: '12px', whiteSpace: 'nowrap' }}
            >
              Create watch
            </a>
          </li>
        ))}
      </ul>
    </div>

    <div>
      <div className="brief-section-title">Next 30 days</div>
      <ul className="brief-list">
        {block.next_30_days.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ul>
    </div>
  </section>
);

export default BriefBlock;
