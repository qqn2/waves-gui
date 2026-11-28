import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseCodeToDiagram } from '../codePanel/codeSync';
import { analoguePathPoints } from '../renderer/analogueGeometry';
import { buildRowLayout } from '../renderer/rowLayout';
import type { Signal } from '../shared/types';
import { toUndulateJSON } from '../undulateBridge';
import { UNDULATE_LESSONS } from './undulateLessons';

interface Lane { name: string; wave: string; data?: string[]; analogue?: unknown[] }

function readSample(slug: string) {
  const source = readFileSync(join(process.cwd(), 'public/samples', `undulate-${slug}.json`), 'utf8');
  const root = JSON.parse(source) as { signal: Lane[] };
  const parsed = parseCodeToDiagram(source, { preferUndulate: true });
  if (parsed.ok === false) throw new Error(parsed.error);
  const signals = parsed.diagram.signals as Signal[];
  const digital = Object.fromEntries(root.signal.filter((lane) => !lane.analogue).map((lane) => {
    let previous = '';
    let dataIndex = 0;
    const values = [...lane.wave].map((char) => {
      if (/[=2-9]/.test(char)) previous = lane.data![dataIndex++];
      else if (char !== '.') previous = char;
      expect(previous, `${lane.name}: no value to extend`).not.toBe('');
      return previous;
    });
    expect(dataIndex).toBe(lane.data?.length ?? 0);
    return [lane.name, values];
  }));
  return { diagram: parsed.diagram, signals, digital, root };
}

describe('worked Undulate teaching traces', () => {
  it('exchanges precisely eight SPI Mode 0 bits, with stable data at each sampling edge', () => {
    const { digital: trace } = readSample('spi-mode0');
    const rising = trace.SCLK.flatMap((level, halfCycle) => (
      level === '1' && trace.SCLK[halfCycle - 1] === '0' ? [halfCycle] : []
    ));
    const falling = trace.SCLK.flatMap((level, halfCycle) => (
      level === '0' && trace.SCLK[halfCycle - 1] === '1' ? [halfCycle] : []
    ));
    expect(rising).toEqual([2, 4, 6, 8, 10, 12, 14, 16]);
    expect(falling).toEqual([3, 5, 7, 9, 11, 13, 15, 17]);
    expect(rising.map((column) => trace.MOSI[column]).join('')).toBe((0xA5).toString(2));
    expect(rising.map((column) => trace.MISO[column]).join('')).toBe((0x3C).toString(2).padStart(8, '0'));

    for (const [bitIndex, column] of rising.entries()) {
      expect(trace.CS_n[column]).toBe('0');
      expect(trace.BIT[column]).toBe(`b${7 - bitIndex}`);
      for (const name of ['MOSI', 'MISO']) {
        expect(trace[name][column], `${name} setup for b${7 - bitIndex}`).toBe(trace[name][column - 1]);
      }
    }
    for (let column = 2; column < 18; column++) {
      expect(trace.CS_n[column]).toBe('0');
      for (const name of ['MOSI', 'MISO']) {
        if (trace[name][column] !== trace[name][column - 1]) {
          expect(falling, `${name} changed on a sampling edge`).toContain(column);
        }
      }
    }
    expect(trace.CS_n[1]).toBe('0');
    expect(trace.CS_n[18]).toBe('1');
    for (const column of [0, 18, 19]) {
      expect(trace.SCLK[column]).toBe('0');
      expect(trace.MISO[column]).toBe('z');
    }
  });

  it('derives every DAC trial and final ADC code from the held sample', () => {
    const { signals, digital: trace } = readSample('adc-conversion');
    const held = signals.find((signal) => signal.name === 'HELD (V)')!;
    const dac = signals.find((signal) => signal.name === 'DAC (V)')!;
    const vin = signals.find((signal) => signal.name === 'VIN (V)')!;
    const sample = vin.analogueCells![2].value;
    expect(sample).toBe(0.626);
    expect(held.analogueCells!.slice(0, 3).map((cell) => cell.value))
      .toEqual(vin.analogueCells!.slice(0, 3).map((cell) => cell.value));
    expect(trace.START[2]).toBe('1');
    let retained = 0;
    for (let bit = 7; bit >= 0; bit--) {
      const step = 10 - bit;
      const trial = retained | (1 << bit);
      expect(Number(trace['TRIAL[7:0]'][step])).toBe(trial);
      expect(dac.analogueCells![step].value).toBe(trial / 256);
      expect(held.analogueCells![step].value).toBe(sample);
      const keep = trial / 256 <= sample;
      expect(trace.KEEP[step]).toBe(keep ? '1' : '0');
      expect(trace.BUSY[step]).toBe('1');
      expect(trace.EOC[step]).toBe('0');
      expect(trace['DATA[7:0]'][step]).toBe('x');
      if (keep) retained = trial;
    }
    expect(retained).toBe(Math.floor(sample * 256));
    expect(retained).toBe(0xA0);
    expect(trace.BUSY[11]).toBe('0');
    expect(trace.EOC.flatMap((level, step) => level === '1' ? [step] : [])).toEqual([11]);
    expect(trace['DATA[7:0]'].slice(11)).toEqual(['0xA0', '0xA0', '0xA0']);
    expect(dac.analogueCells![11].value).toBe(retained / 256);
    expect(vin.analogueCells![11].value).toBe(0.9);
  });

  it('renders and round-trips the held analogue value across every continuation cell', () => {
    const { diagram, signals } = readSample('adc-conversion');
    const held = signals.find((signal) => signal.name === 'HELD (V)')!;
    const dac = signals.find((signal) => signal.name === 'DAC (V)')!;
    const points = analoguePathPoints(held).filter((point) => point.step >= 3);
    expect(points.length).toBeGreaterThan(8);
    expect(points.every((point) => point.value === 0.626)).toBe(true);
    const rows = buildRowLayout(signals);
    expect(rows.find((row) => row.id === held.id)!.y).toBe(rows.find((row) => row.id === dac.id)!.y);

    const reimported = parseCodeToDiagram(JSON.stringify(toUndulateJSON(diagram)), { preferUndulate: true });
    if (reimported.ok === false) throw new Error(reimported.error);
    const roundTripHeld = (reimported.diagram.signals as Signal[]).find((signal) => signal.name === held.name)!;
    expect(roundTripHeld.analogueMin).toBe(0);
    expect(roundTripHeld.analogueMax).toBe(1);
    expect(roundTripHeld.analogueCells!.map((cell) => cell.value))
      .toEqual(held.analogueCells!.map((cell) => cell.value));
    expect(analoguePathPoints(roundTripHeld)).toEqual(analoguePathPoints(held));
  });

  it.each(['spi-mode0', 'adc-conversion'])('%s remains editable and its lesson targets real waveform columns', (slug) => {
    const { diagram, signals, root } = readSample(slug);
    const duration = root.signal[0].wave.length;
    expect(duration).toBeLessThanOrEqual(24);
    expect(root.signal.every((lane) => lane.wave.length === duration)).toBe(true);
    expect(Object.keys(diagram.compatibility?.opaqueUndulate?.signals ?? {})).toEqual([]);
    const names = signals.map((signal) => signal.name);
    const lesson = UNDULATE_LESSONS[`undulate/${slug}`];
    let previousEnd = 0;
    for (const stage of lesson.stages) {
      expect(stage.start).toBeGreaterThanOrEqual(previousEnd);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.end).toBeLessThanOrEqual(duration);
      for (const name of stage.signals) expect(names).toContain(name);
      previousEnd = stage.end;
    }
  });
});
