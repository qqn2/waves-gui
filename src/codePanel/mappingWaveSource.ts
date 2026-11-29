import { isScalar, parseDocument, visit } from 'yaml';
import { undulateMappingToRoot } from '../undulateBridge/mappingFormat';
import { parseUndulateTOML } from '../undulateBridge/undulateTOML';
import type { WdSignalEntry } from '../wavedromBridge';

export interface WaveLiteral {
  wave: string;
  from: number;
  path: number[];
}

type MarkWave = (wave: string, from: number) => string;

// smol-toml exposes values without source ranges. Tag simple wave literals in
// a disposable copy, then let the normal importer resolve tables, dotted keys,
// inline signals and group aliases. Comments and quoted text are whole tokens.
function markedTomlRoot(code: string, mark: MarkWave) {
  const tokens = /#[^\n]*|"""(?:\\[\s\S]|"(?!"")|[^"\\])*?"{3,5}|'''(?:'(?!'')|[^'])*?'{3,5}|"(?:\\[^\n]|[^"\\\n])*"|'[^'\n]*'|[\w-]+|[^\s]/g;
  const pieces: string[] = [];
  let copied = 0;
  let previous = '';
  let waveValue = false;
  for (const token of code.matchAll(tokens)) {
    const raw = token[0];
    if (waveValue && (raw.startsWith('"') || raw.startsWith("'"))) {
      const quotes = raw.startsWith(raw[0]!.repeat(3)) ? 3 : 1;
      const text = raw.slice(quotes, -quotes);
      const wave = quotes === 3 ? text.replace(/^\n/, '') : text;
      if (wave && !/[\s\\'"]/.test(wave)) {
        const from = token.index + quotes + text.length - wave.length;
        pieces.push(code.slice(copied, token.index), JSON.stringify(mark(wave, from)));
        copied = token.index + raw.length;
      }
    }
    waveValue = raw === '=' && ['wave', '"wave"', "'wave'"].includes(previous);
    previous = raw;
  }
  return parseUndulateTOML(pieces.join('') + code.slice(copied));
}

function markedYamlRoot(code: string, mark: MarkWave) {
  const doc = parseDocument(code, { stringKeys: true });
  if (doc.errors.length) throw doc.errors[0];
  visit(doc, {
    Pair(_key, { key, value }) {
      if (!isScalar(key) || key.value !== 'wave' || !isScalar(value)
        || typeof value.value !== 'string' || !value.value || !value.range) return;
      const [start, end] = value.range;
      const raw = code.slice(start, end);
      // Only highlight characters that actually occur verbatim in the scalar.
      // This also accepts literal block scalars whose text is on a single line.
      const i = raw.lastIndexOf(value.value);
      if (i >= 0 && !/\s/.test(value.value)
        && (raw === value.value || raw.slice(1, -1) === value.value
          || (value.type === 'BLOCK_LITERAL' || value.type === 'BLOCK_FOLDED')
            && raw.slice(0, i).includes('\n'))) {
        value.value = mark(value.value, start + i);
      }
    },
  });
  return undulateMappingToRoot(doc.toJS({ maxAliasCount: 0 }), (msg) => new Error(msg));
}

export function mappingWaveLiterals(code: string, toml: boolean): WaveLiteral[] {
  const spans = new Map<string, Pick<WaveLiteral, 'wave' | 'from'>>();
  const mark: MarkWave = (wave, from) => {
    const tag = '@wave-offset:' + from;
    spans.set(tag, { wave, from });
    return tag;
  };
  const root = toml ? markedTomlRoot(code, mark) : markedYamlRoot(code, mark);
  const literals: WaveLiteral[] = [];
  function walk(entries: WdSignalEntry[], parent: number[]) {
    entries.forEach((entry, index) => {
      const path = [...parent, index];
      if (Array.isArray(entry)) {
        walk(entry.slice(1) as WdSignalEntry[], path);
      } else if (typeof entry.wave === 'string') {
        const span = spans.get(entry.wave);
        if (span) literals.push({ ...span, path });
      }
    });
  }
  walk(root.signal, []);
  return literals;
}
