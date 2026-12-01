import { isClockBitState } from '../shared/bitToggle';
import { signalTiming } from '../shared/fineTiming';
import { hasOpaqueMixedWave } from '../shared/mixedWave';
import type { BitState, DiagramState, Signal, SignalOrGroup } from '../shared/types';
import { segmentAtStep } from '../shared/vectorSegments';
import { isSubcycleWaveLane } from '../wavedromBridge/laneWaveOps';

export const TIME_UNITS = ['s', 'ms', 'us', 'ns', 'ps', 'fs'] as const;
export type TimeUnit = typeof TIME_UNITS[number];
const MAX_BITS = 16_384;

interface Lane {
  id: string;
  name: string;
  width: number;
  changes: Map<number, string>;
  end: number;
}

export interface VcdTrace {
  text: string;
  timescale: TimeUnit;
  duration: number;
  signalCount: number;
  timestampCount: number;
  warnings: string[];
  preview: { time: number; changes: string }[];
}

function busBits(label: string, imported: boolean): string | null {
  const value = label.trim().toLowerCase();
  if (/^[xz]$/.test(value)) return value;
  if (/^0b[01xz]+$/.test(value)) return value.slice(2);
  if (/^0x[0-9a-fxz]+$/.test(value)) {
    return Array.from(value.slice(2), c => c === 'x' || c === 'z'
      ? c.repeat(4) : parseInt(c, 16).toString(2).padStart(4, '0')).join('');
  }
  if (imported && /^[01xz]+$/.test(value)) return value;
  return /^\d+$/.test(value) ? BigInt(value).toString(2) : null;
}

function logic(state: BitState | undefined): string {
  switch (state) {
    case '0': case 'l': case 'L': case 'd': return '0';
    case '1': case 'h': case 'H': case 'u': return '1';
    case 'z': return 'z';
    default: return 'x';
  }
}

function uniqueName(raw: string, used: Set<string>): string {
  const base = (raw.trim() || 'unnamed').replace(/[^a-zA-Z0-9_]/g, '_').replace(/^(?=\d)/, '_');
  let name = base;
  for (let i = 2; used.has(name); i++) name = `${base}_${i}`;
  used.add(name);
  return name;
}

function makeLane(signal: Signal, id: string, name: string, rangeWidth: number | undefined,
  imported: boolean, warnings: Set<string>): Lane {
  const values = new Map<string, string>();
  let width = rangeWidth ?? 1;
  for (const seg of signal.segments) {
    if (values.has(seg.value)) continue;
    let bits = busBits(seg.value, imported);
    if (bits === null) {
      bits = 'x';
      warnings.add(`${name}: empty or symbolic bus labels become X.`);
    }
    if (rangeWidth === undefined) width = Math.max(width, bits.length);
    if (rangeWidth !== undefined && bits.length > rangeWidth) {
      if (/[^0]/.test(bits.slice(0, -rangeWidth))) throw Error(`A value in ${name} exceeds its declared width.`);
      bits = bits.slice(-rangeWidth);
    }
    values.set(seg.value, bits);
  }
  if (!Number.isSafeInteger(width) || width < 1 || width > MAX_BITS) throw Error(`Unsupported signal width for ${name}.`);
  const changes = new Map<number, string>([[0, 'x']]);
  let last = 'x';
  function emit(time: number, bits: string) {
    if (bits === last) return;
    changes.set(Math.max(0, time), bits);
    last = bits;
  }
  const timing = signalTiming(signal);
  const ticks = timing?.ticksPerStep ?? 1;
  const phase = timing?.phaseTicks ?? signal.phase ?? 0;
  const period = signal.period ?? 1;
  let start = -phase;
  const length = timing?.cells.length ?? (signal.type === 'bit' ? signal.states.length
    : signal.segments.reduce((n, seg) => Math.max(n, seg.endStep), signal.stepGaps?.length ?? 0));
  if (signal.stepGlitches?.some(Boolean)) warnings.add(`${name}: boundary glitch markers have no duration and are omitted.`);
  if (signal.slewing || timing?.slewing) warnings.add(`${name}: VCD records ideal digital transitions without slew.`);
  for (let i = 0; i < length; i++) {
    const cell = timing?.cells[i];
    const duration = cell?.durationTicks ?? period;
    const time = start / ticks;
    if (signal.stepGaps?.[i]) {
      emit(time, 'x');
      warnings.add(`${name}: time gaps become X.`);
    } else if (signal.type === 'vector') {
      const seg = segmentAtStep(signal.segments, i);
      emit(time, seg ? values.get(seg.value)! : 'x');
    } else {
      const state = signal.digitalTiming?.cells[i]?.state ?? signal.states[i];
      if (state && isClockBitState(state)) {
        const rising = state === 'P' || state === 'p';
        const first = cell?.dutyTicks ?? duration / 2;
        if (first > 0) emit(time, rising ? '1' : '0');
        if (first < duration) emit((start + first) / ticks, rising ? '0' : '1');
      } else {
        const bits = logic(state);
        if (state === 'u' || state === 'd') warnings.add(`${name}: weak pull levels are exported as logic values.`);
        if (bits === 'x' && state !== 'x' && state !== 'X') warnings.add(`${name}: unsupported digital cells become X.`);
        emit(time, bits);
      }
    }
    start = timing ? start + duration : (i + 1) * period - phase;
  }
  return { id, name, width, changes, end: Math.max(0, start / ticks) };
}

function previewValue(bits: string, width: number): string {
  if (/^[01]+$/.test(bits) && width > 1) return '0x' + BigInt('0b' + bits).toString(16).toUpperCase();
  return bits.toUpperCase();
}

export function buildVcd(diagram: DiagramState, cycleDuration: number, unit: TimeUnit): VcdTrace {
  if (!Number.isFinite(cycleDuration) || cycleDuration <= 0) throw Error('Enter a positive cycle duration.');
  const imported = diagram.compatibility?.importMode === 'event-compressed-vcd';
  const warnings = new Set<string>();
  if (imported) warnings.add('This VCD import retained event order only. The selected duration assigns new, equally spaced event columns.');
  const declarations = ['$scope module diagram $end'];
  const lanes: Lane[] = [];

  function visit(items: SignalOrGroup[], path: string) {
    const names = new Set<string>();
    for (const item of items) {
      if (item.type === 'spacer') continue;
      const range = item.type === 'vector' && /\s*\[(\d+)\s*:\s*(\d+)\]\s*$/.exec(item.name);
      const raw = range ? item.name.slice(0, range.index) : item.name;
      const ref = uniqueName(raw, names);
      const name = path + ref;
      if (raw.trim() !== ref) warnings.add(`“${raw}” is named ${name} in the VCD.`);
      if (item.type === 'group') {
        declarations.push(`$scope module ${ref} $end`);
        visit(item.children, name + '.');
        declarations.push('$upscope $end');
        continue;
      }
      const omitted = item.type === 'analogue' ? 'Analogue'
        : hasOpaqueMixedWave(item) ? 'Mixed bus/scalar' : isSubcycleWaveLane(item) ? 'Sub-cycle' : null;
      if (omitted) {
        warnings.add(`${omitted} lane ${name} is omitted.`);
        continue;
      }
      const width = range ? Math.abs(Number(range[1]) - Number(range[2])) + 1 : undefined;
      const lane = makeLane(item, 's' + (lanes.length + 1), name, width, imported, warnings);
      lanes.push(lane);
      const suffix = range ? ` [${range[1]}:${range[2]}]` : lane.width > 1 ? ` [${lane.width - 1}:0]` : '';
      declarations.push(`$var wire ${lane.width} ${lane.id} ${ref}${suffix} $end`);
    }
  }
  visit(diagram.signals, '');
  if (!lanes.length) throw Error('Add a supported digital signal to export a VCD.');
  const end = lanes.reduce((n, lane) => Math.max(n, lane.end), diagram.config.totalSteps);
  const times = new Set([end]);
  for (const lane of lanes) {
    if (lane.end < end && [...lane.changes.values()].at(-1) !== 'x') lane.changes.set(lane.end, 'x');
    for (const time of lane.changes.keys()) times.add(time);
  }
  const boundaries = [...times];
  let scale = cycleDuration;
  let index = TIME_UNITS.indexOf(unit);
  while (!boundaries.every(time => {
    const tick = time * scale;
    const tolerance = Math.min(1e-6, 4 * Number.EPSILON * Math.max(1, Math.abs(tick)));
    return Number.isSafeInteger(Math.round(tick)) && Math.abs(tick - Math.round(tick)) <= tolerance
      && (time === 0 || tick >= 1);
  })) {
    if (++index === TIME_UNITS.length) throw Error('The edges cannot be represented exactly at a standard VCD timescale. Choose a different cycle duration.');
    scale *= 1000;
  }
  const timescale = TIME_UNITS[index]!;
  // Different native timing tracks can compute the same physical edge via
  // different fractions. Emit a single group for each integral VCD tick.
  const groups = new Map<number, Map<Lane, string>>([[Math.round(end * scale), new Map()]]);
  for (const lane of lanes) {
    for (const [time, bits] of lane.changes) {
      const tick = Math.round(time * scale);
      const group = groups.get(tick) ?? new Map<Lane, string>();
      group.set(lane, bits);
      groups.set(tick, group);
    }
  }
  const lines = ['$version Waves GUI $end', `$timescale 1 ${timescale} $end`,
    `$comment One diagram column = ${cycleDuration} ${unit}.${imported ? ' Retimed event-compressed VCD; original timestamps unavailable.' : ''} $end`,
    ...declarations, '$upscope $end', '$enddefinitions $end'];
  const preview: VcdTrace['preview'] = [];
  for (const time of [...groups.keys()].sort((a, b) => a - b)) {
    const changes = groups.get(time)!;
    lines.push('#' + time);
    if (time === 0) lines.push('$dumpvars');
    for (const [lane, bits] of changes) {
      lines.push(lane.width === 1 ? bits + lane.id : `b${bits} ${lane.id}`);
    }
    if (time === 0) lines.push('$end');
    if (preview.length < 12) preview.push({
      time,
      changes: Array.from(changes, ([lane, bits]) => `${lane.name}=${previewValue(bits, lane.width)}`).join('  ') || 'End of trace',
    });
  }
  return { text: lines.join('\n') + '\n', timescale, duration: end * cycleDuration,
    signalCount: lanes.length, timestampCount: groups.size, warnings: [...warnings], preview };
}
