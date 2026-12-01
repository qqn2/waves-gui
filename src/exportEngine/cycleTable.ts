import { isClockBitState } from '../shared/bitToggle';
import { MAX_TOTAL_STEPS } from '../shared/constants';
import { signalDurationTicks, signalTiming, timingDurationTicks } from '../shared/fineTiming';
import { hasOpaqueMixedWave } from '../shared/mixedWave';
import type { BitState, DiagramState, Signal, SignalOrGroup } from '../shared/types';
import { segmentAtStep, VECTOR_UNKNOWN_LABEL } from '../shared/vectorSegments';
import { isSubcycleWaveLane } from '../wavedromBridge/laneWaveOps';

const unavailable = Symbol('unavailable sample');
const gap = Symbol('waveform gap');
type Sample = string | typeof unavailable | typeof gap;

export interface CycleTable {
  headers: string[];
  rows: string[][];
  hasUnavailable: boolean;
  hasGaps: boolean;
  clipped: boolean;
}

function bitValue(state: BitState, elapsed: number, firstInterval: number): Sample {
  if (isClockBitState(state)) {
    const startsHigh = state === 'p' || state === 'P';
    return (elapsed <= firstInterval) === startsHigh ? '1' : '0';
  }
  switch (state) {
    case '1': case 'h': case 'H': case 'u': return '1';
    case '0': case 'l': case 'L': case 'd': return '0';
    case 'x': case 'X': return 'X';
    case 'z': return 'Z';
    default: return unavailable;
  }
}

/** Sample the left limit of each right boundary. A transition on the edge belongs to the next cycle. */
function sampleLane(signal: Signal, count: number): Sample[] {
  if (signal.type === 'analogue' || hasOpaqueMixedWave(signal) || isSubcycleWaveLane(signal)) {
    return Array<Sample>(count).fill(unavailable);
  }
  const timing = signalTiming(signal);
  const ticks = timing?.ticksPerStep ?? 1;
  const phase = timing?.phaseTicks ?? signal.phase ?? 0;
  const period = signal.period ?? 1;
  let index = 0;
  let cellStart = -phase;
  return Array.from({ length: count }, (_, cycle) => {
    const edge = (cycle + 1) * ticks;
    if (timing) {
      while (index < timing.cells.length && edge > cellStart + timing.cells[index]!.durationTicks) {
        cellStart += timing.cells[index]!.durationTicks;
        index++;
      }
      if (index >= timing.cells.length || edge <= cellStart) return '';
    } else {
      index = Math.ceil((edge + phase) / period) - 1;
      if (index < 0) return '';
      cellStart = index * period - phase;
    }
    if (signal.stepGaps?.[index]) return gap;
    if (signal.type === 'vector') {
      const value = segmentAtStep(signal.segments, index)?.value ?? '';
      return value === VECTOR_UNKNOWN_LABEL ? 'X' : value;
    }
    const cell = signal.digitalTiming?.cells[index];
    const state = cell?.state ?? signal.states[index];
    if (!state) return '';
    return bitValue(state, edge - cellStart, cell?.dutyTicks ?? (cell?.durationTicks ?? period) / 2);
  });
}

export function cycleTableLanes(diagram: DiagramState) {
  const used = new Set([diagram.compatibility?.importMode === 'event-compressed-vcd' ? 'Event' : 'Cycle']);
  const lanes: { name: string; signal: Signal }[] = [];
  function visit(items: SignalOrGroup[], parents: string[]) {
    for (const item of items) {
      if (item.type === 'spacer') continue;
      const path = [...parents, item.name || '(unnamed)'];
      if (item.type === 'group') {
        visit(item.children, path);
        continue;
      }
      const base = path.join(' / ');
      let name = base;
      for (let suffix = 2; used.has(name); suffix++) name = `${base} (${suffix})`;
      used.add(name);
      lanes.push({ name, signal: item });
    }
  }
  visit(diagram.signals, []);
  return lanes;
}

export function buildCycleTable(diagram: DiagramState, lanes = cycleTableLanes(diagram)): CycleTable {
  const index = diagram.compatibility?.importMode === 'event-compressed-vcd' ? 'Event' : 'Cycle';
  const headers = [index, ...lanes.map(lane => lane.name)];
  let extent = diagram.config.totalSteps;
  // A stretched or phase-shifted lane can extend beyond the base grid.
  for (const { signal } of lanes) {
    if (isSubcycleWaveLane(signal)) continue;
    const timing = signalTiming(signal);
    const end = timing
      ? (timingDurationTicks(timing) - timing.phaseTicks) / timing.ticksPerStep
      : signalDurationTicks(signal, 1) * (signal.period ?? 1) - (signal.phase ?? 0);
    extent = Math.max(extent, Math.ceil(end));
  }
  const count = Math.min(extent, MAX_TOTAL_STEPS);
  const rows = Array.from({ length: count }, (_, i) => [String(i)]);
  let hasUnavailable = false;
  let hasGaps = false;
  for (const { signal } of lanes) {
    const values = sampleLane(signal, count);
    hasUnavailable ||= values.includes(unavailable);
    hasGaps ||= values.includes(gap);
    rows.forEach((row, i) => {
      const value = values[i]!;
      row.push(value === unavailable ? 'N/A' : value === gap ? 'GAP' : value);
    });
  }
  return { headers, rows, hasUnavailable, hasGaps, clipped: extent > count };
}

export function serializeCycleTable(table: CycleTable, format: 'csv' | 'tsv'): string {
  const delimiter = format === 'csv' ? ',' : '\t';
  function field(value: string): string {
    // Spreadsheet applications may evaluate formula-like labels even in quoted fields.
    const literal = /^(?:[\t\r\n]|\s*[=+@-])/u.test(value) && !/^-?\d+(?:\.\d+)?$/u.test(value)
      ? "'" + value : value;
    return literal.includes(delimiter) || /["\r\n]/u.test(literal)
      ? '"' + literal.replaceAll('"', '""') + '"' : literal;
  }
  return [table.headers, ...table.rows].map((row) => row.map(field).join(delimiter)).join('\r\n') + '\r\n';
}
