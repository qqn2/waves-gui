import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buildCycleTable, cycleTableLanes } from '../exportEngine/cycleTable';
import { parseSampleSource } from '../shell/sampleSource';
import { AXI_ADVANCED } from './axiAdvanced';

type Cell = Record<string, string>;
const payloads = {
  AW: ['AWADDR', 'AWLEN', 'AWSIZE', 'AWBURST'],
  W: ['WDATA', 'WSTRB', 'WLAST'],
  B: ['BRESP'],
};

// Sample the left limit of each right-hand edge, just as the cycle table does.
function readTrace(name: string): Cell[] {
  const file = `amba-axi-${name}.json`;
  const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const parsed = parseSampleSource(source, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const lanes = cycleTableLanes(parsed.diagram);
  const table = buildCycleTable(parsed.diagram, lanes);
  expect(table).toMatchObject({ hasGaps: false, hasUnavailable: false, clipped: false });
  return table.rows.map((row) => Object.fromEntries(lanes.map(({ signal }, i) => [signal.name, row[i + 1]])));
}

function edges(trace: Cell[], channel: keyof typeof payloads, ready = '1') {
  return trace.flatMap((cell, cycle) => cell[`${channel}VALID`] === '1' && cell[`${channel}READY`] === ready ? [cycle] : []);
}

function transfers(trace: Cell[]) {
  return {
    aw: edges(trace, 'AW').map((cycle) => {
      const { AWADDR, AWLEN, AWSIZE, AWBURST } = trace[cycle];
      return { cycle, address: AWADDR, len: AWLEN, size: AWSIZE, burst: AWBURST };
    }),
    w: edges(trace, 'W').map((cycle) => {
      const { WDATA, WSTRB, WLAST } = trace[cycle];
      return { cycle, data: WDATA, strobe: WSTRB, last: WLAST };
    }),
    b: edges(trace, 'B').map((cycle) => ({ cycle, response: trace[cycle].BRESP })),
  };
}

/** These examples each have one write. A pending B offer needs both prior handshakes, even with BREADY low. */
function checkOffers(trace: Cell[]) {
  let addressAccepted = false;
  let lastAccepted = false;
  for (const [cycle, cell] of trace.entries()) {
    if (cell.BVALID === '1' && !addressAccepted) throw new Error('BVALID before AW acceptance');
    if (cell.BVALID === '1' && !lastAccepted) throw new Error('BVALID before final W acceptance');
    for (const [channel, payload] of Object.entries(payloads)) {
      const valid = `${channel}VALID`;
      if (cell[valid] !== '1') continue;
      for (const name of payload) expect(cell[name], `${name} offered in cycle ${cycle}`).not.toMatch(/^(X|x|)$/);
      if (cell[`${channel}READY`] === '0') {
        for (const name of [valid, ...payload]) {
          if (trace[cycle + 1]?.[name] !== cell[name]) throw new Error(`${name} changed after stall in cycle ${cycle}`);
        }
      }
    }
    addressAccepted ||= cell.AWVALID === '1' && cell.AWREADY === '1';
    lastAccepted ||= cell.WVALID === '1' && cell.WREADY === '1' && cell.WLAST === '1';
  }
}

const cases = [
  {
    name: 'data-first', order: 3,
    aw: [{ cycle: 5, address: '0x2040', len: '0', size: '2', burst: 'INCR' }],
    w: [{ cycle: 2, data: '0xCAFE', strobe: '0xF', last: '1' }],
    b: [{ cycle: 6, response: 'OKAY' }],
    stalls: { aw: [4], w: [], b: [] },
  },
  {
    name: 'delayed-response', order: 4,
    aw: [{ cycle: 2, address: '0x2800', len: '1', size: '2', burst: 'INCR' }],
    w: [
      { cycle: 3, data: '0xA1', strobe: '0xF', last: '0' },
      { cycle: 5, data: '0xB2', strobe: '0xF', last: '1' },
    ],
    b: [{ cycle: 10, response: 'SLVERR' }],
    stalls: { aw: [], w: [4], b: [8, 9] },
  },
  {
    name: 'held-address', order: 5,
    aw: [{ cycle: 5, address: '0x3040', len: '0', size: '2', burst: 'INCR' }],
    w: [{ cycle: 5, data: '0x5A', strobe: '0xF', last: '1' }],
    b: [{ cycle: 6, response: 'OKAY' }],
    stalls: { aw: [2, 3, 4], w: [4], b: [] },
  },
];

describe('AXI4 advanced write lessons', () => {
  it.each(cases)('$name decodes every transfer and stall in the plotted write', ({ name, order, aw, w, b, stalls }) => {
    const trace = readTrace(name);
    checkOffers(trace);
    expect(transfers(trace)).toEqual({ aw, w, b });
    expect({ aw: edges(trace, 'AW', '0'), w: edges(trace, 'W', '0'), b: edges(trace, 'B', '0') }).toEqual(stalls);
    const lesson = AXI_ADVANCED[`amba/axi/${name}`];
    expect(lesson).toMatchObject({ protocol: 'AXI', order });
    expect(lesson.level).toBeUndefined();
    expect(lesson.signals.map(({ name }) => name).sort()).toEqual(Object.keys(trace[0]).sort());
    expect(lesson.stages.at(-1)?.end).toBe(b[0].cycle + 1);
  });

  it('can buffer the final beat before AWVALID and respond immediately after a later AW handshake', () => {
    const trace = readTrace('data-first');
    expect(trace.findIndex((cell) => cell.AWVALID === '1')).toBe(4);
    expect(trace[3]).toMatchObject({ WVALID: '0', BREADY: '1', BVALID: '0' });
    // Extend the AW stall as in the prediction, moving the earliest B offer with it.
    trace.splice(5, 0, { ...trace[4] });
    checkOffers(trace);
    expect(edges(trace, 'W')).toEqual([2]);
    expect(edges(trace, 'AW')).toEqual([6]);
    expect(edges(trace, 'B')).toEqual([7]);
  });

  it('early BREADY removes backpressure but cannot remove the two cycles without BVALID', () => {
    const trace = readTrace('delayed-response');
    expect(trace.slice(6, 8).map(({ BVALID, BREADY }) => [BVALID, BREADY])).toEqual([['0', '1'], ['0', '0']]);
    for (const cell of trace.slice(6)) cell.BREADY = '1';
    for (const cell of trace.slice(9)) cell.BVALID = '0';
    checkOffers(trace);
    expect(transfers(trace).b).toEqual([{ cycle: 8, response: 'SLVERR' }]);
  });

  it('allows coupled READY and releases the address only after acceptance', () => {
    const trace = readTrace('held-address');
    expect(trace.every(({ AWREADY, WREADY }) => AWREADY === WREADY)).toBe(true);
    trace[6].AWADDR = '0x3044'; // Legal now: the previous request has transferred.
    checkOffers(trace);
    expect(transfers(trace).aw).toEqual(cases[2].aw);
  });

  it.each([
    ['data-first', 5, 'AW'],
    ['delayed-response', 5, 'final W'],
  ] as const)('rejects BVALID on the %s prerequisite edge, even if BREADY is low', (name, cycle, prerequisite) => {
    const trace = readTrace(name);
    const expected = transfers(trace);
    const { BRESP } = trace[expected.b[0].cycle];
    for (const cell of trace.slice(cycle, expected.b[0].cycle)) Object.assign(cell, { BVALID: '1', BREADY: '0', BRESP });
    expect(transfers(trace)).toEqual(expected);
    expect(() => checkOffers(trace)).toThrow(`BVALID before ${prerequisite} acceptance`);
  });

  it.each([
    ['held-address', 3, 'AWADDR', '0x3044'],
    ['held-address', 3, 'AWVALID', '0'],
    ['held-address', 3, 'AWLEN', '1'],
    ['delayed-response', 4, 'WLAST', '0'],
    ['delayed-response', 9, 'BRESP', 'OKAY'],
    ['delayed-response', 9, 'BVALID', '0'],
  ] as const)('detects a %s cycle %i glitch on %s invisible at transfer edges', (name, cycle, signal, value) => {
    const trace = readTrace(name);
    const expected = transfers(trace);
    trace[cycle][signal] = value;
    expect(transfers(trace)).toEqual(expected);
    expect(() => checkOffers(trace)).toThrow(`${signal} changed after stall`);
  });
});
