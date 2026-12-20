import type { SampleLearningNotes } from './learningTypes';

const manual = 'https://www.nxp.com/docs/en/user-guide/UM10204.pdf';
const timingNote = 'Each column shows the levels after its left boundary, not a full clock cycle. On a _low lane, 1 means pull the wire low and 0 means release it. Read the actual SCL and SDA levels on the unsuffixed lanes.';
const scl = { name: 'SCL', meaning: 'Observed serial clock. The pull-up makes it high only when all devices release it.' };
const sda = { name: 'SDA', meaning: 'Observed serial data. Any pull-down wins. For a data bit, read this level while SCL is high.' };

export const SERIAL_LESSONS: Record<string, SampleLearningNotes> = {
  'serial/clock-stretch': {
    protocol: 'Serial', order: 1, timeUnit: 'step', timingNote,
    summary: 'An I²C controller releases the clock, but the target needs more time. Find the first SCL high that carries a bit of the next byte.',
    modelNote: 'This write fragment starts inside the previous byte’s ACK and shows just two new bits. The target supports optional byte-level clock stretching. Both wires are open-drain: nobody drives high. Pull-up rise time, timing margins and controller timeout policies are outside this digital model.',
    stages: [
      { title: 'Read the previous ACK', start: 0, end: 2, signals: ['SCL', 'C_SDA_low', 'T_SDA_low', 'SDA'],
        description: 'The controller has released SDA. The target pulls it low to acknowledge the byte just received. SCL is already high at step 0, so this high interval belongs to the ACK, not to the next byte.' },
      { title: 'Hand over the data wire', start: 2, end: 4, signals: ['C_SCL_low', 'T_SCL_low', 'SCL', 'T_SDA_low', 'SDA'],
        description: 'The controller pulls SCL low at step 2. At step 3 the target releases SDA and starts holding SCL low too. The controller leaves SDA released to send a 1. SDA rises safely during the low clock phase.' },
      { title: 'Wait for the wire, not the output', start: 4, end: 8, signals: ['C_SCL_low', 'T_SCL_low', 'SCL', 'SDA'],
        description: 'At step 4 the controller turns off its clock pull-down. The target still holds SCL low through step 7. These four extra steps extend one low phase. Even though SDA is high, no new data bit has been clocked yet.' },
      { title: 'Observe the first real high', start: 8, end: 10, signals: ['C_SCL_low', 'T_SCL_low', 'SCL', 'SDA'],
        description: 'At step 8 the target releases SCL. Both clock pull-downs are now off, so the pull-up brings SCL high. The controller starts timing the high phase now. The target reads the most significant data bit, D7 = 1.' },
      { title: 'Compare an unstretched bit', start: 10, end: 16, signals: ['C_SCL_low', 'T_SCL_low', 'SCL', 'C_SDA_low', 'SDA'],
        description: 'SCL falls at step 10. The controller pulls SDA low at 11 for D6 = 0. This time the target leaves SCL released, so the controller’s release at 12 produces a high immediately in this model. The fall at 14 ends that bit.' },
    ],
    signals: [
      { name: 'C_SCL_low', meaning: 'Controller clock pull-down. Turning it off requests a high phase but cannot guarantee one.' },
      { name: 'T_SCL_low', meaning: 'Target clock pull-down. It overlaps the controller’s low phase before extending it.' },
      scl,
      { name: 'C_SDA_low', meaning: 'Controller data pull-down. It releases for ACK and D7, then pulls low for D6.' },
      { name: 'T_SDA_low', meaning: 'Target data pull-down. It asserts ACK, then leaves the write data to the controller.' },
      sda,
    ],
    exercise: {
      question: 'Suppose the target releases SCL at step 10 instead of 8. Keep the controller’s first release at 4 and preserve the phase lengths after the actual rise. When can the target read D7 and D6?',
      answer: 'SCL stays low through step 9, so the controller waits six steps rather than four. D7 = 1 is valid during the high at 10–11. SCL falls at 12, SDA falls at 13, and the next high at 14–15 carries D6 = 0. Moving just the first rise without delaying the next fall would erase the first high phase.',
    },
    reference: { label: 'NXP UM10204 Rev. 7.0 · §§3.1.3, 3.1.6, 3.1.9 · Data validity, ACK and clock stretching', url: `${manual}#page=12` },
  },
  'serial/arbitration': {
    protocol: 'Serial', order: 2, timeUnit: 'step', timingNote,
    summary: 'Two I²C controllers start together. Compare A’s address 0x48 with B’s 0x50, most significant bit first, to find who loses arbitration and when.',
    modelNote: 'Only START and the first four sampled bits of two 7-bit addresses are shown. The open-drain clocks are synchronized; pull-up delays and timing margins are omitted. Both devices are controllers only. The loser must release SDA. Here it also stops clocking, although I²C permits it to clock through the end of this byte. No direction bit, ACK or STOP is shown.',
    stages: [
      { title: 'Make one START together', start: 0, end: 3, signals: ['SCL', 'A_SDA_low', 'B_SDA_low', 'SDA'],
        description: 'Both wires are high at step 0. At step 1 both controllers pull SDA low while SCL is high. The bus sees a single START, not a zero address bit. Both pull SCL low at step 2.' },
      { title: 'Send the same two bits', start: 3, end: 10, signals: ['SCL', 'A_SDA_low', 'B_SDA_low', 'SDA', 'B_lost'],
        description: 'Write the addresses in seven bits: A = 1001000 and B = 1010000. Both release SDA at step 3 for bit 6 and pull it low at 7 for bit 5. During the highs at 4–5 and 8–9, both read back their own prefix, 10. Neither has lost.' },
      { title: 'Set up the first difference', start: 10, end: 12, signals: ['SCL', 'A_SDA_low', 'B_SDA_low', 'SDA', 'B_lost'],
        description: 'SCL falls at 10. For address bit 4, A keeps pulling SDA low for 0. B releases SDA at 11 for 1. The wire stays low because of A, but this is still setup time. B must compare while SCL is high.' },
      { title: 'Compare during SCL high', start: 12, end: 14, signals: ['SCL', 'A_SDA_low', 'B_SDA_low', 'SDA', 'B_lost'],
        description: 'At step 12 SCL is high. A reads its intended 0. B intended 1 but reads 0, so B loses arbitration. B_lost marks that comparison. B’s SDA driver is already off for the 1 and must stay off. B must not issue a STOP.' },
      { title: 'Watch the winner continue', start: 14, end: 20, signals: ['A_SCL_low', 'B_SCL_low', 'SCL', 'A_SDA_low', 'B_SDA_low', 'SDA'],
        description: 'A alone pulls SCL low at 14 and releases SDA at 15 for bit 3. B would have sent 0 here, but stays released. The high at 16–17 carries A’s 1, so the bus prefix is 1001. After the fall at 18, A sets up bit 2. B must wait for a free bus before retrying.' },
    ],
    signals: [
      { name: 'A_SCL_low', meaning: 'Controller A’s clock pull-down. It continues to generate low phases after the decision.' },
      { name: 'B_SCL_low', meaning: 'Controller B’s clock pull-down. In this example it stops contributing once B loses.' },
      scl,
      { name: 'A_SDA_low', meaning: 'Controller A’s data pull-down for START and address 0x48. A releases for each 1.' },
      { name: 'B_SDA_low', meaning: 'Controller B’s data pull-down for START and address 0x50. After losing, B no longer sends its remaining bits.' },
      sda,
      { name: 'B_lost', meaning: 'Internal teaching flag, not a bus wire. It rises on the first high-clock comparison where B sends 1 and reads 0, and stays set here.' },
    ],
    exercise: {
      question: 'Keep A at 0x48 but change B to 0x40. With the same observed SCL timing, who loses now? Which SDA pull-down must remain off after that comparison?',
      answer: 'B now sends 1000000. The first three bits match A’s 100, so both are still transmitting at step 12. At step 16, bit 3, A releases for 1 while B pulls low for 0. A reads 0 and loses. A must leave its SDA pull-down off, even when its next intended bit is 0. B continues.',
    },
    reference: { label: 'NXP UM10204 Rev. 7.0 · §§3.1.7–3.1.8 · Clock synchronization and arbitration', url: `${manual}#page=11` },
  },
};
