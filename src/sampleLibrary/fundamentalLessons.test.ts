import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { fromWavedromJSON } from '../wavedromBridge';
import type { WdRoot, WdSignal } from '../wavedromBridge/wdTypes';
import { FUNDAMENTAL_LESSONS } from './fundamentalLessons';

interface Lane extends WdSignal { name: string; wave: string; data?: string[] }
interface Source extends WdRoot { signal: Lane[]; config: { hscale: number } }
type Trace = Record<string, string[]>;

const cases = [
  { id: 'general/ready-valid', file: 'ready-valid-pipeline' },
  { id: 'general/synchronous-fifo', file: 'synchronous-fifo' },
];

function readSample(file: string): { source: Source; trace: Trace } {
  const source = JSON.parse(readFileSync(join(process.cwd(), 'public/samples', `${file}.json`), 'utf8')) as Source;
  const duration = source.signal.find(({ name }) => name === 'clk')!.wave.length;
  const trace = Object.fromEntries(source.signal.map((lane) => {
    expect(lane.wave.length, `${file}: ${lane.name} duration`).toBe(duration);
    let previous = '';
    let label = 0;
    const values = [...lane.wave].map((character) => {
      if (character === '.') {
        expect(previous, `${lane.name}: continuation needs an initial value`).not.toBe('');
      } else if (/[=2-9]/.test(character)) {
        previous = lane.data?.[label++] ?? '';
        expect(previous, `${lane.name}: missing bus label`).not.toBe('');
      } else {
        expect('01xP').toContain(character);
        previous = character;
      }
      return previous;
    });
    expect(label, `${lane.name}: unused labels`).toBe(lane.data?.length ?? 0);
    return [lane.name, values];
  }));
  return { source, trace };
}

function checkStalledPayload(trace: Trace, valid: string, ready: string, payload: string[]) {
  for (let cycle = 0; cycle < trace.clk.length; cycle++) {
    if (trace.reset_n[cycle] === '0' || trace[valid][cycle] === '0') continue;
    for (const lane of payload) expect(trace[lane][cycle], `${lane}: valid payload at ${cycle}`).not.toBe('x');
    if (trace[ready][cycle] === '1') continue;
    expect(cycle + 1, 'the trace must eventually finish its stalled transfer').toBeLessThan(trace.clk.length);
    expect(trace[valid][cycle + 1], `valid must survive a stall at ${cycle}`).toBe('1');
    for (const lane of payload) {
      expect(trace[lane][cycle + 1], `${lane}: stable through a stall at ${cycle}`).toBe(trace[lane][cycle]);
    }
  }
}

describe('ready/valid packet lesson', () => {
  it('accepts exactly four beats and changes the observer count only after an acceptance edge', () => {
    const { trace } = readSample('ready-valid-pipeline');
    checkStalledPayload(trace, 'valid', 'ready', ['data', 'last']);
    const accepted: Array<{ cycle: number; data: string; last: boolean }> = [];
    let count = 0;
    for (let cycle = 0; cycle < trace.clk.length; cycle++) {
      expect(Number(trace.received[cycle]), `count before edge ${cycle}`).toBe(count);
      const reset = trace.reset_n[cycle] === '0';
      const accept = !reset && trace.valid[cycle] === '1' && trace.ready[cycle] === '1';
      expect(trace.accept[cycle], `derived acceptance at ${cycle}`).toBe(accept ? '1' : '0');
      if (reset) {
        expect(trace.valid[cycle]).toBe('0');
        count = 0;
      } else if (accept) {
        accepted.push({ cycle, data: trace.data[cycle], last: trace.last[cycle] === '1' });
        count++;
      }
    }
    expect(accepted).toEqual([
      { cycle: 3, data: 'A0', last: false },
      { cycle: 6, data: 'A1', last: false },
      { cycle: 8, data: 'A2', last: false },
      { cycle: 11, data: 'A3', last: true },
    ]);
    expect(count).toBe(4);
    expect(trace.valid[7]).toBe('0'); // Source bubble while the receiver is ready.
    expect(trace.ready[7]).toBe('1');
    expect(trace.last.slice(9, 12)).toEqual(['1', '1', '1']);
    expect(trace.accept.slice(9, 12)).toEqual(['0', '0', '1']);
  });
});

describe('two-entry synchronous FIFO lesson', () => {
  it('conserves every accepted word, models full and empty boundaries, and holds stalled payloads', () => {
    const { trace } = readSample('synchronous-fifo');
    checkStalledPayload(trace, 'in_valid', 'in_ready', ['in_data']);
    checkStalledPayload(trace, 'out_valid', 'out_ready', ['out_data']);
    let queue: string[] = [];
    const pushes: Array<[number, string]> = [];
    const pops: Array<[number, string]> = [];
    const simultaneous: number[] = [];
    for (let cycle = 0; cycle < trace.clk.length; cycle++) {
      expect(Number(trace.occupancy[cycle]), `stored count before edge ${cycle}`).toBe(queue.length);
      if (trace.reset_n[cycle] === '0') {
        expect(trace.in_valid[cycle]).toBe('0');
        expect(trace.in_ready[cycle]).toBe('0');
        expect(trace.out_valid[cycle]).toBe('0');
        queue = [];
        continue;
      }
      // The authored model has neither full replacement nor empty bypass.
      expect(trace.in_ready[cycle], `free capacity at ${cycle}`).toBe(queue.length < 2 ? '1' : '0');
      expect(trace.out_valid[cycle], `stored head valid at ${cycle}`).toBe(queue.length > 0 ? '1' : '0');
      expect(trace.out_data[cycle], `oldest word at ${cycle}`).toBe(queue[0] ?? 'x');
      const push = trace.in_valid[cycle] === '1' && trace.in_ready[cycle] === '1';
      const pop = trace.out_valid[cycle] === '1' && trace.out_ready[cycle] === '1';
      const before = queue.length;
      if (pop) {
        pops.push([cycle, trace.out_data[cycle]]);
        expect(queue.shift()).toBe(trace.out_data[cycle]);
      }
      if (push) {
        pushes.push([cycle, trace.in_data[cycle]]);
        queue.push(trace.in_data[cycle]);
      }
      if (push && pop) simultaneous.push(cycle);
      expect(queue.length).toBe(before + Number(push) - Number(pop));
      expect(queue.length).toBeLessThanOrEqual(2);
      expect(queue.length).toBeGreaterThanOrEqual(0);
    }
    expect(pushes).toEqual([[2, 'A0'], [3, 'B0'], [6, 'C0'], [7, 'D0'], [10, 'E0']]);
    expect(pops).toEqual([[5, 'A0'], [6, 'B0'], [7, 'C0'], [8, 'D0'], [12, 'E0']]);
    expect(simultaneous).toEqual([6, 7]);
    expect(pops.map(([, word]) => word)).toEqual(pushes.map(([, word]) => word));
    expect(queue).toEqual([]);
  });
});

describe('fundamentals learning path', () => {
  it.each(cases)('$id imports, covers every lane, and keeps stage highlights inside the trace', ({ id, file }) => {
    const { source, trace } = readSample(file);
    const diagram = fromWavedromJSON(source);
    expect(diagram.signals).toHaveLength(source.signal.length);
    expect(diagram.config.totalSteps).toBe(trace.clk.length);
    expect(source.config.hscale).toBeLessThanOrEqual(4);
    const lesson = FUNDAMENTAL_LESSONS[id];
    expect(lesson.protocol).toBe('Fundamentals');
    expect(lesson.signals.map(({ name }) => name).sort()).toEqual(Object.keys(trace).sort());
    for (const stage of lesson.stages) {
      expect(stage.start).toBeGreaterThanOrEqual(0);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.end).toBeLessThanOrEqual(trace.clk.length);
      for (const lane of stage.signals) expect(trace).toHaveProperty(lane);
    }
  });

  it('teaches one interface before combining two around storage', () => {
    expect(Object.entries(FUNDAMENTAL_LESSONS).sort(([, a], [, b]) => a.order - b.order).map(([id]) => id))
      .toEqual(cases.map(({ id }) => id));
  });
});
