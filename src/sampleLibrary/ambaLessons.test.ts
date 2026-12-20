import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

interface Lane { name: string; wave: string; data?: string[] }
type SignalTree = Lane | Record<string, never> | [string, ...SignalTree[]];
type Trace = Record<string, string[]>;

/** Each cell is the value held before the rising edge at its right boundary. */
function readTrace(file: string): Trace {
  const root = JSON.parse(readFileSync(join(process.cwd(), 'public/samples', file), 'utf8')) as { signal: SignalTree[] };
  const lanes: Lane[] = [];
  function visit(items: SignalTree[]) {
    for (const item of items) {
      if (Array.isArray(item)) visit(item.slice(1) as SignalTree[]);
      else if ('wave' in item) lanes.push(item as Lane);
    }
  }
  visit(root.signal);
  const duration = lanes.find((lane) => /CLK$/.test(lane.name))!.wave.length;
  return Object.fromEntries(lanes.map((lane) => {
    expect(lane.wave.length, `${file}: ${lane.name} duration`).toBe(duration);
    let label = 0;
    let previous = '';
    const values = [...lane.wave].map((character) => {
      if (character === '.') {
        expect(previous).not.toBe('');
      } else if (/[=2-9]/.test(character)) {
        previous = lane.data?.[label++] ?? '';
        expect(previous, `${file}: ${lane.name} missing bus label`).not.toBe('');
      } else {
        expect('01xP').toContain(character);
        previous = character;
      }
      return previous;
    });
    expect(label, `${file}: ${lane.name} unused bus labels`).toBe(lane.data?.length ?? 0);
    return [lane.name.replace(/\[.*\]/, ''), values];
  }));
}

function acceptedCycles(trace: Trace, valid: string, ready: string): number[] {
  return trace[valid].flatMap((value, cycle) => value === '1' && trace[ready][cycle] === '1' ? [cycle] : []);
}

function ahbAddressEdges(trace: Trace): number[] {
  return acceptedCycles(trace, 'HSEL', 'HREADY')
    .filter((cycle) => ['NONSEQ', 'SEQ'].includes(trace.HTRANS[cycle]));
}

function checkAXIChannel(trace: Trace, channel: string, payloads: string[]): number[] {
  const valid = trace[`${channel}VALID`];
  const ready = trace[`${channel}READY`];
  for (let cycle = 0; cycle < valid.length; cycle++) {
    if (valid[cycle] !== '1') continue;
    for (const payload of payloads) expect(trace[payload][cycle], `${payload} valid at ${cycle}`).not.toBe('x');
    if (ready[cycle] === '0') {
      expect(valid[cycle + 1], `${channel} dropped VALID during stall`).toBe('1');
      for (const payload of payloads) {
        expect(trace[payload][cycle + 1], `${payload} changed during stall`).toBe(trace[payload][cycle]);
      }
    }
  }
  const accepted = acceptedCycles(trace, `${channel}VALID`, `${channel}READY`);
  return accepted;
}

describe('AMBA teaching trace semantics', () => {
  it.each(['write', 'read'])('APB %s keeps setup information valid through one access', (direction) => {
    const trace = readTrace(`amba-apb-${direction}.json`);
    const setup: number[] = [];
    const completion: number[] = [];
    for (let cycle = 0; cycle < trace.PCLK.length; cycle++) {
      if (trace.PSEL[cycle] !== '1') continue;
      expect(trace.PWRITE[cycle]).toBe(direction === 'write' ? '1' : '0');
      expect(trace.PADDR[cycle]).not.toBe('x');
      if (trace.PENABLE[cycle] === '0') {
        setup.push(cycle);
        expect(trace.PENABLE[cycle + 1]).toBe('1');
      } else {
        expect(trace.PSEL[cycle - 1]).toBe('1');
        expect(trace.PENABLE[cycle - 1]).toBe('0');
        expect(trace.PADDR[cycle]).toBe(trace.PADDR[cycle - 1]);
        expect(trace.PREADY[cycle]).toBe('1');
        expect(trace.PSLVERR[cycle]).toBe('0');
        expect(trace.PENABLE[cycle + 1]).toBe('0');
        completion.push(cycle);
        if (direction === 'write') {
          expect(trace.PWDATA[cycle]).toBe('0xDEADBEEF');
          expect(trace.PWDATA[cycle - 1]).toBe(trace.PWDATA[cycle]);
        } else expect(trace.PRDATA[cycle]).toBe('0x5A5A');
      }
    }
    expect(setup).toHaveLength(1);
    expect(completion).toHaveLength(1);
  });

  it.each([
    ['read', '0', 'HRDATA', '0x2A'],
    ['write', '1', 'HWDATA', '0x55'],
  ])('AHB single %s accepts one NONSEQ address, then completes its data in an IDLE address slot', (name, direction, data, word) => {
    const trace = readTrace(`amba-ahb-single-${name}.json`);
    expect(ahbAddressEdges(trace)).toEqual([2]);
    expect([trace.HTRANS[2], trace.HADDR[2], trace.HWRITE[2]]).toEqual(['NONSEQ', '0x40', direction]);
    expect([trace.HTRANS[3], trace.HADDR[3], trace.HSEL[3]]).toEqual(['IDLE', '0x44', '1']);
    expect(trace[data].slice(2, 5)).toEqual(['x', word, 'x']);
    expect(new Set(trace.HREADY)).toEqual(new Set(['1']));
    expect(new Set(trace.HRESP)).toEqual(new Set(['0']));
  });

  it('AHB reports an ordinary wait, then both ERROR cycles for the first write and cancels the next address', () => {
    const trace = readTrace('amba-ahb-error.json');
    expect(ahbAddressEdges(trace)).toEqual([2]);
    expect([trace.HADDR[2], trace.HWRITE[2], trace.HTRANS[2]]).toEqual(['0x80', '1', 'NONSEQ']);
    // The visible address in the data phase is the proposed follow-up write.
    expect(trace.HADDR.slice(3, 6)).toEqual(['0x84', '0x84', '0x84']);
    expect(trace.HWDATA.slice(3, 6)).toEqual(['0xDEAD', '0xDEAD', '0xDEAD']);
    expect(trace.HTRANS.slice(3, 6)).toEqual(['NONSEQ', 'NONSEQ', 'IDLE']);
    expect(trace.HREADY.slice(3, 7)).toEqual(['0', '0', '1', '1']);
    expect(trace.HRESP.slice(3, 7)).toEqual(['0', '1', '1', '0']);
  });

  it('AHB WRAP4 wraps four 32-bit writes within one aligned block and holds the first payload during its wait', () => {
    const trace = readTrace('amba-ahb-wrap4.json');
    const addressEdges = ahbAddressEdges(trace);
    expect(addressEdges).toEqual([2, 4, 5, 6]);
    expect(addressEdges.map((cycle) => trace.HTRANS[cycle])).toEqual(['NONSEQ', 'SEQ', 'SEQ', 'SEQ']);
    const dataEdges = addressEdges.map((cycle) => trace.HREADY.indexOf('1', cycle + 1));
    expect(dataEdges).toEqual([4, 5, 6, 7]);
    expect(dataEdges.map((cycle) => trace.HWDATA[cycle])).toEqual(['0xA1', '0xB2', '0xC3', '0xD4']);
    const first = 0x38;
    const blockBase = first - first % 16;
    for (const [beat, cycle] of addressEdges.entries()) {
      expect(Number(trace.HADDR[cycle])).toBe(blockBase + (first - blockBase + beat * 4) % 16);
      expect([trace.HBURST[cycle], trace.HSIZE[cycle], trace.HWRITE[cycle]]).toEqual(['WRAP4', '32-bit', '1']);
      expect(trace.HRESP[dataEdges[beat]]).toBe('0');
    }
    expect(trace.HTRANS[7]).toBe('IDLE');
    expect(trace.HREADY.flatMap((level, cycle) => level === '0' ? [cycle] : [])).toEqual([3]);
    for (const lane of ['HTRANS', 'HADDR', 'HSEL', 'HWRITE', 'HBURST', 'HSIZE', 'HWDATA']) {
      expect(trace[lane][3], lane).toBe(trace[lane][4]);
    }
  });

  it('AHB pipelines two SINGLE writes, retaining the next address during the first data wait', () => {
    const trace = readTrace('amba-ahb-write.json');
    const accepted: Array<{ cycle: number; address: string }> = [];
    const completed: Array<{ cycle: number; address: string; value: string }> = [];
    let pending: string | null = null;
    const waits: number[] = [];
    for (let cycle = 0; cycle < trace.HCLK.length; cycle++) {
      if (trace.HREADY[cycle] === '0') {
        waits.push(cycle);
        expect(pending).not.toBeNull();
        for (const name of ['HSEL', 'HADDR', 'HTRANS', 'HWRITE', 'HSIZE', 'HBURST', 'HWDATA']) {
          expect(trace[name][cycle + 1], `${name} stable through the waited write`).toBe(trace[name][cycle]);
        }
        continue;
      }
      // At this cell's right-hand rising edge, finish the OLD data phase first.
      // Accepting the new address below starts its data phase in the NEXT cell.
      if (pending) {
        expect(trace.HRESP[cycle]).toBe('0');
        completed.push({ cycle, address: pending, value: trace.HWDATA[cycle] });
        pending = null;
      }
      if (trace.HSEL[cycle] === '1' && ['NONSEQ', 'SEQ'].includes(trace.HTRANS[cycle])) {
        expect(trace.HTRANS[cycle]).toBe('NONSEQ');
        expect(trace.HWRITE[cycle]).toBe('1');
        expect(trace.HSIZE[cycle]).toBe('32-bit');
        expect(trace.HBURST[cycle]).toBe('SINGLE');
        pending = trace.HADDR[cycle];
        accepted.push({ cycle, address: pending });
      }
    }
    expect(waits).toEqual([3]);
    expect(accepted).toEqual([{ cycle: 2, address: '0x1000' }, { cycle: 4, address: '0x1004' }]);
    expect(completed).toEqual([
      { cycle: 4, address: '0x1000', value: '0x1111' },
      { cycle: 5, address: '0x1004', value: '0x2222' },
    ]);
    expect(trace.HADDR[3]).toBe('0x1004');
    expect(trace.HWDATA[3]).toBe('0x1111');
    expect(trace.HTRANS[5]).toBe('IDLE');
    expect(trace.HWRITE[5]).toBe('0');
    expect(pending).toBeNull();
  });

  it('AHB burst ignores BUSY and pairs four returned values with the preceding accepted addresses', () => {
    const trace = readTrace('amba-ahb-transfer-types.json');
    const accepted: string[] = [];
    const completed: string[] = [];
    const addressCycles: number[] = [];
    const dataCycles: number[] = [];
    const memory: Record<string, string> = { '0x20': '0xA1', '0x24': '0xB2', '0x28': '0xC3', '0x2C': '0xD4' };
    let pending: string | null = null;
    const busyCycles: number[] = [];
    const waits: number[] = [];
    for (let cycle = 0; cycle < trace.HCLK.length; cycle++) {
      if (trace.HREADY[cycle] === '0') {
        waits.push(cycle);
        expect(pending).not.toBeNull();
        for (const name of ['HSEL', 'HADDR', 'HTRANS', 'HWRITE', 'HSIZE', 'HBURST']) {
          expect(trace[name][cycle + 1], `${name} stable during wait`).toBe(trace[name][cycle]);
        }
        // Read data is required at completion, not throughout an AHB read wait.
        continue;
      }
      if (pending) {
        expect(trace.HRDATA[cycle]).toBe(memory[pending]);
        expect(trace.HRESP[cycle]).toBe('0');
        completed.push(pending);
        dataCycles.push(cycle);
        pending = null;
      }
      if (trace.HTRANS[cycle] === 'BUSY') {
        busyCycles.push(cycle);
        expect(trace.HADDR[cycle]).toBe(trace.HADDR[cycle + 1]);
        expect(trace.HREADY[cycle + 1]).toBe('1');
        expect(trace.HRESP[cycle + 1]).toBe('0');
        expect(trace.HRDATA[cycle + 1]).toBe('x');
      }
      if (trace.HSEL[cycle] === '1' && ['NONSEQ', 'SEQ'].includes(trace.HTRANS[cycle])) {
        expect(trace.HTRANS[cycle]).toBe(accepted.length ? 'SEQ' : 'NONSEQ');
        expect(trace.HWRITE[cycle]).toBe('0');
        expect(trace.HSIZE[cycle]).toBe('32-bit');
        expect(trace.HBURST[cycle]).toBe('INCR');
        pending = trace.HADDR[cycle];
        accepted.push(pending);
        addressCycles.push(cycle);
      }
    }
    expect(accepted).toEqual(['0x20', '0x24', '0x28', '0x2C']);
    expect(completed).toEqual(accepted);
    expect(addressCycles).toEqual([2, 4, 5, 7]);
    expect(dataCycles).toEqual([3, 5, 7, 8]);
    expect(pending).toBeNull();
    expect(busyCycles).toEqual([3]);
    expect(waits).toEqual([6]);
  });

  it('AXI write accepts four stable beats, including data before AW, then a single response', () => {
    const trace = readTrace('amba-axi-write.json');
    const addresses = checkAXIChannel(trace, 'AW', ['AWADDR', 'AWLEN', 'AWSIZE', 'AWBURST']);
    const data = checkAXIChannel(trace, 'W', ['WDATA', 'WSTRB', 'WLAST']);
    const responses = checkAXIChannel(trace, 'B', ['BRESP']);
    expect(addresses).toEqual([4]);
    expect(data).toEqual([2, 4, 5, 7]);
    expect(responses).toEqual([10]);
    const address = addresses[0];
    expect(data[0]).toBeLessThan(trace.AWVALID.indexOf('1'));
    expect(trace.AWLEN[address]).toBe('3');
    expect(data).toHaveLength(Number(trace.AWLEN[address]) + 1);
    expect(trace.AWSIZE[address]).toBe('2');
    expect(trace.AWBURST[address]).toBe('INCR');
    const bytesPerBeat = 2 ** Number(trace.AWSIZE[address]);
    const beatAddresses = data.map((_, beat) => Number(trace.AWADDR[address]) + beat * bytesPerBeat);
    expect(beatAddresses).toEqual([0x1000, 0x1004, 0x1008, 0x100C]);
    expect(beatAddresses.every((value) => value % bytesPerBeat === 0)).toBe(true);
    expect(new Set(beatAddresses.map((value) => value >>> 12)).size).toBe(1);
    expect(data.map((cycle) => trace.WDATA[cycle])).toEqual(['0x1111', '0x2222', '0xBEEF', '0x4444']);
    expect(data.map((cycle) => trace.WSTRB[cycle])).toEqual(['0xF', '0xF', '0x3', '0xF']);
    expect(data.map((cycle) => trace.WLAST[cycle])).toEqual(['0', '0', '0', '1']);
    expect(trace.WLAST.flatMap((value, cycle) => value === '1' ? [cycle] : [])).toEqual([6, 7]);
    expect(trace.WREADY[6]).toBe('0');
    expect(trace.BRESP[responses[0]]).toBe('OKAY');
    const responseStart = trace.BVALID.indexOf('1');
    expect(responseStart).toBeGreaterThan(address);
    expect(responseStart).toBeGreaterThan(data.at(-1)!);
    expect(responseStart).toBeLessThan(responses[0]);

    // Apply the accepted byte enables to verify the lesson's worked memory result.
    const memory = new Map(beatAddresses.map((value) => [value, 0xAABBCCDD]));
    data.forEach((cycle, beat) => {
      const strobe = Number(trace.WSTRB[cycle]);
      const value = Number(trace.WDATA[cycle]);
      expect(strobe & ~0xF).toBe(0);
      let mask = 0;
      for (let lane = 0; lane < bytesPerBeat; lane++) {
        if (strobe & (1 << lane)) mask |= 0xFF << (lane * 8);
      }
      const old = memory.get(beatAddresses[beat])!;
      memory.set(beatAddresses[beat], ((old & ~mask) | (value & mask)) >>> 0);
    });
    expect([...memory.values()]).toEqual([0x00001111, 0x00002222, 0xAABBBEEF, 0x00004444]);
  });

  it.each([
    ['RDATA', '0x33', 'RDATA changed during stall'],
    ['RVALID', '0', 'R dropped VALID during stall'],
    ['RRESP', 'SLVERR', 'RRESP changed during stall'],
    ['RLAST', '1', 'RLAST changed during stall'],
  ])('AXI read rejects a one-cycle %s glitch invisible at transfer edges', (lane, value, reason) => {
    const trace = readTrace('amba-axi-read.json');
    expect(trace.RREADY.slice(6, 9)).toEqual(['0', '0', '1']);
    expect(trace.RVALID.slice(6, 9)).toEqual(['1', '1', '1']);
    expect(trace.RDATA.slice(6, 9)).toEqual(['0x22', '0x22', '0x22']);
    // Mutate only the middle column of the lesson's stalled offer, not the sample file.
    trace[lane][7] = value;
    const edges = acceptedCycles(trace, 'RVALID', 'RREADY');
    expect(edges).toEqual([5, 8, 10, 12]);
    expect(edges.map((cycle) => trace.RDATA[cycle])).toEqual(['0x11', '0x22', '0x33', '0x44']);
    expect(() => checkAXIChannel(trace, 'R', ['RDATA', 'RRESP', 'RLAST'])).toThrow(reason);
  });

  it('AXI read can change payload immediately after a handshake without dropping VALID', () => {
    const trace = readTrace('amba-axi-read.json');
    // Move beat 2 into the cycle-9 bubble, leaving cycle 10 empty instead.
    for (const lane of ['RVALID', 'RDATA', 'RRESP', 'RLAST']) {
      const values = trace[lane];
      [values[9], values[10]] = [values[10], values[9]];
    }
    expect(trace.RREADY.slice(8, 10)).toEqual(['1', '1']);
    expect(trace.RVALID.slice(8, 10)).toEqual(['1', '1']);
    const edges = checkAXIChannel(trace, 'R', ['RDATA', 'RRESP', 'RLAST']);
    expect(edges).toEqual([5, 8, 9, 12]);
    expect(edges.map((cycle) => trace.RDATA[cycle])).toEqual(['0x11', '0x22', '0x33', '0x44']);
    expect(edges.map((cycle) => trace.RLAST[cycle])).toEqual(['0', '0', '0', '1']);
  });

  it('AXI read accepts four INCR words with a source bubble and a stalled final RLAST', () => {
    const trace = readTrace('amba-axi-read.json');
    const addresses = checkAXIChannel(trace, 'AR', ['ARADDR', 'ARLEN', 'ARSIZE', 'ARBURST']);
    const data = checkAXIChannel(trace, 'R', ['RDATA', 'RRESP', 'RLAST']);
    expect(addresses).toEqual([3]);
    expect(data).toEqual([5, 8, 10, 12]);
    const address = addresses[0];
    expect(trace.ARLEN[address]).toBe('3');
    expect(data).toHaveLength(Number(trace.ARLEN[address]) + 1);
    expect(trace.ARSIZE[address]).toBe('2');
    expect(trace.ARBURST[address]).toBe('INCR');
    const bytesPerBeat = 2 ** Number(trace.ARSIZE[address]);
    const beatAddresses = data.map((_, beat) => Number(trace.ARADDR[address]) + beat * bytesPerBeat);
    expect(beatAddresses).toEqual([0x1000, 0x1004, 0x1008, 0x100C]);
    expect(beatAddresses.every((value) => value % bytesPerBeat === 0)).toBe(true);
    expect(new Set(beatAddresses.map((value) => value >>> 12)).size).toBe(1);
    expect(data.map((cycle) => trace.RDATA[cycle])).toEqual(['0x11', '0x22', '0x33', '0x44']);
    expect(data.map((cycle) => trace.RRESP[cycle])).toEqual(['OKAY', 'OKAY', 'OKAY', 'OKAY']);
    expect(data.map((cycle) => trace.RLAST[cycle])).toEqual(['0', '0', '0', '1']);
    expect(trace.RVALID.indexOf('1')).toBeGreaterThan(address);
    expect(trace.RVALID[9]).toBe('0');
    expect(trace.RREADY[9]).toBe('1');
    expect(trace.RLAST.flatMap((value, cycle) => value === '1' ? [cycle] : [])).toEqual([11, 12]);
    expect(trace.RREADY[11]).toBe('0');
  });
});
