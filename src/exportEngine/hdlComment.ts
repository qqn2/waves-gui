import { signalTiming } from '../shared/fineTiming';
import { hasOpaqueMixedWave } from '../shared/mixedWave';
import type { BitState, DiagramState, Signal, SignalOrGroup } from '../shared/types';
import { isSubcycleWaveLane } from '../wavedromBridge/laneWaveOps';

export type CommentLanguage = 'systemverilog' | 'vhdl';

// Six columns leave three for each clock half and keep eight cycles under 80 columns.
const CELL = 6;

function asciiLabel(value: string): string {
  return Array.from(value.replace(/\s+/gu, ' ').trim(), (char) => {
    const code = char.codePointAt(0)!;
    if (code >= 32 && code < 127 && char !== '\\') return char;
    return '\\u{' + code.toString(16) + '}';
  }).join('');
}

function centered(text: string, width: number): string {
  return text.padStart(text.length + Math.floor((width - text.length) / 2)).padEnd(width);
}

function bitTrace(signal: Signal, count: number): string {
  let previous = '';
  function level(high: boolean, width: number, forceEdge = false): string {
    const line = high ? '-' : '_';
    const drawEdge = forceEdge || (previous !== '' && previous !== line);
    previous = line;
    return drawEdge ? (high ? '/' : '\\') + line.repeat(width - 1) : line.repeat(width);
  }

  return Array.from({ length: count }, (_, step) => {
    const state: BitState | undefined = signal.digitalTiming?.cells[step]?.state ?? signal.states[step];
    if (signal.stepGaps?.[step]) {
      previous = '';
      return centered('//', CELL);
    }
    const glitch = step > 0 && signal.stepGlitches?.[step - 1];
    if (state === 'p' || state === 'P' || state === 'N' || state === 'n') {
      const rising = state.toLowerCase() === 'p';
      return level(rising, CELL / 2, true) + level(!rising, CELL / 2);
    }
    if (state && '01hHlL'.includes(state)) {
      const high = '1hH'.includes(state);
      if (glitch) return level(!high, 1, true) + level(high, CELL - 1, true);
      return level(high, CELL);
    }
    previous = '';
    return state ? centered(state, CELL) : ' '.repeat(CELL);
  }).join('');
}

function busTrace(signal: Signal, count: number, legend: Map<string, string>): string {
  const line = Array<string>(count * CELL).fill(' ');
  for (const span of signal.segments) {
    const start = Math.max(0, span.startStep) * CELL;
    const end = Math.min(count, span.endStep) * CELL;
    if (end <= start) continue;
    let label = asciiLabel(span.value);
    if (label.length > end - start - 2) {
      const key = legend.get(label) ?? '@' + (legend.size + 1).toString(36).toUpperCase();
      legend.set(label, key);
      label = key;
    }
    // Segment boundaries stay at their real cycles, even for a long value.
    const width = end - start;
    const box = label.length <= width - 2
      ? '[' + centered(label, width - 2) + ']'
      : centered(label, width);
    for (let i = start; i < end; i++) line[i] = box[i - start]!;
  }
  return line.join('');
}

function laneSummary(signal: Signal): string | undefined {
  if (signal.type === 'analogue') return '[analogue waveform]';
  if (hasOpaqueMixedWave(signal)) return '[mixed bus/scalar waveform]';
  if (isSubcycleWaveLane(signal)) return '[sub-cycle waveform]';
  const timing = signalTiming(signal);
  if ((signal.phase ?? 0) !== 0 || (signal.period ?? 1) !== 1 || (timing && (
    timing.phaseTicks !== 0 || timing.cells.some((cell) =>
      cell.durationTicks !== timing.ticksPerStep ||
      (cell.dutyTicks !== undefined && cell.dutyTicks * 2 !== cell.durationTicks)
    )
  ))) return '[custom lane timing]';
  if (signal.type === 'vector' && signal.stepGaps?.some(Boolean)) return '[bus with time gaps]';
  return undefined;
}

export function buildHdlComment(diagram: DiagramState, language: CommentLanguage): string {
  const count = diagram.config.totalSteps;
  const rows: Array<{ name: string; trace: string }> = [];
  const legend = new Map<string, string>();
  function visit(items: SignalOrGroup[], indent: string): void {
    for (const item of items) {
      const name = indent + asciiLabel(item.name);
      if (item.type === 'group') {
        rows.push({ name, trace: '' });
        visit(item.children, indent + '  ');
      } else if (item.type === 'spacer') {
        rows.push({ name: '', trace: '' });
      } else {
        const trace = laneSummary(item) ?? (item.type === 'vector'
          ? busTrace(item, count, legend)
          : bitTrace(item, count));
        rows.push({ name, trace });
      }
    }
  }
  visit(diagram.signals, '');
  const width = rows.reduce((max, row) => Math.max(max, row.name.length), 4);
  const steps = Array.from({ length: count }, (_, i) => String(i).padEnd(CELL)).join('');
  const prefix = language === 'vhdl' ? '--' : '//';
  const lines = [{ name: 'Step', trace: steps }, ...rows].map(({ name, trace }) =>
    (prefix + ' ' + name.padEnd(width) + '  ' + trace).trimEnd()
  );
  for (const [label, key] of legend) lines.push(prefix + ' ' + key + ' = ' + label);
  if (diagram.edges.length || diagram.annotations?.length) {
    lines.push(prefix + ' Diagram edges and annotations are omitted.');
  }
  return lines.join('\n') + '\n';
}
