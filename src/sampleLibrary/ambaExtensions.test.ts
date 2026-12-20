import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buildCycleTable, cycleTableLanes } from '../exportEngine/cycleTable';
import { parseSampleSource } from '../shell/sampleSource';
import { AMBA_EXTENSIONS } from './ambaExtensions';

type Cell = Record<string, string>;
const axi = 'amba/axi/outstanding-reads';
const apb = 'amba/apb/target-switch';

function readTrace(id: string): Cell[] {
  const file = `${id.replaceAll('/', '-')}.json`;
  const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const parsed = parseSampleSource(source, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const { diagram } = parsed;
  const lanes = cycleTableLanes(diagram);
  const table = buildCycleTable(diagram, lanes);
  expect(table).toMatchObject({ hasGaps: false, hasUnavailable: false, clipped: false });
  return table.rows.map((row) => Object.fromEntries(lanes.map(({ signal }, i) => [signal.name, row[i + 1]])));
}

// Eight hex digits per 32-bit word, as displayed in the two bus groups.
const registers = new Map([['40000000', '11223344'], ['40000004', '55667788']]);

function checkReads(trace: Cell[]) {
  const pending: string[] = [];
  const requests: [number, string][] = [];
  const responses: [number, string][] = [];
  const stalls: number[] = [];
  for (const [cycle, cell] of trace.entries()) {
    if (cell.Outstanding !== String(pending.length)) throw new Error(`Wrong pre-edge count in cycle ${cycle}`);
    // A response must belong to an earlier edge, never an address accepted on this edge.
    if (cell.RVALID === '1') {
      if (!pending.length) throw new Error('Orphan response');
      if (cell.RDATA !== registers.get(pending[0])) throw new Error('Response does not match oldest read');
      if (cell.RRESP !== 'OKAY') throw new Error('Unexpected read status');
      if (cell.RREADY === '1') {
        responses.push([cycle, cell.RDATA]);
        pending.shift();
      } else {
        stalls.push(cycle);
        for (const name of ['RVALID', 'RDATA', 'RRESP']) {
          if (trace[cycle + 1]?.[name] !== cell[name]) throw new Error(`${name} changed after stall`);
        }
      }
    }
    if (cell.ARVALID === '1' && cell.ARREADY === '1') {
      if (!registers.has(cell.ARADDR)) throw new Error('Unknown register');
      pending.push(cell.ARADDR);
      if (pending.length > 2) throw new Error('Read queue overflow');
      requests.push([cycle, cell.ARADDR]);
    }
  }
  if (pending.length) throw new Error('Unanswered read');
  return { requests, responses, stalls };
}

function checkWrites(trace: Cell[]) {
  const writes = [];
  let active: { setup: number; target: string; address: string; data: string } | undefined;
  for (const [cycle, cell] of trace.entries()) {
    const { PSEL_TIMER, PSEL_GPIO, PENABLE, PWRITE, PADDR, PWDATA, PREADY, PSLVERR } = cell;
    if (PSEL_TIMER === '1' && PSEL_GPIO === '1') throw new Error('Dual select');
    const target = PSEL_TIMER === '1' ? 'TIMER' : PSEL_GPIO === '1' ? 'GPIO' : undefined;
    if (!active) {
      if (PENABLE !== '0') throw new Error('ACCESS without SETUP');
      if (!target) continue;
      if (PWRITE !== '1') throw new Error('Expected write SETUP');
      if (PADDR !== (target === 'TIMER' ? '0x1000' : '0x2000')) throw new Error('Wrong target decode');
      active = { setup: cycle, target, address: PADDR, data: PWDATA };
      continue;
    }
    if (target !== active.target) throw new Error('Target changed before completion');
    if (PENABLE !== '1') throw new Error('Expected continuous ACCESS');
    if (PWRITE !== '1' || PADDR !== active.address || PWDATA !== active.data) throw new Error('Write request changed');
    if (PREADY === '0') continue;
    if (PREADY !== '1' || PSLVERR !== '0') throw new Error('Expected successful completion');
    writes.push({ ...active, completion: cycle });
    active = undefined;
  }
  if (active) throw new Error('Incomplete write');
  return writes;
}

describe('guided AMBA extensions', () => {
  it.each([[axi, 'AXI', 6], [apb, 'APB', 10]] as const)('%s uses plotted names and ordered stages', (id, protocol, order) => {
    const trace = readTrace(id);
    const lesson = AMBA_EXTENSIONS[id];
    expect(lesson).toMatchObject({ protocol, order });
    expect(lesson.signals.map(({ name }) => name).sort()).toEqual(Object.keys(trace[0]).sort());
    expect(lesson.stages.length).toBeGreaterThanOrEqual(4);
    let end = 0;
    for (const stage of lesson.stages) {
      expect(stage.start).toBeGreaterThanOrEqual(end);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.end).toBeLessThanOrEqual(trace.length);
      expect(stage.signals.length).toBeGreaterThan(0);
      for (const name of stage.signals) expect(trace[0]).toHaveProperty(name);
      end = stage.end;
    }
  });
});

describe('AXI4-Lite ordered reads', () => {
  it('fills both slots before offering any response, then retires one word per handshake', () => {
    const trace = readTrace(axi);
    expect(Object.keys(trace[0])).toEqual(['ACLK', 'ARADDR', 'ARVALID', 'ARREADY', 'RDATA', 'RRESP', 'RVALID', 'RREADY', 'Outstanding']);
    expect(checkReads(trace)).toEqual({
      requests: [[2, '40000000'], [3, '40000004']],
      stalls: [4, 5],
      responses: [[6, '11223344'], [7, '55667788']],
    });
    expect(trace.map((cell) => cell.Outstanding).join('')).toBe('000122210');
    expect(trace.map((cell) => cell.ARREADY).join('')).toBe('111100011');
  });

  it('keeps both reads outstanding for an extra wait in the worked exercise', () => {
    const trace = readTrace(axi);
    trace.splice(6, 0, { ...trace[5] });
    expect(checkReads(trace).responses).toEqual([[7, '11223344'], [8, '55667788']]);
    expect(trace.slice(7).map((cell) => cell.Outstanding)).toEqual(['2', '1', '0']);
  });

  it('rejects reversed replies even when the first offer is stable through acceptance', () => {
    const trace = readTrace(axi);
    const first = trace[6].RDATA;
    for (const cell of trace.slice(4, 7)) cell.RDATA = trace[7].RDATA;
    trace[7].RDATA = first;
    expect(() => checkReads(trace)).toThrow('Response does not match oldest read');
  });

  it.each([['RDATA', '55667788'], ['RRESP', 'SLVERR'], ['RVALID', '0']])('rejects a stalled %s glitch even if repaired before acceptance', (name, value) => {
    const trace = readTrace(axi);
    trace[5][name] = value;
    expect(() => checkReads(trace)).toThrow(`${name} changed after stall`);
  });

  it('rejects a response with no outstanding read', () => {
    const trace = readTrace(axi);
    trace[8] = { ...trace[7], Outstanding: '0' };
    expect(() => checkReads(trace)).toThrow('Orphan response');
  });
});

describe('APB peripheral change', () => {
  it('waits once for TIMER and goes directly to a fresh GPIO SETUP', () => {
    expect(checkWrites(readTrace(apb))).toEqual([
      { target: 'TIMER', setup: 2, completion: 4, address: '0x1000', data: '0x00000011' },
      { target: 'GPIO', setup: 5, completion: 6, address: '0x2000', data: '0x00000022' },
    ]);
  });

  it('moves the entire GPIO transfer if TIMER needs another wait', () => {
    const trace = readTrace(apb);
    trace.splice(4, 0, { ...trace[3] });
    expect(checkWrites(trace).map(({ setup, completion }) => [setup, completion])).toEqual([[2, 5], [6, 7]]);
  });

  it('rejects switching to GPIO while TIMER is still waiting', () => {
    const trace = readTrace(apb);
    trace[4] = { ...trace[5] };
    expect(() => checkWrites(trace)).toThrow('Target changed before completion');
  });

  it.each([
    [5, 'PSEL_TIMER', '1', 'Dual select'],
    [5, 'PENABLE', '1', 'ACCESS without SETUP'],
    [3, 'PADDR', '0x2000', 'Write request changed'],
    [3, 'PWDATA', '0x00000022', 'Write request changed'],
    [4, 'PWRITE', '0', 'Write request changed'],
    [4, 'PENABLE', '0', 'Expected continuous ACCESS'],
  ] as const)('rejects cycle %i %s=%s: %s', (cycle, name, value, error) => {
    const trace = readTrace(apb);
    trace[cycle][name] = value;
    expect(() => checkWrites(trace)).toThrow(error);
  });
});
