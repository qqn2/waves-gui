import type { SampleLearningNotes } from './learningTypes';

const timingNote = 'Each column is one observation step, not a clock cycle. A rise at the left of step N samples the values just before that edge. Step N shows the updated registers.';

export const CDC_LESSONS: Record<string, SampleLearningNotes> = {
  'cdc/reset-release': {
    protocol: 'CDC', order: 1, timeUnit: 'step', timingNote,
    summary: 'Assert and remove an external reset while the destination clock is stopped. Count the edges needed to release local reset and start work.',
    modelNote: 'Both synchronizer flops clear asynchronously. Otherwise each rising edge shifts a 1 into the pair. The trace assumes a valid reset pulse and a clean restart. It omits propagation delays, recovery and removal timing, and metastability. Two edges describe this release, not a hardware latency guarantee.',
    stages: [
      { title: 'Stop a running domain', start: 0, end: 4, signals: ['dst_clk', 'async_rst_n', 'local_rst_n', 'started'],
        description: 'Both resets are inactive: the suffix _n means low is active. The circuit is already running at the rise in step 1. The clock falls at step 3 and stays low. Stopping the clock alone does not clear started.' },
      { title: 'Assert without an edge', start: 4, end: 7, signals: ['dst_clk', 'async_rst_n', 'release_q', 'local_rst_n', 'started'],
        description: 'At step 4, async_rst_n falls. Both flops clear without waiting for a clock, so local_rst_n goes low too. That local reset clears started in the same observation step. There is no rising edge here.' },
      { title: 'Remove the external reset', start: 7, end: 10, signals: ['async_rst_n', 'dst_clk', 'release_q', 'local_rst_n'],
        description: 'At step 7, async_rst_n returns high. This permits the flops to load again but does not write a 1 into either of them. With no rising edge in steps 7–9, local reset stays asserted.' },
      { title: 'First rise: fill only the first flop', start: 10, end: 14, signals: ['dst_clk', 'release_q', 'local_rst_n'],
        description: 'At step 10 the first flop takes its constant input, 1. The second samples the old release_q=0. Read the pair as (1, 0) after the edge. The fall at step 12 does not advance it.' },
      { title: 'Second rise: release local reset', start: 14, end: 18, signals: ['dst_clk', 'release_q', 'local_rst_n', 'started'],
        description: 'The step 14 rise copies the 1 from release_q into local_rst_n. Just before that edge the local reset was still low, so started remains clear. The new high releases the circuit for a future edge.' },
      { title: 'Third rise: start work', start: 18, end: 20, signals: ['dst_clk', 'local_rst_n', 'started'],
        description: 'Step 18 is the first rising edge since restart that sees local_rst_n already high. The downstream register sets started. This extra edge belongs to the consumer, not to a third synchronizer flop.' },
    ],
    signals: [
      { name: 'dst_clk', meaning: 'Destination clock. Only low-to-high transitions advance the release chain. It is stopped low in steps 3–9.' },
      { name: 'async_rst_n', meaning: 'External active-low reset wired to the asynchronous clear of both synchronizer flops.' },
      { name: 'release_q', meaning: 'First flop, with its data input tied high. Only the second flop uses this intermediate value.' },
      { name: 'local_rst_n', meaning: 'Second flop and active-low reset for the destination. Its assertion is asynchronous; its release follows a rising edge.' },
      { name: 'started', meaning: 'Example downstream register. Local reset clears it asynchronously. It loads 1 on any rising edge that finds local reset inactive.' },
    ],
    exercise: {
      question: 'Assert async_rst_n again at step 12 and return it high at step 13. Keep the clock unchanged. Sketch both flops and started through step 19. Which edge now releases local reset?',
      answer: 'The new reset clears release_q at step 12, erasing the progress made at step 10. Both flops stay low at step 13. The rise at 14 leaves (release_q, local_rst_n) at (1, 0); the rise at 18 makes it (1, 1). Local reset releases at 18, but started stays low through step 19. It needs another rise.',
    },
    reference: { label: 'FPGA Design Elements · Reset Synchronizer', url: 'https://fpgacpu.ca/fpga/Reset_Synchronizer.html' },
  },
  'cdc/pulse-loss': {
    protocol: 'CDC', order: 2, timeUnit: 'step', timingNote,
    summary: 'Two pulses have the same width. One disappears and one reaches the destination. Find the single clock edge that makes the difference.',
    modelNote: 'This two-flop synchronizer samples a level, not a count of events. Both flops start at 0. The input is stable around every sampling edge shown. This digital trace does not model setup and hold violations or metastability. Other clock phases can change capture and latency. For reliable event delivery, consider holding a request until the receiver acknowledges it.',
    stages: [
      { title: 'Mark the sampling edges', start: 0, end: 3, signals: ['dst_clk', 'src_pulse', 'sample_q', 'dst_level'],
        description: 'The destination clock rises every four steps: 2, 6, 10, 14 and 18. At step 2 the source is low. Both flops remain at 0. Use these rises, not every column boundary, to decide what gets through.' },
      { title: 'Miss a two-step pulse', start: 3, end: 6, signals: ['dst_clk', 'src_pulse', 'sample_q'],
        description: 'The source goes high at step 3 and low at step 5. The only clock transition inside this pulse is the fall at step 4. The first flop never samples the high, even though the pulse is easy to see.' },
      { title: 'Check the next sample', start: 6, end: 9, signals: ['dst_clk', 'src_pulse', 'sample_q', 'dst_level'],
        description: 'At step 6 the input is low again. The samples at 2 and 6 are identical to those for a source that stayed low. There is no record for the second flop to recover later.' },
      { title: 'Catch the same width at a different phase', start: 9, end: 14, signals: ['dst_clk', 'src_pulse', 'sample_q', 'dst_level'],
        description: 'The second pulse is high in steps 9 and 10. This time a rise at step 10 samples 1. The first flop holds that sample even after the source falls at 11. The second flop took the old sample_q=0 at 10.' },
      { title: 'Pass the stored high onward', start: 14, end: 18, signals: ['dst_clk', 'src_pulse', 'sample_q', 'dst_level'],
        description: 'At step 14 the two flops swap values: sample_q returns to 0 while dst_level rises to 1. The output reflects the sample from step 10, not the live source. Its high lasts a full destination period.' },
      { title: 'Read the high before it clears', start: 18, end: 20, signals: ['dst_clk', 'sample_q', 'dst_level'],
        description: 'A destination register reading dst_level at the step 18 rise would sample 1. The second flop simultaneously takes the old sample_q=0, so the column shows dst_level low again. Two source pulses produced just one output high interval.' },
    ],
    signals: [
      { name: 'dst_clk', meaning: 'Destination clock. Each rising edge samples both flops; falling edges sample neither.' },
      { name: 'src_pulse', meaning: 'Single bit arriving from another domain. The two high intervals each last half a destination period. Their timing is not locked to dst_clk.' },
      { name: 'sample_q', meaning: 'First destination flop. It samples src_pulse and feeds only the second flop, not the receiving logic.' },
      { name: 'dst_level', meaning: 'Second destination flop. It takes the previous sample_q at each rise and supplies the synchronized level to the receiver.' },
    ],
    exercise: {
      question: 'Move the first pulse to steps 5–6 and keep the second at 9–10. Both now cover a rising edge. Sketch dst_level. Can a receiver counting its rising transitions recover two events?',
      answer: 'No. The rises at 6 and 10 both sample 1. No rise samples the low gap in steps 7–8, so sample_q stays high from step 6 until step 14. One edge later, dst_level is high throughout steps 10–17 and falls at 18. That is one rising transition, even though both pulses were sampled.',
    },
    reference: { label: 'FPGA Design Elements · CDC Bit Synchronizer · Relative Clock Frequency Constraints', url: 'https://fpgacpu.ca/fpga/CDC_Bit_Synchronizer.html' },
  },
};
