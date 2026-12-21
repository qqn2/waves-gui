import { expect, it } from 'vitest';
import { studyPaths } from './studyPaths';
import { SAMPLE_LIBRARY_CATALOG } from './catalog';
import { SAMPLE_LEARNING_NOTES } from './learningNotes';

it.each([['iommu', 25], ['pcie', 28]] as const)('traverses every %s lesson in displayed order, without repeating a lesson', (track, count) => {
  const topics = studyPaths[track]!.flatMap(chapter => chapter.ids);
  expect(new Set(topics).size).toBe(count);
  expect(topics).toEqual(SAMPLE_LIBRARY_CATALOG.filter(entry => entry.category === track).map(entry => entry.id));
  topics.forEach((id, index) => expect(SAMPLE_LEARNING_NOTES[id].order).toBe(index + 1));
});
