import demoResults from '../fixtures/demo-results.json';

export interface DemoResult {
  result_id: string;
  sql: string;
  row_count: number;
  rows: Record<string, unknown>[];
}

const RESULTS = demoResults as Record<string, DemoResult>;

/** Rows for the bundled example thread. Real results are keyed by UUID and come from the API. */
export function getDemoResult(resultId: string | null | undefined): DemoResult | undefined {
  return resultId ? RESULTS[resultId] : undefined;
}
