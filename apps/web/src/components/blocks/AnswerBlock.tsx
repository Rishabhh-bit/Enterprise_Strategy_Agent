import { Link } from 'react-router-dom';
import type { AnswerBlock as AnswerBlockType } from '../../../../../packages/schema/blocks.ts';
import { useUiStore } from '../../lib/uiStore.ts';

interface Props {
  block: AnswerBlockType;
}

const CITE_RE = /\[([csr]\d+)\]/g;

const AnswerBlock = ({ block }: Props) => {
  const openEvidence = useUiStore((s) => s.openEvidence);

  const parts: Array<{ kind: 'text'; value: string } | { kind: 'cite'; id: string; num: number }> = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = CITE_RE.exec(block.text)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ kind: 'text', value: block.text.slice(lastIndex, match.index) });
    }
    const id = match[1];
    const citeIdx = block.cites.indexOf(id);
    const num = citeIdx >= 0 ? citeIdx + 1 : Number(id.slice(1)) || 1;
    parts.push({ kind: 'cite', id, num });
    lastIndex = match.index + match[0].length;
  }
  if (lastIndex < block.text.length) {
    parts.push({ kind: 'text', value: block.text.slice(lastIndex) });
  }
  CITE_RE.lastIndex = 0;

  const showSourcesAction = block.text.startsWith('No sources are ready in this workspace yet');

  return (
    <div className="ledger-answer">
      <p>
        {parts.map((part, i) =>
          part.kind === 'text' ? (
            <span key={i}>{part.value}</span>
          ) : (
            <button
              key={i}
              type="button"
              className="cite-btn"
              aria-label={`Open evidence ${part.num}`}
              onClick={(e) => openEvidence(part.id, e.currentTarget)}
            >
              [{part.num}]
            </button>
          )
        )}
      </p>
      {showSourcesAction && (
        <p style={{ marginTop: 'var(--s2)' }}>
          <Link to="/upload" className="btn-primary">
            Open Sources
          </Link>
        </p>
      )}
    </div>
  );
};

export default AnswerBlock;
