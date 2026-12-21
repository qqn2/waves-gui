import type { SampleLearningNotes } from './learningTypes';

export const VERIFICATION_LESSONS: Record<string, SampleLearningNotes> = {
  'verification/deadline': {
    protocol: 'Verification', order: 1,
    summary: 'Two requests both get an acknowledgment. Only one meets the inclusive one-to-three-cycle deadline. Find the failing edge before looking at fail.',
    timingNote: 'Evaluate sampled values on the rising edge at the right of each column. window and fail are annotations on that edge, not registered outputs.',
    modelNote: 'SystemVerilog assertion: @(posedge clk) req |-> ##[1:3] ack. A true req starts an attempt; any sampled high ack in its window satisfies it. Requests here are isolated pulses. The property does not forbid unsolicited responses, count responses, or match tags. No reset or disable condition.',
    stages: [
      { title: 'Start an obligation', start: 0, end: 2, signals: ['clk', 'req', 'window'],
        description: 'At 1, req starts an attempt. The overlapping implication starts its consequent on that edge, but the explicit delay starts at one. An ack at 1 would not be enough.' },
      { title: 'Include the last legal edge', start: 2, end: 5, signals: ['window', 'ack', 'fail'],
        description: 'The candidates are 2, 3 and 4. Nothing arrives at the first two. The ack sampled at 4 is exactly three edges after the trigger and still satisfies the property.' },
      { title: 'Try again independently', start: 5, end: 8, signals: ['req', 'window', 'ack'],
        description: 'The new pulse at 5 creates a new deadline. Its legal response edges are 6, 7 and 8. The earlier ack at 4 cannot pay for a future request.' },
      { title: 'Fail at the deadline', start: 8, end: 9, signals: ['window', 'ack', 'fail'],
        description: 'At 8 the last candidate has been sampled low. All three possibilities have now failed. Mark this edge, not the next one, as the missed deadline.' },
      { title: 'Do not erase the failure', start: 9, end: 11, signals: ['ack', 'window', 'fail'],
        description: 'The pulse at 9 is four cycles after the request. Counting two ack pulses for two requests would miss the violation. fail is a one-edge diagnostic, not a sticky error flag.' },
    ],
    signals: [
      { name: 'clk', meaning: 'Assertion sampling clock.' },
      { name: 'req', meaning: 'A sampled high starts a separate attempt.' },
      { name: 'ack', meaning: 'A sampled high in the allowed interval is a match.' },
      { name: 'window', meaning: 'An attempt is still waiting and this edge is eligible, including its last candidate.' },
      { name: 'fail', meaning: 'An attempt exhausts its allowed delay on this edge without matching.' },
    ],
    exercise: { question: 'Replace |-> with |=> and retain ##[1:3]. Which requests now pass?',
      answer: 'Both. The non-overlapping implication moves the starting point one edge later: the windows become 3–5 and 7–9. Acks at 4 and 9 now match. This changes the contract, not the hardware.' },
    reference: { label: 'IEEE 1800-2023 · clause 16, Assertions (via Accellera)', url: 'https://www.accellera.org/downloads/ieee' },
  },
};
