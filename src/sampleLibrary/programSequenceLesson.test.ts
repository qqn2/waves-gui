import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { diagramToCodeStringForFormat } from '../codePanel/codeSync';
import { buildSVGString } from '../exportEngine/exportSVG';
import { layoutArrowAnnotations, layoutLineAnnotations } from '../renderer/annotationLayout';
import { buildRowLayout, totalContentHeight } from '../renderer/rowLayout';
import { defaultView } from '../shared/store/helpers';
import type { Signal, SignalOrGroup } from '../shared/types';
import { parseSampleSource } from '../shell/sampleSource';
import { parseUndulateYAML } from '../undulateBridge';
import type { WdSignal, WdSignalEntry } from '../wavedromBridge';
import { PROGRAM_SEQUENCE_LESSONS } from './programSequenceLesson';

const file = 'undulate-program-sequence.yaml';
const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
const lesson = PROGRAM_SEQUENCE_LESSONS['undulate/program-sequence'];

function rawLanes(items: WdSignalEntry[]): WdSignal[] {
  return items.flatMap((item) => Array.isArray(item) ? rawLanes(item.slice(1) as WdSignalEntry[]) : [item]);
}

function lanes(items: SignalOrGroup[]): Signal[] {
  return items.flatMap((item): Signal[] => item.type === 'group' ? lanes(item.children)
    : item.type === 'spacer' ? [] : [item]);
}

function read(text = source) {
  const parsed = parseSampleSource(text, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const signals = lanes(parsed.diagram.signals);
  const raw = rawLanes(parseUndulateYAML(text).signal);
  const trace = Object.fromEntries(raw.filter((lane) => lane.wave && !('analogue' in lane)).map((lane) => {
    let previous = '';
    let dataIndex = 0;
    const data = Array.isArray(lane.data) ? lane.data : [];
    const values = [...lane.wave!].map((char) => {
      if (/[=2-9]/.test(char)) previous = String(data[dataIndex++]);
      else if (/[hH1]/.test(char)) previous = '1';
      else if (/[lL0]/.test(char)) previous = '0';
      else if (char !== '.') previous = char;
      return previous;
    });
    expect(dataIndex, lane.name).toBe(data.length);
    expect(values, lane.name).toHaveLength(37);
    return [lane.name!, values];
  }));
  return { diagram: parsed.diagram, signals, trace };
}

describe('worked programming-controller sequence', () => {
  it('acknowledges one captured command long before its completion notification', () => {
    const { trace } = read();
    const accepted = trace.REQ_VALID.flatMap((level, index) => level === '1' && trace.REQ_READY[index] === '1' ? [index] : []);
    expect(accepted).toEqual([5]);
    expect(trace.REQ_ADDR.slice(4, 6)).toEqual(['0x48', '0x48']);
    expect(trace.REQ_DATA.slice(4, 6)).toEqual(['0x0003', '0x0003']);
    expect(trace.REQ_ADDR.slice(6).every((value) => value === 'x')).toBe(true);
    expect(trace.REQ_DATA.slice(6).every((value) => value === 'x')).toBe(true);
    expect(trace.DONE.flatMap((level, index) => level === '1' ? [index] : [])).toEqual([33]);
    expect(trace.BUSY.slice(6, 34).every((level) => level === '1')).toBe(true);
    expect(trace.BUSY[34]).toBe('0');
    expect(trace.DONE[5]).toBe('0');
  });

  it('programs the two requested bits while selection, row, supply, and enable stay valid', () => {
    const { signals, trace } = read();
    const supply = signals.find((signal) => signal.name === 'VPROG')!.analogueCells!;
    const rising = trace.PROG_CLK.flatMap((level, index) => level === '1' && trace.PROG_CLK[index - 1] === '0' ? [index] : []);
    const falling = trace.PROG_CLK.flatMap((level, index) => level === '0' && trace.PROG_CLK[index - 1] === '1' ? [index] : []);
    expect(rising).toEqual([10, 27]);
    expect(falling).toEqual([21, 31]);
    const programmedBits = rising.map((index) => Number(trace.BIT[index]));
    expect(programmedBits).toEqual([0, 1]);
    expect(programmedBits.reduce((mask, bit) => mask | (1 << bit), 0)).toBe(Number(trace.REQ_DATA[5]));
    expect(Number(trace.ROW[10])).toBe(Number(trace.REQ_ADDR[5]) / 4);
    for (const [index, level] of trace.PROG_CLK.entries()) {
      if (level !== '1') continue;
      expect(trace.BUSY[index]).toBe('1');
      expect(trace.PGM_EN[index]).toBe('1');
      expect(trace.CS_n[index]).toBe('0');
      expect(trace.ROW[index]).toBe('0x12');
      expect(trace.BIT[index]).toBe(index < 21 ? '0' : '1');
      expect(supply[index].value).toBe(1);
      expect(trace.DONE[index]).toBe('0');
    }
  });

  it('changes bit selection only between pulses and holds the target until the controller is available', () => {
    const { trace } = read();
    expect(trace.BIT.slice(8, 25).every((value) => value === '0')).toBe(true);
    expect(trace.BIT.slice(25, 34).every((value) => value === '1')).toBe(true);
    expect(trace.PROG_CLK.slice(21, 27).every((value) => value === '0')).toBe(true);
    expect(trace.ROW.slice(8, 34).every((value) => value === '0x12')).toBe(true);
    expect(trace.CS_n.slice(32).every((value) => value === '1')).toBe(true);
    expect(trace.PGM_EN.slice(32).every((value) => value === '0')).toBe(true);
    expect(trace.PROG_CLK.slice(31).every((value) => value === '0')).toBe(true);
    expect(trace.ROW[34]).toBe('x');
    expect(trace.BIT[34]).toBe('x');
  });

  it('prepares the supply before enabling and returns it to standby after disabling', () => {
    const { signals, trace } = read();
    const supply = signals.find((signal) => signal.name === 'VPROG')!.analogueCells!;
    expect(supply[0].value).toBe(0.5);
    expect(supply.slice(1, 35).every((cell) => cell.value === 1)).toBe(true);
    expect(supply.slice(35).every((cell) => cell.value === 0.5)).toBe(true);
    expect(trace.PGM_EN.slice(0, 6).every((value) => value === '0')).toBe(true);
    expect(trace.CS_n.slice(0, 8).every((value) => value === '1')).toBe(true);
    expect(trace.PROG_CLK.slice(0, 10).every((value) => value === '0')).toBe(true);
    expect(trace.DONE[33]).toBe('1');
    expect(trace.PGM_EN[35]).toBe('0');
    expect(trace.CS_n[35]).toBe('1');
  });

  it('renders all named timing arrows at transition boundaries and retains bounded guides', () => {
    const { diagram, signals } = read();
    const rows = buildRowLayout(diagram.signals);
    const arrows = layoutArrowAnnotations(diagram, rows);
    expect(arrows).toHaveLength(6);
    expect(arrows).toHaveLength(diagram.annotations!.filter((annotation) => annotation.type === 'arrow').length);
    const pulseRow = rows.find((row) => row.id === signals.find((signal) => signal.name === 'PROG_CLK')!.id)!;
    expect(pulseRow.height).toBe(40);
    for (const text of ['Program pulse', 'Repeat pulse']) {
      const arrow = arrows.find((item) => item.annotation.text === text)!;
      expect(arrow.from.y).toBe(pulseRow.y + pulseRow.height / 2);
    }
    for (const [text, start, end] of [['Supply setup', 2, 6], ['Enable setup', 6, 10],
      ['Program pulse', 10, 21], ['Repeat pulse', 27, 31], ['Recovery', 32, 35]] as const) {
      const arrow = arrows.find((item) => item.annotation.text === text)!;
      expect(arrow.from.x, text).toBe(start * 40);
      expect(arrow.to.x, text).toBe(end * 40);
      expect(arrow.from.y).toBeGreaterThan(0);
      expect(arrow.to.y).toBeLessThan(totalContentHeight(rows));
    }
    const guides = layoutLineAnnotations(diagram, rows);
    expect(guides.filter((guide) => guide.orientation === 'compression')).toHaveLength(3);
    const boundary = guides.find((guide) => guide.orientation === 'vertical')!;
    expect(boundary.rangeStart).toBeGreaterThan(0);
    expect(boundary.rangeEnd).toBe(totalContentHeight(rows));
    const svg = buildSVGString(diagram, defaultView());
    expect(svg).toContain('Supply setup');
    expect(svg).toContain('Program pulse');
    expect(svg).toContain('Not to scale');
  });

  it('round-trips editable YAML and keeps the nonuniform timing convention explicit', () => {
    const { diagram, trace, signals } = read();
    expect(diagram.config.totalSteps).toBe(37);
    expect(Object.keys(diagram.compatibility?.opaqueUndulate?.signals ?? {})).toEqual([]);
    expect(Object.keys(diagram.compatibility?.opaqueUndulate?.annotations ?? {})).toEqual([]);
    const exported = diagramToCodeStringForFormat(diagram, 'undulate-yaml');
    const roundTrip = read(exported);
    expect(roundTrip.trace).toEqual(trace);
    expect(roundTrip.diagram.annotations).toHaveLength(diagram.annotations!.length);
    expect(roundTrip.signals.find((signal) => signal.name === 'VPROG')!.analogueCells!.map((cell) => cell.value))
      .toEqual(signals.find((signal) => signal.name === 'VPROG')!.analogueCells!.map((cell) => cell.value));
    expect(lesson.overviewFirst).toBe(true);
    expect(lesson.timeUnit).toBe('position');
    expect(lesson.timingNote).toContain('not physical durations');
    expect(lesson.signals.map((signal) => signal.name).sort()).toEqual(signals.map((signal) => signal.name).sort());
  });
});
