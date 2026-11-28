// @vitest-environment happy-dom
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { diagramToCodeString } from '../codePanel/codeSync';
import { buildSVGString } from '../exportEngine/exportSVG';
import { layoutArrowAnnotations } from '../renderer/annotationLayout';
import { buildRowLayout, totalContentHeight } from '../renderer/rowLayout';
import { defaultView } from '../shared/store/helpers';
import { parseSampleSource } from '../shell/sampleSource';
import { parseUndulateYAML, toUndulateJSON } from '../undulateBridge';
import type { WdSignal, WdSignalEntry } from '../wavedromBridge/wdTypes';
import { CONVERSION_AVERAGE_LESSONS } from './conversionAverageLesson';

const file = 'undulate-conversion-average.yaml';
const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');

function readTrace() {
  const root = parseUndulateYAML(source);
  const parsed = parseSampleSource(source, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const flatten = (items: WdSignalEntry[]): WdSignal[] => items.flatMap((item) => Array.isArray(item)
    ? flatten(item.slice(1) as WdSignalEntry[]) : item.wave ? [item] : []);
  const lanes = flatten(root.signal);
  const trace = Object.fromEntries(lanes.map((lane) => {
    expect(lane.wave!.length, lane.name).toBe(27);
    let previous = '';
    let dataIndex = 0;
    const data = lane.data as string[] | undefined;
    const values = [...lane.wave!].map((char) => {
      if (/[=2-9]/.test(char)) previous = data![dataIndex++];
      else if (char !== '.') previous = char === 'h' ? '1' : char === 'l' ? '0' : char;
      expect(previous, `${lane.name}: missing value`).not.toBe('');
      return previous;
    });
    expect(dataIndex, `${lane.name}: unused data`).toBe(data?.length ?? 0);
    return [lane.name!, values];
  }));
  return { diagram: parsed.diagram, trace, root };
}

function transitions(values: string[], from: string, to: string): number[] {
  return values.flatMap((value, index) => value === to && values[index - 1] === from ? [index] : []);
}

describe('settling and averaging controller lesson', () => {
  it('waits for the full compressed settling count and readiness before the first acquisition', () => {
    const { trace, diagram } = readTrace();
    expect(transitions(trace.trigger, '0', '1')).toEqual([4]);
    expect(transitions(trace.batch_req, '0', '1')).toEqual([5]);
    expect(trace.delay.slice(1)).toEqual(Array(26).fill('31'));
    expect(trace.counter.slice(5, 8)).toEqual(['0', '1', '31']);
    expect(trace.start.slice(1, 8)).toEqual(Array(7).fill('0'));
    expect(trace.ready[6]).toBe('0');
    expect(trace.ready[7]).toBe('1');
    expect(trace.start[8]).toBe('1');
    expect(diagram.annotations?.filter((item) => item.type === 'global-compression'))
      .toMatchObject([{ x: 6.9 }]);
    const lesson = CONVERSION_AVERAGE_LESSONS['undulate/conversion-average'];
    expect(lesson.timeUnit).toBe('position');
    expect(lesson.timingNote).toContain('counts 2–30');
    expect(lesson.timingNote).toContain('32 timer ticks');
  });

  it('performs four complete level handshakes before acknowledging the batch', () => {
    const { trace } = readTrace();
    const starts = transitions(trace.start, '0', '1');
    const busy = transitions(trace.done, '1', '0');
    const completions = transitions(trace.done, '0', '1');
    expect(starts).toEqual([8, 12, 16, 20]);
    expect(busy).toEqual([9, 13, 17, 21]);
    expect(completions).toEqual([11, 15, 19, 23]);
    for (let index = 0; index < starts.length; index++) {
      const start = starts[index];
      expect(trace.ready[start]).toBe('1');
      expect(trace.counter[start]).toBe(String(index));
      expect(trace.start.slice(start, busy[index] + 1)).toEqual(['1', '1']);
      expect(trace.start[busy[index] + 1]).toBe('0');
      expect(trace.done[busy[index] + 1]).toBe('0');
    }
    expect(trace.batch_req.slice(5, 9)).toEqual(['1', '1', '1', '1']);
    expect(trace.batch_req[9]).toBe('0');
    expect(trace.batch_ack.slice(8, 24)).toEqual(Array(16).fill('0'));
    expect(trace.batch_ack[24]).toBe('1');
    expect(trace.trim_code.slice(1, 25)).toEqual(Array(24).fill('0x12'));
    expect(trace.trim_code[25]).toBe('0x13');
  });

  it('accumulates the four completed values exactly once and publishes their mean afterward', () => {
    const { trace } = readTrace();
    const completed = transitions(trace.done, '0', '1');
    const samples = completed.map((position) => Number(trace.sample[position]));
    expect(samples).toEqual([257, 256, 259, 256]);
    expect(trace.sum[8]).toBe('0');
    let accumulated = 0;
    for (const [index, position] of completed.entries()) {
      accumulated += samples[index];
      expect(Number(trace.sum[position + 1])).toBe(accumulated);
      expect(trace.average[position]).toBe('x');
      expect(trace.sample.slice(position, completed[index + 1] ?? 27))
        .toEqual(Array((completed[index + 1] ?? 27) - position).fill(trace.sample[position]));
    }
    expect(accumulated).toBe(1028);
    expect(Number(trace.average[24])).toBe(accumulated / samples.length);
    expect(trace.average.slice(24)).toEqual(['0x101', '0x101', '0x101']);
    expect(trace.counter[24]).toBe('0');
  });

  it('keeps all named arrows, timing markers and waveforms editable across native YAML persistence', () => {
    const { diagram } = readTrace();
    expect(diagram.compatibility?.sourceFormat).toBe('undulate-yaml');
    expect(diagram.compatibility?.opaqueUndulate).toBeUndefined();
    expect(diagram.annotations).toHaveLength(16);
    const arrows = diagram.annotations!.filter((item) => item.type === 'arrow');
    expect(arrows).toHaveLength(12);
    const rows = buildRowLayout(diagram.signals);
    const resolved = layoutArrowAnnotations(diagram, rows);
    expect(resolved).toHaveLength(arrows.length);
    expect(resolved.every(({ from, to }) => [from.x, from.y, to.x, to.y].every(Number.isFinite))).toBe(true);
    const settlingSpan = resolved.find(({ annotation }) => annotation.text === '32 settling ticks')!;
    const acquisitionSpan = resolved.find(({ annotation }) => annotation.text === '4 acquisitions, then one mean')!;
    expect(settlingSpan.from).toEqual({ x: 200, y: 28 });
    expect(settlingSpan.to).toEqual({ x: 320, y: 28 });
    expect(acquisitionSpan.from).toEqual(settlingSpan.to);
    expect(acquisitionSpan.to).toEqual({ x: 960, y: 28 });
    for (const { from, to } of resolved) for (const point of [from, to]) {
      expect(point.x).toBeGreaterThanOrEqual(0);
      expect(point.x).toBeLessThanOrEqual(27 * 40);
      expect(point.y).toBeGreaterThanOrEqual(0);
      expect(point.y).toBeLessThanOrEqual(totalContentHeight(rows));
    }
    const svg = buildSVGString(diagram, defaultView());
    expect(svg).toContain('32 settling ticks');
    expect(svg).toContain('4 acquisitions, then one mean');
    const saved = diagramToCodeString(diagram);
    expect(saved).toContain('Sequencer:');
    expect(saved).toContain('annotations:');
    const reparsed = parseSampleSource(saved, file);
    if (reparsed.ok === false) throw new Error(reparsed.error);
    expect(reparsed.diagram.compatibility?.sourceFormat).toBe('undulate-yaml');
    expect(toUndulateJSON(reparsed.diagram)).toEqual(toUndulateJSON(diagram));
  });
});
