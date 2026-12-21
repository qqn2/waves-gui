import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

type Row = Record<string, string>;
function decode(file: string): Row[] {
  const raw = JSON.parse(readFileSync(`public/samples/${file}.json`, 'utf8')) as {
    signal: { name: string; wave: string; data?: string[] }[];
  };
  const rows: Row[] = Array.from(raw.signal[0].wave, () => ({}));
  for (const { name, wave, data = [] } of raw.signal) {
    expect(wave).toHaveLength(rows.length);
    let next = 0;
    for (const [edge, code] of Array.from(wave).entries()) {
      const value = code === '.' ? rows[edge - 1][name] : /[2-9=]/.test(code) ? data[next++] : code;
      if (!value) throw new Error(`No ${name} at ${edge}`);
      rows[edge][name] = value;
    }
    expect(next).toBe(data.length);
  }
  return rows;
}

function transfers(rows: Row[], payload: string[]) {
  return rows.filter((row, i) => {
    const prev = rows[i - 1];
    if (prev?.TVALID === '1' && prev.TREADY === '0') {
      for (const key of ['TVALID', 'TLAST', ...payload]) {
        if (row[key] !== prev[key]) throw new Error(`${key} not held at ${i}`);
      }
    }
    const taken = row.TVALID === '1' && row.TREADY === '1';
    if (row.accept !== (taken ? '1' : '0')) throw new Error(`Wrong accept at ${i}`);
    return taken;
  });
}
function packets(rows: Row[]) {
  const result: string[] = [];
  let bytes = '';
  for (const { TDATA, TKEEP, TLAST } of transfers(rows, ['TDATA', 'TKEEP'])) {
    if (!/^[0-9A-F]{8}$/.test(TDATA) || !/^[01]{4}$/.test(TKEEP)) throw new Error('Unknown payload');
    for (let i = 3; i >= 0; i--) if (TKEEP[i] === '1') bytes += TDATA.slice(2 * i, 2 * i + 2);
    if (TLAST === '1') { result.push(bytes); bytes = ''; }
  }
  if (bytes) throw new Error('Unfinished packet');
  return result;
}
function image(rows: Row[]) {
  return transfers(rows, ['SOF', 'pixel']).map(({ SOF, TLAST, pixel }, n) => {
    if ((SOF === '1') !== (n % 4 === 0)) throw new Error('Wrong frame boundary');
    if ((TLAST === '1') !== (n % 2 === 1)) throw new Error('Wrong line length');
    return pixel;
  });
}
function monitor(rows: Row[], shift = 0) {
  const eligible = new Set<number>();
  const failures: number[] = [];
  for (const [i, row] of rows.entries()) {
    if (row.req !== '1') continue;
    for (let n = i + 1 + shift; n <= i + 3 + shift; n++) {
      if (!rows[n]) throw new Error('Inconclusive: incomplete observation window');
      eligible.add(n);
      if (rows[n].ack === '1') break;
      if (n === i + 3 + shift) failures.push(n);
    }
  }
  return { eligible: [...eligible], failures };
}
describe('AXI-Stream: sample transfers, not changes', () => {
  it('preserves packet boundaries, byte order and sparse masks', () => {
    const rows = decode('streams-byte-mask');
    expect(packets(rows)).toEqual(['112233445566778899AA', '3412BADC']);
    for (const i of [4, 5, 6]) rows[i].TKEEP = '0101';
    expect(packets(rows)).toEqual(['112233445566778899FE', '3412BADC']);
    rows[5].TKEEP = '1111';
    expect(() => packets(rows)).toThrow('TKEEP not held at 5');
  });
  it('rejects an early last-beat withdrawal and a phantom handshake', () => {
    const rows = decode('streams-byte-mask');
    rows[6].TLAST = '0';
    expect(() => packets(rows)).toThrow('TLAST not held at 6');
    rows[4].accept = '1';
    expect(() => packets(rows)).toThrow('Wrong accept at 4');
  });
  it('places the pixels at accepted boundaries and permits a longer stall', () => {
    const rows = decode('streams-video-line');
    expect(image(rows)).toEqual(['A0', 'A1', 'B0', 'B1', 'C0']);
    rows[4] = { ...rows[3] };
    rows[3] = { ...rows[2] };
    expect(image(rows)).toEqual(['A0', 'A1', 'B0', 'B1', 'C0']);
    rows[6].TLAST = '0';
    expect(() => image(rows)).toThrow('Wrong line length');
    rows[5].SOF = '1';
    expect(() => image(rows)).toThrow('Wrong frame boundary');
  });
});
describe('bounded response annotations', () => {
  it('checks each eligibility and failure marker against request and acknowledgment only', () => {
    const rows = decode('verification-deadline');
    const highs = (key: string) => rows.flatMap((row, i) => row[key] === '1' ? [i] : []);
    expect(monitor(rows)).toEqual({ eligible: highs('window'), failures: highs('fail') });
    expect(monitor(rows).failures).toEqual([8]);
    expect(monitor(rows, 1).failures).toEqual([]);
    rows[8].ack = '1';
    expect(monitor(rows).failures).toEqual([]);
    rows[4].ack = '0'; rows[1].ack = '1';
    expect(monitor(rows).failures).toEqual([4]);
    rows[2].ack = '1';
    expect(monitor(rows).failures).toEqual([]);
    rows[10].req = '1';
    expect(() => monitor(rows)).toThrow('Inconclusive');
  });
});
