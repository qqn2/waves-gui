import { tokenize } from 'jju/lib/parse.js';
import type { SignalOrGroup } from '../shared/types';
import type { WaveSourceCell, WaveSourceLane } from '../shared/waveSourceGuide';
import { decodeWaveDetail } from '../wavedromBridge/waveStringCodec';

export function waveSourceLanes(code: string, signals: SignalOrGroup[]): WaveSourceLane[] {
  const lanes: WaveSourceLane[] = [];
  let offset = 0;
  try {
    for (const token of tokenize(code, { mode: 'json5', reserved_keys: 'throw' })) {
      const from = offset + 1;
      offset += token.raw.length;
      const path: readonly (string | number)[] = token.stack;
      const wave: unknown = token.value;
      if (token.type !== 'literal' || path[0] !== 'signal' || path.at(-1) !== 'wave'
        || typeof wave !== 'string' || !wave.length || /[<>]/.test(wave)
        || wave !== token.raw.slice(1, -1)) continue;

      // WaveDrom groups use their first array entry for the group label.
      let entries = signals;
      let signal: SignalOrGroup | undefined;
      const parents: string[] = [];
      for (let i = 1; i < path.length - 1; i++) {
        const index = path[i];
        if (typeof index !== 'number') { signal = undefined; break; }
        signal = entries[index - (i === 1 ? 0 : 1)];
        if (i === path.length - 2) break;
        if (signal?.type !== 'group') { signal = undefined; break; }
        parents.push(signal.id);
        entries = signal.children;
      }
      if (!signal || (signal.type !== 'bit' && signal.type !== 'vector')
        || signal.digitalTiming || signal.vectorTiming || signal.sourceWaveData) continue;
      if (signal.type === 'bit' && decodeWaveDetail(wave).states.length !== wave.length) continue;
      lanes.push({ signal, wave, from, parents });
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
