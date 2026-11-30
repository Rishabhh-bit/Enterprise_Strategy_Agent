import type { FiguresBlock as FiguresBlockType } from '../../../../../packages/schema/blocks.ts';

interface Props {
  block: FiguresBlockType;
}

const FiguresRow = ({ block }: Props) => (
  <div className="ledger-figures">
    {block.items.map((item, idx) => (
      <div key={idx} className="figure-item">
        <span className="figure-label">{item.label}</span>
        <span className="figure-value">{item.value}</span>
        {item.delta && <span className="figure-delta">{item.delta}</span>}
      </div>
    ))}
  </div>
);

export default FiguresRow;
