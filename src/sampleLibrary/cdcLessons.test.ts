import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { CDC_LESSONS } from './cdcLessons';

type Trace = Record<string, string[]>;
const slugs = ['reset-release', 'pulse-loss'];

function readTrace(slug: string): Trace {
  const file = `cdc-${slug}.json`;
  const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const parsed = parseSampleSource(source, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  expect(parsed.diagram.config.totalSteps).toBe(20);
  const trace: Trace = {};
  for (const lane of parsed.diagram.signals) {
    if (lane.type !== 'bit') throw new Error('Expected a flat binary trace');
    expect(lane.states.join(''), lane.name).toMatch(/^[01]{20}$/);
    expect(lane.stepGlitches?.some(Boolean)).not.toBe(true);
    expect(lane.phase ?? 0).toBe(0);
    expect(lane.period ?? 1).toBe(1);
    trace[lane.name] = lane.states;
  }
  return trace;
}

const transitions = (lane: string[], to: string) => lane.flatMap((value, step) =>
  step > 0 && value === to && lane[step - 1] !== to ? [step] : []);

// Reconstruct the post-edge state from the external stimulus only. Each register
// samples the previous step, even on the edge that releases the local reset.
function resetModel({ dst_clk, async_rst_n }: Trace) {
  const rises = transitions(dst_clk, '1');
  const result: Trace = { release_q: [], local_rst_n: [], started: [] };
  let first = '1';
  let local = '1';
  let started = '1';
  for (const [step, reset] of async_rst_n.entries()) {
    if (reset === '0') first = local = started = '0';
    else if (rises.includes(step)) [first, local, started] = ['1', first, local];
    result.release_q.push(first);
    result.local_rst_n.push(local);
    result.started.push(started);
  }
  return result;
}

function pulseModel({ dst_clk, src_pulse }: Trace) {
  const rises = transitions(dst_clk, '1');
  const samples = ['0', '0'];
  const result: Trace = { sample_q: [], dst_level: [] };
  for (let step = 0; step < dst_clk.length; step++) {
    if (rises.includes(step)) {
      expect(src_pulse[step], `input stable across rise at ${step}`).toBe(src_pulse[step - 1]);
      samples.push(src_pulse[step - 1]);
    }
    result.sample_q.push(samples[samples.length - 1]);
    result.dst_level.push(samples[samples.length - 2]);
  }
  return result;
}

describe('CDC observation steps', () => {
  it.each(slugs)('%s covers the decoded lanes and every step in order', (slug) => {
    const trace = readTrace(slug);
    const lesson = CDC_LESSONS[`cdc/${slug}`];
    expect(lesson).toMatchObject({ protocol: 'CDC', order: slugs.indexOf(slug) + 1, timeUnit: 'step' });
    expect(lesson.signals.map(({ name }) => name)).toEqual(Object.keys(trace));
    expect(lesson.reference?.url).toMatch(/^https:\/\//);
    let next = 0;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(next);
      expect(stage.end).toBeGreaterThan(stage.start);
      for (const name of stage.signals) expect(trace).toHaveProperty(name);
      next = stage.end;
    }
    expect(next).toBe(trace.dst_clk.length);
  });

  it('clears while stopped, then releases and starts on distinct rising edges', () => {
    const trace = readTrace('reset-release');
    expect(transitions(trace.dst_clk, '1')).toEqual([1, 10, 14, 18]);
    expect(trace.dst_clk.slice(3, 10).join('')).toBe('0000000');
    expect(transitions(trace.async_rst_n, '1')).toEqual([7]);
    for (const name of ['async_rst_n', 'release_q', 'local_rst_n', 'started']) {
      expect(transitions(trace[name], '0')).toEqual([4]);
    }
    expect(trace).toMatchObject(resetModel(trace));
    expect(transitions(trace.release_q, '1')).toEqual([10]);
    expect(transitions(trace.local_rst_n, '1')).toEqual([14]);
    expect(transitions(trace.started, '1')).toEqual([18]);

    // A consumer using the newly released reset at 14 would start one edge early.
    expect({ ...trace, started: trace.local_rst_n }).not.toMatchObject(resetModel(trace));
    const interrupted = resetModel({ ...trace, async_rst_n: trace.async_rst_n.with(12, '0') });
    expect(transitions(interrupted.release_q, '1')).toEqual([10, 14]);
    expect(transitions(interrupted.local_rst_n, '1')).toEqual([18]);
    expect(transitions(interrupted.started, '1')).toEqual([]);
  });

  it('distinguishes equal pulses by phase and propagates the previous sample only', () => {
    const trace = readTrace('pulse-loss');
    const rises = transitions(trace.dst_clk, '1');
    expect(rises).toEqual([2, 6, 10, 14, 18]);
    expect(transitions(trace.src_pulse, '1')).toEqual([3, 9]);
    expect(transitions(trace.src_pulse, '0')).toEqual([5, 11]);
    expect(rises.map((edge) => trace.src_pulse[edge - 1])).toEqual(['0', '0', '1', '0', '0']);
    expect(trace).toMatchObject(pulseModel(trace));
    expect(transitions(trace.sample_q, '1')).toEqual([10]);
    expect(transitions(trace.sample_q, '0')).toEqual([14]);
    expect(transitions(trace.dst_level, '1')).toEqual([14]);
    expect(transitions(trace.dst_level, '0')).toEqual([18]);
    expect({ ...trace, dst_level: trace.sample_q }).not.toMatchObject(pulseModel(trace));

    // Erasing the first pulse is invisible. Moving it across edge 6 merges the two highs.
    const erased = trace.src_pulse.slice().fill('0', 3, 5);
    expect(trace).toMatchObject(pulseModel({ ...trace, src_pulse: erased }));
    const merged = pulseModel({ ...trace, src_pulse: erased.slice().fill('1', 5, 7) });
    expect(transitions(merged.sample_q, '1')).toEqual([6]);
    expect(transitions(merged.sample_q, '0')).toEqual([14]);
    expect(transitions(merged.dst_level, '1')).toEqual([10]);
    expect(transitions(merged.dst_level, '0')).toEqual([18]);
  });
});
