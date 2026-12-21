import type { SampleLearningNotes } from './learningTypes';

const timingNote = 'Sample each cycle at the rising edge on its right. State changes appear in the next column. A load hit returns its byte on the lookup edge; a miss returns it one cycle after the fill. An x marks an unused or unspecified value.';
const mapping = 'Four direct-mapped slots, four bytes per line. Split each 8-bit byte address into tag [7:4], index [3:2] and offset [1:0]. This blocking model handles one request at a time; each whole-line memory transfer takes one illustrative cycle.';
const clock = { name: 'CLK', meaning: 'Model clock for the CPU lookup, cache state and memory transfer.' };
const address = { name: 'ADDR', meaning: 'CPU byte address. Each non-x column starts one lookup, even if the address repeats.' };
const hit = { name: 'HIT', meaning: 'Lookup result only: 1 if the indexed slot is valid and its stored tag matches the request, 0 for a miss.' };
const response = { name: 'RDATA', meaning: 'Byte returned to the CPU. A value after a fill completes the pending load without starting another lookup.' };
const tag = { name: 'TAG', meaning: 'Tag bits stored in slot 1, not the tag of an incoming request.' };
const line = { name: 'LINE', meaning: 'Contents of slot 1. Read the four hex pairs from left to right as bytes at offsets 0, 1, 2 and 3, not as an integer.' };
const memoryAddress = { name: 'MEM_ADDR', meaning: 'Base address of the line transferred at this edge. Its two offset bits are zero.' };
const reference = 'https://www.cs.cornell.edu/courses/cs3410/2024fa/notes/caches.html';

export const CACHE_LESSONS: Record<string, SampleLearningNotes> = {
  'cache/hit-miss': {
    protocol: 'Cache', order: 1,
    summary: 'Read 0x25 and then 0x27. The first read misses despite a matching tag. The second hits even though the address changed.',
    timingNote,
    modelNote: `${mapping} All slots start invalid. Only slot 1 is shown; its unused tag bits happen to hold 2. Both CPU requests are loads.`,
    stages: [
      { title: 'Select a slot, then check its contents', start: 1, end: 2, signals: ['ADDR', 'REQ_TAG', 'INDEX', 'OFFSET', 'TAG', 'VALID', 'HIT'],
        description: 'Split 0x25 as 0010 | 01 | 01. Index 1 selects the only slot to check. Its tag matches 2, but VALID=0, so HIT=0. This is the first access to this block: a compulsory miss.' },
      { title: 'Fetch four bytes for one load', start: 2, end: 3, signals: ['MEM_ADDR', 'MEM_DATA', 'VALID', 'LINE'],
        description: 'Clear the two offset bits of 0x25 to get 0x24. Memory supplies 10, 20, 30 and 40 in hex for addresses 0x24 through 0x27. The closing edge installs all four bytes and marks slot 1 valid.' },
      { title: 'Return the requested byte', start: 3, end: 4, signals: ['VALID', 'TAG', 'LINE', 'RDATA', 'HIT'],
        description: 'The saved offset was 1, so the CPU gets the second byte, 0x20. HIT is x because this response finishes the miss from cycle 1. There is no new lookup here.' },
      { title: 'Use a different byte of the same line', start: 4, end: 5, signals: ['ADDR', 'INDEX', 'REQ_TAG', 'VALID', 'OFFSET', 'HIT', 'RDATA', 'MEM_ADDR'],
        description: '0x27 splits as 0010 | 01 | 11. Slot 1 is now valid with tag 2. Only the offset changed: 3 selects the last byte, 0x40. The CPU receives it on this lookup edge without a second memory read.' },
    ],
    signals: [
      clock, address, hit, response,
      { name: 'REQ_TAG', meaning: 'High four address bits. Compare these with TAG after INDEX selects the slot.' },
      { name: 'INDEX', meaning: 'Two bits selecting one of four slots. A matching index alone does not prove the block is present.' },
      { name: 'OFFSET', meaning: 'Two low bits selecting a byte within the line. Offset 0 selects the first byte.' },
      { name: 'VALID', meaning: 'Only a 1 makes the tag and data in slot 1 usable.' },
      tag, line, memoryAddress,
      { name: 'MEM_DATA', meaning: 'Four bytes supplied together by memory on the fill edge, in increasing address order.' },
    ],
    exercise: {
      question: 'Replace the second load with 0x28. Its tag is still 2. Does it hit, and what line would memory supply on a miss?',
      answer: 'It misses. Split 0x28 as 0010 | 10 | 00: index 2 selects a different, still invalid slot. Offset 0 puts the base at 0x28, so the fill covers 0x28 through 0x2B. Slot 1 keeps its original line.',
    },
    reference: { label: 'Cornell CS 3410 · Caches: Direct-Mapped Cache and Block', url: `${reference}#direct-mapped-cache` },
  },
  'cache/dirty-eviction': {
    protocol: 'Cache', order: 2,
    summary: 'Store 0x99 at 0x25, then read it while memory still holds 0x20. A load from 0x36 needs the same slot. Where must the modified line go?',
    timingNote,
    modelNote: `${mapping} Slot 1 starts valid and clean with bytes 0x24–0x27 cached. It stays valid throughout. This write-back cache has no write buffer or other agents; it finishes a dirty write-back before the refill.`,
    stages: [
      { title: 'Change the cached byte', start: 1, end: 2, signals: ['OP', 'ADDR', 'WDATA', 'HIT', 'LINE', 'DIRTY'],
        description: 'The store to 0x25 hits tag 2 in slot 1. At the right edge, offset 1 replaces just the second byte with 0x99 and sets DIRTY. No memory write accompanies this store.' },
      { title: 'Read the newer copy', start: 2, end: 3, signals: ['ADDR', 'LINE', 'DIRTY', 'RDATA', 'MEM_25', 'MEM_OP'],
        description: 'The next load hits the updated line 10 99 30 40 and returns 0x99. Compare MEM_25: backing memory still holds 0x20. With write-back, the cache can hold the only current copy.' },
      { title: 'Find the conflict', start: 3, end: 4, signals: ['ADDR', 'TAG', 'HIT', 'DIRTY', 'LINE'],
        description: '0x36 splits as 0011 | 01 | 10. Index 1 selects the same slot, but tag 3 does not match tag 2. The load misses. Replacing this dirty victim immediately would lose the store to 0x25.' },
      { title: 'Rebuild the victim address', start: 4, end: 5, signals: ['TAG', 'DIRTY', 'LINE', 'MEM_OP', 'MEM_ADDR', 'MEM_DATA', 'MEM_25'],
        description: 'Join the old tag 0010, index 01 and zero offset 00: 0010 | 01 | 00 = 0x24. WB writes all four bytes, 10 99 30 40, there. Using the incoming tag would overwrite 0x34 instead. This edge updates memory and clears DIRTY.' },
      { title: 'Refill from the incoming block', start: 5, end: 6, signals: ['MEM_25', 'DIRTY', 'TAG', 'MEM_OP', 'MEM_ADDR', 'MEM_DATA'],
        description: 'MEM_25 now reads 0x99. The old line is clean, so the cache can replace it. RD uses the pending address 0x36 with its offset cleared: 0x34. Memory returns 50 60 70 80 in hex.' },
      { title: 'Finish the waiting load', start: 6, end: 7, signals: ['TAG', 'LINE', 'DIRTY', 'RDATA', 'MEM_25'],
        description: 'Slot 1 now holds tag 3 and a clean line. Offset 2 selects the third byte, 0x70, for the CPU. The evicted byte 0x99 survives in memory at 0x25.' },
    ],
    signals: [
      clock,
      { name: 'OP', meaning: 'CPU request: ST stores a byte and LD loads a byte. An x means no new request.' },
      address,
      { name: 'WDATA', meaning: 'CPU byte written at the store address, not the entire line sent to memory.' },
      hit, response, tag,
      { name: 'DIRTY', meaning: 'Slot 1 has been written since fill or write-back. A 1 requires preserving its contents before replacement.' },
      line,
      { name: 'MEM_OP', meaning: 'WB sends the old line to memory. RD brings the requested line into the cache.' },
      memoryAddress,
      { name: 'MEM_DATA', meaning: 'Whole line transferred in the direction indicated by MEM_OP, lowest address first.' },
      { name: 'MEM_25', meaning: 'Observation of backing memory at byte address 0x25 before each edge. This is not an extra memory read.' },
    ],
    exercise: {
      question: 'Omit the store in cycle 1 but keep both loads. What does the first load return, and which memory transfer can the cache skip?',
      answer: 'The load at 0x25 reads the original second byte, 0x20. Slot 1 remains clean, so the miss at 0x36 needs no WB to 0x24. The cache can read 0x34 in cycle 4 and return 0x70 in cycle 5, one cycle earlier.',
    },
    reference: { label: 'Cornell CS 3410 · Caches: Handling Stores', url: `${reference}#handling-stores` },
  },
};
