import { describe, expect, it } from 'vitest';
import { parseCodeToDiagram, type DiagramCodeFormat } from './codeSync';
import { fromWavedromJSON } from '../wavedromBridge/fromWavedromJSON';
import { waveCellAtRange, waveSourceLanes } from './waveSourceMap';

describe('wave string source positions', () => {
  it('follows group indexes across spacers, comments and repeated lane names', () => {
    const diagram = fromWavedromJSON({ signal: [{ name: 'A', wave: 'P...' }, {},
      ['outer', ['inner', { name: 'A', wave: '=.|3' }]]] });
    const code = `{signal:[{name:'A',wave:'P...'}, {}, // wave: 'fake'
      ['outer',['inner',{name:"A",wave:"=.|3"}]]], config:{wave:'ignore'}}`;
    const lanes = waveSourceLanes(code, diagram.signals);
    expect(lanes.map((lane) => lane.wave)).toEqual(['P...', '=.|3']);
    expect(lanes[0].signal.id).not.toBe(lanes[1].signal.id);
    expect(lanes[1].parents).toHaveLength(2);
    const at = code.indexOf('|');
    expect(waveCellAtRange(lanes, at, at + 1)).toEqual({ lane: lanes[1], step: 2 });
    expect(waveCellAtRange(lanes, at + 1, at + 1)?.step).toBe(3);
    expect(waveCellAtRange(lanes, at, at + 2)).toBeNull();
    expect(waveCellAtRange(lanes, at + 2, at + 2)).toBeNull();
  });

  it('omits ambiguous spellings and clears invalid documents', () => {
    const diagram = fromWavedromJSON({ signal: [{ wave: '0.0' }, { wave: '0<1>' }, { wave: '1.' }] });
    const code = String.raw`{signal:[{wave:'0.0'},{wave:'0<1>'},{wave:'\u0031.'}]}`;
    expect(waveSourceLanes(code, diagram.signals)).toEqual([]);
    expect(waveSourceLanes('{signal:[', diagram.signals)).toEqual([]);
  });
});

function undulateLanes(code: string, format: DiagramCodeFormat) {
  const result = parseCodeToDiagram(code, {
    preferUndulate: true, preferYAML: format === 'undulate-yaml', preferTOML: format === 'undulate-toml',
  });
  if (result.ok === false) throw new Error(result.error);
  return waveSourceLanes(code, result.diagram.signals, format);
}

describe('Undulate source positions', () => {
  it.each([
    ['undulate', "{signal:[['g',{name:'a',wave:'sc.',analogue:[0,1],repeat:2},{name:'v',wave:'=3',data:['A','B'],periods:[0.5,2]}]]}"],
    ['undulate-yaml', "g:\n  a: {wave: sc., analogue: [0, 1], repeat: 2}\n  v: {wave: '=3', data: [A, B], periods: [0.5, 2]}"],
    ['undulate-toml', "[g.a] # wave = 'fake'\nwave='sc.'\nanalogue=[0,1]\nrepeat=2\n[g.v]\nwave='=3'\ndata=['A','B']\nperiods=[0.5,2]"],
  ] as const)('locates analogue, repeat and timed bus literals in %s', (format, code) => {
    const lanes = undulateLanes(code, format);
    expect(lanes.map((lane) => [lane.signal.name, lane.signal.type, lane.cellCount])).toEqual([
      ['a', 'analogue', 6], ['v', 'vector', 2],
    ]);
    expect(lanes[0].parents).toHaveLength(1);
    for (const lane of lanes) expect(code.slice(lane.from, lane.from + lane.wave.length)).toBe(lane.wave);
  });

  it('resolves YAML group aliases, duplicate lane names and array-form JSON-compatible YAML', () => {
    const code = "one: {wave: '01', name: gate}\ntwo: {name: section, signal: {two: {wave: '10', name: gate}}}";
    const [a, b] = undulateLanes(code, 'undulate-yaml');
    expect(a.signal.name).toBe(b.signal.name);
    expect(a.signal.id).not.toBe(b.signal.id);
    expect(b.from).toBe(code.indexOf('10'));
    const array = "signal: [[group, {name: gate, wave: '01'}]]";
    expect(undulateLanes(array, 'undulate-yaml')[0].from).toBe(array.indexOf('01'));
  });

  it('resolves TOML inline, dotted and array tables while ignoring wave-like comments and strings', () => {
    const inline = `"io.group".bus = {wave = '=3', data = ["wave='01'", "B"]}
"inner".gate.wave = '01' # wave = '01'`;
    const [bus, gate] = undulateLanes(inline, 'undulate-toml');
    expect(bus.from).toBe(inline.indexOf('=3'));
    expect(gate.from).toBe(inline.indexOf("'01'", inline.indexOf('gate.wave')) + 1);
    const array = `[[signal]]
name = """line 1
wave = '01'
line 3"""
wave = """01"""`;
    expect(undulateLanes(array, 'undulate-toml')[0].from).toBe(array.lastIndexOf('01'));
  });
});
