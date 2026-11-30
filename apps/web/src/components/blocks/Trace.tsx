import { useState } from 'react';
import type { TraceBlock as TraceBlockType } from '../../../../../packages/schema/blocks.ts';

interface Props {
  block: TraceBlockType;
}

const Trace = ({ block }: Props) => {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="ledger-trace">
      <button
        type="button"
        className="trace-toggle"
        aria-expanded={expanded}
        onClick={() => setExpanded((v) => !v)}
      >
        {block.steps.length} steps · {block.total_ms} ms · ${block.cost_usd.toFixed(4)}
      </button>

      {expanded && (
        <div className="trace-steps">
          {block.steps.map((step, i) => (
            <div key={i} className="trace-step-row">
              <span>{step.agent}</span>
              <span>{step.detail}</span>
              <span className="trace-step-ms">{step.ms} ms</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default Trace;
