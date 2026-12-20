import type { SampleLearningNotes } from './learningTypes';

export const AMBA_EXTENSIONS: Record<string, SampleLearningNotes> = {
  'amba/axi/outstanding-reads': {
    protocol: 'AXI', order: 6,
    summary: 'Track two AXI4-Lite reads from address acceptance to data return. Both requests are outstanding when the first word stalls.',
    timingNote: 'Sample each cycle at the rising edge of ACLK on its right. Outstanding shows the count before that edge. Look one column to the right for the updated count.',
    modelNote: 'This 32-bit AXI4-Lite subordinate has two read slots by design. Each request reads one full word. ARADDR and RDATA show eight hex digits without the 0x prefix. There are no transaction IDs or bursts. Reset, protection attributes and writes are omitted.',
    stages: [
      {
        title: 'Accept the first address', start: 2, end: 3,
        signals: ['ARADDR', 'ARVALID', 'ARREADY', 'Outstanding'],
        description: 'Start with an empty queue. ARVALID and ARREADY are both high, so the edge ending cycle 2 accepts 0x40000000. This register holds 0x11223344. The subordinate now owes the manager one word.',
      },
      {
        title: 'Fill the second slot', start: 3, end: 4,
        signals: ['ARADDR', 'ARVALID', 'ARREADY', 'RVALID', 'Outstanding'],
        description: 'ARVALID and ARREADY stay high, but ARADDR changes to 0x40000004. The edge ending cycle 3 accepts a separate read of the register holding 0x55667788. RVALID is still low. Two address handshakes distinguish these reads from a single burst.',
      },
      {
        title: 'Hold the oldest word', start: 4, end: 6,
        signals: ['Outstanding', 'ARREADY', 'RVALID', 'RREADY', 'RDATA', 'RRESP'],
        description: 'Both slots are full, so this design lowers ARREADY. The subordinate offers 0x11223344 with OKAY. RREADY is low in cycles 4 and 5. Neither edge removes a request: RVALID must stay high and both RDATA and RRESP must stay unchanged through acceptance.',
      },
      {
        title: 'Accept the first response', start: 6, end: 7,
        signals: ['RVALID', 'RREADY', 'RDATA', 'RRESP', 'Outstanding'],
        description: 'RREADY rises. The right edge of cycle 6 transfers 0x11223344 exactly once. AXI4-Lite returns reads in request order, so the manager matches this word to 0x40000000 without a returned address or ID.',
      },
      {
        title: 'Return the second word', start: 7, end: 8,
        signals: ['RVALID', 'RREADY', 'RDATA', 'RRESP', 'Outstanding'],
        description: 'One read remains. RVALID need not fall between responses: the previous handshake lets RDATA change to 0x55667788. The edge ending cycle 7 accepts that word with OKAY for 0x40000004.',
      },
      {
        title: 'Check the empty queue', start: 8, end: 9,
        signals: ['Outstanding', 'ARVALID', 'RVALID', 'RREADY'],
        description: 'Outstanding is back to zero: two accepted addresses minus two accepted responses. RREADY is still high, but RVALID is low, so the manager cannot count a third word.',
      },
    ],
    signals: [
      { name: 'ACLK', meaning: 'Clock for both the read address (AR) and read response (R) channels.' },
      { name: 'ARADDR', meaning: 'Byte address of the requested word. The two aligned addresses are four bytes apart.' },
      { name: 'ARVALID', meaning: 'The manager is presenting a valid read address.' },
      { name: 'ARREADY', meaning: 'The subordinate can accept an address. Each edge with ARVALID and ARREADY high adds one request.' },
      { name: 'RDATA', meaning: 'The full 32-bit word for the oldest accepted read still awaiting a response.' },
      { name: 'RRESP', meaning: 'Status returned with the word. OKAY (00) means the read succeeded.' },
      { name: 'RVALID', meaning: 'The subordinate is offering valid data and status. It must hold the offer until the manager accepts it.' },
      { name: 'RREADY', meaning: 'The manager can accept a response. Each edge with RVALID and RREADY high removes one request.' },
      { name: 'Outstanding', meaning: 'Teaching counter, not an AXI signal: accepted addresses minus accepted responses before this cycle’s closing edge.' },
    ],
    exercise: {
      question: 'Suppose RREADY stays low for cycle 6 as well, then stays high. With the second word ready to follow immediately, when do the reads finish and when does Outstanding show zero?',
      answer: 'The first word stays at 0x11223344 through the edge ending cycle 7. The second transfers at the end of cycle 8. The count is still 2 in cycle 7, falls to 1 in cycle 8 and first returns to 0 in a new cycle 9.',
    },
    reference: {
      label: 'Arm AMBA AXI IHI 0022H.c · §§A3.2 and B1.1 · handshakes and AXI4-Lite transactions',
      url: 'https://documentation-service.arm.com/static/602a9df190ee6824a1e02b98',
    },
  },
  'amba/apb/target-switch': {
    protocol: 'APB', order: 10,
    summary: 'Write to TIMER, wait for it to finish, then select GPIO without an idle cycle. Find the new SETUP even though PWRITE never drops between writes.',
    timingNote: 'Sample each cycle at the rising edge of PCLK on its right. A write completes only with its select, PENABLE, PWRITE and PREADY all high at that edge.',
    modelNote: 'One APB requester writes full 32-bit words. The decoder maps 0x1000 to TIMER and 0x2000 to GPIO. PREADY and PSLVERR show the selected peripheral’s response. Reset and optional attributes are omitted.',
    stages: [
      {
        title: 'Select TIMER for SETUP', start: 2, end: 3,
        signals: ['PSEL_TIMER', 'PSEL_GPIO', 'PENABLE', 'PWRITE', 'PADDR', 'PWDATA'],
        description: 'Only PSEL_TIMER rises. With PENABLE low, the requester presents 0x1000, write direction and 0x00000011 for one SETUP cycle. PREADY is already high, but a SETUP edge cannot complete the write.',
      },
      {
        title: 'Wait in TIMER ACCESS', start: 3, end: 4,
        signals: ['PSEL_TIMER', 'PSEL_GPIO', 'PENABLE', 'PREADY', 'PADDR', 'PWRITE', 'PWDATA'],
        description: 'PENABLE rises for ACCESS, but TIMER drives PREADY low. The edge ending cycle 3 makes no write. Keep TIMER selected and GPIO deselected. Hold PENABLE, the address, the direction and the data for another ACCESS cycle.',
      },
      {
        title: 'Finish the TIMER write', start: 4, end: 5,
        signals: ['PSEL_TIMER', 'PENABLE', 'PREADY', 'PSLVERR', 'PADDR', 'PWDATA'],
        description: 'PREADY rises while TIMER is still selected. The right edge of cycle 4 completes one write of 0x00000011 to 0x1000 with PSLVERR low. Only after this edge may the requester change targets.',
      },
      {
        title: 'Switch directly to GPIO SETUP', start: 5, end: 6,
        signals: ['PSEL_TIMER', 'PSEL_GPIO', 'PENABLE', 'PWRITE', 'PADDR', 'PWDATA'],
        description: 'PSEL_TIMER falls as PSEL_GPIO rises. PENABLE drops and the requester presents 0x2000 with 0x00000022. This is SETUP, not idle: GPIO is already selected. PWRITE stays high because both requests are writes.',
      },
      {
        title: 'Complete GPIO ACCESS', start: 6, end: 7,
        signals: ['PSEL_TIMER', 'PSEL_GPIO', 'PENABLE', 'PREADY', 'PWDATA', 'PSLVERR'],
        description: 'PENABLE rises again. GPIO is ready on its first ACCESS, so the edge ending cycle 6 completes the write of 0x00000022 without error. TIMER is deselected and does not sample a second write.',
      },
      {
        title: 'Compare idle with SETUP', start: 7, end: 8,
        signals: ['PSEL_TIMER', 'PSEL_GPIO', 'PENABLE'],
        description: 'PENABLE is low just as it was in cycle 5. This time both selects are low too. The bus is idle for the first time since the two writes began.',
      },
    ],
    signals: [
      { name: 'PCLK', meaning: 'Shared clock for the requester, TIMER and GPIO.' },
      { name: 'PSEL_TIMER', meaning: 'Selects TIMER from its SETUP through its final ACCESS, including every wait cycle.' },
      { name: 'PSEL_GPIO', meaning: 'Selects GPIO for the second write. The decoder never raises both selects together.' },
      { name: 'PENABLE', meaning: 'Low during SETUP or idle. High throughout ACCESS, even while waiting.' },
      { name: 'PWRITE', meaning: 'High selects a write. It gives the direction, not the boundary between requests.' },
      { name: 'PADDR', meaning: 'Byte address that determines which peripheral the decoder selects.' },
      { name: 'PWDATA', meaning: 'Write word held from SETUP through the edge that completes ACCESS.' },
      { name: 'PREADY', meaning: 'The selected peripheral can finish ACCESS. A low value in ACCESS extends that same request.' },
      { name: 'PSLVERR', meaning: 'Error result sampled only at completion. Low means success for both writes here.' },
    ],
    exercise: {
      question: 'A monitor logs a write on every selected edge with PENABLE and PWRITE high. Which cycles does it log, and how should you fix it?',
      answer: 'It logs cycles 3, 4 and 6. Cycle 3 is a wait, so it double-counts TIMER. Require PREADY high as well: only cycle 4 writes TIMER and only cycle 6 writes GPIO.',
    },
    reference: {
      label: 'Arm AMBA APB IHI 0024E · §§3.1.2 and 4.1 · write waits and state transitions',
      url: 'https://documentation-service.arm.com/static/63fe2c1356ea36189d4e79f3#page=21',
    },
  },
};
