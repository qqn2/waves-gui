import guide from './reference/guide.json';
import { paths } from './paths';
import { AMBA_EXTENSIONS } from './ambaExtensions';
import { LOGIC_EXTENSIONS } from './logicExtensions';
import { SAMPLING_EXTENSIONS } from './samplingExtensions';
import { PACKET_EXTENSIONS } from './packetExtensions';
import { CACHE_LESSONS } from './cacheLessons';
import { POWER_LESSONS } from './powerLessons';
import { SERIAL_LESSONS } from './serialLessons';
import { DDR_LESSONS } from './ddrLessons';
import { PCIE_LESSONS } from './pcieLessons';
import { CDC_LESSONS } from './cdcLessons';
import { STREAM_LESSONS } from './streamLessons';
import { VERIFICATION_LESSONS } from './verificationLessons';
import { LOGIC_ADVANCED } from './logicAdvanced';
import { AXI_ADVANCED } from './axiAdvanced';
import { BUS_ADVANCED } from './busAdvanced';
import { APB_LESSONS } from './apbLessons';
import { AHB_LESSONS } from './ahbLessons';
import { AXI_LESSONS } from './axiLessons';
import { FUNDAMENTAL_LESSONS } from './fundamentalLessons';
import { UNDULATE_LESSONS } from './undulateLessons';
import { CONVERSION_AVERAGE_LESSONS } from './conversionAverageLesson';
import { PROGRAM_SEQUENCE_LESSONS } from './programSequenceLesson';
import type { SampleLearningNotes } from './learningTypes';

export type { SampleLearningNotes } from './learningTypes';

// Derive order from the same catalog that populates the results list.
const referenceNotes = guide as Record<string, Omit<SampleLearningNotes, 'order'>>;
const referenceLessons: Record<string, SampleLearningNotes> = {};
for (const path of paths) {
  path.lessons.forEach(([slug], i) => {
    const id = `${path.id}/${slug}`;
    if (referenceNotes[id]) referenceLessons[id] = { ...referenceNotes[id], order: i + 1 };
  });
}

export const SAMPLE_LEARNING_NOTES: Record<string, SampleLearningNotes> = {
  ...referenceLessons,
  ...SERIAL_LESSONS,
  ...PACKET_EXTENSIONS,
  ...SAMPLING_EXTENSIONS,
  ...LOGIC_EXTENSIONS,
  ...AMBA_EXTENSIONS,
  ...CACHE_LESSONS,
  ...POWER_LESSONS,
  ...DDR_LESSONS,
  ...PCIE_LESSONS,
  ...CDC_LESSONS,
  ...STREAM_LESSONS,
  ...VERIFICATION_LESSONS,
  ...APB_LESSONS,
  ...AHB_LESSONS,
  ...AXI_LESSONS,
  ...FUNDAMENTAL_LESSONS,
  ...BUS_ADVANCED,
  ...AXI_ADVANCED,
  ...LOGIC_ADVANCED,
  ...UNDULATE_LESSONS,
  ...CONVERSION_AVERAGE_LESSONS,
  ...PROGRAM_SEQUENCE_LESSONS,
};

export function protocolLessons(protocol: SampleLearningNotes['protocol'], level?: SampleLearningNotes['level']) {
  return Object.entries(SAMPLE_LEARNING_NOTES)
    .filter(([, lesson]) => lesson.protocol === protocol && lesson.level === level)
    .sort(([, a], [, b]) => a.order - b.order);
}
