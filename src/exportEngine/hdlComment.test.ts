import { describe, expect, it } from 'vitest';
import apb from '../../public/samples/amba-apb-write.json';
import { fromWavedromJSON } from '../wavedromBridge/fromWavedromJSON';
import { buildHdlComment } from './hdlComment';

describe('HDL comment export', () => {
  it('aligns APB setup, access and bus values to the same cycle ruler', () => {
    const diagram = fromWavedromJSON(apb);
    const lines = buildHdlComment(diagram, 'systemverilog').trimEnd().split('\n');
    const origin = lines[0]!.indexOf('0');
    const trace = (name: string) => lines.find((line) => line.startsWith('// ' + name))!.slice(origin);
    expect(trace('PCLK')).toBe('/--\\__'.repeat(8));
    expect(trace('PSEL')).toBe('_'.repeat(12) + '/' + '-'.repeat(11) + '\\' + '_'.repeat(23));
    expect(trace('PENABLE').indexOf('/')).toBe(18);
    expect(trace('PWDATA').slice(12, 24)).toBe('[0xDEADBEEF]');
    expect(lines[0]!.indexOf('3')).toBe(origin + 18);
    expect(buildHdlComment(diagram, 'vhdl')).toBe(
      buildHdlComment(diagram, 'systemverilog').replace(/^\/\//gm, '--'),
    );
  });

  it('keeps long values, group order, and multiline labels inside HDL comments', () => {
    const diagram = fromWavedromJSON({ signal: [['Ports', {
      name: 'bus\nvalue', wave: '==', data: ['first long value', 'data\nsecond'],
    }], { name: 'clk', wave: 'n.' }] });
    const text = buildHdlComment(diagram, 'vhdl');
    expect(text).toContain('-- Ports\n--   bus value');
    expect(text).toContain('[ @1 ][ @2 ]');
    expect(text).toContain('@2 = data second');
    expect(text).toContain('\\__/--\\__/--');
    expect(text.trimEnd().split('\n').every((line) => line.startsWith('--'))).toBe(true);
  });

  it('identifies timing that cannot be drawn on the fixed ASCII grid', () => {
    const diagram = fromWavedromJSON({ signal: [
      { name: 'slow', wave: 'P.', period: 2 }, { name: 'shifted', wave: '01', phase: 0.5 },
      { name: 'gap', wave: '0|1' }, { name: 'glitch', wave: '00' },
    ] });
    const text = buildHdlComment(diagram, 'vhdl');
    expect(text.match(/\[custom lane timing\]/g)).toHaveLength(2);
    expect(text).toContain('______  //');
    expect(text).toContain('______/\\____');
  });
});
