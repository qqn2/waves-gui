import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { PACKET_EXTENSIONS } from './packetExtensions';

const split = 'pcie/split-completion';
const gap = 'networking/interpacket-gap';
type Column = Record<string, string>;

function decode(id: string) {
  const file = `${id.replace('/', '-')}.json`;
  const parsed = parseSampleSource(readFileSync(`public/samples/${file}`, 'utf8'), file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const { config, signals } = parsed.diagram;
  const columns = Array.from({ length: config.totalSteps }, (): Column => ({}));
  for (const lane of signals) {
    if (lane.type !== 'bit' && lane.type !== 'vector') throw new Error('Expected flat digital lanes');
    expect(lane.period ?? 1).toBe(1);
    expect(lane.phase ?? 0).toBe(0);
    expect(lane.stepGlitches?.some(Boolean)).not.toBe(true);
    if (lane.type === 'bit') {
      expect(lane.states).toHaveLength(columns.length);
      lane.states.forEach((state, i) => { columns[i][lane.name] = state; });
    } else {
      for (const { startStep, endStep, value } of lane.segments) {
        for (let i = startStep; i < endStep; i++) {
          expect(columns[i][lane.name]).toBeUndefined();
          columns[i][lane.name] = value;
        }
      }
    }
  }
  return columns;
}

// Replay one fully enabled, aligned read. Only packet fields drive the cursor;
// the buffer offset, remaining count and tag reservation are observations to check.
function assemble([request, ...rest]: Column[]) {
  expect([request.Event, request.TLP, request.Status, request['Byte Count'], request['Lower Addr'], request['Dest offset']])
    .toEqual(['Send', 'MRd', 'x', 'x', 'x', 'x']);
  const base = Number(request.Address);
  const size = Number(request['Length (DW)']) * 4;
  const key = (p: Column) => `${p['Requester ID']}/${p.Tag}`;
  expect([key(request), base, size]).toEqual(['0x0300/0x17', 0x4000, 256]);
  expect(base % 128).toBe(0);
  expect(base % 4096 + size).toBeLessThanOrEqual(4096);
  let cursor = 0;
  const ranges: number[][] = [];
  function checkState(p: Column) {
    expect(p['Bytes left'], 'remaining bytes').toBe(String(size - cursor));
    expect(p['Tag busy'], 'tag reservation').toBe(cursor < size ? '1' : '0');
  }
  checkState(request);
  for (const p of rest) {
    if (p.Event === 'Check') {
      for (const field of ['TLP', 'Requester ID', 'Tag', 'Address', 'Length (DW)', 'Status', 'Byte Count', 'Lower Addr', 'Dest offset']) {
        expect(p[field], `local check has ${field}`).toBe('x');
      }
    } else {
      if (cursor === size) throw new Error('reply after retirement');
      expect([p.Event, p.TLP, p.Address, p.Status], 'successful CplD').toEqual(['Receive', 'CplD', 'x', 'SC']);
      expect(key(p), 'unmatched reply').toBe(key(request));
      const bytes = Number(p['Length (DW)']) * 4;
      expect(bytes, 'positive payload').toBeGreaterThan(0);
      expect(bytes, 'MPS or overrun').toBeLessThanOrEqual(Math.min(128, size - cursor));
      expect(Number(p['Byte Count']), 'inclusive Byte Count').toBe(size - cursor);
      expect(Number(p['Lower Addr']), 'low seven bits').toBe((base + cursor) & 0x7f);
      expect(Number(p['Dest offset']), 'buffer position').toBe(cursor);
      ranges.push([base + cursor, base + cursor + bytes - 1]);
      cursor += bytes;
      if (cursor < size) expect((base + cursor) % 128, 'split boundary').toBe(0);
    }
    checkState(p);
  }
  if (cursor !== size) throw new Error('incomplete read');
  return ranges;
}

// Find the gap from control pins, not from Phase, Idle count or the data value.
function measure(cycles: Column[]) {
  for (const c of cycles) {
    expect(c.GTX_CLK).toBe('P');
    expect(c.TX_ER, 'transmit error').toBe('0');
    expect(c.TX_EN).toMatch(/^[01]$/);
  }
  const firstIdle = cycles.findIndex(c => c.TX_EN === '0');
  const firstPre = cycles.findIndex((c, i) => i > firstIdle && c.TX_EN === '1');
  const idle = firstPre - firstIdle;
  if (idle < 12) throw new Error(`short gap: ${idle * 8} bit times`);
  const fcs = cycles.slice(0, firstIdle);
  expect(fcs.map(c => c['TXD[7:0]']), 'FCS').toEqual(['ED', '4A', 'B3', '98']);
  const next = cycles.slice(firstPre);
  expect(next.map(c => c['TXD[7:0]']), 'preamble and SFD').toEqual([...Array(7).fill('55'), 'D5']);
  expect(next.every(c => c.TX_EN === '1'), 'active preamble').toBe(true);
  for (const [i, c] of cycles.entries()) {
    const phase = i < firstIdle ? 'FCS' : i < firstPre ? 'Idle' : i < firstPre + 7 ? 'Preamble' : 'SFD';
    expect(c.Phase, 'phase annotation').toBe(phase);
    expect(c['Idle count'], 'idle annotation').toBe(phase === 'Idle' ? String(i - firstIdle + 1) : 'x');
  }
  return { firstIdle, firstPre, bits: idle * 8, ns: idle * (1000 / 125) };
}

describe('packet lesson traces', () => {
  it.each([[split, 'PCIe', 3, 'position'], [gap, 'Ethernet', 1, 'cycle']] as const)(
    '%s covers every lane and observation', (id, protocol, order, timeUnit) => {
      const columns = decode(id);
      const lesson = PACKET_EXTENSIONS[id];
      expect(lesson).toMatchObject({ protocol, order, timeUnit });
      const names = lesson.signals.map(s => s.name).sort();
      for (const c of columns) expect(Object.keys(c).sort()).toEqual(names);
      expect(lesson.stages.length).toBeGreaterThanOrEqual(4);
      let cursor = 0;
      for (const stage of lesson.stages) {
        expect(stage.start).toBe(cursor);
        expect(stage.end).toBeGreaterThan(cursor);
        for (const name of stage.signals) expect(names).toContain(name);
        cursor = stage.end;
      }
      expect(cursor).toBe(columns.length);
    },
  );

  it('fills adjacent address ranges with one key and releases it only once', () => {
    const trace = decode(split);
    expect(trace.map(p => p.Event)).toEqual(['Send', 'Receive', 'Check', 'Receive']);
    expect(assemble(trace)).toEqual([[0x4000, 0x407f], [0x4080, 0x40ff]]);
    expect(() => assemble(trace.slice(0, -1))).toThrow('incomplete read');
    expect(() => assemble([...trace, trace[3]])).toThrow('reply after retirement');
    expect(() => assemble([trace[0], trace[3], trace[2], trace[1]])).toThrow('inclusive Byte Count');
  });

  it.each([
    [1, 'Byte Count', '128', 'inclusive Byte Count'], [3, 'Byte Count', '0', 'inclusive Byte Count'],
    [1, 'Length (DW)', '64', 'MPS'], [1, 'Length (DW)', '16', 'split boundary'],
    [3, 'Tag', '0x18', 'unmatched reply'], [1, 'Requester ID', '0x0400', 'unmatched reply'],
    [1, 'Status', 'UR', 'successful CplD'], [3, 'Lower Addr', '0x80', 'low seven bits'],
    [3, 'Dest offset', '0', 'buffer position'], [1, 'Bytes left', '0', 'remaining bytes'],
    [1, 'Tag busy', '0', 'tag reservation'], [3, 'Tag busy', '1', 'tag reservation'],
    [2, 'TLP', 'MRd', 'local check'],
  ] as const)('rejects position %i: %s = %s', (i, field, value, reason) => {
    const trace = decode(split);
    trace[i][field] = value;
    expect(() => assemble(trace)).toThrow(reason);
  });

  it('excludes both active endpoints and permits a longer idle interval', () => {
    const trace = decode(gap);
    expect(measure(trace)).toEqual({ firstIdle: 4, firstPre: 16, bits: 96, ns: 96 });
    trace.splice(15, 1);
    expect(() => measure(trace)).toThrow('short gap: 88 bit times');
    trace.splice(15, 0, ...['12', '13'].map(count => ({ ...trace[14], 'Idle count': count })));
    expect(measure(trace).bits).toBe(104);
  });

  it.each([
    [15, 'TX_EN', '1', 'short gap'], [8, 'TX_ER', '1', 'transmit error'],
    [3, 'TX_EN', '0', 'FCS'], [16, 'TXD[7:0]', 'D5', 'preamble and SFD'],
    [23, 'TXD[7:0]', '55', 'preamble and SFD'], [15, 'Idle count', '11', 'idle annotation'],
    [16, 'Phase', 'Idle', 'phase annotation'], [20, 'TX_EN', '0', 'active preamble'],
  ] as const)('rejects cycle %i: %s = %s', (i, field, value, reason) => {
    const trace = decode(gap);
    trace[i][field] = value;
    expect(() => measure(trace)).toThrow(reason);
  });
});
