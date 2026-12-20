import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { DDR_LESSONS } from './ddrLessons';

const activate = 'ddr/activate-read';
const conflict = 'ddr/row-conflict';
interface Lane { name: string; wave: string; data?: string[] }
type Trace = Record<string, string[]>;

// Decode each WaveDrom cell independently of the lesson prose and the editor.
function read(id: string) {
  const file = `${id.replace('/', '-')}.json`;
  const text = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const source = JSON.parse(text) as { signal: (Lane | [string, ...Lane[]])[] };
  const lanes = source.signal.flatMap((item) => Array.isArray(item) ? item.slice(1) as Lane[] : [item]);
  expect(lanes[0].name).toBe('CK');
  expect(lanes[0].wave).toMatch(/^P\.+$/);
  const trace: Trace = {};
  for (const { name, wave, data = [] } of lanes) {
    expect(trace[name]).toBeUndefined();
    expect(wave, name).toHaveLength(lanes[0].wave.length);
    let value = '';
    let index = 0;
    trace[name] = [...wave].map((cell) => {
      if (/[=2-9]/.test(cell)) value = data[index++];
      else if (cell !== '.') {
        expect('P01x').toContain(cell);
        value = cell;
      }
      expect(value, name).toBeTruthy();
      return value;
    });
    expect(index, name).toBe(data.length);
  }
  return { trace, file, text };
}

// The lessons model only one bank with explicit PRE and zero additive latency.
// Derive the row and FIRST from commands, never from the displayed annotations.
function replay(t: Trace, { cl = 4, ras = 6 } = {}) {
  let row = 'none';
  let act = -Infinity;
  let pre = -Infinity;
  let lastRead = -Infinity;
  let pending = 'x';
  const rows: string[] = [];
  const first = t.CK.map(() => '0');
  const events: string[] = [];
  for (const [c, cmd] of t.CMD.entries()) {
    rows.push(row);
    const addr = t.ADDR[c];
    if (t.TARGET) {
      if (pending !== 'x') expect(t.TARGET[c], 'changed pending request').toBe(pending);
      pending = t.TARGET[c];
    }
    if (cmd === 'idle') {
      expect(addr).toBe('x');
    } else if (cmd === 'ACT') {
      expect(row, 'ACT without PRE').toBe('none');
      expect(c - pre, 'tRP').toBeGreaterThanOrEqual(2);
      expect(addr).toMatch(/^R\d+$/);
      if (t.TARGET) expect(addr, 'wrong row').toBe(pending.split(':')[0]);
      act = c;
      row = addr;
      events.push(`${c} ACT ${row}`);
    } else if (cmd === 'READ') {
      expect(row, 'READ without ACT').not.toBe('none');
      expect(c - act, 'tRCD').toBeGreaterThanOrEqual(3);
      expect(c - lastRead, 'tCCD').toBeGreaterThanOrEqual(2);
      expect(addr).toMatch(/^C\d+$/);
      if (t.TARGET) expect(`${row}:${addr}`, 'wrong read target').toBe(pending);
      pending = 'x';
      lastRead = c;
      if (t.FIRST) first[c + cl] = '1';
      events.push(`${c} READ ${row}:${addr}`);
    } else {
      expect(cmd).toBe('PRE');
      expect(addr).toBe('x');
      expect(row, 'nothing to precharge').not.toBe('none');
      expect(c - act, 'tRAS').toBeGreaterThanOrEqual(ras);
      expect(c - lastRead, 'tRTP').toBeGreaterThanOrEqual(2);
      pre = c;
      row = 'none';
      events.push(`${c} PRE`);
    }
  }
  expect(pending).toBe('x');
  expect(t.B0_ROW, 'bank state before each edge').toEqual(rows);
  if (t.FIRST) expect(t.FIRST, 'FIRST must follow READ by CL').toEqual(first);
  return events;
}

function move(t: Trace, from: number, to: number) {
  expect(t.CMD[to]).toBe('idle');
  for (const lane of [t.CMD, t.ADDR]) [lane[from], lane[to]] = [lane[to], lane[from]];
}

describe('DDR command lessons', () => {
  it.each([[activate, 1], [conflict, 2]] as const)('%s opens with named lanes and consecutive stage highlights', (id, order) => {
    const { text, file, trace } = read(id);
    const parsed = parseSampleSource(text, file);
    if (parsed.ok === false) throw new Error(parsed.error);
    const { config } = parsed.diagram;
    expect(config.totalSteps).toBe(trace.CK.length);
    expect(config.head?.text).toContain('DDR');
    expect(config.foot?.text).toContain('Example only');
    const lesson = DDR_LESSONS[id];
    expect(lesson.protocol).toBe('DDR');
    expect(lesson.order).toBe(order);
    expect(lesson.modelNote).toContain('not JEDEC timings');
    expect(lesson.reference?.url).toMatch(/^https:\/\/.+#.+/);
    expect(lesson.signals.map(({ name }) => name)).toEqual(Object.keys(trace));
    expect(Object.keys(trace)).toEqual(['CK', 'CMD', 'ADDR', 'B0_ROW', order === 1 ? 'FIRST' : 'TARGET']);
    let next = 2;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(next);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.end).toBeLessThanOrEqual(config.totalSteps);
      expect(stage.signals.length).toBeGreaterThan(0);
      for (const name of stage.signals) expect(trace).toHaveProperty(name);
      next = stage.end;
    }
    expect(next).toBe(order === 1 ? 10 : 15);
  });

  it('separates minimum ACT spacing from fixed read latency, including the worked change', () => {
    const { trace } = read(activate);
    expect(replay(trace)).toEqual(['2 ACT R4', '5 READ R4:C2']);
    expect(trace.FIRST.indexOf('1')).toBe(9);
    move(trace, 5, 6);
    expect(() => replay(trace)).toThrow('FIRST must follow READ by CL');
    expect(replay(trace, { cl: 3 })).toEqual(['2 ACT R4', '6 READ R4:C2']);
  });

  it('reuses R4 on the hit and changes rows, not columns, on the conflict', () => {
    const { trace } = read(conflict);
    expect(replay(trace)).toEqual(['2 ACT R4', '5 READ R4:C2', '7 READ R4:C6', '9 PRE', '11 ACT R9', '14 READ R9:C6']);
    expect(trace.TARGET.indexOf('R4:C6')).toBe(6);
    expect(trace.TARGET.indexOf('R9:C6')).toBe(8);
  });

  it('moves all three conflict commands when tRAS becomes the binding constraint', () => {
    const { trace } = read(conflict);
    expect(() => replay(trace, { ras: 8 })).toThrow('tRAS');
    move(trace, 9, 10);
    move(trace, 11, 12);
    move(trace, 14, 15);
    trace.B0_ROW[10] = 'R4';
    trace.B0_ROW[12] = 'none';
    trace.TARGET[15] = 'R9:C6';
    expect(replay(trace, { ras: 8 }).slice(-3)).toEqual(['10 PRE', '12 ACT R9', '15 READ R9:C6']);
  });

  it.each([[activate, 5, 4, 'tRCD'], [conflict, 7, 6, 'tCCD'], [conflict, 9, 8, 'tRTP'],
    [conflict, 11, 10, 'tRP'], [conflict, 14, 13, 'tRCD']] as const)(
    '%s rejects moving command %i to %i before %s is met', (id, from, to, constraint) => {
      const { trace } = read(id);
      move(trace, from, to);
      expect(() => replay(trace)).toThrow(constraint);
    },
  );

  it.each([['CMD', 9, 'idle', 'ACT without PRE'], ['ADDR', 11, 'R4', 'wrong row'],
    ['ADDR', 14, 'C2', 'wrong read target'], ['B0_ROW', 10, 'R9', 'bank state']] as const)(
    'rejects an incorrect %s at cycle %i', (name, cycle, value, reason) => {
      const { trace } = read(conflict);
      trace[name][cycle] = value;
      expect(() => replay(trace)).toThrow(reason);
    },
  );
});
