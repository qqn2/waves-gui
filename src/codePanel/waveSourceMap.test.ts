import { describe, expect, it } from 'vitest';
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
