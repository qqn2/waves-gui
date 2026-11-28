import type { SampleLearningNotes } from './learningTypes';

const handshakeReference = {
  label: 'Arm AXI IHI 0022H.c · §A3.2.1 · ready/valid handshake rules',
  url: 'https://documentation-service.arm.com/static/602a9df190ee6824a1e02b98#page=41',
};
const clock = { name: 'clk', meaning: 'Clock. Read the values held in each cell at the rising edge on its right.' };
const reset = { name: 'reset_n', meaning: 'Active-low synchronous reset in this example. No transfer occurs while low; counters and stored data are cleared at a rising edge.' };

/** Original traces: interface rules come from AXI; packet and FIFO models are defined here. */
export const FUNDAMENTAL_LESSONS: Record<string, SampleLearningNotes> = {
  'general/ready-valid': {
    protocol: 'Fundamentals', order: 1,
    summary: 'Follow one four-beat packet through a source bubble and receiver backpressure. Only A0, A1, A2, and A3 are received, once each.',
    objective: 'Identify accepted beats from valid AND ready, and keep a stalled payload and its final-beat marker together.',
    modelNote: 'This is a synchronous packet interface using ready/valid rules, not a complete AXI-Stream interface. The source holds valid, data, and last until acceptance. last marks the packet’s final beat. accept is a derived observation; received is the cumulative accepted-beat count before the cell’s ending edge. x means unspecified data while valid=0.',
    stages: [
      { title: 'Reset, then become ready', start: 0, end: 3, signals: ['reset_n', 'valid', 'ready', 'accept', 'received'],
        description: 'Reset is active in cells 0 and 1, so the source offers no beat and received stays zero. In cell 2 the receiver raises ready while valid remains low. A willing receiver alone does not cause a transfer.' },
      { title: 'Accept the first beat', start: 3, end: 4, signals: ['valid', 'ready', 'data', 'accept', 'received'],
        description: 'The source presents A0 with valid=1 and the receiver already has ready=1. Their handshake accepts A0 at the right-hand rising edge of cell 3. received is still zero before this edge and becomes one in cell 4.' },
      { title: 'Hold A1 through backpressure', start: 4, end: 6, signals: ['valid', 'ready', 'data', 'last', 'accept'],
        description: 'The source offers A1 even though ready=0. Neither ending edge in cells 4 and 5 accepts it. valid stays high, data stays A1, and last stays low. The source must not advance to A2 or withdraw A1 while it waits.' },
      { title: 'Resume the pending transfer', start: 6, end: 7, signals: ['valid', 'ready', 'data', 'accept', 'received'],
        description: 'ready returns high in cell 6. The same A1 is accepted at this cell’s ending edge, and received becomes two in cell 7. Three cells displaying A1 produced one accepted beat.' },
      { title: 'A source bubble, then A2', start: 7, end: 9, signals: ['valid', 'ready', 'data', 'accept', 'received'],
        description: 'In cell 7, ready=1 but valid=0: the source has a bubble, so no data is accepted. A2 appears with valid=1 in cell 8 and is accepted at that cell’s ending edge. The packet can contain an idle cycle between its beats.' },
      { title: 'Stall the final beat too', start: 9, end: 11, signals: ['valid', 'ready', 'data', 'last', 'accept'],
        description: 'A3 carries last=1, but ready=0 in cells 9 and 10. The packet has not finished. Both A3 and its last marker remain stable until the receiver accepts them together.' },
      { title: 'Finish only on acceptance', start: 11, end: 13, signals: ['valid', 'ready', 'last', 'accept', 'received'],
        description: 'The right-hand edge of cell 11 accepts A3 with last=1 and finishes the packet. Cell 12 shows valid=0 and received=4. Count the four accept cells—3, 6, 8, and 11—not the number of cells with valid or last high.' },
    ],
    signals: [
      clock, reset,
      { name: 'valid', meaning: 'Source has a beat available. Once asserted, it remains high until that beat is accepted.' },
      { name: 'ready', meaning: 'Receiver can accept a beat at this cell’s ending edge. ready=0 applies backpressure.' },
      { name: 'data', meaning: 'Source payload: A0 through A3 in order. The pending value is held during a stall.' },
      { name: 'last', meaning: 'Source metadata marking the final beat. It is meaningful with valid and is accepted with data.' },
      { name: 'accept', meaning: 'Derived teaching lane: reset_n AND valid AND ready. A high cell denotes one transfer at its ending edge.' },
      { name: 'received', meaning: 'Observer register counting accepted beats. Its visible value changes in the cell after acceptance; it is not part of the interface.' },
    ],
    takeaway: 'An offered beat is a promise to hold its payload until acceptance. Backpressure and source bubbles change timing, not packet contents or beat count.',
    exercise: { question: 'If ready stayed low for cell 11 as well, what would have to move?', answer: 'Keep valid=1, data=A3, and last=1 through cell 11 and onward until a rising edge samples ready=1. Delay the final accept and the received=4 update. The source cannot enter idle while that last beat is pending.' },
    reference: handshakeReference,
  },
  'general/synchronous-fifo': {
    protocol: 'Fundamentals', order: 2,
    summary: 'Store five words in a two-entry FIFO without loss or reordering, even when the consumer pauses and the producer runs out of room.',
    objective: 'Track occupancy from accepted pushes and pops, and explain what happens at full, empty, and simultaneous-transfer boundaries.',
    modelNote: 'This original FIFO model has two storage entries and synchronous active-low reset. Outside reset, in_ready=(occupancy<2) and out_valid=(occupancy>0). out_data shows the oldest stored word. There is no empty bypass or same-edge replacement when full: a push into an empty FIFO becomes readable in the following cell, and a full FIFO accepts input only in the cell after a pop. occupancy shows stored words before the cell’s ending edge.',
    stages: [
      { title: 'Put A0 into an empty FIFO', start: 1, end: 3, signals: ['reset_n', 'in_valid', 'in_ready', 'in_data', 'out_valid', 'occupancy'],
        description: 'Reset leaves the FIFO empty. In cell 2, in_valid and in_ready are high, so A0 is pushed at the ending edge. out_valid remains low in this cell because A0 was not yet stored. Cell 3 starts with one word.' },
      { title: 'Fill the second entry', start: 3, end: 4, signals: ['in_valid', 'in_ready', 'in_data', 'out_ready', 'out_data', 'occupancy'],
        description: 'A0 is now visible at the output, but out_ready=0 prevents a pop. B0 is accepted at the input on the ending edge of cell 3. The queue becomes [A0, B0], reaching occupancy=2 in cell 4.' },
      { title: 'Backpressure protects the full queue', start: 4, end: 6, signals: ['in_valid', 'in_ready', 'in_data', 'out_ready', 'out_data', 'occupancy'],
        description: 'The producer offers C0, but the full FIFO holds in_ready=0 in cells 4 and 5, so C0 must remain unchanged. The consumer accepts A0 at the ending edge of cell 5. This conservative design still rejects C0 at that same edge: the free slot is advertised in cell 6.' },
      { title: 'Push and pop on the same edge', start: 6, end: 8, signals: ['in_valid', 'in_ready', 'in_data', 'out_ready', 'out_data', 'occupancy'],
        description: 'At the ending edge of cell 6, B0 leaves and C0 enters. At the ending edge of cell 7, C0 leaves and D0 enters. Occupancy stays one across both edges, although the stored word changes. The input and output handshakes are independent events.' },
      { title: 'Drain without inventing a word', start: 8, end: 10, signals: ['in_valid', 'out_valid', 'out_ready', 'out_data', 'occupancy'],
        description: 'The source has no new word in cell 8. The consumer accepts D0, leaving occupancy=0 in cell 9. out_ready remains high, but out_valid=0 blocks an empty pop. x does not mean a real word was received.' },
      { title: 'An empty FIFO does not bypass', start: 10, end: 11, signals: ['in_valid', 'in_ready', 'in_data', 'out_valid', 'out_ready', 'occupancy'],
        description: 'E0 is pushed at the ending edge of cell 10. Although out_ready=1, out_valid=0 means there is no simultaneous pop. The stored E0 becomes visible with out_valid=1 in cell 11. This one-edge latency is a property of this model.' },
      { title: 'Hold the head, then finish', start: 11, end: 14, signals: ['out_valid', 'out_ready', 'out_data', 'occupancy'],
        description: 'The consumer pauses in cell 11, so the FIFO holds E0 with out_valid=1. The ending edge of cell 12 finally pops it. Cell 13 is empty. The observed output order is A0, B0, C0, D0, E0—every accepted input appears exactly once.' },
    ],
    signals: [
      clock, reset,
      { name: 'in_valid', meaning: 'Producer offers a word. The producer holds this and in_data until an input handshake.' },
      { name: 'in_ready', meaning: 'FIFO has a free slot before the edge. Low while full or in reset in this model.' },
      { name: 'in_data', meaning: 'Offered input word. Only in_valid AND in_ready pushes it into storage.' },
      { name: 'out_valid', meaning: 'FIFO contains a readable word. It stays high while the head waits for the consumer.' },
      { name: 'out_ready', meaning: 'Consumer can accept the oldest word. Only out_valid AND out_ready pops it.' },
      { name: 'out_data', meaning: 'Oldest stored word, held stable while the output is stalled. x marks an empty output.' },
      { name: 'occupancy', meaning: 'Stored-word count before the ending edge. Next count = count + accepted push − accepted pop; reset clears it.' },
    ],
    takeaway: 'Count handshakes, not requests. A simultaneous push and pop preserves occupancy while advancing the queue; full and empty behavior depends on the stated FIFO design.',
    exercise: { question: 'Why is C0 not accepted in cell 5, even though A0 is removed at that edge?', answer: 'This FIFO computes in_ready only from its occupancy before the edge. It starts cell 5 full, so in_ready=0 and C0 waits. A design with full replacement could accept both, but would need a different ready rule; that behavior must not be assumed here.' },
    reference: { ...handshakeReference, label: 'Arm AXI IHI 0022H.c · §A3.2.1 · interface rules; FIFO storage model stated above' },
  },
};
