import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ExhibitKind } from '../../../../packages/schema/blocks.ts';
import Exhibit from '../components/blocks/Exhibit.tsx';
import { buildPlotNode, serializePlotSvg } from '../components/blocks/PlotChart.tsx';

const SAMPLE_ROWS: Record<string, unknown>[] = [
  { x: 'Jul', y: 3.6, series: 'Mid-Market', fill: 3.6 },
  { x: 'Aug', y: 3.9, series: 'Mid-Market', fill: 3.9 },
  { x: 'Sep', y: 4.2, series: 'Mid-Market', fill: 4.2 },
];

const CHART_KINDS: Exclude<ExhibitKind, 'table'>[] = [
  'line',
  'bar',
  'pie',
  'scatter',
  'heatmap',
  'funnel',
  'waterfall',
];

describe('Exhibit and Observable Plot renderer', () => {
  for (const kind of CHART_KINDS) {
    it(`renders ${kind} chart without throwing and produces parseable SVG`, () => {
      const svg = buildPlotNode(kind, SAMPLE_ROWS, { x: 'x', y: 'y', fill: 'fill' });
      const xml = serializePlotSvg(svg);
      const parsed = new DOMParser().parseFromString(xml, 'image/svg+xml');
      expect(parsed.querySelector('svg')).not.toBeNull();
      expect(parsed.querySelector('parsererror')).toBeNull();

      const qc = new QueryClient();
      const { container } = render(
        <QueryClientProvider client={qc}>
          <Exhibit
            block={{
              type: 'exhibit',
              kind,
              result_id: `res_${kind}`,
              encoding: { x: 'x', y: 'y' },
              caption: `Exhibit. ${kind}`,
            }}
            rows={SAMPLE_ROWS}
          />
        </QueryClientProvider>
      );
      expect(container.querySelector('.exhibit-plot svg')).not.toBeNull();
    });
  }

  it('renders table exhibit', () => {
    const qc = new QueryClient();
    const { container } = render(
      <QueryClientProvider client={qc}>
        <Exhibit
          block={{
            type: 'exhibit',
            kind: 'table',
            result_id: 'res_table',
            encoding: { x: 'x', y: 'y' },
            caption: 'Exhibit. Table',
          }}
          rows={SAMPLE_ROWS}
        />
      </QueryClientProvider>
    );
    expect(container.querySelectorAll('tbody tr').length).toBe(3);
  });
});
