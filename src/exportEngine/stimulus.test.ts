import { describe, expect, it } from 'vitest';
import apb from '../../public/samples/amba-apb-write-wait.json';
import { fromWavedromJSON } from '../wavedromBridge/fromWavedromJSON';
import { buildStimulus, stimulusModel } from './stimulus';

describe('synchronous digital stimulus', () => {
  it('emits only marked requester inputs for each rising edge, including the final cycle', () => {
    const model = stimulusModel(fromWavedromJSON(apb));
    const names = ['PSEL', 'PENABLE', 'PWRITE', 'PADDR', 'PWDATA'];
    const ids = new Set(model.inputs.filter(i => names.includes(i.name)).map(i => i.id));
    const { text, cycles } = buildStimulus(model, ids, 10);
    expect(cycles).toBe(10);
    expect(text.split('\n').filter(line => line.trim() === 'tick();')).toHaveLength(10);
    expect(text).toContain("drive_PWDATA = 32'h0000002a;");
    expect(text).toContain("drive_PADDR = 16'h1000;");
    expect(text).not.toMatch(/PREADY|PSLVERR/);
    expect(text).toContain("// Cycle 9\n    tick();\n    done = 1'b1;");
    expect(() => buildStimulus(model, ids, 0.000001)).toThrow(/femtoseconds/);
    expect(() => buildStimulus(model, new Set(), 10)).toThrow(/Select/);
    expect(() => buildStimulus(model, new Set([model.inputs[0]!.id]), 10)).toThrow(/clock|cycle data/i);
  });

  it('preserves four-state literals, explicit bus indices and unique legal port names', () => {
    const model = stimulusModel(fromWavedromJSON({ signal: [['port', { name: 'q-x [0:3]', wave: '==', data: ['0b10xz', 'z'] },
      { name: 'q_x', wave: '01' }]] }));
    const { text } = buildStimulus(model, new Set(model.inputs.map(i => i.id)), 2.5);
    expect(text).toContain('output logic [0:3] drive_port_q_x');
    expect(text).toContain('output logic drive_port_q_x_2');
    expect(text).toContain("4'b10xz");
    expect(text).toContain("4'bz");
    expect(text).toContain('HALF_PERIOD = 1.25;');
  });

  it('uses the edges of a testbench clock even when the diagram has no clock lane', () => {
    const model = stimulusModel(fromWavedromJSON({ signal: [{ name: 'req', wave: '010' }] }));
    const ids = new Set([model.inputs[0]!.id]);
    const { text } = buildStimulus(model, ids, 'testbench');
    expect(text).toContain('input wire clk');
    expect(text).toContain('@(posedge clk);\n    @(negedge clk);');
    expect(text).not.toMatch(/HALF_PERIOD|#|\bclk\s*=(?!=)/);
    expect(text).toContain("drive_req = 1'b0;\n    wait (clk === 1'b0);");
    expect(text.split('\n').filter(line => line.trim() === 'tick();')).toHaveLength(3);
    expect(text.split('// Cycle 1')[1]).toBe(buildStimulus(model, ids, 10).text.split('// Cycle 1')[1]);
  });

  it('rejects a symbolic or overflowing marked input but permits an unmarked reference lane', () => {
    const model = stimulusModel(fromWavedromJSON({ signal: [
      { name: 'valid', wave: '01' }, { name: 'state', wave: '=.', data: ['IDLE'] },
      { name: 'byte [3:0]', wave: '=.', data: ['0x12'] },
    ] }));
    expect(() => buildStimulus(model, new Set([model.inputs[1]!.id]), 10)).toThrow(/IDLE/);
    expect(() => buildStimulus(model, new Set([model.inputs[2]!.id]), 10)).toThrow(/width/);
    expect(buildStimulus(model, new Set([model.inputs[0]!.id]), 10).ports).toHaveLength(1);
  });
});
