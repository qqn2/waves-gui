// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { parseCodeToDiagram, diagramToCodeString } from '../codePanel/codeSync';
import { defaultView } from '../shared/store/helpers';
import { buildSVGString } from './exportSVG';
import { readEditableSvg } from './editableSvgSource';

const wave = '{ // author note <&> Ω\n signal: [{name: "gate", wave: "0.1."}] }';
const xml = (content: string) => '<svg xmlns="http://www.w3.org/2000/svg">' + content + '</svg>';

describe('editable SVG source', () => {
  it.each([
    ['wavedrom-json', wave, {}],
    ['undulate-json', readFileSync('public/samples/undulate-adc-conversion.json', 'utf8'), { preferUndulate: true }],
    ['undulate-yaml', readFileSync('public/samples/undulate-program-sequence.yaml', 'utf8'), { preferUndulate: true, preferYAML: true }],
    ['undulate-toml', '[[signal]]\nname = "gate"\nwave = "01.."', { preferUndulate: true, preferTOML: true }],
  ] as const)('restores the edited document in %s', (format, source, options) => {
    const original = parseCodeToDiagram(source, options);
    if (original.ok === false) throw new Error(original.error);
    original.diagram.config.hscale = 3;
    const standard = buildSVGString(original.diagram, defaultView());
    expect(standard).not.toContain('waves-gui-source');
    expect(standard).not.toContain('author note');
    const editable = buildSVGString(original.diagram, defaultView(), true);
    const opened = readEditableSvg(editable);
    expect(opened.format).toBe(format);
    expect(opened.diagram.compatibility?.sourceText).toBe(diagramToCodeString(original.diagram));
    expect(opened.diagram.config.hscale).toBe(3);
    expect(opened.diagram.signals.map(({ name }) => name)).toEqual(original.diagram.signals.map(({ name }) => name));
    if (format === 'undulate-json') {
      expect(opened.diagram.signals).toEqual(expect.arrayContaining([
        expect.objectContaining({ type: 'analogue', analogueCells: expect.any(Array) }),
      ]));
    }
    expect(editable.replace(/\n {2}<metadata[^>]*>.*?<\/metadata>/s, '')).toBe(standard);
  });

  it('rejects a plain image, ambiguous metadata, and invalid waveform source', () => {
    const tag = '<metadata id="waves-gui-source">{"version":1,"format":"wavedrom","source":"{}"}</metadata>';
    expect(() => readEditableSvg(xml(''))).toThrow(/no editable source/);
    expect(() => readEditableSvg(xml(tag + tag))).toThrow(/metadata/);
    expect(() => readEditableSvg(xml(tag.replace('"version":1', '"version":2')))).toThrow(/version/);
    expect(() => readEditableSvg(xml(tag))).toThrow(/embedded source/);
    expect(() => readEditableSvg('<!DOCTYPE svg>' + xml(tag))).toThrow(/document type/);
  });
});
