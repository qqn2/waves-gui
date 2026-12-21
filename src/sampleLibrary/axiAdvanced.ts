import type { SampleLearningNotes } from './learningTypes';

const spec = 'https://documentation-service.arm.com/static/602a9df190ee6824a1e02b98';
const timingNote = 'Read each cycle at its right-hand rising edge. Count a transfer only when VALID and READY are both high on the same channel.';
const modelNote = 'One AXI4 write on a 32-bit data bus. Short hex words omit leading zeros. Reset, IDs and unrelated attributes are omitted.';
const signals = [
  { name: 'ACLK', meaning: 'Clock shared by the write address (AW), write data (W) and write response (B) channels.' },
  { name: 'AWADDR', meaning: 'Manager → subordinate: first byte address of the write. The data channel carries no address.' },
  { name: 'AWLEN', meaning: 'Manager → subordinate: number of data beats minus one. A value of 0 requests one beat; 1 requests two.' },
  { name: 'AWSIZE', meaning: 'Manager → subordinate: 2 selects four bytes per beat (2² bytes).' },
  { name: 'AWBURST', meaning: 'Manager → subordinate: INCR (01) advances the address by four bytes for each additional aligned beat here.' },
  { name: 'AWVALID', meaning: 'Manager → subordinate: the address and attributes are valid. Hold them with AWVALID high until acceptance.' },
  { name: 'AWREADY', meaning: 'Subordinate → manager: the address receiver can accept the request at this edge.' },
  { name: 'WDATA', meaning: 'Manager → subordinate: the 32-bit word offered on the data channel.' },
  { name: 'WSTRB', meaning: 'Manager → subordinate: one enable bit per byte lane. 0xF enables all four bytes, including any leading zeros.' },
  { name: 'WLAST', meaning: 'Manager → subordinate: marks the final data beat. It counts only at a W handshake.' },
  { name: 'WVALID', meaning: 'Manager → subordinate: WDATA, WSTRB and WLAST are valid and stay stable until accepted.' },
  { name: 'WREADY', meaning: 'Subordinate → manager: the data receiver can accept a beat at this edge.' },
  { name: 'BRESP', meaning: 'Subordinate → manager: one result for the entire write. OKAY (00) reports success; SLVERR (10) reports a subordinate error.' },
  { name: 'BVALID', meaning: 'Subordinate → manager: the response is valid. Both the address and the final data beat must already have transferred.' },
  { name: 'BREADY', meaning: 'Manager → subordinate: the manager can accept a response at this edge.' },
];

export const AXI_ADVANCED: Record<string, SampleLearningNotes> = {
  'amba/axi/data-first': {
    protocol: 'AXI', order: 3,
    timingNote, modelNote, signals,
    summary: 'Follow a complete word into a buffer before its address appears. Find the first cycle in which the subordinate can offer a response.',
    stages: [
      {
        title: 'Buffer the only data beat', start: 2, end: 3,
        signals: ['WVALID', 'WREADY', 'WDATA', 'WSTRB', 'WLAST', 'AWVALID'],
        description: 'WVALID and WREADY are high in cycle 2. The subordinate accepts 0xCAFE with all four byte lanes enabled. WLAST=1 marks this as the final beat, yet AWVALID is still low. AXI4 allows the two channels to transfer in either order. This receiver has room to buffer the word.',
      },
      {
        title: 'Wait for the destination', start: 3, end: 4,
        signals: ['WVALID', 'WDATA', 'AWVALID', 'BREADY', 'BVALID'],
        description: 'The manager can release WDATA because the beat transferred. The x in cycle 3 does not erase the buffered word. BREADY is already high, but the subordinate still lacks the address and must keep BVALID low.',
      },
      {
        title: 'Pair the address with the buffered word', start: 4, end: 6,
        signals: ['AWADDR', 'AWLEN', 'AWSIZE', 'AWBURST', 'AWVALID', 'AWREADY', 'WVALID'],
        description: 'The manager offers 0x2040 in cycle 4. AWREADY=0 stalls it until the edge ending cycle 5. AWLEN=0 and AWSIZE=2 describe one four-byte beat. That beat arrived in cycle 2, so the manager does not send 0xCAFE again.',
      },
      {
        title: 'Return OKAY at the first opportunity', start: 6, end: 7,
        signals: ['BVALID', 'BREADY', 'BRESP'],
        description: 'Cycle 6 is the first cycle after both required handshakes. The subordinate offers OKAY immediately. With BREADY still high, the manager accepts the response at the edge ending cycle 6.',
      },
    ],
    exercise: {
      question: 'If AWREADY delayed address acceptance until the end of cycle 6, what would be the earliest cycle for BVALID=1?',
      answer: 'Cycle 7. The final W beat already transferred in cycle 2, but the AW handshake would now be the edge ending cycle 6. BVALID must wait until after that edge, even with BREADY high.',
    },
    reference: { label: 'Arm IHI 0022H.c · §§A3.2–A3.3 · handshakes and write channel dependencies', url: spec },
  },
  'amba/axi/delayed-response': {
    protocol: 'AXI', order: 4,
    timingNote, modelNote, signals,
    summary: 'Separate two cycles with no response from two cycles with a stalled response. Only one SLVERR transfers for the two-beat write.',
    stages: [
      {
        title: 'Request two words', start: 2, end: 3,
        signals: ['AWADDR', 'AWLEN', 'AWSIZE', 'AWBURST', 'AWVALID', 'AWREADY'],
        description: 'The AW handshake at the end of cycle 2 accepts 0x2800. AWLEN=1 calls for two beats. With AWSIZE=2 and INCR, the second word goes to 0x2804. Neither word has transferred yet.',
      },
      {
        title: 'Accept the first word', start: 3, end: 4,
        signals: ['WDATA', 'WSTRB', 'WVALID', 'WREADY', 'WLAST', 'BVALID'],
        description: 'The edge ending cycle 3 accepts 0xA1 for 0x2800. WLAST=0 means another beat is due. The subordinate cannot issue a response for this first word alone.',
      },
      {
        title: 'Wait for the final handshake', start: 4, end: 6,
        signals: ['WDATA', 'WSTRB', 'WLAST', 'WVALID', 'WREADY', 'BVALID'],
        description: 'WLAST rises in cycle 4, but WREADY=0. The manager holds 0xB2, WSTRB=0xF and WLAST=1 with WVALID high. The edge ending cycle 5 accepts the final beat for 0x2804. Only now have both the address and the last data beat transferred.',
      },
      {
        title: 'Measure the response delay', start: 6, end: 8,
        signals: ['BVALID', 'BREADY', 'BRESP'],
        description: 'The subordinate could respond in cycle 6, but BVALID stays low in cycles 6 and 7. BREADY is high in cycle 6 and low in cycle 7. Neither edge can transfer a response because none is offered. These two cycles are response latency, not a stalled offer.',
      },
      {
        title: 'Hold SLVERR under backpressure', start: 8, end: 10,
        signals: ['BVALID', 'BREADY', 'BRESP'],
        description: 'In cycle 8 the subordinate raises BVALID with BRESP=SLVERR. It must not wait for BREADY to assert BVALID. The manager holds BREADY low in cycles 8 and 9, so the subordinate keeps the same error response valid through both stalls.',
      },
      {
        title: 'Accept one error for the burst', start: 10, end: 11,
        signals: ['BVALID', 'BREADY', 'BRESP'],
        description: 'BREADY rises while BVALID and SLVERR remain unchanged. The edge ending cycle 10 completes the write with a subordinate error. This single response covers the burst; it does not identify a failing beat or tell us which bytes changed in memory.',
      },
    ],
    exercise: {
      question: 'If BREADY stayed high from cycle 6 onward and the subordinate still offered SLVERR in cycle 8, when would the write complete?',
      answer: 'At the right-hand edge of cycle 8. BVALID is low in cycles 6 and 7, so an earlier BREADY cannot remove that delay. It would remove both cycles of backpressure.',
    },
    reference: { label: 'Arm IHI 0022H.c · §§A3.2–A3.4 · channel dependencies and write responses', url: spec },
  },
  'amba/axi/held-address': {
    protocol: 'AXI', order: 5,
    timingNote, modelNote, signals,
    summary: 'Check the address on every stalled cycle, not just at acceptance. The receiver takes the address and data together on one edge.',
    stages: [
      {
        title: 'Offer the address without waiting', start: 2, end: 3,
        signals: ['AWADDR', 'AWLEN', 'AWSIZE', 'AWBURST', 'AWVALID', 'AWREADY'],
        description: 'The manager raises AWVALID with address 0x3040 for one four-byte beat. It must not wait for AWREADY to make the offer. AWREADY is low at the edge ending cycle 2, so the manager must carry that same request into cycle 3.',
      },
      {
        title: 'Check the stalled address', start: 3, end: 4,
        signals: ['AWVALID', 'AWREADY', 'AWADDR', 'AWLEN', 'AWSIZE', 'AWBURST'],
        description: 'AWREADY is still low. Compare cycle 3 with cycle 2: AWVALID stays high, AWADDR stays at 0x3040, and AWLEN, AWSIZE and AWBURST do not change. The manager cannot revise the request while it waits.',
      },
      {
        title: 'Add the data offer', start: 4, end: 5,
        signals: ['AWADDR', 'AWVALID', 'AWREADY', 'WDATA', 'WSTRB', 'WLAST', 'WVALID', 'WREADY'],
        description: 'The manager now offers 0x5A with WLAST=1. Both READY signals are low. This is the third stall for the address and the first for the data. Each channel must retain its own VALID and payload through the next edge.',
      },
      {
        title: 'Accept both offers together', start: 5, end: 6,
        signals: ['AWADDR', 'AWVALID', 'AWREADY', 'WDATA', 'WVALID', 'WREADY', 'WLAST'],
        description: 'The edge ending cycle 5 accepts 0x3040 on AW and 0x5A on W. Coupled READY signals are not themselves a violation. A subordinate may wait until it has seen both VALID signals, then raise both READY signals together. It must still avoid combinational paths from interface inputs to outputs.',
      },
      {
        title: 'Release the request', start: 6, end: 7,
        signals: ['AWVALID', 'AWADDR', 'WVALID', 'BVALID', 'BREADY', 'BRESP'],
        description: 'After the two handshakes, the manager drops AWVALID and WVALID. AWADDR is now unspecified. The manager accepts OKAY at the edge ending cycle 6, completing one write despite four cycles of AWVALID.',
      },
    ],
    exercise: {
      question: 'In a faulty trace (not plotted), AWADDR changes to 0x3044 only in cycle 3, then returns to 0x3040. Would a checker that samples only AW handshakes catch it?',
      answer: 'No. The checker would still see 0x3040 at the only AW handshake, in cycle 5. But cycle 2 ended with AWVALID=1 and AWREADY=0, so changing AWADDR in cycle 3 already broke the hold rule. Restoring it before acceptance cannot repair the violation.',
    },
    reference: { label: 'Arm IHI 0022H.c · §§A3.1–A3.3 · interface timing, stable payloads and READY dependencies', url: spec },
  },
};
