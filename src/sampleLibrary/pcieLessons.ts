import type { SampleLearningNotes } from './learningTypes';

const timingNote = 'Each position shows one decoded Transaction Layer Packet (TLP), not a clock cycle. Read down a column for its fields and across for packet order. Column width says nothing about latency.';
const model = 'Each request covers one aligned 32-bit word with all four bytes enabled. Hex payloads omit leading zeros. Each read succeeds in one CplD. The trace omits other header fields, errors, link traffic and physical signaling. An x marks a field that does not apply.';
const direction = { name: 'Direction', meaning: 'From the requester’s point of view: TX sends a request and RX receives a completion.' };
const requester = { name: 'Requester ID', meaning: 'Identifies the function that issued the request. A completion repeats that ID, even though the completer sends it.' };
const address = { name: 'Address', meaning: 'Full byte address in the request. The completion does not repeat this full address.' };
const lower = { name: 'Lower Addr', meaning: 'Lower Address in a read completion: the low seven bits of the first returned byte’s address.' };
const status = { name: 'Status', meaning: 'Completion Status. SC means Successful Completion (000). Requests do not report a result.' };
const open = { name: 'Open reads', meaning: 'Count of outstanding reads after this packet, starting from zero. This is a teaching aid, not a TLP field.' };

// PG213 v1.3 (2022), pp. 159–160: Lower Address, SC, Requester ID and Tag;
// pp. 181, 189: non-posted reads and posted writes. These are decoded TLPs, not core interface beats.
export const PCIE_LESSONS: Record<string, SampleLearningNotes> = {
  'pcie/posted-write-read': {
    protocol: 'PCIe', order: 1, timeUnit: 'position', timingNote,
    summary: 'Send a posted Memory Write and a non-posted Memory Read. Only one needs a Completion with Data (CplD). Follow the payload to see which one.',
    modelNote: model,
    stages: [
      { title: 'Send the word with the write', start: 0, end: 1, signals: ['Direction', 'TLP', 'Address', 'Data', 'Open reads'],
        description: 'The requester sends 0x35 to 0x1000 in the Memory Write (MWr) itself. Posted means the target does not send a Completion TLP for this write. Seeing it leave the requester does not prove the target has acted on it.' },
      { title: 'Save a place for the read', start: 1, end: 2, signals: ['TLP', 'Requester ID', 'Tag', 'Address', 'Data', 'Open reads'],
        description: 'The Memory Read (MRd) asks for a word at 0x1010 without carrying a data payload. It is non-posted: a response is due. Record Requester ID 0x0300 and Tag 0x0B against that address. One read is now open.' },
      { title: 'Match the returning word', start: 2, end: 3, signals: ['Direction', 'TLP', 'Requester ID', 'Tag', 'Status', 'Data', 'Open reads'],
        description: 'Direction changes to RX. The CplD repeats 0x0300 and 0x0B, so 0xA502 belongs to the read at 0x1010. SC reports success and all four bytes are here. Close the read. This packet is not a receipt for the write.' },
    ],
    signals: [
      direction,
      { name: 'TLP', meaning: 'Decoded packet type: Memory Write (MWr), Memory Read (MRd) or Completion with Data (CplD).' },
      requester,
      { name: 'Tag', meaning: 'The read’s tracking number, repeated in its completion. The 0x00 on this posted write does not reserve a response.' },
      address, lower,
      { name: 'Data', meaning: 'The write carries its word out. The read request has no payload; its completion carries the word back.' },
      status, open,
    ],
    exercise: {
      question: 'Imagine the capture ends just after the MRd. What would you keep in a pending-request table, and what could you conclude about the missing response?',
      answer: 'Keep one entry: (0x0300, 0x0B) → 0x1010, four bytes expected. The posted write needs no entry. The read is still open at the cutoff; packet order alone cannot tell you whether it later succeeded or timed out.',
    },
    reference: { label: 'Xillybus · How PCI Express devices talk, part I · The Completion and posted operations', url: 'https://xillybus.com/tutorials/pci-express-tlp-pcie-primer-tutorial-guide-1' },
  },
  'pcie/reordered-completions': {
    protocol: 'PCIe', order: 2, timeUnit: 'position', timingNote,
    summary: 'Two outstanding reads finish in reverse order. Match each returned word by Requester ID + Tag, even when both completions show the same Lower Address.',
    modelNote: `${model} Different reads can complete in either order. A larger read may instead return multiple split completions for one request. Those pieces stay in address order; keep the tag until the entire read finishes.`,
    stages: [
      { title: 'Record the first read', start: 0, end: 1, signals: ['TLP', 'Requester ID', 'Tag', 'Address', 'Open reads'],
        description: 'Requester 0x0300 asks for 0x2040. Save the address under the pair (0x0300, 0x06). The request carries no data. Its tag is now in use.' },
      { title: 'Keep both requests open', start: 1, end: 2, signals: ['Requester ID', 'Tag', 'Address', 'Open reads'],
        description: 'Before any reply arrives, the same requester reads 0x2140 with Tag 0x12. It cannot reuse 0x06 while that read is outstanding. The table now holds two different keys.' },
      { title: 'Return the second word first', start: 2, end: 3, signals: ['TLP', 'Requester ID', 'Tag', 'Lower Addr', 'Data', 'Status', 'Open reads'],
        description: 'Both addresses end in the same seven bits, 0x40. Look up (0x0300, 0x12) instead: the successful CplD returns 0xB7 for 0x2140. All four bytes arrived, so remove only that entry. Tag 0x06 is still busy.' },
      { title: 'Finish the older read', start: 3, end: 4, signals: ['Requester ID', 'Tag', 'Lower Addr', 'Data', 'Status', 'Open reads'],
        description: 'This CplD also shows 0x40, but its pair is (0x0300, 0x06). The full word 0x4D belongs to 0x2040. SC and the complete payload let the requester release the last tag. No reads remain open.' },
    ],
    signals: [
      direction,
      { name: 'TLP', meaning: 'Two Memory Read requests (MRd) followed by two Completions with Data (CplD). Color follows each request into its reply.' },
      requester,
      { name: 'Tag', meaning: 'Distinguishes outstanding reads from the same requester. Use Requester ID and Tag together, not arrival order.' },
      address, lower,
      { name: 'Data', meaning: 'Returned word in the matching CplD. Neither MRd carries a payload.' },
      status, open,
    ],
    exercise: {
      question: 'A trace viewer assigns every reply to the oldest open read. What address-to-data table would it print, and why might its final count look correct?',
      answer: 'It would print 0x2040 → 0xB7 and 0x2140 → 0x4D. Both values are swapped. Removing one entry per reply still leaves zero open reads. Matching the pairs instead gives 0x2040 → 0x4D and 0x2140 → 0xB7.',
    },
    reference: { label: 'AMD/Xilinx PG213 v1.3 · pp. 155, 159–160, 185–186 · ordering, completion fields and tags', url: 'https://www.xilinx.com/support/documents/ip_documentation/pcie4_uscale_plus/v1_3/pg213-pcie4-ultrascale-plus.pdf#page=155' },
  },
};
