import { describe, expect, it } from 'vitest';
import apb from '../../public/samples/amba-apb-write.json';
import { fromWavedromJSON } from '../wavedromBridge/fromWavedromJSON';
import { buildVcd } from './exportVcd';

describe('digital VCD export', () => {
  it('emits APB clock half-cycles, exact bus values and the final hold interval', () => {
    const t = buildVcd(fromWavedromJSON(apb), 10, 'ns');
    expect(t.warnings).toEqual([]);
    expect(t.signalCount).toBe(8);
    expect(t.text).toContain('$var wire 32 s6 PWDATA [31:0] $end');
    expect(t.text).toContain('#5\n0s1\n#10\n1s1');
    expect(t.text).toContain('#20\n1s1\n1s2\n1s4\nb0001000000000000 s5\nb11011110101011011011111011101111 s6');
    expect(t.text).toContain('#30\n1s1\n1s3\n');
    expect(t.text).toContain('#40\n1s1\n0s2\n0s3\n0s4\nbx s5\nbx s6');
    expect(t.text).toMatch(/#75\n0s1\n#80\n$/);
  });

  it('selects a finer timescale to preserve fractional edges or reports unrepresentable timing', () => {
    const diagram = fromWavedromJSON({ signal: [{ name: 'clk', wave: 'N.' }] });
    expect(buildVcd(diagram, 1, 'ns').text).toContain('#500\n1s1\n#1000\n0s1');
    expect(buildVcd(diagram, 1, 'ns').timescale).toBe('ps');
    expect(() => buildVcd(diagram, 1, 'fs')).toThrow(/timescale/);
    expect(() => buildVcd(diagram, 0, 'ns')).toThrow(/positive/);
  });

  it('clips negative time, preserves native clock duty, and ends short lanes at X', () => {
    const d = fromWavedromJSON({ signal: [{name: 'clk', wave: 'P'}, {name: 'end', wave: '1...'}] });
    const s = d.signals[0]!;
    if (s.type !== 'bit') throw Error('Expected a bit lane');
    s.digitalTiming = { ticksPerStep: 4, phaseTicks: 2, cells: [
      {state:'P', durationTicks:8, dutyTicks:1}, {state:'N',durationTicks:4, dutyTicks:3},
    ] };
    const t = buildVcd(d, 4, 'us');
    expect(t.text).toContain('$dumpvars\n0s1\n1s2\n$end');
    expect(t.text).toContain('#9\n1s1\n#10\nxs1\n#16');
  });

  it('honors period and phase and safely disambiguates names within scopes', () => {
    const d = fromWavedromJSON({ signal: [['ports', {name:'a b',wave:'01',period:2,phase:-1},{name:'a_b',wave:'1'}]] });
    const t = buildVcd(d, 1, 'ns');
    expect(t.text).toContain('$scope module ports $end\n$var wire 1 s1 a_b $end\n$var wire 1 s2 a_b_2 $end');
    expect(t.text).toContain('#3\n1s1\n#5');
  });

  it('retimes VCD imports explicitly and retains the original binary labels and declared range', () => {
    const d = fromWavedromJSON({signal:[{name:'data [7:4]',wave:'==',data:['0011','1010']}],
      'x-waves-gui':{importMode:'event-compressed-vcd'}});
    const t = buildVcd(d, 10, 'ns');
    expect(t.warnings.join(' ')).toContain('event order only');
    expect(t.text).toContain('original timestamps unavailable');
    expect(t.text).toContain('$var wire 4 s1 data [7:4] $end');
    expect(t.text).toContain('#10\nb1010 s1');
  });

  it('reports symbolic labels and omitted analogue lanes and preserves Z', () => {
    const d = fromWavedromJSON({signal:[{name:'data',wave:'===',data:['0bzz','IDLE','15']},{name:'v',wave:'0'}]});
    const s=d.signals[1]!;
    if (s.type === 'group') throw Error('Expected a lane');
    s.type='analogue';
    const t=buildVcd(d, 2, 'ns');
    expect(t.signalCount).toBe(1);
    expect(t.warnings.join(' ')).toMatch(/symbolic.*omitted/);
    expect(t.text).toContain('bzz s1\n$end\n#2\nbx s1\n#4\nb1111 s1');
  });
});
