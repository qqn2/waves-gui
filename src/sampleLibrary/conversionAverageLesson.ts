import type { SampleLearningNotes } from './learningTypes';

/** Adapted controller timing: settling, level handshakes, repeated acquisition, then a result. */
export const CONVERSION_AVERAGE_LESSONS: Record<string, SampleLearningNotes> = {
  'undulate/conversion-average': {
    protocol: 'Undulate', level: 'worked', order: 1, overviewFirst: true,
    summary: 'Follow a complete measurement batch: wait for settling and readiness, acquire four samples through request/completion handshakes, then publish their average.',
    objective: 'Connect controller requests, an initial settling counter, repeated instrument handshakes, accumulation, and the point at which a batch result becomes usable.',
    timeUnit: 'position',
    timingNote: 'Columns locate illustrated events; transitions occur at the start of the named position. The break between positions 6 and 7 hides settling counts 2–30. This is not a uniform clock-cycle axis: positions 5–7 represent 32 timer ticks, while all four acquisition handshakes are shown.',
    modelNote: 'Illustrative configurable controller, not a specific chip interface. start is held until the instrument lowers done; done rises when that measurement and its sample are complete. batch_ack is high while idle and again after the final accumulation; this trace lowers it at the first acquisition, after initial settling. Earlier samples and partial sums are not completed batch results. phase and sum expose the controller’s progress for explanation. x means unspecified before the first valid value.',
    stages: [
      {
        title: 'Configure, then request one batch', start: 0, end: 5,
        signals: ['phase', 'trim_code', 'trigger', 'batch_req', 'batch_ack', 'ready', 'delay'],
        description: 'trim_code=0x12 and delay=31 are established in position 1. A trigger in position 4 causes batch_req to rise in position 5; the dashed arrow shows this causal handoff. ready is still low, so a trigger is not permission to start sampling immediately. batch_ack starts high because the previous idle state is complete, not because this new batch has produced data.',
      },
      {
        title: 'Wait for settling and readiness', start: 5, end: 8,
        signals: ['phase', 'batch_req', 'batch_ack', 'ready', 'delay', 'counter', 'start'],
        description: 'The WAIT interval shows counter=0, then 1, then 31. The compression mark hides the intervening values 2–30: delay=31 means 32 timer ticks, counting zero. ready becomes high in position 7. Only after both settling and readiness are satisfied does the first start appear in position 8. batch_req remains asserted while this setup is pending.',
      },
      {
        title: 'Complete the first level handshake', start: 8, end: 12,
        signals: ['batch_req', 'batch_ack', 'counter', 'start', 'done', 'sample', 'sum'],
        description: 'Step 8 starts acquisition 0 and lowers batch_ack; the caller releases batch_req in position 9. start stays high until the instrument acknowledges by lowering done in position 9. The controller then lowers start in position 10. done rises in position 11 with sample=0x101. The paired green arrows show request → busy acknowledgement → request release. That first sample enters sum in position 12.',
      },
      {
        title: 'Accumulate and request the next sample', start: 12, end: 16,
        signals: ['counter', 'start', 'done', 'sample', 'sum', 'average'],
        description: 'Step 12 shows sum=0x101 and counter=1 while the next start begins. The same handshake repeats: done falls in position 13, start falls in position 14, and sample=0x100 completes in position 15. The next sum is 0x101+0x100=0x201. average remains unspecified: two samples are only half of this four-measurement batch.',
      },
      {
        title: 'Finish all four acquisitions', start: 16, end: 24,
        signals: ['phase', 'counter', 'start', 'done', 'sample', 'sum', 'batch_ack'],
        description: 'The third start is in position 16 with counter=2; its result is 0x103 in position 19, making sum=0x304 in position 20. The fourth start then runs with counter=3 and returns 0x100 in position 23. No acquisition is hidden by compression here: starts are 8, 12, 16, 20 and completions are 11, 15, 19, 23. batch_ack stays low until the last sample has been accumulated.',
      },
      {
        title: 'Publish one average for the batch', start: 24, end: 27,
        signals: ['phase', 'trim_code', 'batch_ack', 'counter', 'sample', 'sum', 'average'],
        description: 'Step 24 contains the final sum, 0x404 (1028), and average=0x101 (257). The arithmetic is (257+256+259+256)/4=257; the last sample alone was only 256. batch_ack returns high, marking the completed batch. The blue arrow connects the last instrument result to this publication. trim_code changes to 0x13 in position 25, after the old batch is complete; its result remains available until replaced.',
      },
    ],
    signals: [
      { name: 'phase', meaning: 'Overview of the illustrated sequence: idle, initial wait, four acquisitions, then completed result.' },
      { name: 'trim_code', meaning: 'Configuration being measured. It stays at 0x12 through this batch; 0x13 is prepared only after completion.' },
      { name: 'trigger', meaning: 'One external event requesting a new batch. It causes the controller’s batch_req in the following illustrated position.' },
      { name: 'batch_req', meaning: 'Caller’s request, held from position 5 until batch_ack drops at the first acquisition; it is released in position 9.' },
      { name: 'batch_ack', meaning: 'Idle/completion indication for this source-defined interface: high initially, low throughout acquisitions, high again when the complete average is available. Its initial high level is not a new result.' },
      { name: 'ready', meaning: 'Instrument readiness, which arrives during the initial settling interval. The sequencer needs both readiness and elapsed settling time before the first start.' },
      { name: 'delay', meaning: 'Programmed settling terminal count, 31. Counting from 0 through 31 gives 32 timer ticks before the first acquisition.' },
      { name: 'counter', meaning: 'Shared sequencer counter: settling ticks first, then acquisition indices 0–3, then zero after completion. The break hides only settling values 2–30.' },
      { name: 'start', meaning: 'Level request to the instrument. For each acquisition it stays high until done falls to acknowledge that measurement has begun.' },
      { name: 'done', meaning: 'Instrument handshake: initially high while idle, falls to acknowledge start, rises with a completed sample. A falling edge is acknowledgement, not result completion.' },
      { name: 'sample', meaning: 'Most recently completed instrument sample. Values are 0x101, 0x100, 0x103, and 0x100; each arrives with a rising done edge.' },
      { name: 'sum', meaning: 'Accumulator after each completed sample is captured: 0x101, 0x201, 0x304, then 0x404. It remains a partial sum until the fourth result.' },
      { name: 'average', meaning: 'Completed four-sample mean, published as 0x101 together with batch_ack. Earlier partial calculations are intentionally unspecified.' },
    ],
    takeaway: 'One controller request produces four instrument handshakes and one usable batch result. Settling, readiness, request acknowledgement, measurement completion, and result publication are different events.',
    exercise: {
      question: 'If the fourth sample were 0x104 instead of 0x100, what sum and average should appear in position 24? Would batch_ack rise at position 23?',
      answer: 'The first three samples sum to 0x304 (772). Adding 0x104 (260) gives 0x408 (1032), and dividing by four gives 0x102 (258). batch_ack still rises in position 24, after the position-23 completion has been captured into the final sum; the measurement edge alone is not publication of the aggregate.',
    },
  },
};
