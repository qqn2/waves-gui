import { tokenize } from 'jju/lib/parse.js';
import { signalTiming } from '../shared/fineTiming';
import type { SignalOrGroup } from '../shared/types';
import type { WaveSourceCell, WaveSourceLane } from '../shared/waveSourceGuide';
import { decodeWaveDetail } from '../wavedromBridge/waveStringCodec';
import type { DiagramCodeFormat } from './codeSync';
import { mappingWaveLiterals, type WaveLiteral } from './mappingWaveSource';

function jsonWaveLiterals(code: string): WaveLiteral[] {
  const literals: WaveLiteral[] = [];
  let offset = 0;
  for (const token of tokenize(code, { mode: 'json5', reserved_keys: 'throw' })) {
    const from = offset + 1;
    offset += token.raw.length;
    const path: readonly (string | number)[] = token.stack;
    const wave: unknown = token.value;
    if (token.type !== 'literal' || path[0] !== 'signal' || path.at(-1) !== 'wave'
      || typeof wave !== 'string' || !wave || wave !== token.raw.slice(1, -1)) continue;
    const indexes = path.slice(1, -1);
    if (indexes.every((part): part is number => typeof part === 'number')) {
      // The first item inside each WaveDrom group is its label.
      literals.push({ wave, from, path: indexes.map((n, i) => i ? n - 1 : n) });
    }
  }
  return literals;
}

export function waveSourceLanes(code: string, signals: SignalOrGroup[], format: DiagramCodeFormat = 'wavedrom'): WaveSourceLane[] {
  const lanes: WaveSourceLane[] = [];
  try {
    const literals = format === 'undulate-yaml' || format === 'undulate-toml'
      ? mappingWaveLiterals(code, format === 'undulate-toml')
      : jsonWaveLiterals(code);
    for (const { path, wave, from } of literals) {
      let signal = signals[path[0]!];
      const parents: string[] = [];
      for (const index of path.slice(1)) {
        if (signal?.type !== 'group') { signal = undefined; break; }
        parents.push(signal.id);
        signal = signal.children[index];
      }
      if (!signal || signal.type === 'group' || signal.type === 'spacer' || /[<>]/.test(wave)) continue;
      if (format === 'wavedrom' && (signal.sourceWaveData || signal.type === 'analogue')) continue;
      const repeat = signal.undulateRepeat ?? signal.undulateAnalogueRepeat;
      const cellCount = wave.length * (repeat?.wave === wave ? repeat.repeat : 1);
      const timing = signalTiming(signal);
      if (timing) {
        if (timing.cells.length !== cellCount) continue;
      } else if (signal.type === 'bit' && decodeWaveDetail(wave).states.length !== wave.length) continue;
      if (signal.type === 'analogue' && (signal.analogueCells?.length ?? 0) < cellCount) continue;
      lanes.push({ signal, wave, from, parents, cellCount });
    }
  } catch {
    return [];
  }
  return lanes;
}

export function waveCellAtRange(lanes: WaveSourceLane[], from: number, to: number): WaveSourceCell | null {
  if (to - from > 1) return null;
  const lane = lanes.find((entry) => from >= entry.from && from < entry.from + entry.wave.length);
  return lane ? { lane, step: from - lane.from } : null;
}
