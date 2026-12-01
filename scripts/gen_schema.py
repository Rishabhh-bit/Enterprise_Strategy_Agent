"""Emit JSON Schema and TypeScript types from apps/api/esa/blocks.py."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))

from esa.blocks import Message  # noqa: E402

SCHEMA_DIR = ROOT / "packages" / "schema"
SCHEMA_DIR.mkdir(parents=True, exist_ok=True)

TS_OUTPUT = """/* Generated from apps/api/esa/blocks.py — do not edit manually. */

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
"""


def main() -> None:
    schema = Message.model_json_schema()
    (SCHEMA_DIR / "blocks.schema.json").write_text(
        json.dumps(schema, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (SCHEMA_DIR / "blocks.ts").write_text(TS_OUTPUT, encoding="utf-8")


if __name__ == "__main__":
    main()
