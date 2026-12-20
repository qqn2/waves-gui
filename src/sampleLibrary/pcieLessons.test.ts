import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { PCIE_LESSONS } from './pcieLessons';

const posted = 'pcie/posted-write-read';
const reversed = 'pcie/reordered-completions';
type Packet = Record<string, string>;

// Read columns from the editor's actual vector segments, including continued x regions.
function decode(id: string) {
  const file = `${id.replace('/', '-')}.json`;
  const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const parsed = parseSampleSource(source, file);
  if (parsed.ok === false) throw new Error(parsed.error);
  const { config, signals } = parsed.diagram;
  const packets = Array.from({ length: config.totalSteps }, (): Packet => ({}));
  const colors = Array.from({ length: config.totalSteps }, (): Packet => ({}));
  for (const lane of signals) {
    if (lane.type !== 'vector') throw new Error(`Expected a decoded field, got ${lane.name}`);
    for (const { startStep, endStep, value, color } of lane.segments) {
      for (let i = startStep; i < endStep; i++) {
        expect(packets[i][lane.name]).toBeUndefined();
        packets[i][lane.name] = value;
        if (color) colors[i][lane.name] = color;
      }
    }
  }
  return { packets, colors };
}

// Deliberately limited to these full-word, single-successful-completion examples.
// Derive the count independently: neither colors nor Open reads identify a reply.
function track(packets: Packet[]) {
  const pending = new Map<string, { address: string; sent: number }>();
  const reads: { address: string; sent: number; received: number; data: string }[] = [];
  const writes: { address: string; data: string }[] = [];
  for (const [i, p] of packets.entries()) {
    const key = `${p['Requester ID']}/${p.Tag}`;
    expect(p['Requester ID']).toMatch(/^0x[\dA-F]{4}$/);
    expect(p.Tag).toMatch(/^0x[\dA-F]{2}$/);
    if (p.TLP === 'CplD') {
      const request = pending.get(key);
      if (!request) throw new Error(`No open read for ${key}`);
      expect([p.Direction, p.Address]).toEqual(['RX', 'x']);
      expect(p.Status, 'not a successful completion').toBe('SC');
      expect(Number(p['Lower Addr']), 'wrong lower address').toBe(Number(request.address) & 0x7f);
      expect(p.Data, 'missing read payload').toMatch(/^0x[\dA-F]{1,8}$/);
      reads.push({ ...request, received: i, data: p.Data });
      pending.delete(key);
    } else {
      expect([p.Direction, p.Status, p['Lower Addr']]).toEqual(['TX', 'x', 'x']);
      expect(p.Address).toMatch(/^0x[\dA-F]+$/);
      expect(Number(p.Address) % 4).toBe(0);
      if (p.TLP === 'MWr') {
        expect(p.Data, 'missing write payload').toMatch(/^0x[\dA-F]{1,8}$/);
        writes.push({ address: p.Address, data: p.Data });
      } else {
        expect(p.TLP).toBe('MRd');
        expect(p.Data, 'read request with payload').toBe('x');
        if (pending.has(key)) throw new Error(`Tag reuse while outstanding: ${key}`);
        pending.set(key, { address: p.Address, sent: i });
      }
    }
    expect(p['Open reads'], `outstanding after packet ${i}`).toBe(String(pending.size));
  }
  expect(pending.size, 'missing completion').toBe(0);
  return { reads, writes };
}

describe('PCIe decoded packet observations', () => {
  it.each([[posted, 1, 3], [reversed, 2, 4]] as const)('%s highlights one TLP per position, not clock edges', (id, order, count) => {
    const { packets, colors } = decode(id);
    const lesson = PCIE_LESSONS[id];
    expect(lesson).toMatchObject({ protocol: 'PCIe', order, timeUnit: 'position' });
    expect(lesson.timingNote).toContain('not a clock cycle');
    expect(lesson.reference?.url).toMatch(/^https:\/\//);
    expect(lesson.stages).toHaveLength(count);
    expect(packets).toHaveLength(count);
    const names = lesson.signals.map(({ name }) => name).sort();
    for (const [i, stage] of lesson.stages.entries()) {
      expect([stage.start, stage.end]).toEqual([i, i + 1]);
      expect(Object.keys(packets[i]).sort()).toEqual(names);
      for (const signal of stage.signals) expect(names).toContain(signal);
      expect(packets[i]['Requester ID']).toBe('0x0300');
      expect(colors[i].TLP).toBeTruthy();
      for (const field of ['Address', 'Data', 'Lower Addr', 'Status']) {
        if (packets[i][field] !== 'x') expect(colors[i][field]).toBe(colors[i].TLP);
      }
    }
    expect(colors[0].TLP).not.toBe(colors[1].TLP);
    for (const { sent, received } of track(packets).reads) {
      expect(colors[sent].Tag).toBe(colors[sent].TLP);
      expect(colors[received].Tag).toBe(colors[sent].Tag);
      expect(colors[received].TLP).toBe(colors[sent].TLP);
    }
  });

  it('opens no entry for MWr and returns the only CplD to the MRd', () => {
    const { packets } = decode(posted);
    expect(packets.map((p) => p.Tag)).toEqual(['0x00', '0x0B', '0x0B']);
    expect(track(packets)).toEqual({
      writes: [{ address: '0x1000', data: '0x35' }],
      reads: [{ sent: 1, received: 2, address: '0x1010', data: '0xA502' }],
    });
    packets[2].Tag = packets[0].Tag;
    expect(() => track(packets)).toThrow('No open read');
  });

  it('returns the newer word first even though the low seven address bits are identical', () => {
    const { packets } = decode(reversed);
    expect(packets.map((p) => p.Tag)).toEqual(['0x06', '0x12', '0x12', '0x06']);
    expect(track(packets)).toEqual({ writes: [], reads: [
      { sent: 1, received: 2, address: '0x2140', data: '0xB7' },
      { sent: 0, received: 3, address: '0x2040', data: '0x4D' },
    ] });
    expect(() => track(packets.slice(0, 3))).toThrow('missing completion');
    expect(() => track([...packets, packets[3]])).toThrow('No open read');
  });

  it.each([
    [2, 'Requester ID', '0x0400', 'No open read'], [2, 'Tag', '0x0C', 'No open read'],
    [1, 'Tag', '0x06', 'Tag reuse while outstanding'], [1, 'Data', '0x01', 'read request with payload'],
    [2, 'Status', 'UR', 'not a successful completion'], [2, 'Lower Addr', '0x44', 'wrong lower address'],
    [2, 'Data', 'x', 'missing read payload'], [2, 'Open reads', '0', 'outstanding after packet 2'],
  ] as const)('rejects packet %i with %s = %s', (index, field, value, error) => {
    const { packets } = decode(reversed);
    packets[index][field] = value;
    expect(() => track(packets)).toThrow(error);
  });

  it('allows the same tag for different requester IDs or after a complete reply', () => {
    const { packets: [a, b, replyB, replyA] } = decode(reversed);
    b.Tag = replyB.Tag = a.Tag;
    b['Requester ID'] = replyB['Requester ID'] = '0x0400';
    expect(track([a, b, replyB, replyA]).reads.map((r) => r.sent)).toEqual([1, 0]);
    b['Requester ID'] = replyB['Requester ID'] = a['Requester ID'];
    b['Open reads'] = '1';
    replyB['Open reads'] = '0';
    expect(track([a, replyA, b, replyB]).reads.map((r) => r.sent)).toEqual([0, 2]);
  });
});
