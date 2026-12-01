import { isClockBitState } from '../shared/bitToggle';
import type { DiagramState } from '../shared/types';
import { isSubcycleWaveLane } from '../wavedromBridge/laneWaveOps';
import { buildCycleTable, cycleTableLanes } from './cycleTable';
import { busBits, MAX_BITS } from './digitalBus';

/** Capture the same pre-edge samples shown by cycle-table export. */
export function stimulusModel(diagram: DiagramState) {
  const lanes = cycleTableLanes(diagram);
  const table = buildCycleTable(diagram, lanes);
  const used = new Set<string>();
  const inputs = lanes.map(({ name, signal }, index) => {
    const range = signal.type === 'vector' && /\[(\d+)\s*:\s*(\d+)\]\s*$/.exec(signal.name);
    const portLabel = range ? name.replace(/\s*\[\d+\s*:\s*\d+\](?=\s*(?:\(\d+\))?$)/, '') : name;
    const stem = portLabel.trim().replace(/[^a-zA-Z0-9_]+/g, '_');
    const base = 'drive_' + (stem || 'signal');
    let port = base;
    for (let n = 2; used.has(port); n++) port = base + '_' + n;
    used.add(port);
    let reason = '';
    if (signal.type === 'analogue') reason = 'Analogue lane';
    else if (signal.sourceWaveData || isSubcycleWaveLane(signal)) reason = 'Mixed or sub-cycle lane';
    else if (signal.states.some(isClockBitState)) reason = 'Clock lane';
    return { id: signal.id, name, port, index: index + 1,
      range: range ? [Number(range[1]), Number(range[2])] : null, reason };
  });
  return { inputs, table, imported: diagram.compatibility?.importMode === 'event-compressed-vcd' };
}

function generatedHalfPeriodNs(periodNs: number, cycles: number): number {
  const halfFs = Math.round(periodNs * 500_000);
  if (!Number.isSafeInteger(halfFs) || halfFs < 1 || halfFs / 500_000 !== periodNs) {
    throw Error('Choose a positive clock period whose half-period is a whole number of femtoseconds.');
  }
  if (BigInt(halfFs) * BigInt(2 * cycles + 1) > (1n << 64n) - 1n) throw Error('This period exceeds the simulator time range.');
  return halfFs / 1e6;
}

export function buildStimulus(model: ReturnType<typeof stimulusModel>, ids: ReadonlySet<string>, clock: number | 'testbench') {
  if (model.table.clipped) throw Error('The diagram exceeds the cycle-table limit for stimulus export.');
  const cycles = model.table.rows.length;
  const external = clock === 'testbench';
  const selected = model.inputs.filter(input => ids.has(input.id));
  if (!selected.length) throw Error('Select at least one DUT input.');
  const ports = selected.map(input => {
    if (input.reason) throw Error(`${input.name} cannot be driven as cycle data.`);
    let width = 1;
    const values = model.table.rows.map((row, cycle) => {
      const value = row[input.index];
      const bits = value === '' ? 'x' : busBits(value, model.imported);
      if (bits === null) throw Error(`${input.name}, cycle ${cycle}: “${value}” has no four-state numeric value. Use a number, X, or Z.`);
      width = Math.max(width, bits.length);
      return bits;
    });
    if (input.range) {
      if (!input.range.every(Number.isSafeInteger)) throw Error(`Invalid bit range on ${input.name}.`);
      width = Math.abs(input.range[0] - input.range[1]) + 1;
    }
    if (width > MAX_BITS) throw Error(`${input.name} exceeds the supported bus width.`);
    const literals = values.map(bits => {
      if (bits.length > width && /[^0]/.test(bits.slice(0, -width))) throw Error(`A value exceeds the declared width of ${input.name}.`);
      const data = bits.slice(-width);
      if (width > 1 && /^[01]+$/.test(data)) {
        return `${width}'h${BigInt('0b' + data).toString(16).padStart(Math.ceil(width / 4), '0')}`;
      }
      return `${width}'b${data}`;
    });
    const range = input.range ? `[${input.range[0]}:${input.range[1]}] ` : width > 1 ? `[${width - 1}:0] ` : '';
    return { name: input.port, range, literals };
  });

  const lines = [
    '// Generated synchronous stimulus. Connect these outputs to your DUT inputs.',
    ...(model.imported ? ['// Imported VCD event columns have been assigned a new clock period.'] : []),
    'module waves_stimulus (',
    [external ? '  input wire clk' : '  output logic clk', '  output logic done',
      ...ports.map(p => '  output logic ' + p.range + p.name)].join(',\n'),
    ');', '  timeunit 1ns;', '  timeprecision 1fs;',
  ];
  if (external) {
    lines.push('', '  task automatic tick();', '    @(posedge clk);', '    @(negedge clk);');
  } else {
    lines.push(`  localparam realtime HALF_PERIOD = ${generatedHalfPeriodNs(clock, cycles)}; // ns`, '',
      '  task automatic tick();', "    #HALF_PERIOD clk = 1'b1;", "    #HALF_PERIOD clk = 1'b0;");
  }
  lines.push('  endtask', '', '  initial begin');
  if (!external) lines.push("    clk = 1'b0;");
  lines.push("    done = 1'b0;");
  for (let i = 0; i < cycles; i++) {
    lines.push('', `    // Cycle ${i}`);
    for (const p of ports) {
      if (i === 0 || p.literals[i] !== p.literals[i - 1]) lines.push(`    ${p.name} = ${p.literals[i]};`);
    }
    if (i === 0) lines.push(external
      ? "    wait (clk === 1'b0); // Arm cycle 0 from a known low clock."
      : '    #HALF_PERIOD; // First rising edge is at the end of cycle 0.');
    lines.push('    tick();');
  }
  lines.push("    done = 1'b1;", '  end', 'endmodule', '');
  return { text: lines.join('\n'), cycles, ports };
}
