import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { CACHE_LESSONS } from './cacheLessons';

const cold = 'cache/hit-miss';
const eviction = 'cache/dirty-eviction';
type Trace = Record<string, string[]>;
interface Lane { name: string; wave: string; data?: string[] }

function read(id: string) {
  const file = `${id.replace('/', '-')}.json`;
  const source = readFileSync(join(process.cwd(), 'public/samples', file), 'utf8');
  const { signal } = JSON.parse(source) as { signal: (Lane | [string, ...Lane[]])[] };
  const lanes = signal.flatMap((row) => Array.isArray(row) ? row.slice(1) as Lane[] : [row]);
  expect(lanes[0].name).toBe('CLK');
  expect(lanes[0].wave).toMatch(/^P\.+$/);
  const trace: Trace = {};
  for (const { name, wave, data = [] } of lanes) {
    expect(trace[name]).toBeUndefined();
    expect(wave, name).toHaveLength(lanes[0].wave.length);
    let i = 0;
    let value = '';
    trace[name] = [...wave].map((cell) => {
      if (/[=2-9]/.test(cell)) value = data[i++];
      else if (cell !== '.') {
        expect('P01x').toContain(cell);
        value = cell;
      }
      expect(value, name).toBeTruthy();
      return value;
    });
    expect(i, name).toBe(data.length);
  }
  return { file, source, trace };
}

const hex = (n: number) => `0x${n.toString(16).padStart(2, '0').toUpperCase()}`;
const byte = (line: string, offset: number) => `0x${line.slice(2 * offset, 2 * offset + 2)}`;

// Only CPU requests and the initial conditions drive the model. Check every other
// lane before the edge, then apply the store, write-back or fill at that edge.
function replay(t: Trace, warm: boolean) {
  const memory = new Map([[0x24, '10203040'], [0x34, '50607080']]);
  let valid = warm;
  let tag = 2;
  let line = valid ? memory.get(0x24)! : 'x';
  let dirty = false;
  let pending: number | undefined;
  let phase: 'lookup' | 'write-back' | 'fill' | 'reply' = 'lookup';
  const events: string[] = [];
  for (let c = 0; c < t.CLK.length; c++) {
    const check = (lane: string, value: string) => expect(t[lane][c], `${lane} at ${c}`).toBe(value);
    check('TAG', String(tag));
    check('LINE', line);
    if (warm) {
      check('DIRTY', dirty ? '1' : '0');
      check('MEM_25', byte(memory.get(0x24)!, 1));
    } else check('VALID', valid ? '1' : '0');

    const addr = t.ADDR[c];
    const op = warm ? t.OP[c] : addr === 'x' ? 'x' : 'LD';
    const request = addr !== 'x';
    expect(op !== 'x').toBe(request);
    if (warm && op !== 'ST') check('WDATA', 'x');
    const a = Number(addr);
    const index = (a >> 2) & 3;
    const offset = a & 3;
    if (!warm) {
      check('REQ_TAG', request ? String(a >> 4) : 'x');
      check('INDEX', request ? String(index) : 'x');
      check('OFFSET', request ? String(offset) : 'x');
    }
    let hit = 'x';
    let result = 'x';
    let transfer = 'x';
    let base = 'x';
    let data = 'x';
    if (request) {
      expect(phase, 'overlapping CPU requests').toBe('lookup');
      expect(index, 'only slot 1 shown').toBe(1);
      expect(['ST', 'LD']).toContain(op);
      hit = valid && tag === (a >> 4) ? '1' : '0';
      events.push(`${c} ${op} ${addr} ${hit === '1' ? 'hit' : 'miss'}`);
      if (hit === '0') {
        expect(op).toBe('LD');
        pending = a;
        phase = dirty ? 'write-back' : 'fill';
      } else if (op === 'ST') {
        const input = t.WDATA[c];
        expect(input).toMatch(/^0x[0-9A-F]{2}$/);
        line = line.slice(0, 2 * offset) + input.slice(2) + line.slice(2 * offset + 2);
        dirty = true;
      } else result = byte(line, offset);
    } else if (pending !== undefined) {
      if (phase === 'write-back') {
        const victim = (tag << 4) | (pending & 0x0c);
        transfer = 'WB';
        base = hex(victim);
        data = line;
        memory.set(victim, line);
        dirty = false;
        phase = 'fill';
      } else if (phase === 'fill') {
        const incoming = pending & 0xfc;
        transfer = 'RD';
        base = hex(incoming);
        data = memory.get(incoming)!;
        expect(data, 'unmodeled block').toBeDefined();
        tag = pending >> 4;
        line = data;
        valid = true;
        phase = 'reply';
      } else {
        expect(phase).toBe('reply');
        result = byte(line, pending & 3);
        pending = undefined;
        phase = 'lookup';
      }
    }
    check('HIT', hit);
    check('RDATA', result);
    if (warm) check('MEM_OP', transfer);
    check('MEM_ADDR', base);
    check('MEM_DATA', data);
    if (transfer !== 'x') events.push(`${c} ${transfer} ${base} ${data}`);
    if (result !== 'x') events.push(`${c} reply ${result}`);
  }
  expect(pending, 'unfinished load').toBeUndefined();
  return events;
}

describe('direct-mapped cache lessons', () => {
  it.each([[cold, 1], [eviction, 2]] as const)('%s opens with a complete signal guide and timed stages', (id, order) => {
    const { file, source, trace } = read(id);
    const parsed = parseSampleSource(source, file);
    if (parsed.ok === false) throw new Error(parsed.error);
    const { config } = parsed.diagram;
    expect(config.totalSteps).toBe(trace.CLK.length);
    expect(config.head?.text).toContain('Cache');
    expect(config.foot?.text).toBeTruthy();
    const lesson = CACHE_LESSONS[id];
    expect(lesson.protocol).toBe('Cache');
    expect(lesson.order).toBe(order);
    expect(lesson.timingNote).toContain('rising edge');
    expect(lesson.modelNote).toContain('four bytes per line');
    expect(lesson.reference?.url).toMatch(/^https:\/\/.+#.+/);
    expect(lesson.signals.map(({ name }) => name)).toEqual(Object.keys(trace));
    expect(lesson.stages.length).toBeGreaterThanOrEqual(3);
    let next = 1;
    for (const stage of lesson.stages) {
      expect(stage.start).toBe(next);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.signals.length).toBeGreaterThan(0);
      for (const name of stage.signals) expect(trace).toHaveProperty(name);
      next = stage.end;
    }
    expect(next).toBe(config.totalSteps - 1);
  });

  it('rejects the invalid matching tag, then serves a different offset from the single fill', () => {
    expect(replay(read(cold).trace, false)).toEqual([
      '1 LD 0x25 miss', '2 RD 0x24 10203040', '3 reply 0x20', '4 LD 0x27 hit', '4 reply 0x40',
    ]);
  });

  it('reads the dirty byte locally, writes its entire old block and only then refills the conflicting block', () => {
    expect(replay(read(eviction).trace, true)).toEqual([
      '1 ST 0x25 hit', '2 LD 0x25 hit', '2 reply 0x99', '3 LD 0x36 miss',
      '4 WB 0x24 10993040', '5 RD 0x34 50607080', '6 reply 0x70',
    ]);
  });

  it('can skip the write-back and reply a cycle earlier without the store', () => {
    const { trace: t } = read(eviction);
    for (const name of ['OP', 'ADDR', 'WDATA', 'HIT']) t[name][1] = 'x';
    t.RDATA[2] = '0x20';
    t.LINE.fill('10203040', 2, 6);
    t.MEM_25.fill('0x20');
    t.DIRTY.fill('0');
    for (const lane of Object.values(t)) lane.splice(4, 1);
    expect(replay(t, true)).toEqual([
      '2 LD 0x25 hit', '2 reply 0x20', '3 LD 0x36 miss', '4 RD 0x34 50607080', '5 reply 0x70',
    ]);
  });

  it.each([
    [cold, 'HIT', 1, '1'], [cold, 'INDEX', 1, '2'], [cold, 'MEM_ADDR', 2, '0x25'],
    [cold, 'OFFSET', 4, '1'], [cold, 'RDATA', 4, '0x20'],
    [eviction, 'MEM_25', 2, '0x99'], [eviction, 'HIT', 3, '1'], [eviction, 'TAG', 4, '3'],
    [eviction, 'MEM_OP', 4, 'RD'], [eviction, 'MEM_ADDR', 4, '0x34'], [eviction, 'MEM_DATA', 4, '10203040'],
    [eviction, 'MEM_25', 5, '0x20'], [eviction, 'DIRTY', 6, '1'], [eviction, 'RDATA', 6, '0x99'],
  ] as const)('%s rejects corrupt %s at %i (%s)', (id, lane, cycle, value) => {
    const { trace } = read(id);
    trace[lane][cycle] = value;
    expect(() => replay(trace, id === eviction)).toThrow(`${lane} at ${cycle}`);
  });
});
