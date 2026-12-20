import type { SampleLearningNotes } from './learningTypes';

const apb = 'https://documentation-service.arm.com/static/63fe2c1356ea36189d4e79f3';
const ahb = 'https://documentation-service.arm.com/static/6141bf0d674a052ae36ca811';
const request = [
  { name: 'PCLK', meaning: 'Sample each numbered cycle at the rising edge on its right.' },
  { name: 'PSEL', meaning: 'The requester selects this peripheral for SETUP and ACCESS.' },
  { name: 'PENABLE', meaning: 'Low during the one-cycle SETUP, high throughout ACCESS, including any waits.' },
  { name: 'PWRITE', meaning: 'High selects a write. The direction stays fixed until completion.' },
  { name: 'PADDR', meaning: 'Byte address of the register selected for this transfer.' },
  { name: 'PWDATA', meaning: '32-bit word supplied by the requester from SETUP through the completion edge.' },
];
const response = [
  { name: 'PREADY', meaning: 'High allows a selected ACCESS to finish. It cannot complete SETUP.' },
  { name: 'PSLVERR', meaning: 'Peripheral response sampled at completion. Low reports success.' },
];

export const BUS_ADVANCED: Record<string, SampleLearningNotes> = {
  'amba/apb/write-strobes': {
    protocol: 'APB', order: 8,
    summary: 'Use APB4 write strobes to replace two nonadjacent bytes of a 32-bit register in one transfer.',
    timingNote: 'Read PSTRB from bit 3 on the left to bit 0 on the right. REG32 changes in the column after the write completes.',
    modelNote: 'REG32 is a peripheral register, not an APB signal. This model supports sparse writes and preserves disabled bytes.',
    stages: [
      { title: 'Choose two byte lanes', start: 2, end: 3, signals: ['PSEL', 'PENABLE', 'PWRITE', 'PADDR', 'PWDATA', 'PSTRB'],
        description: 'SETUP selects 0x1000 for a write. Split 0x11223344 into bytes 11 | 22 | 33 | 44, from lane 3 down to lane 0. PSTRB=0b0101 selects lane 2 (0x22) and lane 0 (0x44). Each strobe enables a whole byte, not one data bit.' },
      { title: 'Hold the mask during ACCESS', start: 3, end: 4, signals: ['PENABLE', 'PREADY', 'PWDATA', 'PSTRB', 'REG32'],
        description: 'PENABLE rises, but PREADY=0 delays completion. Keep the address, direction, data and strobes unchanged. REG32 still holds 0xAABBCCDD.' },
      { title: 'Accept the selected bytes', start: 4, end: 5, signals: ['PSEL', 'PENABLE', 'PREADY', 'PSLVERR', 'PSTRB', 'PWDATA'],
        description: 'PSEL, PENABLE and PREADY are high. The rising edge ending cycle 4 completes one successful write with PSLVERR=0. The peripheral takes bytes 0x22 and 0x44 from PWDATA and keeps 0xAA and 0xCC from the old word.' },
      { title: 'Check the stored word', start: 5, end: 6, signals: ['REG32', 'PSEL', 'PENABLE'],
        description: 'Read REG32 from lane 3 to lane 0: AA | 22 | CC | 44 gives 0xAA22CC44. The bus is idle. This row shows the result inside the peripheral, not a second bus transfer.' },
    ],
    signals: [
      ...request,
      { name: 'PSTRB', meaning: 'APB4 byte enables. Bit n selects PWDATA[8n+7:8n]; bit 0 selects bits 7:0. All strobes must be low on reads.' },
      ...response,
      { name: 'REG32', meaning: 'Stored 32-bit word at 0x1000, initially 0xAABBCCDD. A change appears in the column after completion.' },
    ],
    exercise: {
      question: 'Start again from 0xAABBCCDD. If PSTRB were 0b1010 from SETUP through completion, what would REG32 show in cycle 5?',
      answer: '0x11BB33DD. Lanes 3 and 1 take 0x11 and 0x33 from PWDATA. Lanes 2 and 0 keep 0xBB and 0xDD. Changing the mask only during the wait would be illegal.',
    },
    reference: { label: 'Arm APB IHI 0024E · §3.2, write strobes · p. 22', url: `${apb}#page=22` },
  },
  'amba/apb/clear-flags': {
    protocol: 'APB', order: 9,
    summary: 'Clear pending flags with two writes to the same address. APB determines when a write completes; the peripheral defines what each bit does.',
    timingNote: 'Match each address and write mask by color. FLAGS shows the four status bits, with bit 0 on the right.',
    modelNote: 'This peripheral implements write-one-to-clear (W1C) in bits 3:0 of 0x1004. It ignores upper bits. Both writes are full-word writes, and no new hardware events set flags during the trace. W1C is not an APB rule.',
    stages: [
      { title: 'Select the flags to acknowledge', start: 2, end: 3, signals: ['PSEL', 'PENABLE', 'PWRITE', 'PADDR', 'PWDATA', 'FLAGS'],
        description: 'All four flags are set: 0b1111. SETUP presents address 0x1004 and PWDATA=0x00000005. The low four bits are 0b0101. Each written one requests a clear; a zero leaves that flag alone.' },
      { title: 'Wait without clearing', start: 3, end: 4, signals: ['PENABLE', 'PREADY', 'PWDATA', 'FLAGS'],
        description: 'ACCESS starts with PREADY=0. The requester holds the write. This peripheral updates FLAGS only on a successful completion, so all four bits remain set.' },
      { title: 'Clear bits 2 and 0', start: 4, end: 5, signals: ['PSEL', 'PENABLE', 'PREADY', 'PSLVERR', 'PWDATA'],
        description: 'PSEL, PENABLE and PREADY are high with PSLVERR=0. At the rising edge ending cycle 4 the peripheral applies FLAGS AND NOT mask: 0b1111 AND 0b1010 gives 0b1010. It does not store 0b0101 as ordinary data.' },
      { title: 'Set up another mask', start: 5, end: 6, signals: ['FLAGS', 'PSEL', 'PENABLE', 'PADDR', 'PWDATA'],
        description: 'FLAGS now reads 0b1010. PSEL stays high and PENABLE falls for a fresh SETUP at 0x1004. The new word 0x00000003 requests a clear of bits 1 and 0. Bit 0 is already clear.' },
      { title: 'Clear, do not toggle', start: 6, end: 7, signals: ['PSEL', 'PENABLE', 'PREADY', 'PSLVERR', 'PWDATA'],
        description: 'The edge ending cycle 6 completes the second write without a wait. Bit 1 clears. Writing a one to bit 0 again leaves it clear, and writing a zero to bit 3 preserves it.' },
      { title: 'Find the remaining event', start: 7, end: 8, signals: ['FLAGS', 'PSEL', 'PENABLE'],
        description: 'Only bit 3 remains set: FLAGS=0b1000. This is the peripheral’s internal state. No APB read was needed to draw it.' },
    ],
    signals: [
      ...request, ...response,
      { name: 'FLAGS', meaning: 'Four pending events inside this peripheral, not an APB signal. A successful write clears only the bits marked by ones in PWDATA[3:0].' },
    ],
    exercise: {
      question: 'With FLAGS=0b1010, software wants to clear only bit 1. Predict the result if it writes the whole observed value, 0b1010, instead of the mask 0b0010.',
      answer: 'Writing 0b1010 clears both pending events, leaving 0b0000. Writing just 0b0010 clears bit 1 and preserves bit 3, leaving 0b1000. For this W1C register, write only the bits you intend to acknowledge.',
    },
    reference: { label: 'Arm APB IHI 0024E · §3.1, write timing only · pp. 20–21', url: `${apb}#page=20` },
  },
  'amba/ahb/pipeline-stall': {
    protocol: 'AHB', order: 7,
    summary: 'Follow three pipelined reads. Two wait cycles on the second word delay acceptance of the third address.',
    timingNote: 'Match each HADDR color to its later HRDATA word. Check HREADY at the right-hand rising edge of each cycle.',
    modelNote: 'Three independent, aligned 32-bit SINGLE reads target one subordinate. Short hex values omit leading zeros. An x on HRDATA means no value is promised yet.',
    stages: [
      { title: 'Accept the first address', start: 2, end: 3, signals: ['HSEL', 'HTRANS', 'HADDR', 'HWRITE', 'HREADY'],
        description: 'HSEL=1, HTRANS=NONSEQ and HWRITE=0 request a read of 0x500. HREADY is high, so the rising edge ending cycle 2 accepts that address. Its data phase starts in cycle 3.' },
      { title: 'Advance both phases', start: 3, end: 4, signals: ['HADDR', 'HTRANS', 'HBURST', 'HRDATA', 'HREADY', 'HRESP'],
        description: 'The edge ending cycle 3 returns 0xA1 for 0x500 and accepts 0x504. The addresses are adjacent, but HBURST=SINGLE and HTRANS=NONSEQ make each read independent.' },
      { title: 'Hold the third address', start: 4, end: 6, signals: ['HADDR', 'HSEL', 'HTRANS', 'HWRITE', 'HSIZE', 'HBURST', 'HREADY', 'HRDATA'],
        description: 'The subordinate needs two more cycles for 0x504. With HREADY=0 in cycles 4 and 5, neither edge completes that read or accepts 0x508. The manager holds 0x508 and its controls steady. HRDATA may change while the read waits.' },
      { title: 'Return one word and accept one address', start: 6, end: 7, signals: ['HADDR', 'HTRANS', 'HRDATA', 'HREADY', 'HRESP'],
        description: 'HREADY rises and HRESP=0 reports OKAY. At the edge ending cycle 6, the manager captures 0xB2 for 0x504. The subordinate accepts 0x508 once, even though that address occupied three columns.' },
      { title: 'Finish the pending read', start: 7, end: 8, signals: ['HTRANS', 'HSEL', 'HRDATA', 'HREADY', 'HRESP'],
        description: 'HTRANS=IDLE leaves the new address slot empty. It does not cancel the accepted read of 0x508. The edge ending cycle 7 returns 0xC3, the third and final word.' },
    ],
    signals: [
      { name: 'HCLK', meaning: 'Clock. Sample each numbered column at its right-hand rising edge.' },
      { name: 'HSEL', meaning: 'The address decoder selects this subordinate for the current address phase.' },
      { name: 'HTRANS', meaning: 'NONSEQ (10) starts each independent read here. IDLE (00) requests no new transfer.' },
      { name: 'HWRITE', meaning: 'Direction captured with HADDR. Low selects a read.' },
      { name: 'HSIZE', meaning: 'Word size (010) means four bytes per transfer.' },
      { name: 'HBURST', meaning: 'SINGLE (000) means each transfer stands alone.' },
      { name: 'HADDR', meaning: 'Byte address offered for the next data phase, not the address of the word currently returning.' },
      { name: 'HRDATA', meaning: 'Read data for the previously accepted address. Only the successful completion edge requires a valid word.' },
      { name: 'HREADY', meaning: 'High advances the pipeline. Low extends the current data phase and delays acceptance of the next address.' },
      { name: 'HRESP', meaning: 'Response for the current data phase. Low with HREADY high completes a transfer with OKAY.' },
    ],
    exercise: {
      question: 'Suppose HRDATA briefly showed 0xEE in cycle 5. Which word would the manager capture for 0x504? Could HADDR also change just for cycle 5?',
      answer: 'The manager still captures 0xB2 at the end of cycle 6. HREADY=0 prevents a capture in cycle 5. But the pending NONSEQ address 0x508 and its controls must stay stable through the wait. Restoring a changed address in cycle 6 would not fix the violation.',
    },
    reference: { label: 'Arm IHI 0033C · §3.1, fig. 3-5 · overlapping phases', url: `${ahb}#page=29` },
  },
};
