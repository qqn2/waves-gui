import { useState } from 'react';
import styles from './SampleBrowser.module.css';

import { pathPredictions, type PredictionCase } from './pathPredictions';

// Counterfactuals use their own values; they never change the sample being previewed.
const predictions: Partial<Record<string, PredictionCase>> = {
  ...pathPredictions,
  'general/credit-recovery': {
    prompt: 'A5 is waiting and a credit returns in cycle 4. Which edge may first send it in this model?',
    answers: ['Cycle 4', 'Cycle 5', 'Cycle 7'], correct: 1,
    feedback: ['The opening balance is zero. This design has no same-edge bypass for a return.', 'The return updates the balance after edge 4. Edge 5 spends that credit on A5.', 'The second return is for the next opportunity. A5 did not need two credits.'],
  },
  'general/pipeline-flush': {
    prompt: 'Stall and flush are both high at edge 3. Which instruction writes r1 on that edge?',
    answers: ['J1', 'W2', 'Neither'], correct: 0,
    feedback: ['Flush takes priority in this model. The older jump retires and writes its link value 14.', 'W2 is younger and on the wrong path. Its tag is killed, not retired.', 'An ordinary stall would hold both slots, but the flush overrides it here.'],
  },
  'amba/axi/outstanding-reads': {
    prompt: 'Both addresses have transferred. The second word is ready while the first response is stalled. Can it replace the first on RDATA?',
    answers: ['Yes, once ARVALID falls', 'Yes, if both responses are OKAY', 'No, hold the first word'], correct: 2,
    feedback: ['The address channel does not release a pending data response.', 'Matching status does not make the two payloads interchangeable. There are no response IDs here.', 'Hold the stalled response until the R handshake. The second response follows in address acceptance order.'],
  },
  'amba/apb/target-switch': {
    prompt: 'TIMER completes at edge 4. Which controls start the GPIO transfer in cycle 5 without an idle gap?',
    answers: ['Both selects high', 'GPIO only, PENABLE low', 'GPIO only, PENABLE high'], correct: 1,
    feedback: ['This decoder selects only one target. TIMER is no longer part of the request.', 'Change the target and drop PENABLE for the new SETUP. GPIO can enter ACCESS in cycle 6.', 'Continuous traffic does not remove the SETUP phase. High would skip it.'],
  },
  'amba/axi/read': {
    prompt: 'Change only RDATA at cycle 7, then restore it before cycle 8. What will a checker that logs only accepted beats see?',
    answers: ['A fifth beat', 'The original four words', 'A missing beat'], correct: 1,
    feedback: ['RREADY is low at 7. A new value cannot create a handshake.', 'The transfer log still matches, but the stalled payload changed. Check stability on every stalled edge too.', 'Neither VALID nor READY changed. The same four edges still transfer.'],
  },
  'amba/apb/write-wait': {
    prompt: 'Keep PREADY low for one more ACCESS cycle. How many times does this write complete?',
    answers: ['Once', 'Twice', 'Never'], correct: 0,
    feedback: ['Only the final edge with PSEL, PENABLE and PREADY high completes it.', 'An extended ACCESS is not a second SETUP.', 'The extra wait delays completion; it does not cancel the request.'],
  },
  'general/synchronous-fifo': {
    prompt: 'The displayed FIFO starts a cycle full. Both sides want to transfer. Which action occurs at the edge?',
    answers: ['Push and pop', 'Push only', 'Pop only'], correct: 2,
    feedback: ['This model has no same-edge replacement while full. Compare the elastic buffer.', 'A full queue has no free slot before this edge.', 'The pop creates room. Here the producer sees ready only in the following cycle.'],
  },
  'amba/axi/data-first': {
    prompt: 'A single W beat with WLAST was accepted, but AW has not transferred. Can the subordinate assert BVALID now?',
    answers: ['Yes, WLAST is enough', 'No, AW must transfer too', 'No, W must be resent'], correct: 1,
    feedback: ['WLAST ends the data, not the address handshake.', 'AXI4 requires both the address and the final data handshake before a write response.', 'The accepted W beat still counts. Sending it again would duplicate data.'],
  },
  'amba/axi/delayed-response': {
    prompt: 'BVALID is high with SLVERR and BREADY is low. What must the source present through acceptance?',
    answers: ['BVALID high and SLVERR', 'BVALID low until ready', 'BVALID high and OKAY'], correct: 0,
    feedback: ['A pending error response follows the same hold rule as a successful response.', 'The source cannot withdraw a pending response because the receiver stalled.', 'Changing status would replace the pending response.'],
  },
  'amba/axi/held-address': {
    prompt: 'AWVALID stays high during a stall. Which change is sufficient evidence of a protocol violation?',
    answers: ['WREADY stays low', 'AWREADY rises', 'AWADDR changes before acceptance'], correct: 2,
    feedback: ['A receiver can delay WREADY. Its internal reason cannot be inferred from this alone.', 'The receiver can raise AWREADY to accept the current address.', 'A pending address must be stable through its handshake, even if a later sample restores it.'],
  },
  'amba/apb/write-strobes': {
    prompt: 'On a 32-bit peripheral that honours PSTRB, write 0xAABBCCDD over 0x11223344 with PSTRB=0101. What remains?',
    answers: ['0xAA22CC44', '0x11BB33DD', '0xAABBCCDD'], correct: 1,
    feedback: ['This replaces lanes 3 and 1. Bit 0 selects the least significant byte.', 'Lanes 2 and 0 take BB and DD; lanes 3 and 1 keep 11 and 33.', 'All four bytes would require 1111.'],
  },
  'amba/apb/clear-flags': {
    prompt: 'Four W1C flags read 1101. With no hardware events, software writes 0101 once. What is the new value?',
    answers: ['1000', '0101', '1101'], correct: 0,
    feedback: ['Clear each written one and preserve the others: old AND NOT mask.', 'These are clear-on-one flags, not a regular storage register.', 'A completed write clears the two selected flags.'],
  },
  'amba/ahb/pipeline-stall': {
    prompt: 'A is in its data phase, B in its address phase. HREADY returns high with an OKAY response. What happens on that edge?',
    answers: ['Only A finishes', 'Both data phases finish', 'A finishes and B is accepted'], correct: 2,
    feedback: ['A legal pending B address also advances on the ready edge.', 'B is still in its address phase before this edge.', 'The pipeline advances both phases together. B’s data belongs to a later edge.'],
  },
  'general/clock-enable': {
    prompt: 'Reset is inactive. Enable is low at the sampling edge while D changes. Which value will Q show next?',
    answers: ['The previous Q', 'The new D', 'The reset value'], correct: 0,
    feedback: ['The disabled register retains its state.', 'A changing input is not a load request. Check enable at the edge.', 'Disabling a register is not a reset.'],
  },
  'general/edge-detector': {
    prompt: 'After a sampled zero the input stays high for three sampled cycles. How many rising transitions occur?',
    answers: ['Zero', 'One', 'Three'], correct: 1,
    feedback: ['The first high follows a sampled low.', 'Only the first high follows a low. A second rise needs another sampled low first.', 'Three high samples are not three low-to-high transitions.'],
  },
  'general/elastic-buffer': {
    prompt: 'The slot holds A. On the same edge the receiver takes A and the source transfers B. What is stored next?',
    answers: ['Nothing', 'A and B', 'Only B'], correct: 2,
    feedback: ['The accepted input refills the slot at the same edge.', 'There is only one slot; A was consumed.', 'The occupancy stays at one, but the resident word changes.'],
  },
};

export function Prediction({ id }: { id: string }) {
  const [picked, setPicked] = useState<number | null>(null);
  const item = predictions[id];
  if (!item) return null;
  return <section aria-label="Predict" className={styles.prediction}>
    <h4>Predict · change one condition</h4>
    <p>{item.prompt}</p>
    <div role="group" aria-label={item.prompt}>
      {item.answers.map((answer, i) => <button key={answer} type="button" aria-pressed={picked === i}
        onClick={() => setPicked(i)}>{answer}</button>)}
    </div>
    <p aria-live="polite" aria-atomic="true">{picked !== null && <>
      <strong>{picked === item.correct ? 'Correct. ' : 'Try again. '}</strong>{item.feedback[picked]}
    </>}</p>
  </section>;
}
