import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { LOGIC_EXTENSIONS } from './logicExtensions';

type Row = Record<string, string>;
const files = ['credit-recovery', 'pipeline-flush'];

// Read the same bit states and bus spans as the preview, not a second interpretation of WaveDrom.
function read(file: string): Row[] {
  const source = readFileSync(join(process.cwd(), 'public/samples', `${file}.json`), 'utf8');
  const parsed = parseSampleSource(source, `${file}.json`);
  if (parsed.ok === false) throw new Error(parsed.error);
  const { signals, config } = parsed.diagram;
  const raw = JSON.parse(source) as { signal: { name: string; wave: string; data?: string[] }[] };
  expect(raw).toMatchObject({ head: { tick: 0, text: expect.stringMatching(/\S/) }, foot: { text: expect.stringMatching(/\S/) } });
  expect(raw.signal[0]).toMatchObject({ name: 'clk', wave: expect.stringMatching(/^P\.+$/) });
  for (const { name, wave, data } of raw.signal) {
    expect(wave, name).toHaveLength(config.totalSteps);
    expect(wave.match(/[=2-9]/g) ?? [], name).toHaveLength(data?.length ?? 0);
  }
  const rows: Row[] = Array.from({ length: config.totalSteps }, () => ({}));
  for (const lane of signals) {
    if (lane.type !== 'bit' && lane.type !== 'vector') throw new Error('Expected flat digital lanes');
    expect(lane.stepGlitches?.some(Boolean)).not.toBe(true);
    expect(lane.phase ?? 0).toBe(0);
    expect(lane.period ?? 1).toBe(1);
    const values = lane.type === 'bit' ? lane.states : lane.segments.flatMap(
      ({ startStep, endStep, value }) => Array<string>(endStep - startStep).fill(value),
    );
    expect(values, lane.name).toHaveLength(rows.length);
    if (lane.type === 'bit' && lane.name !== 'clk') expect(values.join('')).toMatch(/^[01]+$/);
    rows.forEach((row, c) => { row[lane.name] = values[c]; });
  }
  expect(Object.keys(rows[0])).toEqual(raw.signal.map(({ name }) => name));
  return rows;
}

function check(row: Row, cycle: number, expected: Row) {
  for (const [name, value] of Object.entries(expected)) {
    if (row[name] !== value) throw new Error(`${name} at ${cycle}: expected ${value}, got ${row[name]}`);
  }
}

function credits(rows: Row[]) {
  let available = 1;
  let waiting: string | undefined;
  const sent: string[] = [];
  for (const [c, row] of rows.entries()) {
    if (waiting) check(row, c, { pending: '1', payload: waiting });
    const offered = row.pending === '1';
    if (offered) expect(row.payload, `offered byte at ${c}`).toMatch(/^[0-9A-F]{2}$/);
    else check(row, c, { payload: 'x' });
    const spend = offered && available > 0;
    check(row, c, { credits: String(available), send: spend ? '1' : '0', tx_data: spend ? row.payload : 'x' });
    if (spend) sent.push(`${c}:${row.tx_data}`);
    waiting = offered && !spend ? row.payload : undefined;
    // The return is applied only after deciding whether the old balance permits a send.
    if (row.credit_return === '1' && available === 1) throw new Error(`unearned return at ${c}`);
    available += Number(row.credit_return) - Number(spend);
    expect([0, 1]).toContain(available);
    check(row, c, { next_credits: String(available) });
  }
  expect(waiting).toBeUndefined();
  return { sent, available };
}

// Only issue, stall and flush drive the slots. Compare every side effect, including transient writes.
function pipeline(rows: Row[]) {
  const results: Row = { J1: '14', W2: 'DE', T3: '2A' };
  const issued = new Set<string>();
  const writes: string[] = [];
  let young = 'x';
  let old = 'x';
  let r1 = '00';
  for (const [c, row] of rows.entries()) {
    check(row, c, { young_tag: young, old_tag: old, r1 });
    const flush = row.flush === '1';
    const hold = row.stall === '1' && !flush;
    if (flush) expect(old).toBe('J1');
    if (hold || flush) check(row, c, { issue_tag: 'x' });
    if (row.issue_tag !== 'x') {
      expect(Object.keys(results)).toContain(row.issue_tag);
      expect(issued.has(row.issue_tag), `reissued ${row.issue_tag}`).toBe(false);
      issued.add(row.issue_tag);
    }
    const retire = hold ? 'x' : old;
    const write = retire !== 'x';
    check(row, c, {
      kill_tag: flush ? young : 'x', retire_tag: retire,
      write_en: write ? '1' : '0', write_data: write ? results[retire] : 'x',
    });
    if (write) {
      r1 = results[retire];
      writes.push(`${c}:${retire}=${r1}`);
    }
    if (flush) [old, young] = ['x', 'x'];
    else if (!hold) [old, young] = [young, row.issue_tag];
  }
  expect([old, young]).toEqual(['x', 'x']);
  return writes;
}

describe('Fundamentals: credit recovery and pipeline flush', () => {
  it.each(files)('%s explains every parsed signal and covers each cycle exactly once', (file) => {
    const rows = read(file);
    const lesson = LOGIC_EXTENSIONS[`general/${file}`];
    expect(lesson).toMatchObject({ protocol: 'Fundamentals', order: files.indexOf(file) + 6 });
    expect(lesson.reference?.url).toMatch(/^https:\/\//);
    expect(lesson.signals.map(({ name }) => name)).toEqual(Object.keys(rows[0]));
    expect(lesson.stages.length).toBeGreaterThanOrEqual(4);
    let start = 0;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(start);
      expect(stage.end).toBeGreaterThan(start);
      expect(stage.signals.length).toBeGreaterThan(0);
      for (const name of stage.signals) expect(rows[0]).toHaveProperty(name);
      start = stage.end;
    }
    expect(start).toBe(rows.length);
  });

  it('spends on A0 and A5 once each, then allows the exercise byte only on edge 8', () => {
    const rows = read(files[0]);
    expect(credits(rows)).toEqual({ sent: ['1:A0', '5:A5'], available: 1 });
    expect(rows.flatMap((row, c) => row.credit_return === '1' ? [c] : [])).toEqual([4, 7]);
    expect(rows.slice(2, 6).map((r) => r.payload)).toEqual(['A5', 'A5', 'A5', 'A5']);
    for (const c of [6, 7, 8]) Object.assign(rows[c], { pending: '1', payload: 'B7' });
    Object.assign(rows[8], { send: '1', tx_data: 'B7', next_credits: '0' });
    expect(credits(rows)).toEqual({ sent: ['1:A0', '5:A5', '8:B7'], available: 0 });
  });

  it.each([
    [1, { tx_data: 'x' }, 'tx_data at 1'],
    [3, { payload: 'A6' }, 'payload at 3'],
    [4, { send: '1', tx_data: 'A5', next_credits: '0' }, 'send at 4'],
    [4, { next_credits: '0' }, 'next_credits at 4'],
    [5, { credits: '0' }, 'credits at 5'],
    [5, { tx_data: 'x' }, 'tx_data at 5'],
    [6, { send: '1', tx_data: 'A5' }, 'send at 6'],
    [8, { credit_return: '1' }, 'unearned return at 8'],
  ] as const)('rejects invalid credit behavior: %i %j', (cycle, patch, reason) => {
    const rows = read(files[0]);
    Object.assign(rows[cycle], patch);
    expect(() => credits(rows)).toThrow(reason);
  });

  it('kills only W2, and removing the second stall advances only the target write', () => {
    const rows = read(files[1]);
    expect(pipeline(rows)).toEqual(['3:J1=14', '7:T3=2A']);
    expect(rows[2]).toMatchObject({ stall: '1', flush: '0', young_tag: 'W2', old_tag: 'J1' });
    expect(rows[3]).toMatchObject({ stall: '1', flush: '1', kill_tag: 'W2', retire_tag: 'J1' });
    rows[5].stall = '0';
    rows[6] = { ...rows[7] };
    rows[7] = { ...rows[8] };
    expect(pipeline(rows)).toEqual(['3:J1=14', '6:T3=2A']);
  });

  it.each([
    [2, { kill_tag: 'W2' }, 'kill_tag at 2'],
    [3, { young_tag: 'x' }, 'young_tag at 3'],
    [3, { retire_tag: 'x', write_en: '0' }, 'retire_tag at 3'],
    [3, { write_data: 'DE' }, 'write_data at 3'],
    [4, { old_tag: 'W2' }, 'old_tag at 4'],
    [5, { retire_tag: 'W2', write_en: '1', write_data: 'DE' }, 'retire_tag at 5'],
    [6, { write_en: '1', write_data: 'DE' }, 'write_en at 6'],
    [7, { r1: 'DE' }, 'r1 at 7'],
  ] as const)('rejects invalid pipeline behavior: %i %j', (cycle, patch, reason) => {
    const rows = read(files[1]);
    Object.assign(rows[cycle], patch);
    expect(() => pipeline(rows)).toThrow(reason);
  });
});
