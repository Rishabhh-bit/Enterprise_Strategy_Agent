import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type {
  AnswerBlock as AnswerBlockType,
  BriefBlock as BriefBlockType,
  CaveatsBlock as CaveatsBlockType,
  ExhibitBlock as ExhibitBlockType,
  FiguresBlock as FiguresBlockType,
  Message,
  TraceBlock as TraceBlockType,
} from '../../../../packages/schema/blocks.ts';
import AnswerBlock from '../components/blocks/AnswerBlock.tsx';
import BriefBlock from '../components/blocks/BriefBlock.tsx';
import Caveats from '../components/blocks/Caveats.tsx';
import Exhibit from '../components/blocks/Exhibit.tsx';
import FiguresRow from '../components/blocks/FiguresRow.tsx';
import Trace from '../components/blocks/Trace.tsx';
import Turn, { assertBlockOrder } from '../components/blocks/Turn.tsx';

import answerFixture from '../fixtures/answer.json';
import briefFixture from '../fixtures/brief.json';
import caveatsFixture from '../fixtures/caveats.json';
import exhibitFixture from '../fixtures/exhibit.json';
import figuresFixture from '../fixtures/figures.json';
import fullMessageFixture from '../fixtures/full-message.json';
import traceFixture from '../fixtures/trace.json';

describe('Ledger block components', () => {
  it('renders AnswerBlock fixture', () => {
    const { container } = render(<AnswerBlock block={answerFixture as AnswerBlockType} />);
    expect(container).toMatchSnapshot();
  });

  it('renders FiguresRow fixture', () => {
    const { container } = render(<FiguresRow block={figuresFixture as FiguresBlockType} />);
    expect(container).toMatchSnapshot();
  });

  it('renders Exhibit fixture', () => {
    const qc = new QueryClient();
    const { container } = render(
      <QueryClientProvider client={qc}>
        <Exhibit block={exhibitFixture as ExhibitBlockType} />
      </QueryClientProvider>
    );
    expect(container).toMatchSnapshot();
  });

  it('renders BriefBlock fixture', () => {
    const { container } = render(<BriefBlock block={briefFixture as BriefBlockType} />);
    expect(container).toMatchSnapshot();
  });

  it('renders Caveats fixture', () => {
    const { container } = render(<Caveats block={caveatsFixture as CaveatsBlockType} />);
    expect(container).toMatchSnapshot();
  });

  it('renders Trace fixture', () => {
    const { container } = render(<Trace block={traceFixture as TraceBlockType} />);
    expect(container).toMatchSnapshot();
  });

  it('renders full message fixture in order', () => {
    const qc = new QueryClient();
    const msg = fullMessageFixture as unknown as Message;
    const { container } = render(
      <QueryClientProvider client={qc}>
        <Turn question="What drove Q3 churn?" timestamp="10:14" message={msg} />
      </QueryClientProvider>
    );
    expect(container).toMatchSnapshot();
  });

  it('enforces assistant block order', () => {
    const bad: Message = {
      id: 'm_bad',
      thread_id: 't1',
      role: 'assistant',
      blocks: [
        caveatsFixture as CaveatsBlockType,
        answerFixture as AnswerBlockType,
      ],
      citations: {},
    };
    expect(() => assertBlockOrder(bad.blocks)).toThrow(/Invalid block order/);
    expect(() => render(<Turn message={bad} />)).toThrow(/Invalid block order/);
  });
});
