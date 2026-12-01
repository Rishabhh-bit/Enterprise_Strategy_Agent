import type { CaveatsBlock as CaveatsBlockType } from '../../../../../packages/schema/blocks.ts';

interface Props {
  block: CaveatsBlockType;
}

const Caveats = ({ block }: Props) => (
  <div className="ledger-caveats">
    <h4>Coverage and assumptions</h4>
    <ul>
      {block.items.map((item, idx) => (
        <li key={idx}>{item}</li>
      ))}
    </ul>
  </div>
);

export default Caveats;
