import { useEffect } from 'react';
import type { Block, Message } from '../../../../../packages/schema/blocks.ts';
import { useUiStore } from '../../lib/uiStore.ts';
import AnswerBlock from './AnswerBlock.tsx';
import BriefBlock from './BriefBlock.tsx';
import Caveats from './Caveats.tsx';
import Exhibit from './Exhibit.tsx';
import FiguresRow from './FiguresRow.tsx';
import Trace from './Trace.tsx';
import './blocks.css';

export function assertBlockOrder(blocks: Block[]): void {
  const types = blocks.map((b) => b.type);
  let idx = 0;
  const n = types.length;

  if (idx >= n || types[idx] !== 'answer') {
    throw new Error(`Invalid block order: expected 'answer' first, got [${types.join(', ')}]`);
  }
  idx += 1;

  if (idx < n && types[idx] === 'figures') idx += 1;
  while (idx < n && types[idx] === 'exhibit') idx += 1;
  if (idx < n && types[idx] === 'brief') idx += 1;

  if (idx >= n || types[idx] !== 'caveats') {
    throw new Error(`Invalid block order: expected 'caveats', got [${types.join(', ')}]`);
  }
  idx += 1;

  if (idx >= n || types[idx] !== 'trace') {
    throw new Error(`Invalid block order: expected 'trace' last, got [${types.join(', ')}]`);
  }
  idx += 1;

  if (idx !== n) {
    throw new Error(`Invalid block order: unexpected trailing blocks [${types.join(', ')}]`);
  }
}

interface QuestionProps {
  text: string;
  timestamp?: string;
}

export const Question = ({ text, timestamp }: QuestionProps) => (
  <div className="ledger-question">
    <span>{text}</span>
    {timestamp && <span className="ledger-question-time">{timestamp}</span>}
  </div>
);

interface TurnProps {
  question?: string;
  timestamp?: string;
  allowPartial?: boolean;
  message: Message;
}

const Turn = ({ question, timestamp, allowPartial = false, message }: TurnProps) => {
  const registerCitations = useUiStore((s) => s.registerCitations);

  useEffect(() => {
    if (message.citations && Object.keys(message.citations).length > 0) {
      registerCitations(message.citations);
    }
  }, [message.citations, registerCitations]);

  if (message.role === 'assistant' && !allowPartial) {
    assertBlockOrder(message.blocks);
  }

  return (
    <article className="ledger-turn">
      {question && <Question text={question} timestamp={timestamp} />}
      {message.blocks.map((block, idx) => {
        switch (block.type) {
          case 'answer':
            return <AnswerBlock key={idx} block={block} />;
          case 'figures':
            return <FiguresRow key={idx} block={block} />;
          case 'exhibit':
            return <Exhibit key={idx} block={block} />;
          case 'brief':
            return <BriefBlock key={idx} block={block} />;
          case 'caveats':
            return <Caveats key={idx} block={block} />;
          case 'trace':
            return <Trace key={idx} block={block} />;
        }
      })}
    </article>
  );
};

export default Turn;
