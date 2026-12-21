import referenceIndex from '../../docs/REFERENCE_INDEX.json';
import { describe, expect, it } from 'vitest';
import { filterSampleLibrary, SAMPLE_LIBRARY_CATALOG } from './catalog';
import { SAMPLE_LEARNING_NOTES, protocolLessons } from './learningNotes';
import { paths } from './paths';
import { pathPredictions } from './pathPredictions';

const entries = paths.flatMap(({ id }) => filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, id, ''));
describe('expanded learning paths', () => {
  it('does not silently fall back to Fundamentals or leave orphan questions', () => {
    expect(paths.slice(0, 9).map(p => p.id)).toEqual(['ddr', 'pcie', 'cdc', 'streams', 'serial', 'networking', 'cache', 'power', 'verification']);
    expect(entries).toHaveLength(19 + referenceIndex.length);
    expect(new Set(paths.map(p => p.id)).size).toBe(paths.length);
    const ids = entries.map(e => e.id);
    for (const entry of referenceIndex) expect(ids).toContain(entry.id);
    expect(Object.keys(pathPredictions).sort()).toEqual(entries.map(entry => entry.id).sort());
    for (const path of paths) {
      const track = entries.filter(entry => entry.category === path.id);
      expect(track.map(entry => entry.id)).toEqual(path.lessons.map(lesson => `${path.id}/${lesson[0]}`));
      expect(protocolLessons(SAMPLE_LEARNING_NOTES[track[0].id].protocol).map(([id]) => id)).toEqual(track.map(entry => entry.id));
      expect(track.map(entry => SAMPLE_LEARNING_NOTES[entry.id].order)).toEqual(track.map((_, i) => i + 1));
    }
  });
  it.each(entries)('$id includes a full walkthrough, exercise, reference and retry feedback', ({ id }) => {
    const lesson = SAMPLE_LEARNING_NOTES[id];
    expect(lesson.stages.length).toBeGreaterThanOrEqual(3);
    expect(lesson.modelNote).toBeTruthy();
    expect(lesson.reference?.url).toMatch(/^https:\/\//);
    expect(lesson.exercise.answer).toBeTruthy();
    if (lesson.timeUnit && lesson.timeUnit !== 'cycle') expect(lesson.timingNote).toBeTruthy();
    const item = pathPredictions[id];
    expect(item.prompt).not.toEqual(lesson.exercise.question);
    expect(new Set(item.answers).size).toBe(3);
    expect(new Set(item.feedback).size).toBe(3);
    expect(item.answers[item.correct]).toBeTruthy();
  });
  it.each([
    ['tRCD CL', 'ddr/activate-read'], ['DDR row conflict', 'ddr/row-conflict'],
    ['PCIe posted', 'pcie/posted-write-read'], ['Requester ID Tag reverse', 'pcie/reordered-completions'],
    ['CDC pulse', 'cdc/pulse-loss'], ['TKEEP', 'streams/byte-mask'], ['TUSER', 'streams/video-line'],
    ['I2C SDA arbitration', 'serial/arbitration'], ['SVA deadline', 'verification/deadline'],
    ['PCIe split', 'pcie/split-completion'], ['pulse stretching', 'cdc/pulse-stretch'],
    ['I2C repeated START', 'serial/repeated-start'], ['Ethernet IPG', 'networking/interpacket-gap'],
    ['credit recovery', 'general/credit-recovery'], ['pipeline flush', 'general/pipeline-flush'],
    ['AXI4-Lite outstanding', 'amba/axi/outstanding-reads'], ['APB switch', 'amba/apb/target-switch'],
    ['dirty writeback', 'cache/dirty-eviction'], ['UPF clamp', 'power/isolation'],
  ])('finds %s in the global catalog', (query, id) => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', query).map(entry => entry.id)).toContain(id);
  });
});
