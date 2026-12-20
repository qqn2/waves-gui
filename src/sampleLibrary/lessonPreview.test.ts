import referenceIndex from '../../docs/REFERENCE_INDEX.json';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { parseSampleSource } from '../shell/sampleSource';
import { defaultView } from '../shared/store/helpers';
import type { DiagramState, Signal, SignalOrGroup } from '../shared/types';
import { collectSampleLeaves } from '../shell/samples';
import { fromWavedromJSON } from '../wavedromBridge';
import { fillHexForColorIndex } from '../wavedromBridge/wavedromColors';
import { fromUndulateJSON } from '../undulateBridge';
import { computeExportDimensions } from '../exportEngine/exportDimensions';
import { SAMPLE_LEARNING_NOTES } from './learningNotes';
import { lessonHighlight, lessonPreviewDiagram, stageCycleLabel } from './lessonPreview';
import type { LessonStage } from './learningTypes';

function readLesson(id: string): DiagramState {
  const sample = collectSampleLeaves().find((entry) => entry.id === id);
  if (!sample) throw new Error(`Missing lesson asset: ${id}`);
  const source = readFileSync(join(process.cwd(), 'public/samples', sample.file), 'utf8');
  const parsed = parseSampleSource(source, sample.file);
  if (parsed.ok === false) throw new Error(parsed.error);
  return parsed.diagram;
}

function lanes(signals: SignalOrGroup[]): Signal[] {
  return signals.flatMap((signal): Signal[] => signal.type === 'group'
    ? lanes(signal.children) : signal.type === 'spacer' ? [] : [signal]);
}

function freezeTree(value: unknown): void {
  if (!value || typeof value !== 'object') return;
  for (const child of Object.values(value)) freezeTree(child);
  Object.freeze(value);
}

describe('lesson preview projection', () => {
  it('preserves all signal rows, source timing, and hscale without mutation', () => {
    const source = readLesson('amba/axi/write');
    const before = structuredClone(source);
    freezeTree(source);

    const preview = lessonPreviewDiagram(source);

    expect(preview).not.toBe(source);
    expect(preview.config).not.toBe(source.config);
    expect(preview.config.hscale).toBe(before.config.hscale);
    expect(preview.config.hscale).toBeGreaterThan(1);
    expect(preview.config.totalSteps).toBe(before.config.totalSteps);
    expect(preview.config.head).toBeUndefined();
    expect(preview.config.foot).toBeUndefined();
    expect(source).toEqual(before);
    expect(source.config.head?.text).toBeTruthy();
    expect(source.config.foot?.text).toBeTruthy();
    expect(preview.signals).toEqual(before.signals);
  });

  it('places the highlight on cycle boundaries in the rendered image coordinate system', () => {
    const source = fromWavedromJSON({
      config: { hscale: 2.5 },
      head: { text: 'Source title', tick: 0 },
      foot: { text: 'Source footnote' },
      signal: [['Channel', { name: 'ACLK', wave: 'P.....' }, { name: 'data', wave: 'x.=..x', data: ['word'] }]],
    });
    const data = lanes(source.signals).find((lane) => lane.name === 'data')!;
    data.rowHeight = 52;
    const stage: LessonStage = { title: 'Wait', start: 2, end: 5, description: 'Three cells', signals: ['data'] };
    const preview = lessonPreviewDiagram(source);
    const view = { ...defaultView(), labelWidth: 173, zoom: 2, scrollX: 60, scrollY: 20 };

    const dims = computeExportDimensions(preview, view);
    expect(dims).toMatchObject({ totalWidth: 773, totalHeight: 144 });
    expect(lessonHighlight(dims, preview.config.hscale, stage)).toEqual({
      x: 373, // 173px labels + two 100px cycles.
      y: 24, // Time axis only; lesson headings are outside the image.
      width: 300, // Three cycles at 40px × hscale 2.5.
      height: 120, // 28px group + 40px clock + 52px data.
    });
  });

  it('labels the included cycles rather than treating the exclusive boundary as another cycle', () => {
    const stage: LessonStage = { title: 'Access', start: 3, end: 4, description: '', signals: [] };
    expect(stageCycleLabel(stage)).toBe('Cycle 3');
    expect(stageCycleLabel({ ...stage, end: 6 })).toBe('Cycles 3–5');
    expect(stageCycleLabel(stage, 'half-cycle')).toBe('Half-cycle 3');
    expect(stageCycleLabel({ ...stage, end: 6 }, 'half-cycle')).toBe('Half-cycles 3–5');
    expect(stageCycleLabel({ ...stage, end: 6 }, 'step')).toBe('Steps 3–5');
    expect(stageCycleLabel({ ...stage, end: 6 }, 'position')).toBe('Positions 3–5');
    expect(stageCycleLabel({ ...stage, start: 1.5, end: 2.5 }, 'step')).toBe('Step interval 1.5–2.5');
  });

  it('keeps every annotation on its original lane in the worked Undulate sequences', () => {
    for (const id of ['undulate/conversion-average', 'undulate/program-sequence']) {
      const source = readLesson(id);
      const preview = lessonPreviewDiagram(source);
      expect(source.annotations?.length).toBeGreaterThan(0);
      expect(preview.annotations).toEqual(source.annotations);
      expect(preview.signals).toEqual(source.signals);
    }
  });

  it('highlights global intervals independently of a lane’s fractional period', () => {
    const source = fromUndulateJSON({ signal: [{ name: 'fast', wave: '01010101', period: 0.5 }], config: { hscale: 2 } });
    const stage: LessonStage = { title: 'Fine timing', start: 1.5, end: 2.5, description: '', signals: ['fast'] };
    const dims = computeExportDimensions(source, { ...defaultView(), labelWidth: 140 });
    const highlight = lessonHighlight(dims, source.config.hscale, stage);
    expect(highlight.x).toBe(260);
    expect(highlight.width).toBe(80);
    expect(source.config.totalSteps).toBe(4);
  });
});

describe('guided lesson source consistency', () => {
  const pairedTransfers = collectSampleLeaves().filter(({ id }) => /^amba\/(apb|ahb)\//.test(id));
  it.each(pairedTransfers)('$id matches each transfer address to its data by color', ({ id }) => {
    const diagram = lessonPreviewDiagram(readLesson(id));
    const signals = lanes(diagram.signals);
    const addresses = signals.find(({ name }) => /^[PH]ADDR\b/.test(name))!;
    const data = signals.find(({ name }) => /^[PH][RW]DATA\b/.test(name))!;
    const neutral = fillHexForColorIndex(2);
    const addressColors = addresses.segments.filter((s) => s.value !== 'x' && s.color !== neutral).map((s) => s.color);
    const dataColors = data.segments.filter((s) => s.value !== 'x').map((s) => s.color);
    expect(dataColors.length).toBeGreaterThan(0);
    expect(dataColors).not.toContain(undefined);
    expect(new Set(dataColors).size).toBe(dataColors.length);
    expect(addressColors).toEqual(dataColors);
    if (id.startsWith('amba/ahb/')) {
      const groups = diagram.signals.filter((row) => row.type === 'group');
      expect(groups.map((row) => row.name)).toEqual(['Address phase', 'Data phase']);
      expect(groups[0].children.at(-1)?.name).toBe(addresses.name);
      expect(groups[1].children[0].name).toBe(data.name);
    }
  });

  it('gives every curated sample a complete walkthrough', () => {
    const ids = collectSampleLeaves().map((entry) => entry.id);
    expect(Object.keys(SAMPLE_LEARNING_NOTES)).toHaveLength(53 + referenceIndex.length);
    expect(Object.keys(SAMPLE_LEARNING_NOTES).sort()).toEqual(ids.sort());
  });

  it.each(Object.entries(SAMPLE_LEARNING_NOTES))('%s uses valid ordered stages and source signal names', (id, lesson) => {
    const source = readLesson(id);
    const sourceLanes = lanes(source.signals);
    const sourceNames = sourceLanes.map((lane) => lane.name);
    const glossaryNames = lesson.signals.map((signal) => signal.name);
    expect(new Set(glossaryNames).size).toBe(glossaryNames.length);
    expect(glossaryNames.toSorted()).toEqual(sourceNames.toSorted());
    expect(lesson.stages.length).toBeGreaterThan(0);
    let end = 0;
    for (const stage of lesson.stages) {
      expect(Number.isFinite(stage.start)).toBe(true);
      expect(Number.isFinite(stage.end)).toBe(true);
      expect(stage.start).toBeGreaterThanOrEqual(end);
      expect(stage.end).toBeGreaterThan(stage.start);
      expect(stage.end).toBeLessThanOrEqual(source.config.totalSteps);
      expect(stage.signals.length).toBeGreaterThan(0);
      expect(new Set(stage.signals).size).toBe(stage.signals.length);
      for (const name of stage.signals) expect(sourceNames, `${stage.title}: ${name}`).toContain(name);
      end = stage.end;
    }
    // Stage intervals use global columns; individual lanes may have fine timing.
  });
});
