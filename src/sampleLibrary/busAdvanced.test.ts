import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { BUS_ADVANCED } from './busAdvanced';

interface Lane { name: string; wave: string; data?: string[] }
type Trace = Record<string, string[]>;
const strobes = 'amba/apb/write-strobes';
const flags = 'amba/apb/clear-flags';
const pipeline = 'amba/ahb/pipeline-stall';

// Decode the authored cells independently of the editor and lesson text.
function read(id: string) {
  const file = `${id.replaceAll('/', '-')}.json`;
  const text = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const source = JSON.parse(text) as { signal: (Lane | [string, ...Lane[]])[] };
  const lanes = source.signal.flatMap((item) => Array.isArray(item) ? item.slice(1) as Lane[] : [item]);
  const duration = lanes[0].wave.length;
  expect(lanes[0].wave).toMatch(/^P\.+$/);
  const trace: Trace = {};
  for (const { name, wave, data = [] } of lanes) {
    expect(trace[name]).toBeUndefined();
    expect(wave, name).toHaveLength(duration);
    let value = '';
    let label = 0;
    trace[name] = [...wave].map((cell) => {
      if (/[=2-9]/.test(cell)) value = data[label++];
      else if (cell !== '.') {
        expect('P01x').toContain(cell);
        value = cell;
      }
      expect(value, `${name}: missing value`).toBeTruthy();
      return value;
    });
    expect(label, name).toBe(data.length);
  }
  return { file, text, trace, duration };
}

// Single peripheral, successful writes only. State changes after the sampled edge.
function writes(t: Trace) {
  const events: { setup: number; end: number; address: number; data: number; strobe: number }[] = [];
  const request = ['PADDR', 'PWRITE', 'PWDATA', ...(t.PSTRB ? ['PSTRB'] : [])];
  let setup: number | undefined;
  for (let c = 0; c < t.PCLK.length; c++) {
    if (setup === undefined) {
      expect(t.PENABLE[c], 'ACCESS without SETUP').toBe('0');
      if (t.PSEL[c] === '0') continue;
      expect(t.PSEL[c]).toBe('1');
      expect(t.PWRITE[c]).toBe('1');
      expect(t.PADDR[c]).toMatch(/^0x[\dA-F]+$/);
      expect(t.PWDATA[c]).toMatch(/^0x[\dA-F]{8}$/);
      if (t.PSTRB) expect(t.PSTRB[c]).toMatch(/^0b[01]{4}$/);
      setup = c;
      continue;
    }
    expect(t.PSEL[c], 'PSEL dropped').toBe('1');
    expect(t.PENABLE[c], 'PENABLE dropped').toBe('1');
    for (const name of request) expect(t[name][c], `${name} changed`).toBe(t[name][setup]);
    if (t.PREADY[c] === '0') continue;
    expect(t.PREADY[c]).toBe('1');
    expect(t.PSLVERR[c], 'unsuccessful write').toBe('0');
    events.push({ setup, end: c, address: Number(t.PADDR[c]), data: Number(t.PWDATA[c]), strobe: Number(t.PSTRB?.[c] ?? 15) });
    setup = undefined;
  }
  expect(setup).toBeUndefined();
  return events;
}

function merge(old: number, data: number, strobe: number) {
  let result = old;
  for (let lane = 0; lane < 4; lane++) {
    if (!(strobe & (1 << lane))) continue;
    const mask = 0xff << (8 * lane);
    result = (result & ~mask) | (data & mask);
  }
  return result >>> 0;
}

function reads(t: Trace) {
  const completed: { address: string; accepted: number; end: number; data: string }[] = [];
  const waits: number[] = [];
  let pending: { address: string; accepted: number } | undefined;
  for (let c = 0; c < t.HCLK.length; c++) {
    expect(t.HRESP[c]).toBe('0');
    if (t.HREADY[c] === '0') {
      expect(pending).toBeDefined();
      waits.push(c);
      for (const lane of ['HSEL', 'HTRANS', 'HADDR', 'HWRITE', 'HSIZE', 'HBURST']) {
        expect(t[lane][c + 1], `${lane} changed during wait`).toBe(t[lane][c]);
      }
      continue;
    }
    expect(t.HREADY[c]).toBe('1');
    // Retire the older read before sampling the overlapping address.
    if (pending) {
      expect(t.HRDATA[c], 'missing read data').toMatch(/^0x[\dA-F]+$/);
      completed.push({ ...pending, end: c, data: t.HRDATA[c] });
      pending = undefined;
    }
    if (t.HTRANS[c] === 'IDLE') continue;
    expect([t.HSEL[c], t.HTRANS[c], t.HWRITE[c], t.HSIZE[c], t.HBURST[c]])
      .toEqual(['1', 'NONSEQ', '0', '32-bit', 'SINGLE']);
    pending = { address: t.HADDR[c], accepted: c };
  }
  expect(pending).toBeUndefined();
  return { completed, waits };
}

describe('advanced APB and AHB teaching traces', () => {
  it.each([[strobes, 8], [flags, 9], [pipeline, 7]] as const)('%s has editable lanes and ordered highlights', (id, order) => {
    const { trace, file, text, duration } = read(id);
    const parsed = parseSampleSource(text, file);
    if (parsed.ok === false) throw new Error(parsed.error);
    expect(parsed.diagram.config.totalSteps).toBe(duration);
    const lesson = BUS_ADVANCED[id];
    expect(lesson.order).toBe(order);
    expect(lesson.level).toBeUndefined();
    expect(lesson.protocol).toBe(id.split('/')[1].toUpperCase());
    expect(lesson.reference?.url).toMatch(/^https:\/\/documentation-service\.arm\.com\/static\/.+#page=\d+$/);
    expect(lesson.signals.map(({ name }) => name).sort()).toEqual(Object.keys(trace).sort());
    let next = 2;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(next);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.end).toBeLessThanOrEqual(duration);
      for (const signal of stage.signals) expect(trace).toHaveProperty(signal);
      next = stage.end;
    }
  });

  it('updates just the enabled bytes after the completing edge, not during the wait', () => {
    const { trace } = read(strobes);
    const events = writes(trace);
    expect(events).toEqual([{ setup: 2, end: 4, address: 0x1000, data: 0x11223344, strobe: 5 }]);
    const { end, data, strobe } = events[0];
    const result = merge(0xaabbccdd, data, strobe);
    expect(result).toBe(0xaa22cc44);
    expect(trace.REG32.map(Number)).toEqual(trace.PCLK.map((_, c) => c <= end ? 0xaabbccdd : result));
    expect(BUS_ADVANCED[strobes].stages.at(-1)?.description).toContain(trace.REG32[end + 1]);
    // Choose different disabled bytes before SETUP, not halfway through ACCESS.
    trace.PWDATA.fill('0xFF220044', 2, 5);
    expect(merge(0xaabbccdd, writes(trace)[0].data, strobe)).toBe(result);
    trace.PWDATA.fill('0x11223344', 2, 5);
    trace.PSTRB.fill('0b1010', 2, 5);
    expect(merge(0xaabbccdd, data, writes(trace)[0].strobe)).toBe(0x11bb33dd);
  });

  it('applies each W1C mask once, preserving zeros and never toggling cleared bits', () => {
    const { trace } = read(flags);
    const events = writes(trace);
    expect(events).toEqual([
      { setup: 2, end: 4, address: 0x1004, data: 5, strobe: 15 },
      { setup: 5, end: 6, address: 0x1004, data: 3, strobe: 15 },
    ]);
    let state = 0b1111;
    for (const [c, value] of trace.FLAGS.entries()) {
      expect(Number(value), `FLAGS cycle ${c}`).toBe(state);
      const event = events.find(({ end }) => end === c);
      if (event) state &= ~event.data;
    }
    expect(state).toBe(0b1000);
    expect(trace.FLAGS[5]).toBe('0b1010');
    expect(BUS_ADVANCED[flags].modelNote).toContain('not an APB rule');
    trace.PSLVERR[3] = '1'; // No response sampled while PREADY is low.
    expect(writes(trace)).toEqual(events);
    trace.PSLVERR[4] = '1';
    expect(() => writes(trace)).toThrow('unsuccessful write');
  });

  it.each([['0x0000000A', 0b0000], ['0x00000002', 0b1000], ['0x00000000', 0b1010]] as const)(
    'predicts the W1C result if the second write uses %s', (mask, expected) => {
      const { trace } = read(flags);
      trace.PWDATA.fill(mask, 5, 7);
      expect(writes(trace).reduce((state, { data }) => state & ~data, 0b1111)).toBe(expected);
    },
  );

  it.each([['PSTRB', '0b1111'], ['PWDATA', '0x00000000'], ['PWRITE', '0'], ['PADDR', '0x1004'],
    ['PSEL', '0'], ['PENABLE', '0']])('rejects a one-cycle %s glitch before APB completion', (lane, value) => {
    const { trace } = read(strobes);
    trace[lane][3] = value;
    expect(() => writes(trace)).toThrow(lane);
  });

  it('samples read data only on completion and advances the stalled address once', () => {
    const { trace } = read(pipeline);
    const result = reads(trace);
    expect(result).toEqual({ waits: [4, 5], completed: [
      { address: '0x500', accepted: 2, end: 3, data: '0xA1' },
      { address: '0x504', accepted: 3, end: 6, data: '0xB2' },
      { address: '0x508', accepted: 6, end: 7, data: '0xC3' },
    ] });
    expect(trace.HTRANS[7]).toBe('IDLE');
    trace.HRDATA[5] = '0xEE';
    expect(reads(trace)).toEqual(result);
    trace.HRDATA[6] = 'x';
    expect(() => reads(trace)).toThrow('missing read data');
  });

  it.each([['HADDR', '0x50C'], ['HSEL', '0'], ['HTRANS', 'IDLE'], ['HWRITE', '1'],
    ['HSIZE', '16-bit'], ['HBURST', 'INCR']])('rejects a %s change inside the AHB wait even if restored before acceptance', (lane, value) => {
    const { trace } = read(pipeline);
    trace[lane][5] = value;
    expect(() => reads(trace)).toThrow(`${lane} changed during wait`);
  });
});
