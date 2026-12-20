import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { SERIAL_LESSONS } from './serialLessons';

type Trace = Record<string, string[]>;
const slugs = ['clock-stretch', 'arbitration'];

function readTrace(slug: string): Trace {
  const file = `serial-${slug}.json`;
  const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const parsed = parseSampleSource(source, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const { signals, config } = parsed.diagram;
  const trace: Trace = {};
  for (const lane of signals) {
    if (lane.type !== 'bit') throw new Error('Expected binary levels and pull-down enables');
    expect(lane.states).toHaveLength(config.totalSteps);
    expect(lane.states.join('')).toMatch(/^[01]+$/);
    expect(lane.stepGlitches?.some(Boolean)).not.toBe(true);
    expect(lane.phase ?? 0).toBe(0);
    expect(lane.period ?? 1).toBe(1);
    trace[lane.name] = lane.states;
  }
  expect(Object.keys(trace)).toHaveLength(signals.length);
  return trace;
}

const edges = (lane: string[], to: string) => lane.flatMap((value, step) =>
  step && value === to && lane[step - 1] !== to ? [step] : []);

// A 1 on either enable sinks the wire. The leading ACK high and idle high
// are not rising edges and must not be counted as new data bits.
function checkBus(trace: Trace, drivers: string[], start?: number) {
  const { SCL, SDA } = trace;
  for (const step of SCL.keys()) {
    for (const wire of ['SCL', 'SDA']) {
      const low = drivers.some((name) => trace[`${name}_${wire}_low`][step] === '1');
      expect(trace[wire][step], `${wire} resolution at ${step}`).toBe(low ? '0' : '1');
    }
    if (step === start) {
      expect(SCL.slice(step - 1, step + 1).join('')).toBe('11');
      expect(SDA.slice(step - 1, step + 1).join('')).toBe('10');
    } else if (step && SCL[step] === '1') {
      expect(SDA[step], `SDA stable at ${step}`).toBe(SDA[step - 1]);
    }
  }
  return edges(SCL, '1');
}

function checkStretch(trace: Trace) {
  const rises = checkBus(trace, ['C', 'T']);
  const releases = edges(trace.C_SCL_low, '0');
  expect(trace.C_SDA_low.slice(0, rises[0] + 3)).not.toContain('1');
  expect(trace.T_SDA_low.slice(0, 3).join('')).toBe('111');
  expect(trace.T_SDA_low.slice(3)).not.toContain('1');
  expect(edges(trace.T_SDA_low, '0')).toEqual([3]);
  expect(edges(trace.T_SCL_low, '1')).toEqual([3]);
  expect(edges(trace.T_SCL_low, '0')).toEqual([rises[0]]);
  expect(releases).toEqual([4, rises[1]]);
  expect(edges(trace.SCL, '0')).toEqual([2, rises[0] + 2, rises[1] + 2]);
  expect(edges(trace.C_SDA_low, '1')).toEqual([rises[0] + 3]);
  expect(rises.map((step) => trace.SDA[step])).toEqual(['1', '0']);
  return { rises, wait: rises[0] - releases[0] };
}

function checkArbitration(trace: Trace, addressB = 0x50) {
  const rises = checkBus(trace, ['A', 'B'], 1);
  expect(rises).toEqual([4, 8, 12, 16]);
  expect(edges(trace.SCL, '0')).toEqual([2, 6, 10, 14, 18]);
  const addresses = { A: 0x48, B: addressB };
  const controllers = ['A', 'B'] as const;
  const lost = new Map<string, number>();
  for (const step of trace.SCL.keys()) {
    for (const name of controllers) {
      const data = trace[`${name}_SDA_low`][step];
      const clock = trace[`${name}_SCL_low`][step];
      if (lost.has(name)) {
        expect(data, `${name} releases SDA after loss`).toBe('0');
        // This example opts out of the permitted extra clocks.
        expect(clock, `${name} stops clocking after loss`).toBe('0');
        continue;
      }
      expect(clock).toBe(trace.SCL[step] === '0' ? '1' : '0');
      if (step < 3) {
        expect(data).toBe(step === 0 ? '0' : '1');
        continue;
      }
      // Each address bit is prepared one step before its high interval.
      const bit = 6 - Math.floor((step - 3) / 4);
      const sendOne = (addresses[name] & (1 << bit)) !== 0;
      expect(data, `${name} drives address bit ${bit}`).toBe(sendOne ? '0' : '1');
      if (rises.includes(step) && sendOne && trace.SDA[step] === '0') lost.set(name, step);
    }
    expect(trace.B_lost[step], `B loss flag at ${step}`).toBe(lost.has('B') ? '1' : '0');
  }
  return { prefix: rises.map((step) => trace.SDA[step]).join(''), losses: [...lost] };
}

describe('I²C observation steps', () => {
  it.each(slugs)('%s annotates every decoded lane and step in order', (slug) => {
    const trace = readTrace(slug);
    const lesson = SERIAL_LESSONS[`serial/${slug}`];
    expect(lesson).toMatchObject({ protocol: 'Serial', order: slugs.indexOf(slug) + 1, timeUnit: 'step' });
    expect(lesson.signals.map(({ name }) => name)).toEqual(Object.keys(trace));
    const page = slug === 'clock-stretch' ? 12 : 11;
    expect(lesson.reference?.url).toBe(`https://www.nxp.com/docs/en/user-guide/UM10204.pdf#page=${page}`);
    expect(lesson.stages.length).toBeGreaterThanOrEqual(3);
    let next = 0;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(next);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.signals).toContain('SCL');
      for (const name of stage.signals) expect(trace).toHaveProperty(name);
      next = stage.end;
    }
    expect(next).toBe(trace.SCL.length);
  });

  it('waits for actual SCL high and preserves both high phases in the longer-stretch exercise', () => {
    const trace = readTrace('clock-stretch');
    expect(checkStretch(trace)).toEqual({ rises: [8, 12], wait: 4 });
    const longer = Object.fromEntries(Object.entries(trace).map(([name, lane]) =>
      [name, [...lane.slice(0, 8), lane[7], lane[7], ...lane.slice(8)]]));
    expect(checkStretch(longer)).toEqual({ rises: [10, 14], wait: 6 });
  });

  it('rejects a clock that follows the controller alone and a data change during high', () => {
    const trace = readTrace('clock-stretch');
    const premature = trace.SCL.slice().fill('1', 4, 8);
    expect(() => checkStretch({ ...trace, SCL: premature })).toThrow(/SCL resolution at 4/);
    const unstable = { ...trace, C_SDA_low: trace.C_SDA_low.with(9, '1'), SDA: trace.SDA.with(9, '0') };
    expect(() => checkStretch(unstable)).toThrow(/SDA stable at 9/);
  });

  it('compares only on observed highs and leaves the next bit to A', () => {
    const trace = readTrace('arbitration');
    expect(checkArbitration(trace)).toEqual({ prefix: '1001', losses: [['B', 12]] });
    const early = { ...trace, B_lost: trace.B_lost.with(11, '1') };
    expect(() => checkArbitration(early)).toThrow(/B loss flag at 11/);
    // Electrically consistent, but the loser illegally sends its next zero.
    const intruder = { ...trace, B_SDA_low: trace.B_SDA_low.slice().fill('1', 15), SDA: trace.SDA.slice().fill('0', 15) };
    expect(() => checkArbitration(intruder)).toThrow(/B releases SDA after loss/);
  });

  it('reverses the loser one bit later for the 0x40 exercise', () => {
    const trace = readTrace('arbitration');
    const alternate = {
      ...trace,
      B_lost: trace.B_lost.map(() => '0'),
      B_SDA_low: trace.B_SDA_low.slice().fill('1', 11),
      B_SCL_low: trace.A_SCL_low,
      A_SCL_low: trace.A_SCL_low.slice().fill('0', 16),
      A_SDA_low: trace.A_SDA_low.slice().fill('0', 15),
      SDA: trace.SDA.slice().fill('0', 15),
    };
    expect(checkArbitration(alternate, 0x40)).toEqual({ prefix: '1000', losses: [['A', 16]] });
  });
});
