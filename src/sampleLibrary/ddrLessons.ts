import type { SampleLearningNotes } from './learningTypes';

const timingNote = 'Each column is one full CK period. Sample commands at the rising edge on the right. Subtract cycle numbers to count elapsed periods.';
const bankSignals = [
  { name: 'CK', meaning: 'Command clock. Double data rate refers to data transfers on both strobe edges, not two command cycles per column.' },
  { name: 'CMD', meaning: 'Decoded command for bank 0. ACT selects a row, READ selects a column and PRE starts closing the row. Idle means no command to this bank.' },
  { name: 'ADDR', meaning: 'Row number R on ACT or column number C on READ. An x means no row or column is needed here.' },
  { name: 'B0_ROW', meaning: 'Row selected in bank 0 before the command edge. A change appears in the next column. This annotation tracks the row, not whether the bank is ready.' },
];

export const DDR_LESSONS: Record<string, SampleLearningNotes> = {
  'ddr/activate-read': {
    protocol: 'DDR', order: 1,
    summary: 'Open row R4 in bank 0 and read column C2. Count the wait before READ separately from the wait for its first data.',
    timingNote,
    modelNote: 'Illustrative values, not JEDEC timings: tRCD = 3 CK minimum and CAS latency CL = 4 CK. With zero additive latency, read latency equals CL. One initially closed bank, no auto-precharge. The model omits DQ, DQS and burst details.',
    stages: [
      { title: 'Select the row', start: 2, end: 3, signals: ['CK', 'CMD', 'ADDR', 'B0_ROW'],
        description: 'Bank 0 starts with no row open. At the edge ending cycle 2, ACT takes R4 from ADDR and starts opening that row. No column has been requested yet.' },
      { title: 'Count from ACT, not from the first idle slot', start: 3, end: 5, signals: ['CK', 'CMD', 'B0_ROW'],
        description: 'B0_ROW now says R4, but a READ must wait at least tRCD after ACT. The edges ending cycles 3 and 4 are only one and two CK after cycle 2. Neither can issue the READ.' },
      { title: 'Issue the column command', start: 5, end: 6, signals: ['CMD', 'ADDR', 'B0_ROW', 'FIRST'],
        description: 'At cycle 5, 5 − 2 = 3 CK meets tRCD exactly. READ supplies C2 within the selected row R4. FIRST is still low: this edge starts the read latency, not the data burst.' },
      { title: 'Count again from READ', start: 6, end: 9, signals: ['CK', 'CMD', 'FIRST'],
        description: 'Cycles 6, 7 and 8 are one, two and three CK after READ. The command lane is idle, but the read is in progress. CL counts from cycle 5, not from ACT in cycle 2.' },
      { title: 'Locate the first data beat', start: 9, end: 10, signals: ['CMD', 'FIRST', 'B0_ROW'],
        description: 'FIRST marks the edge ending cycle 9: 5 + 4 = 9. The first beat starts seven CK after ACT, even though READ was legal after only three. The marker falling in cycle 10 says nothing about when the burst ends.' },
    ],
    signals: [
      ...bankSignals,
      { name: 'FIRST', meaning: 'A one-column marker for the nominal start of read data at the right edge. It is not a DDR pin, a data value or a burst-length indicator.' },
    ],
    exercise: {
      question: 'Keep ACT at 2 and tRCD at 3 CK. The controller issues READ one CK later than shown, but a different configuration uses CL = 3 CK. Where do READ and FIRST land? Explain why one moves and the other does not.',
      answer: 'READ moves to 6. The gap from ACT is 6 − 2 = 4 CK, which exceeds the three-CK minimum. FIRST stays at 9 because 6 + 3 = 9. The shorter read latency offsets the extra scheduling cycle.',
    },
    reference: { label: 'SystemVerilog.io · DDR4 READ timing, table 3 · CL, AL and RL', url: 'https://www.systemverilog.io/design/understanding-ddr4-timing-parameters/#read-timing' },
  },
  'ddr/row-conflict': {
    protocol: 'DDR', order: 2,
    summary: 'Read column C6 twice in bank 0. The first request hits open row R4. The second needs row R9, so the controller must close R4 and open R9.',
    timingNote,
    modelNote: 'Illustrative minima in CK, not JEDEC timings: tRCD = 3, tCCD = 2, tRAS = 6, tRTP = 2 and tRP = 2. One initially closed bank, no auto-precharge or additive latency. Only command scheduling is shown, not data returns or a full device timing check.',
    stages: [
      { title: 'Leave R4 open after a read', start: 2, end: 6, signals: ['TARGET', 'CMD', 'ADDR', 'B0_ROW'],
        description: 'TARGET asks for R4:C2. ACT opens R4 at cycle 2 and READ selects C2 at cycle 5. The gap is 5 − 2 = 3 CK, exactly the ACT-to-READ minimum tRCD. This READ leaves R4 selected.' },
      { title: 'Row hit: reuse R4', start: 6, end: 8, signals: ['TARGET', 'B0_ROW', 'CMD', 'ADDR'],
        description: 'At cycle 6, TARGET changes to R4:C6. The row matches, so no ACT is needed. A hit still has to respect the READ-to-READ spacing tCCD: 6 − 5 is too short, but 7 − 5 = 2 CK allows READ at 7.' },
      { title: 'Row conflict: check both limits', start: 8, end: 9, signals: ['TARGET', 'B0_ROW', 'CMD'],
        description: 'C6 is unchanged, but R9:C6 needs a different row. Another READ now would still address R4. The minimum active time tRAS permits PRE at 2 + 6 = 8. The latest READ adds a second limit, tRTP: 7 + 2 = 9. Both must hold, so cycle 8 stays idle.' },
      { title: 'Precharge bank 0', start: 9, end: 11, signals: ['CMD', 'B0_ROW', 'TARGET'],
        description: 'PRE at 9 starts closing R4. The row has been active for 9 − 2 = 7 CK and the last READ was 9 − 7 = 2 CK ago. B0_ROW shows none in cycle 10, but only one CK has elapsed since PRE. The bank is still precharging.' },
      { title: 'Activate the replacement row', start: 11, end: 14, signals: ['CMD', 'ADDR', 'B0_ROW', 'TARGET'],
        description: 'The PRE-to-ACT delay tRP is now satisfied: 11 − 9 = 2 CK. ACT selects R9 at 11. This starts a fresh tRCD wait. Even though B0_ROW shows R9 in cycles 12 and 13, neither edge can issue READ.' },
      { title: 'Read C6 from R9', start: 14, end: 15, signals: ['TARGET', 'B0_ROW', 'CMD', 'ADDR'],
        description: 'READ at 14 meets tRCD again: 14 − 11 = 3 CK. Both C6 commands use the same column address, but the active rows differ. From the first TARGET column to READ, the hit took 7 − 6 = 1 CK and the conflict took 14 − 8 = 6 CK. Neither count includes read latency.' },
    ],
    signals: [
      ...bankSignals,
      { name: 'TARGET', meaning: 'Controller request shown as row:column from arrival through READ. This annotation is not a DDR signal. An x means no pending request in the example.' },
    ],
    exercise: {
      question: 'Keep both reads of R4 as drawn, but raise tRAS to 8 CK. Which limit now determines PRE? Find the earliest PRE, ACT and READ for R9:C6.',
      answer: 'The active-time limit now wins. PRE must wait for both 2 + 8 = 10 and 7 + 2 = 9, so use cycle 10. Adding tRP gives ACT at 12. Adding tRCD gives READ at 15. Each command moves one CK later.',
    },
    reference: { label: 'gem5 DRAM interface · ACT, PRE and READ timing definitions', url: 'https://github.com/gem5/gem5/blob/v25.0.0.0/src/mem/DRAMInterface.py#L84-L108' },
  },
};
