import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { fromWavedromJSON } from '../wavedromBridge';
import type { WdRoot, WdSignal } from '../wavedromBridge/wdTypes';
import { LOGIC_ADVANCED } from './logicAdvanced';

interface Lane extends WdSignal { name: string; wave: string; data?: string[] }
interface Source extends WdRoot { signal: Lane[] }
type Trace = Record<string, string[]>;
const files = ['clock-enable', 'edge-detector', 'elastic-buffer'];
const bit = (value: boolean) => value ? '1' : '0';
const highs = (values: string[]) => values.flatMap((v, i) => v === '1' ? [i] : []);

function sample(file: string) {
  const source = JSON.parse(readFileSync(join(process.cwd(), 'public/samples', `${file}.json`), 'utf8')) as Source;
  const trace: Trace = {};
  const cycles = source.signal[0].wave.length;
  for (const { name, wave, data = [] } of source.signal) {
    expect(wave, name).toHaveLength(cycles);
    expect(wave, name).toMatch(name === 'clk' ? /^P\.*$/ : /^[01x=2-9][01x=2-9.]*$/);
    let value = '';
    let label = 0;
    trace[name] = [...wave].map((symbol) => {
      if (symbol !== '.') value = /[=2-9]/.test(symbol) ? data[label++] : symbol;
      expect(value, `${name}: missing value`).toBeTruthy();
      return value;
    });
    expect(label, `${name}: unused labels`).toBe(data.length);
  }
  return { source, trace };
}

// Derive every response from stimuli alone. Save the visible state before applying each edge.
function register({ reset_n, enable, d }: Trace) {
  let word = 'x';
  const q: string[] = [];
  const load: string[] = [];
  for (const [i, reset] of reset_n.entries()) {
    q.push(word);
    load.push(bit(reset === '1' && enable[i] === '1'));
    if (reset === '0') word = '00';
    else if (enable[i] === '1') word = d[i];
  }
  return { q, load };
}

function detector({ reset_n, level }: Trace) {
  let history = '0';
  let pulse = '0';
  const previous: string[] = [];
  const rise: string[] = [];
  for (const [i, reset] of reset_n.entries()) {
    previous.push(history);
    rise.push(pulse);
    pulse = bit(reset === '1' && history === '0' && level[i] === '1');
    history = reset === '0' ? '0' : level[i];
  }
  return { previous, rise };
}

function buffer({ reset_n, in_valid, in_data, out_ready }: Trace) {
  const queue: string[] = [];
  let pending: string | undefined;
  const result: Trace = { in_ready: [], out_valid: [], out_data: [], push: [], pop: [] };
  for (const [i, reset] of reset_n.entries()) {
    const active = reset === '1';
    if (pending !== undefined && active) {
      expect([in_valid[i], in_data[i]], `producer stalled before ${i}`).toEqual(['1', pending]);
    }
    expect(in_data[i] !== 'x', `offered word at ${i}`).toBe(in_valid[i] === '1');
    const valid = active && queue.length > 0;
    const pop = valid && out_ready[i] === '1';
    const ready = active && (queue.length === 0 || pop);
    const push = ready && in_valid[i] === '1';
    result.in_ready.push(bit(ready));
    result.out_valid.push(bit(valid));
    result.out_data.push(valid ? queue[0] : 'x');
    result.push.push(bit(push));
    result.pop.push(bit(pop));
    if (!active) queue.length = 0;
    if (pop) queue.shift();
    if (push) queue.push(in_data[i]);
    expect(queue.length, `capacity after ${i}`).toBeLessThanOrEqual(1);
    pending = active && !ready && in_valid[i] === '1' ? in_data[i] : undefined;
  }
  expect(pending).toBeUndefined();
  expect(queue).toEqual([]);
  return result;
}

describe('sequential logic walkthroughs', () => {
  it.each(files)('%s imports and covers every lane and cycle in order', (file) => {
    const { source, trace } = sample(file);
    const diagram = fromWavedromJSON(source);
    expect(diagram.config.totalSteps).toBe(trace.clk.length);
    expect(diagram.signals).toHaveLength(source.signal.length);
    const lesson = LOGIC_ADVANCED[`general/${file}`];
    expect(lesson.protocol).toBe('Fundamentals');
    expect(lesson.order).toBe(3 + files.indexOf(file));
    expect(lesson.level).toBeUndefined();
    expect(lesson.signals.map(({ name }) => name)).toEqual(source.signal.map(({ name }) => name));
    let next = 0;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(next);
      expect(stage.end).toBeGreaterThan(stage.start);
      for (const lane of stage.signals) expect(trace).toHaveProperty(lane);
      next = stage.end;
    }
    expect(next).toBe(trace.clk.length);
  });

  it('distinguishes a repeated load from a hold and clears despite either enable value', () => {
    const { trace } = sample('clock-enable');
    expect(trace).toMatchObject(register(trace));
    expect(highs(trace.load)).toEqual([2, 5, 6, 7, 10]);
    expect(trace.q.slice(5, 8)).toEqual(['3A', '6D', '6D']);
    expect([8, 11].map((i) => [trace.reset_n[i], trace.enable[i], trace.q[i], trace.q[i + 1]]))
      .toEqual([['0', '1', '7E', '00'], ['0', '0', 'A2', '00']]);

    trace.enable[5] = '0';
    const delayed = register(trace);
    expect(delayed.q).toEqual(trace.q.with(6, '3A'));
    expect(highs(delayed.load)).toEqual([2, 6, 7, 10]);
  });

  it('pulses once per sampled rise and treats a high after reset as a new event', () => {
    const { trace } = sample('edge-detector');
    expect(trace).toMatchObject(detector(trace));
    expect(highs(trace.rise)).toEqual([3, 7, 9, 11]);
    expect(trace.level[7]).toBe('0');
    expect(trace.level.slice(8, 12)).toEqual(['1', '1', '1', '1']);
    expect(trace.reset_n[9]).toBe('0');

    trace.reset_n[9] = '1';
    const uninterrupted = detector(trace);
    expect(uninterrupted.previous).toEqual(trace.previous.with(10, '1'));
    expect(highs(uninterrupted.rise)).toEqual([3, 7, 9]);
  });

  it('replaces a full slot without bypassing an empty one, even with an extra stalled edge', () => {
    const { trace } = sample('elastic-buffer');
    expect(trace).toMatchObject(buffer(trace));
    expect(highs(trace.push)).toEqual([1, 4, 5, 8, 10]);
    expect(highs(trace.pop)).toEqual([4, 5, 6, 10, 11]);
    const words = ['A1', 'B2', 'C3', 'D4', 'E5'];
    expect(highs(trace.push).map((i) => trace.in_data[i])).toEqual(words);
    expect(highs(trace.pop).map((i) => trace.out_data[i])).toEqual(words);
    expect(trace.out_ready[8]).toBe('1'); // Even a ready receiver cannot take D4 on its arrival edge.

    trace.out_ready[4] = '0';
    trace.in_data[5] = 'B2';
    trace.in_valid[6] = '1';
    trace.in_data[6] = 'C3';
    const delayed = buffer(trace);
    expect(highs(delayed.push)).toEqual([1, 5, 6, 8, 10]);
    expect(highs(delayed.pop)).toEqual([5, 6, 7, 10, 11]);
    expect(highs(delayed.pop).map((i) => delayed.out_data[i])).toEqual(words);
  });
});
