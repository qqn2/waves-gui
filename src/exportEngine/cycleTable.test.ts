import { describe, expect, it } from 'vitest';
import apb from '../../public/samples/amba-apb-write.json';
import { fromWavedromJSON } from '../wavedromBridge/fromWavedromJSON';
import { buildCycleTable, serializeCycleTable } from './cycleTable';

describe('cycle table export', () => {
  it('samples APB setup, completion and idle at the right boundaries', () => {
    const table = buildCycleTable(fromWavedromJSON(apb));
    expect(table.headers).toEqual(['Cycle', 'PCLK', 'PSEL', 'PENABLE', 'PWRITE', 'PADDR', 'PWDATA', 'PREADY', 'PSLVERR']);
    expect(table.rows).toHaveLength(8);
    expect(table.rows[2]).toEqual(['2', '0', '1', '0', '1', '0x1000', '0xDEADBEEF', '1', '0']);
    expect(table.rows[3]).toEqual(['3', '0', '1', '1', '1', '0x1000', '0xDEADBEEF', '1', '0']);
    expect(table.rows[4]).toEqual(['4', '0', '0', '0', '0', 'X', 'X', '1', '0']);
  });

  it('honors phase, period and the level just before a clock transition', () => {
    const diagram = fromWavedromJSON({ signal: [
      { name: 'slow', wave: 'P.', period: 2 }, { name: 'shift', wave: '0z', phase: -1, period: 1 },
      { name: 'extent', wave: '1...' },
    ] });
    const { rows } = buildCycleTable(diagram);
    expect(rows.map((row) => row[1])).toEqual(['1', '0', '1', '0']);
    expect(rows.map((row) => row[2])).toEqual(['', '0', 'Z', '']);
  });

  it('uses native digital durations and duty ticks on either side of a phase shift', () => {
    const diagram = fromWavedromJSON({ signal: [{ name: 'native', wave: '0...' }] });
    const lane = diagram.signals[0]!;
    if (lane.type !== 'bit') throw Error('Expected a bit lane');
    lane.digitalTiming = { ticksPerStep: 4, phaseTicks: 1, cells: [
      { state: 'N', durationTicks: 8, dutyTicks: 5 }, { state: '1', durationTicks: 4 },
    ] };
    expect(buildCycleTable(diagram).rows.map((row) => row[1])).toEqual(['0', '1', '', '']);
  });

  it('includes the full span of a stretched bus even when it is the only lane', () => {
    const diagram = fromWavedromJSON({ signal: [{ name: 'bus', wave: '==', data: ['A', 'B'], period: 2 }] });
    expect(buildCycleTable(diagram).rows).toEqual([['0', 'A'], ['1', 'A'], ['2', 'B'], ['3', 'B']]);
  });

  it('keeps grouped and duplicate signal names distinct and marks gaps and unsupported lanes', () => {
    const diagram = fromWavedromJSON({ signal: [
      ['ports', { name: 'q', wave: '0|' }, {}, { name: 'q', wave: '1.' }],
      { name: 'Cycle', wave: '0.' },
    ] });
    const lane = diagram.signals[1]!;
    if (lane.type === 'group') throw Error('Expected a signal');
    lane.type = 'analogue';
    const table = buildCycleTable(diagram);
    expect(table.headers).toEqual(['Cycle', 'ports / q', 'ports / q (2)', 'Cycle (2)']);
    expect(table.rows[1]).toEqual(['1', 'GAP', '1', 'N/A']);
    expect(table.hasUnavailable && table.hasGaps).toBe(true);
  });

  it('quotes separators, quotes and line breaks and keeps formula-like labels literal', () => {
    const table = { headers: ['Cycle', '=sig'], rows: [['0', 'a,b\t"c"\nd'], ['1', '@SUM(1)']],
      hasGaps: false, hasUnavailable: false, clipped: false };
    expect(serializeCycleTable(table, 'csv')).toBe('Cycle,\'=sig\r\n0,"a,b\t""c""\nd"\r\n1,\'@SUM(1)\r\n');
    expect(serializeCycleTable(table, 'tsv')).toBe('Cycle\t\'=sig\r\n0\t"a,b\t""c""\nd"\r\n1\t\'@SUM(1)\r\n');
  });
});
