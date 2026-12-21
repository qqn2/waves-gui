import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import index from '../../docs/REFERENCE_INDEX.json';
import manifest from '../../scripts/reference/manifest.json';
import answerKey from '../../tests/e2e/reference-answers.json';
import { filterSampleLibrary, SAMPLE_LIBRARY_CATALOG } from './catalog';
import { SAMPLE_LEARNING_NOTES } from './learningNotes';
import { pathPredictions } from './pathPredictions';
import guide from './reference/guide.json';

const history = new Set(readFileSync('docs/SAMPLE_REVIEW.tsv', 'utf8').split('\n').slice(1).map(s => s.split('\t')[0]));
const originals = readFileSync('docs/SAMPLE_BASELINE_53.txt', 'utf8').trim().split('\n');
const published = new Map(SAMPLE_LIBRARY_CATALOG.map(entry => [entry.id, entry]));
const ids = index.map(row => row.id);

describe('reference release', () => {
  it('includes all originals plus exactly the approved unit manifest', () => {
    expect(originals).toHaveLength(53);
    expect(ids).toEqual(Object.values(manifest).flat());
    expect(Object.keys(guide)).toEqual(ids);
    expect([...published.keys()].sort()).toEqual([...originals, ...ids].sort());
    expect(new Set(index.map(row => row.file)).size).toBe(index.length);
    expect(new Set(index.map(row => pathPredictions[row.id].prompt)).size).toBe(index.length);
    expect(new Set(index.map(row => SAMPLE_LEARNING_NOTES[row.id].exercise.question)).size).toBe(index.length);
    expect(answerKey.map(([, id]) => id)).toEqual(ids);
  });
  it.each(index)('$id has complete, contiguous guidance and an auditable origin', ({ id, file, source, model, stages }) => {
    const lesson = SAMPLE_LEARNING_NOTES[id];
    const entry = published.get(id)!;
    const wave = JSON.parse(readFileSync(`public/samples/${file}`, 'utf8'));
    const width = wave.signal[0].wave.length;
    expect(entry.file).toBe(file);
    expect(wave.head.text).toBe(entry.title);
    expect(lesson.stages).toHaveLength(stages);
    expect(lesson.stages[0].start).toBe(0);
    expect(lesson.stages.at(-1)?.end).toBe(width);
    expect(new Set(lesson.stages.map(stage => stage.title)).size).toBe(stages);
    lesson.stages.forEach((stage, i) => {
      expect(stage.start).toBe(i ? lesson.stages[i - 1].end : 0);
      expect(stage.description.length).toBeGreaterThan(25);
    });
    expect(lesson.timingNote).toBeTruthy();
    expect(new URL(lesson.reference!.url).protocol).toBe('https:');
    expect(source.length).toBeGreaterThan(0);
    expect(model.length).toBeGreaterThan(0);
    for (const n of source) expect(n === 'new' || history.has(String(n))).toBe(true);
    const prediction = pathPredictions[id];
    expect(answerKey.find(row => row[1] === id)).toEqual([entry.categoryLabel, id, prediction.answers[prediction.correct]]);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', id).map(x => x.id)).toContain(id);
  });
});
