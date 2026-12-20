import type { SampleLearningNotes } from './learningTypes';

const timingNote = 'Each column ends at a rising clk edge. A transfer requires TVALID and TREADY together at that edge.';
const handshake = [
  { name: 'clk', meaning: 'Common interface clock (ACLK). Look at the right edge of each column.' },
  { name: 'TVALID', meaning: 'The source is offering a beat. Once asserted it stays high until the transfer.' },
  { name: 'TREADY', meaning: 'The sink can accept a beat. A high value alone does not advance the stream.' },
];
const accept = { name: 'accept', meaning: 'A derived observation, TVALID AND TREADY, not an extra bus signal.' };

export const STREAM_LESSONS: Record<string, SampleLearningNotes> = {
  'streams/byte-mask': {
    protocol: 'Streams', order: 1, timingNote,
    summary: 'A 32-bit interface carries a ten-byte packet in three transfers. Which two bytes of the final word make it through?',
    modelNote: 'Hex words, binary TKEEP, low byte first. One stream, no interleaving or position bytes. Unkept lanes are null bytes even if the bus shows nonzero bits. x denotes no offer. The sink is free to stall.',
    stages: [
      { title: 'Start at lane zero', start: 0, end: 2, signals: ['TDATA', 'TKEEP', 'accept'],
        description: 'Ready is already high at 0, but no data moves. At 1, TKEEP=1111 qualifies all four lanes of 44332211. Read from bits 7:0 upwards: 11, 22, 33, 44.' },
      { title: 'Skip the bubble', start: 2, end: 4, signals: ['TVALID', 'TREADY', 'TDATA', 'TKEEP'],
        description: 'Nothing transfers at 2. At 3, the next four bytes are 55, 66, 77, 88. Eight bytes have now crossed, and TLAST has yet to arrive.' },
      { title: 'Hold a partial word', start: 4, end: 6, signals: ['TREADY', 'TDATA', 'TKEEP', 'TLAST'],
        description: 'The source offers CAFEAA99 and TLAST, but TREADY is low at both 4 and 5. The source keeps this offer stable. Mask 0011 selects lanes 0 and 1; FE and CA will not enter the packet.' },
      { title: 'Close the first packet', start: 6, end: 7, signals: ['accept', 'TKEEP', 'TLAST'],
        description: 'At 6, and only now, accept the final two bytes 99 and AA. Three transfers carried 4 + 4 + 2 = 10 bytes. Do not count the stalled copies of TLAST.' },
      { title: 'Allow adjacent boundaries', start: 7, end: 9, signals: ['TDATA', 'TKEEP', 'TLAST', 'accept'],
        description: 'TLAST stays high at 7, but the previous beat has retired. DCBA1234 is a new, complete four-byte packet. Two consecutive accepted TLAST beats close two packets without a low pulse between them.' },
    ],
    signals: [...handshake,
      { name: 'TDATA', meaning: 'Four byte lanes. The rightmost two hex digits are lane 0.' },
      { name: 'TKEEP', meaning: 'One bit per lane. Rightmost bit = lane 0; a zero denotes a null byte.' },
      { name: 'TLAST', meaning: 'Marks the offered beat as the last one of this packet.' }, accept],
    exercise: { question: 'If the final mask of the first packet were 0101 throughout the stall and acceptance, which bytes would it end with?',
      answer: '99 then FE. Bits 0 and 2 select those lanes. The count stays at ten; checking length alone would miss the change.' },
    reference: { label: 'Arm IHI 0051 · AXI-Stream: byte qualifiers and packet boundaries', url: 'https://developer.arm.com/documentation/ihi0051/latest/' },
  },
  'streams/video-line': {
    protocol: 'Streams', order: 2, timingNote,
    summary: 'Reconstruct a two-line image from four accepted pixels. Here TLAST marks the last pixel of a line, not the last pixel of a frame.',
    modelNote: 'AXI4-Stream Video conventions, one active pixel per transfer. SOF is TUSER[0]; pixel is decoded TDATA. Clock enable is high and reset inactive. A 2 × 2 active image is used for counting; gaps need not encode display blanking or sync times.',
    stages: [
      { title: 'Locate the first pixel', start: 0, end: 2, signals: ['pixel', 'SOF', 'accept'],
        description: 'The handshake at 1 carries A0 and SOF together. Place it at (x=0, y=0). The first frame marker travels with a pixel, not in a separate header.' },
      { title: 'Wait at the line boundary', start: 2, end: 4, signals: ['pixel', 'TLAST', 'TREADY', 'accept'],
        description: 'A1 and TLAST appear at 2 and 3. The sink stalls at 2, so there is only one line end: the edge at 3 accepts A1 at (1,0). The next accepted pixel will start the second line.' },
      { title: 'Advance a line, not a frame', start: 4, end: 7, signals: ['TVALID', 'SOF', 'pixel', 'TLAST'],
        description: 'Ignore the gap at 4. B0 arrives at 5 with SOF low, then B1 at 6 with TLAST high. Both lines are complete. The known height tells us that B1 ends the image; TLAST alone does not.' },
      { title: 'Resynchronize at SOF', start: 7, end: 10, signals: ['SOF', 'pixel', 'accept'],
        description: 'The idle edge at 7 conveys no pixels. SOF on C0 at 8 starts the next frame at (0,0). The trace stops before its first line ends.' },
    ],
    signals: [...handshake,
      { name: 'pixel', meaning: 'A0/A1 are positions in row A, B0/B1 in row B. C0 begins the next frame. x is idle.' },
      { name: 'SOF', meaning: 'Start of frame: TUSER[0] on the first active pixel of the frame.' },
      { name: 'TLAST', meaning: 'End of line, qualified by a transfer. It is not an end-of-frame flag.' }, accept],
    exercise: { question: 'If A1 stalls for one more edge, can B0 still transfer at 5?',
      answer: 'Yes. Hold A1 and TLAST through a handshake at 4, replacing the idle slot. B0 can still follow at 5. Nothing guarantees that it will.' },
    reference: { label: 'AMD UG934 · AXI4-Stream Video, start of frame and end of line', url: 'https://docs.amd.com/v/u/en-US/ug934_axi_videoIP' },
  },
};
