import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { SAMPLING_EXTENSIONS } from './samplingExtensions';

const serial = 'serial/repeated-start';
const cdc = 'cdc/pulse-stretch';
type Trace = Record<string, string[]>;

function readTrace(id: string): Trace {
  const file = `${id.replace('/', '-')}.json`;
  const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const parsed = parseSampleSource(source, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const { signals, config } = parsed.diagram;
  expect(config.head?.tick).toBe(0);
  expect(config.head?.text).toBeTruthy();
  expect(config.foot?.text).toBeTruthy();
  const trace: Trace = {};
  for (const lane of signals) {
    if (lane.type === 'vector' && id === serial) {
      trace[lane.name] = lane.segments.map(({ startStep, endStep, value }, i) => {
        expect([startStep, endStep]).toEqual([i, i + 1]);
        return value;
      });
    } else if (lane.type === 'bit' && id !== serial) {
      expect(lane.states.join('')).toMatch(/^[01]+$/);
      expect(lane.stepGlitches?.some(Boolean)).not.toBe(true);
      trace[lane.name] = lane.states;
    } else throw new Error(`Unexpected lane in ${file}`);
    expect(lane.phase ?? 0).toBe(0);
    expect(lane.period ?? 1).toBe(1);
    expect(trace[lane.name]).toHaveLength(config.totalSteps);
  }
  expect(Object.keys(trace)).toHaveLength(signals.length);
  return trace;
}

function positions() {
  const trace = readTrace(serial);
  return trace.Field.map((field, i) => ({ field, owner: trace['SDA owner'][i], scl: trace.SCL[i], sda: trace.SDA[i] }));
}

// Replay one pointer write and a variable-length read. The receiver of each
// byte owns clock nine, even when the sender is addressing a target for read.
function combinedRead(bus: ReturnType<typeof positions>) {
  let i = 0;
  let clocks = 0;
  function condition(field: 'START' | 'Sr' | 'STOP') {
    expect(bus[i], `condition ${field} at ${i}`).toEqual({ field, owner: 'Ctrl', scl: 'high', sda: field === 'STOP' ? '0→1' : '1→0' });
    i++;
  }
  function byte(field: 'Addr W' | 'Ptr' | 'Addr R' | 'Data') {
    const sender = field === 'Data' ? 'Tgt' : 'Ctrl';
    const receiver = sender === 'Ctrl' ? 'Tgt' : 'Ctrl';
    const last = field === 'Data' && bus[i + 2]?.field === 'STOP';
    const value = bus[i];
    expect(value, `byte at ${i}`).toMatchObject({ field, owner: sender, scl: '8 clk' });
    expect(value.sda).toMatch(/^0x[\dA-F]{2}$/);
    expect(bus[i + 1], `response at ${i + 1}`).toEqual({
      field: last ? 'NACK' : 'ACK', owner: receiver, scl: '9th', sda: last ? '1' : '0',
    });
    i += 2;
    clocks += 9;
    return Number(value.sda);
  }
  condition('START');
  const write = byte('Addr W');
  expect(write & 1, 'write direction').toBe(0);
  const pointer = byte('Ptr');
  condition('Sr');
  expect(byte('Addr R'), 'same address with read direction').toBe(write | 1);
  const data = [byte('Data')];
  while (bus[i]?.field === 'Data') data.push(byte('Data'));
  condition('STOP');
  expect(i).toBe(bus.length);
  return { address: write >> 1, pointer, data, clocks };
}

const edges = (lane: string[], level: string) => lane.flatMap((value, i) =>
  i && value === level && value !== lane[i - 1] ? [i] : []);

// Compute both post-edge values from pre-edge state, holding between rises.
function replay(clock: string[], input: string[]) {
  let first = '0';
  let second = '0';
  const q: string[] = [];
  const dst: string[] = [];
  for (const [i, level] of clock.entries()) {
    if (level === '1' && clock[i - 1] === '0') {
      expect(input[i], `stable at ${i}`).toBe(input[i - 1]);
      [first, second] = [input[i - 1], first];
    }
    q.push(first);
    dst.push(second);
  }
  return { q, dst };
}

function checkChains(t: Trace) {
  expect({ q: t.narrow_q, dst: t.narrow_dst }, 'narrow chain').toEqual(replay(t.dst_clk, t.narrow));
  expect({ q: t.stretch_q, dst: t.stretch_dst }, 'stretched chain').toEqual(replay(t.dst_clk, t.stretched));
}

describe('sampling extensions', () => {
  it.each([[serial, 'Serial', 'position', 11], [cdc, 'CDC', 'step', 20]] as const)('%s covers every lane and column', (id, protocol, timeUnit, count) => {
    const trace = readTrace(id);
    const lesson = SAMPLING_EXTENSIONS[id];
    expect(lesson).toMatchObject({ protocol, order: 3, timeUnit });
    expect(lesson.signals.map(({ name }) => name)).toEqual(Object.keys(trace));
    expect(lesson.reference?.url).toMatch(/^https:\/\//);
    expect(lesson.stages.length).toBeGreaterThanOrEqual(4);
    let next = 0;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(next);
      expect(stage.end).toBeGreaterThan(stage.start);
      for (const name of stage.signals) expect(trace).toHaveProperty(name);
      next = stage.end;
    }
    expect(next).toBe(count);
    expect(Object.values(trace)[0]).toHaveLength(count);
  });

  it('returns one byte, then extends the read with a controller ACK for the exercise', () => {
    const bus = positions();
    const result = combinedRead(bus);
    expect(result).toEqual({ address: 0x48, pointer: 0x2a, data: [0xb6], clocks: 36 });
    const longer = [...bus.slice(0, 9), { ...bus[9], field: 'ACK', sda: '0' }, { ...bus[8], sda: '0x3C' }, ...bus.slice(9)];
    expect(combinedRead(longer)).toEqual({ ...result, data: [0xb6, 0x3c], clocks: 45 });
    expect(() => combinedRead(longer.with(9, bus[9]))).toThrow(/response at 9/);
  });

  it('rejects a STOP between addresses, wrong address or direction, and wrong ninth-clock decisions', () => {
    const bus = positions();
    expect(() => combinedRead(bus.with(5, bus[10]))).toThrow(/condition Sr/);
    for (const sda of ['0x90', '0x93']) {
      expect(() => combinedRead(bus.with(6, { ...bus[6], sda }))).toThrow(/same address with read direction/);
    }
    for (const i of [2, 4, 7, 9]) {
      const owner = i === 9 ? 'Tgt' : 'Ctrl';
      expect(() => combinedRead(bus.with(i, { ...bus[i], owner }))).toThrow(/response at/);
    }
    expect(() => combinedRead(bus.with(9, { ...bus[9], sda: '0' }))).toThrow(/response at 9/);
    expect(() => combinedRead(bus.with(10, { ...bus[10], scl: 'low' }))).toThrow(/condition STOP/);
  });

  it('keeps the pulse-loss launch and clock fixed and changes only the hold time', () => {
    const t = readTrace(cdc);
    const prior = readTrace('cdc/pulse-loss');
    expect(t.dst_clk).toEqual(prior.dst_clk);
    expect(t.narrow.slice(0, 9)).toEqual(prior.src_pulse.slice(0, 9));
    expect(edges(t.dst_clk, '1')).toEqual([2, 6, 10, 14, 18]);
    for (const lane of [t.narrow, t.stretched]) expect(edges(lane, '1')).toEqual([3]);
    expect(edges(t.narrow, '0')).toEqual([5]);
    expect(edges(t.stretched, '0')).toEqual([11]);
    checkChains(t);
    expect(t.narrow_dst).not.toContain('1');
    expect(edges(t.stretch_q, '1')).toEqual([6]);
    expect(edges(t.stretch_q, '0')).toEqual([14]);
    expect(edges(t.stretch_dst, '1')).toEqual([10]);
    expect(edges(t.stretch_dst, '0')).toEqual([18]);
    expect(() => checkChains({ ...t, stretch_dst: t.stretch_q })).toThrow(/stretched chain/);
    expect(() => checkChains({ ...t, narrow_q: t.narrow })).toThrow(/narrow chain/);
    expect(() => checkChains({ ...t, stretched: t.stretched.with(6, '0') })).toThrow(/stable at 6/);
  });

  it('loses sampling opportunities during the clock pause and merges highs without a sampled low', () => {
    const t = readTrace(cdc);
    const restart = (at: number) => replay(t.dst_clk.slice().fill('0', 4, at), t.stretched);
    expect(edges(restart(10).q, '1')).toEqual([10]);
    expect(edges(restart(10).dst, '1')).toEqual([14]);
    expect(edges(restart(10).dst, '0')).toEqual([18]);
    expect(restart(14).dst).not.toContain('1');
    const split = t.stretched.slice().fill('0', 7, 9);
    expect(edges(split, '1')).toEqual([3, 9]);
    expect(replay(t.dst_clk, split)).toEqual({ q: t.stretch_q, dst: t.stretch_dst });
  });
});
