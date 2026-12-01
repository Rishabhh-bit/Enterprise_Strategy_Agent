/* Generated from apps/api/esa/blocks.py — do not edit manually. */

export interface Citation {
  id: string;
  kind: 'query' | 'passage' | 'external';
  result_id?: string | null;
  sql?: string | null;
  row_count?: number | null;
  file_id?: string | null;
  page?: number | null;
  span?: [number, number] | null;
  url?: string | null;
  retrieved_at?: string | null;
}

export interface AnswerBlock {
  type: 'answer';
  text: string;
  cites: string[];
}

export interface FigureItem {
  label: string;
  value: string;
  delta?: string | null;
  unit?: string | null;
}

export interface FiguresBlock {
  type: 'figures';
  items: FigureItem[];
}

export type ExhibitKind =
  | 'line'
  | 'bar'
  | 'pie'
  | 'scatter'
  | 'heatmap'
  | 'funnel'
  | 'waterfall'
  | 'table';

export interface ExhibitBlock {
  type: 'exhibit';
  kind: ExhibitKind;
  result_id: string;
  encoding: Record<string, unknown>;
  caption: string;
}

export interface BriefOption {
  name: string;
  effect: string;
  cost: string;
  time_to_impact: string;
  cites?: string[];
  assumption?: boolean;
  basis?: string | null;
}

export interface BriefBlock {
  type: 'brief';
  decision: string;
  options: BriefOption[];
  recommendation: string;
  reasoning: string[];
  risks: string[];
  flips_if: string[];
  next_30_days: string[];
}

export interface CaveatsBlock {
  type: 'caveats';
  items: string[];
}

export type AgentName = 'router' | 'search' | 'analyst' | 'research' | 'strategy';

export interface TraceStep {
  agent: AgentName;
  ms: number;
  detail: string;
}

export interface TraceBlock {
  type: 'trace';
  steps: TraceStep[];
  total_ms: number;
  cost_usd: number;
}

export type Block =
  | AnswerBlock
  | FiguresBlock
  | ExhibitBlock
  | BriefBlock
  | CaveatsBlock
  | TraceBlock;

export interface Message {
  id: string;
  thread_id: string;
  role: 'user' | 'assistant';
  blocks: Block[];
  citations: Record<string, Citation>;
}

export const BLOCK_ORDER = ['answer', 'figures', 'exhibit', 'brief', 'caveats', 'trace'] as const;
