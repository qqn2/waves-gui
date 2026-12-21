import questions from './reference/questions.json';

export interface PredictionCase {
  prompt: string;
  answers: [string, string, string];
  correct: 0 | 1 | 2;
  feedback: [string, string, string];
}

function triple(items: string[]): PredictionCase['answers'] {
  if (items.length !== 3) throw new Error('Each prediction needs three choices and explanations');
  return [items[0], items[1], items[2]];
}
const referencePredictions: Record<string, PredictionCase> = {};
for (const [id, { prompt, answers, feedback, correct }] of Object.entries(questions)) {
  if (correct !== 0 && correct !== 1 && correct !== 2) throw new Error(`Invalid answer key: ${id}`);
  referencePredictions[id] = { prompt, correct, answers: triple(answers), feedback: triple(feedback) };
}

// Each question changes a condition or asks for a decision before a stage is explained.
export const pathPredictions: Record<string, PredictionCase> = {
  ...referencePredictions,
  'pcie/split-completion': {
    prompt: 'One successful CplD has returned 32 DW of the 256-byte read. Can the requester reuse tag 0x17?',
    answers: ['Yes, status is SC', 'No, 128 bytes remain', 'No, all 256 bytes remain'], correct: 1,
    feedback: ['SC means success for this completion. It is not a last-packet flag.', '32 DW deliver 128 bytes. Keep the tag until the second half reaches its destination.', 'Byte Count includes this payload. Subtract the 128 bytes just received.'],
  },
  'networking/interpacket-gap': {
    prompt: 'The last FCS octet is in cycle 3. What is the earliest legal cycle for the first preamble byte here?',
    answers: ['Cycle 15', 'Cycle 17', 'Cycle 16'], correct: 2,
    feedback: ['Only cycles 4–14 would be idle. Eleven byte times are eight bit times short.', 'That would work, but it adds an unnecessary thirteenth idle slot.', 'Twelve idle octets fill 4–15 inclusive. At 1 Gbit/s they occupy 96 ns.'],
  },
  'serial/repeated-start': {
    prompt: 'The pointer has been acknowledged. Which byte must follow the repeated START to read the same target?',
    answers: ['0x91', '0x90', '0x49'], correct: 0,
    feedback: ['Shift the seven-bit address 0x48 left once and set the read bit: 0x91.', 'That is the address byte for a write, just as before the pointer.', 'The direction bit is appended below the address, not substituted for its low bit.'],
  },
  'cdc/pulse-stretch': {
    prompt: 'If the stretched source instead fell at step 9, which rising edges would sample it high at the first flop?',
    answers: ['None', '6 and 10', '6 only'], correct: 2,
    feedback: ['The high still spans step 6. That capture can reach the second flop at 10.', 'The input is already low by 10. The first flop and its delayed copy need not agree.', 'The event starts at 3, covers the rise at 6, then ends before the rise at 10.'],
  },
  'ddr/activate-read': {
    prompt: 'ACT was sampled at 2. With tRCD = 3 CK, could the controller issue READ at 4?',
    answers: ['Yes, three columns are visible', 'No, wait until 5', 'No, wait until 9'], correct: 1,
    feedback: ['Counting both endpoints adds a cycle. Only 4 − 2 = 2 CK have elapsed.', 'The earliest READ is 2 + 3 = 5. CAS latency starts with READ.', 'First data is expected at 9. The command must come earlier.'],
  },
  'ddr/row-conflict': {
    prompt: 'At 10 the bank shows no open row. Can we move the second ACT from 11 to 10?',
    answers: ['No, tRP is still running', 'Yes, the bank is empty', 'No, wait for CL'], correct: 0,
    feedback: ['PRE was at 9. With tRP = 2 CK, the earliest ACT is 11.', 'The visible row is gone, but precharge has not finished.', 'CL measures read latency, not the PRE-to-ACT interval.'],
  },
  'pcie/posted-write-read': {
    prompt: 'Replace the Memory Read with another ordinary posted Memory Write. How many Completion TLPs should the requester expect for these two writes?',
    answers: ['Two', 'One', 'None'], correct: 2,
    feedback: ['Both requests are posted. Neither gets a transaction-layer receipt.', 'The original CplD answered the read, which is now gone.', 'Posted Memory Writes do not request Completion TLPs. Link-layer acknowledgments are a different mechanism.'],
  },
  'pcie/reordered-completions': {
    prompt: 'Immediately after the first CplD, which of the two tags may requester 0x0300 reuse for a new read?',
    answers: ['0x06 only', '0x12 only', 'Either one'], correct: 1,
    feedback: ['0x06 was issued first but has not completed yet.', 'The CplD for 0x12 returned its entire word. That tag is free; 0x06 is still live.', 'Only one of the two requests has finished. Reusing a live tag would make the next reply ambiguous.'],
  },
  'cdc/reset-release': {
    prompt: 'The second synchronizer stage releases local reset at step 14. When can the downstream register first show started = 1?',
    answers: ['Step 10', 'Step 14', 'Step 18'], correct: 2,
    feedback: ['At 10 only the first release stage has advanced.', 'At the edge at 14 the consumer still samples the old, asserted local reset.', 'The consumer sees reset inactive on the next rising edge, at 18, in this model.'],
  },
  'cdc/pulse-loss': {
    prompt: 'If we remove the second pulse entirely, what reaches dst_level?',
    answers: ['No pulse', 'A narrower pulse', 'A delayed copy of the first pulse'], correct: 0,
    feedback: ['No destination rising edge samples the first high level. There is nothing to shift.', 'The synchronizer samples levels at edges. It does not measure the input pulse width.', 'A second flop can delay a captured value, but cannot recover an edge missed by the first.'],
  },
  'streams/byte-mask': {
    prompt: 'Change the held mask from 0011 to 0111 for the whole final beat of packet one. How many bytes does that packet now contain?',
    answers: ['Ten', 'Eleven', 'Twelve'], correct: 1,
    feedback: ['Ten used the original two-lane mask. Bit 2 now keeps FE as well.', 'Two full beats plus three kept lanes: 4 + 4 + 3 = 11.', 'A third full beat would need all four mask bits set.'],
  },
  'streams/video-line': {
    prompt: 'Suppose a line counter increments every cycle with TLAST high, ignoring the handshake. How many line ends does it count through cycle 6?',
    answers: ['One', 'Two', 'Three'], correct: 2,
    feedback: ['It sees both lines, plus a stalled copy of the first boundary.', 'Two is the correct handshake-qualified result, not what this faulty counter reports.', 'It counts 2, 3 and 6. The pixel at 2 did not transfer, so only 3 and 6 should count.'],
  },
  'serial/clock-stretch': {
    prompt: 'At step 4 the controller releases SCL. What must it observe before timing the next high phase?',
    answers: ['SDA becomes high', 'SCL actually goes high', 'The target pulls SDA low'], correct: 1,
    feedback: ['SDA already carries the next data bit. It does not release the clock.', 'The target still holds the line low. Only after its release at 8 does SCL go high.', 'Pulling SDA low would change the intended high bit, not end stretching.'],
  },
  'serial/arbitration': {
    prompt: 'At step 11 controller B intends a 1 and sees a 0. Is that enough to declare arbitration lost?',
    answers: ['No, compare while SCL is high', 'Yes, stop immediately', 'No, wait for an ACK'], correct: 0,
    feedback: ['The low phase is setup. At step 12 SCL rises and the mismatch is decisive.', 'SDA can still change in this low phase. A premature STOP would disturb the other controller.', 'Arbitration can be lost on an address bit before any ACK.'],
  },
  'cache/hit-miss': {
    prompt: 'At the first lookup, address 0x25 selects slot 1 and both tags read 2. Can the cache return its byte immediately?',
    answers: ['Yes, the tags match', 'No, VALID is clear', 'No, offset 1 is unaligned'], correct: 1,
    feedback: ['A tag match only identifies usable data when the slot is valid.', 'The old tag bits are a coincidence. Fill 0x24–0x27 before using offset 1.', 'A single byte can start at any byte offset. It is the invalid slot that forces the miss.'],
  },
  'cache/dirty-eviction': {
    prompt: 'The load from 0x36 displaces the modified line. Which base address must the write-back use?',
    answers: ['0x34', '0x25', '0x24'], correct: 2,
    feedback: ['That is the incoming line. Writing the victim there would corrupt the requested data.', 'The store changed one byte at offset 1, but memory receives a whole line starting at offset 0.', 'Use the old tag 2, index 1 and zero offset: 0010 | 01 | 00. The saved bytes are 10 99 30 40.'],
  },
  'power/isolation': {
    prompt: 'Suppose raw_irq reads 0 instead of x at step 5. Is it safe to release the clamp then?',
    answers: ['No, the source is not qualified', 'Yes, it matches the clamp', 'Yes, the receiver has power'], correct: 0,
    feedback: ['A plausible level does not prove readiness. In this model the controller waits for power and source readiness, then releases at 10.', 'The unpowered source could change again. One matching observation gives no guarantee.', 'The receiver stays on throughout. It is the switched source that cannot be trusted yet.'],
  },
  'power/retention': {
    prompt: 'At step 7, power has just returned and restore has not run yet. What is the live mode?',
    answers: ['5', '2', '0'], correct: 2,
    feedback: ['5 is safe in backup, but the live register will not read it until step 9.', '2 was the previous snapshot. The save replaced it at step 3.', 'This register wakes at its default of 0. Restoring the snapshot is a separate action.'],
  },
  'verification/deadline': {
    prompt: 'Move the acknowledgment at 9 to 8 without changing the requests. Which attempt fails now?',
    answers: ['Neither', 'The request at 5', 'The request at 1'], correct: 0,
    feedback: ['Both pulses now arrive three cycles after their triggers, exactly on the inclusive upper bound.', 'The last legal response to 5 is 8, not 7.', 'The response at 4 still satisfies the first request.'],
  },
};
