import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { POWER_LESSONS } from './powerLessons';

type Trace = Record<string, string[]>;

function decode(slug: string): Trace {
  const file = `power-${slug}.json`;
  const parsed = parseSampleSource(readFileSync(`public/samples/${file}`, 'utf8'), file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const { config, signals } = parsed.diagram;
  expect(config.totalSteps).toBe(12);
  const trace: Trace = {};
  for (const lane of signals) {
    if (lane.type !== 'bit' && lane.type !== 'vector') throw new Error('Expected flat digital lanes');
    expect(lane.period ?? 1).toBe(1);
    expect(lane.phase ?? 0).toBe(0);
    trace[lane.name] = lane.type === 'bit' ? lane.states : lane.segments.flatMap(
      ({ value, startStep, endStep }) => Array<string>(endStep - startStep).fill(value),
    );
    expect(trace[lane.name], lane.name).toHaveLength(config.totalSteps);
  }
  return trace;
}

function receiver({ pwr_en, pwr_good, src_ready, isolate, raw_irq }: Trace) {
  const qualified = (i: number) => [pwr_en, pwr_good, src_ready].every((lane) => lane[i] === '1');
  return isolate.map((clamped, i) => {
    if (pwr_en[i] === '0' && pwr_en[i - 1] === '1' && isolate[i - 1] !== '1') {
      throw new Error(`Late clamp at ${i}`);
    }
    if (clamped === '1') return '0';
    if (!qualified(i) || (isolate[i - 1] === '1' && !qualified(i - 1)) || raw_irq[i] === 'x') {
      throw new Error(`Unqualified connection at ${i}`);
    }
    return raw_irq[i];
  });
}

// Rebuild both registers from their initial contents and the control lanes alone.
function replay({ pwr_good, run, save, restore, mode, backup }: Trace) {
  const live = [mode[0]];
  const saved = [backup[0]];
  for (let i = 0; i < pwr_good.length; i++) {
    const copying = save[i] === '1' || restore[i] === '1';
    if (copying && (save[i] === restore[i] || pwr_good[i] !== '1' || pwr_good[i + 1] !== '1'
      || run[i] !== '0' || run[i + 1] !== '0')) throw new Error(`Unsafe copy at ${i}`);
    if (run[i] === '1' && pwr_good[i] !== '1') throw new Error(`Unpowered run at ${i}`);
    if (i + 1 === pwr_good.length) break;
    saved.push(save[i] === '1' ? live[i] : saved[i]);
    if (pwr_good[i + 1] === '0') live.push('x');
    else if (pwr_good[i] === '0') live.push('0');
    else live.push(restore[i] === '1' ? saved[i] : live[i]);
  }
  return { mode: live, backup: saved };
}

describe('Power sequencing', () => {
  it.each(['isolation', 'retention'])('maps every %s step and lane to the lesson', (slug) => {
    const trace = decode(slug);
    const notes = POWER_LESSONS[`power/${slug}`];
    expect(notes).toMatchObject({ protocol: 'Power', timeUnit: 'step', order: slug === 'isolation' ? 1 : 2 });
    expect(notes.signals.map(({ name }) => name)).toEqual(Object.keys(trace));
    expect(notes.stages.length).toBeGreaterThanOrEqual(3);
    let next = 0;
    for (const { start, end, signals } of notes.stages) {
      expect(start).toBe(next);
      expect(end).toBeGreaterThan(start);
      for (const name of signals) expect(trace).toHaveProperty(name);
      next = end;
    }
    expect(next).toBe(trace.pwr_good.length);
  });

  it('clamps before shutdown and waits beyond both the supply indication and a plausible high', () => {
    const trace = decode('isolation');
    expect(trace.pwr_en.join('')).toBe('111000111111');
    expect(trace.pwr_good.join('')).toBe('111100011111');
    expect(trace.src_ready.join('')).toBe('111000000111');
    expect(trace.raw_irq.join('')).toBe('111xxxxx1110');
    expect(trace.aon_irq).toEqual(receiver(trace));
    expect(trace.aon_irq.join('')).toBe('110000000010');
  });

  it('rejects a simultaneous shutdown and clamp, leakage, and premature release', () => {
    const trace = decode('isolation');
    trace.isolate[2] = '0';
    expect(() => receiver(trace)).toThrow('Late clamp at 3');
    trace.isolate[2] = '1';
    for (const i of [4, 7, 8, 9]) {
      trace.isolate[i] = '0';
      expect(() => receiver(trace)).toThrow(`Unqualified connection at ${i}`);
      trace.isolate[i] = '1';
    }
    trace.aon_irq[5] = 'x';
    expect(trace.aon_irq).not.toEqual(receiver(trace));
  });

  it('does not replay a high that ended before delayed release', () => {
    const trace = decode('isolation');
    trace.src_ready[9] = '0';
    expect(() => receiver(trace)).toThrow('Unqualified connection at 10');
    trace.isolate[10] = '1';
    expect(receiver(trace).slice(9)).toEqual(['0', '0', '0']);
  });

  it('saves the non-default mode before loss and restores it before use', () => {
    const trace = decode('retention');
    expect(trace.run.join('')).toBe('110000000011');
    expect(trace.save.join('')).toBe('001000000000');
    expect(trace.restore.join('')).toBe('000000001000');
    expect(trace).toMatchObject(replay(trace));
    expect(trace.mode.join('')).toBe('5555xxx00555');
    expect(trace.backup.join('')).toBe('222555555555');
  });

  it.each([['save', 2, '2', '2'], ['restore', 8, '0', '5']] as const)(
    'diagnoses a missing %s from the first resumed pair', (control, step, mode, backup) => {
      const trace = decode('retention');
      trace[control][step] = '0';
      const result = replay(trace);
      expect([result.mode[10], result.backup[10]]).toEqual([mode, backup]);
      expect(result.mode[10]).not.toBe(trace.mode[1]);
    },
  );

  it('rejects power loss during save, an unpowered restore and use before restore completes', () => {
    const trace = decode('retention');
    trace.pwr_good[3] = '0';
    expect(() => replay(trace)).toThrow('Unsafe copy at 2');
    trace.pwr_good[3] = '1';
    trace.restore[6] = '1';
    expect(() => replay(trace)).toThrow('Unsafe copy at 6');
    trace.restore[6] = '0';
    trace.run[9] = '1';
    expect(() => replay(trace)).toThrow('Unsafe copy at 8');
  });
});
