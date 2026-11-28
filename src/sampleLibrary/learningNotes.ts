import { APB_LESSONS } from './apbLessons';
import { AHB_LESSONS } from './ahbLessons';
import { AXI_LESSONS } from './axiLessons';
import { FUNDAMENTAL_LESSONS } from './fundamentalLessons';
import { UNDULATE_LESSONS } from './undulateLessons';
import { CONVERSION_AVERAGE_LESSONS } from './conversionAverageLesson';
import { PROGRAM_SEQUENCE_LESSONS } from './programSequenceLesson';
import type { SampleLearningNotes } from './learningTypes';

export type { SampleLearningNotes } from './learningTypes';

/** A small collection of worked traces, ordered within each learning path. */
export const SAMPLE_LEARNING_NOTES: Record<string, SampleLearningNotes> = {
  ...APB_LESSONS,
  ...AHB_LESSONS,
  ...AXI_LESSONS,
  ...FUNDAMENTAL_LESSONS,
  ...UNDULATE_LESSONS,
  ...CONVERSION_AVERAGE_LESSONS,
  ...PROGRAM_SEQUENCE_LESSONS,
};

export function protocolLessons(protocol: SampleLearningNotes['protocol'], level?: SampleLearningNotes['level']) {
  return Object.entries(SAMPLE_LEARNING_NOTES)
    .filter(([, lesson]) => lesson.protocol === protocol && lesson.level === level)
    .sort(([, a], [, b]) => a.order - b.order);
}
