import { useEffect, useRef } from 'react';
import * as Plot from '@observablehq/plot';
import * as d3 from 'd3';
import type { ExhibitKind } from '../../../../../packages/schema/blocks.ts';

export interface PlotChartProps {
  kind: Exclude<ExhibitKind, 'table'>;
  rows: Record<string, unknown>[];
  encoding: Record<string, unknown>;
  svgRef?: React.MutableRefObject<SVGSVGElement | null>;
}

export function buildPlotNode(
  kind: Exclude<ExhibitKind, 'table'>,
  rows: Record<string, unknown>[],
  encoding: Record<string, unknown>
): SVGSVGElement {
  const x = String(encoding.x ?? 'x');
  const y = String(encoding.y ?? 'y');
  const series = encoding.series ? String(encoding.series) : undefined;
  const fillKey = encoding.fill ? String(encoding.fill) : y;

  const width = 640;
  const height = 280;

  if (kind === 'pie') {
    const svg = d3
      .create('svg')
      .attr('width', width)
      .attr('height', height)
      .attr('viewBox', `${-width / 2} ${-height / 2} ${width} ${height}`)
      .attr('xmlns', 'http://www.w3.org/2000/svg');

    const radius = Math.min(width, height) / 2 - 24;
    const pie = d3
      .pie<Record<string, unknown>>()
      .value((d) => Number(d[y] ?? 0));
    const arc = d3
      .arc<d3.PieArcDatum<Record<string, unknown>>>()
      .innerRadius(0)
      .outerRadius(radius);

    const shades = ['#1A1A17', '#55534C', '#8A877D', '#B5B1A6', '#DAD6CB'];
    const arcs = svg.selectAll('path').data(pie(rows)).enter();

    arcs
      .append('path')
      .attr('d', arc)
      .attr('fill', (_, i) => shades[i % shades.length])
      .attr('stroke', '#FBFAF7')
      .attr('stroke-width', 1.5);

    const labelArc = d3
      .arc<d3.PieArcDatum<Record<string, unknown>>>()
      .innerRadius(radius * 0.65)
      .outerRadius(radius * 0.65);

    arcs
      .append('text')
      .attr('transform', (d) => `translate(${labelArc.centroid(d)})`)
      .attr('text-anchor', 'middle')
      .attr('font-size', 11)
      .attr('fill', '#FBFAF7')
      .text((d) => String(d.data[x] ?? ''));

    return svg.node() as SVGSVGElement;
  }

  let marks: Plot.Markish[] = [];

  switch (kind) {
    case 'line':
      marks = [
        Plot.ruleY([0], { stroke: 'var(--rule)' }),
        Plot.lineY(rows, {
          x,
          y,
          stroke: series ?? 'var(--ink)',
          strokeWidth: 1.75,
        }),
        Plot.dot(rows, { x, y, fill: series ?? 'var(--ink)', r: 2.5 }),
      ];
      break;
    case 'bar':
      marks = [
        Plot.ruleY([0], { stroke: 'var(--rule)' }),
        Plot.barY(rows, {
          x,
          y,
          fill: series ? series : 'var(--ink)',
        }),
      ];
      break;
    case 'scatter':
      marks = [
        Plot.dot(rows, {
          x,
          y,
          stroke: series ?? 'var(--ink)',
          fill: series ?? 'var(--ink)',
          r: 3.5,
        }),
      ];
      break;
    case 'heatmap':
      marks = [
        Plot.cell(rows, {
          x,
          y,
          fill: fillKey,
          inset: 1,
        }),
      ];
      break;
    case 'funnel': {
      const centered = rows.map((r) => {
        const val = Number(r[y] ?? 0);
        return { ...r, _x1: -val / 2, _x2: val / 2 };
      });
      marks = [
        Plot.barX(centered, {
          y: x,
          x1: '_x1',
          x2: '_x2',
          fill: 'var(--ink)',
        }),
        Plot.text(centered, {
          y: x,
          x: 0,
          text: (d: Record<string, unknown>) => `${String(d[x])} (${String(d[y])})`,
          fill: 'var(--surface)',
          fontSize: 11,
        }),
      ];
      break;
    }
    case 'waterfall': {
      let running = 0;
      const wf = rows.map((r) => {
        const delta = Number(r[y] ?? 0);
        const y1 = running;
        running += delta;
        return { ...r, _y1: Math.min(y1, running), _y2: Math.max(y1, running), _dir: delta >= 0 ? 'up' : 'down' };
      });
      marks = [
        Plot.ruleY([0], { stroke: 'var(--rule)' }),
        Plot.rectY(wf, {
          x,
          y1: '_y1',
          y2: '_y2',
          fill: (d: Record<string, unknown>) => (d._dir === 'up' ? 'var(--up)' : 'var(--down)'),
        }),
      ];
      break;
    }
  }

  const node = Plot.plot({
    width,
    height,
    marginLeft: 48,
    marginBottom: 36,
    style: {
      background: 'transparent',
      color: 'var(--ink-2)',
      fontFamily: 'var(--font-num)',
      fontSize: '11px',
    },
    x: kind === 'bar' ? { line: true, tickSize: 4, type: 'band' } : { line: true, tickSize: 4 },
    y: { grid: true, tickSize: 4 },
    marks,
  });

  return node as unknown as SVGSVGElement;
}

export function serializePlotSvg(svg: SVGSVGElement): string {
  const serializer = new XMLSerializer();
  let source = serializer.serializeToString(svg);
  if (!source.includes('xmlns=')) {
    source = source.replace('<svg', '<svg xmlns="http://www.w3.org/2000/svg"');
  }
  return source;
}

export function exportPlotPng(svg: SVGSVGElement, filename: string): void {
  const svgStr = serializePlotSvg(svg);
  const blob = new Blob([svgStr], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const img = new Image();
  img.onload = () => {
    const canvas = document.createElement('canvas');
    canvas.width = svg.clientWidth || 640;
    canvas.height = svg.clientHeight || 280;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.drawImage(img, 0, 0);
      const a = document.createElement('a');
      a.download = filename;
      a.href = canvas.toDataURL('image/png');
      a.click();
    }
    URL.revokeObjectURL(url);
  };
  img.src = url;
}

const PlotChart = ({ kind, rows, encoding, svgRef }: PlotChartProps) => {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    el.innerHTML = '';
    const node = buildPlotNode(kind, rows, encoding);
    el.appendChild(node);
    if (svgRef) {
      svgRef.current = node;
    }
  }, [kind, rows, encoding, svgRef]);

  return <div ref={containerRef} className="exhibit-plot" />;
};

export default PlotChart;
