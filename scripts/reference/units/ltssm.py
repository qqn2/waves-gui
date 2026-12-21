from kit import lesson


# The April 2002 revision has RcvrCfg and Idle in Recovery (Fig. 4-23).
# Do not substitute the later Recovery path or a later Hot Reset duration.
BASE = 'https://0x04.net/~mwk/doc/pci/PCI%20Express%20Base%20Specification%20v1.0%20-%202002.pdf'
LINK = 'PCIe Gen1 x1, Base Rev. 1.0 (2.5 GT/s, 8b/10b, non-FLIT). '


def spec(page, sections):
    return ('PCI-SIG · PCI Express Base Specification Rev. 1.0 · ' + sections,
            BASE + '#page=' + str(page))


def retrain(t):
    state, queued = 'L0', None
    received = sent = retrains = 0
    offered, issued = [], []
    for i, request in enumerate(t['RL']):
        assert t['PERST#'][i] == '1' and request in ('0', '1')
        word, span = t['Offer'][i], t['Span'][i]
        if word != '_':
            assert queued is None and 0 <= int(word, 16) < 2**32
            queued = word
            offered.append(word)
        phy = data = rx_count = tx_count = '_'
        if request == '1':
            assert state == 'L0' and span == '_'
            state, received, sent = 'R.Cfg', 0, 0
            retrains += 1
        elif state == 'L0':
            assert span == '_'
            if queued is not None:
                phy, data, queued = 'MWr', queued, None
                issued.append(data)
        else:
            n = int(span)
            assert n > 0 and state in ('R.Cfg', 'R.Idle')
            phy = 'TS2' if state == 'R.Cfg' else 'Idle'
            # One matching receive unit per transmitted unit in this trace.
            # No batch may straddle the boundary between two substates.
            for k in range(n):
                if received or state == 'R.Idle':
                    sent += 1
                received += 1
                if received >= 8 and sent >= 16:
                    assert k == n - 1
                    state = 'R.Idle' if state == 'R.Cfg' else 'L0'
                    break
            rx_count, tx_count = str(received), str(sent)
            if sent >= 16 and received >= 8:
                received = sent = 0
        assert t['PHY'][i] == phy and t['MWr data'][i] == data
        assert t['RX run'][i] == rx_count and t['TX count'][i] == tx_count
        assert t['LTSSM'][i] == state and t['Queued'][i] == (queued or '_')
    assert retrains == 1 and state == 'L0' and queued is None
    assert issued == offered and len(issued) == 2


lesson('pcie/retrain', 542, 'PCIe retraining: hold a write through Recovery',
       'Count TS2 ordered sets and logical Idle symbols to decide when a queued Memory Write can use the link again.',
       'PCIe LTSSM Retrain Link RL Recovery RcvrCfg TS2 L0 directed retrain posted MWr PERST',
       LINK + 'A Root Port retrains at the same rate and width. The link starts in L0; credits are available. A one-word local queue issues immediately in L0. Matching TX/RX bursts are aligned for counting; no timeout, ASPM or reset. This revision has just RcvrCfg and Idle in Recovery.',
       spec(188, '§§4.2.6.4–5, Fig. 4-23 (Recovery), §5.8.7 bit 5 (Retrain Link)'),
       [('RL', '0 1 0 . . . . .', 'One means software writes 1 to Retrain Link in Root Port Link Control. This is an action, not a readback.'),
        ('PERST#', '1 . . . . . . .', 'Board reset, active low. High throughout means no assertion.'),
        ('Offer', '2A _ _ B6 _ _ _ _', 'Hex word offered locally for a posted Memory Write (MWr); x means none.'),
        ('Span', '_ _ 1 7 9 8 8 _', 'Number of matching units exchanged in this burst: TS2 ordered sets or logical Idle symbols. x = no burst.'),
        ('PHY', 'MWr _ TS2 TS2 TS2 Idle Idle MWr', 'Selected traffic on the lane. TS2 is training, Idle is driven data, and x marks only the control action.'),
        ('RX run', '_ _ 1 8 17 8 16 _', 'Consecutive matching units received in the current burst type, including this column. x outside Recovery.'),
        ('TX count', '_ _ 0 7 16 8 16 _', 'Eligible units sent: TS2s after the first received TS2, then all Idle symbols in Recovery.Idle. x outside Recovery.'),
        ('LTSSM', 'L0 R.Cfg . . R.Idle . L0 .', 'Link training and status state machine after the event. R.Cfg = Recovery.RcvrCfg; R.Idle = Recovery.Idle.'),
        ('Queued', '_ _ _ B6 . . . _', 'Local word still waiting after the event; x means empty. This is not a PCIe field.'),
        ('MWr data', '2A _ _ _ _ _ _ B6', 'Hex payload launched on this link, not proof of a target update. x = no write.')],
       [(1, 'Use the open link', 'The local queue accepts 0x2A and immediately launches its MWr in L0. There is no outstanding local word when software requests retraining.', 'Offer,LTSSM,Queued,MWr data'),
        (2, 'Direct Recovery, not reset', 'The Root Port write to bit 5 directs the physical layer into Recovery.RcvrCfg. PERST# stays high. No transaction is being launched by this control action.', 'RL,PERST#,LTSSM,PHY'),
        (5, 'Satisfy both TS2 counts', 'At 1 + 7 received TS2s the eight-in-a-row test passes, but only seven have been sent after the first reception. Nine more bring TX count to 16. The link moves to Recovery.Idle; 0xB6 stays local.', 'Span,PHY,RX run,TX count,LTSSM,Queued'),
        (7, 'Drive Idle before L0', 'The units now change to symbol times and both counts restart. Eight received Idle symbols suffice on RX, but TX must drive at least 16. The second group of eight finishes Recovery. This is not electrical idle.', 'Span,PHY,RX run,TX count,LTSSM'),
        (8, 'Launch the saved word', 'L0 was reached at the end of the last Idle burst. The next issue opportunity sends 0xB6 once and empties the local queue. Retraining did not ask software to repeat the write.', 'LTSSM,Queued,PHY,MWr data')],
       ('Immediately after RX run reaches eight TS2s, what can this port send next?',
        [('The queued MWr', '0xB6 is ready locally, but the transmitter is still training.'),
         ('More TS2s', 'Only seven TS2s count toward the 16 required after the first received TS2.'),
         ('Logical Idle', 'The receive threshold alone does not finish RcvrCfg. The transmit minimum still applies.')], 1),
       ('Suppose Recovery.Idle is observed with 13 Idle symbols sent and six consecutive ones received. How many more does each side of the local test need?',
        'TX needs 16 − 13 = 3 more symbol times; RX needs 8 − 6 = 2 more matching symbols. If both advance together without a break, the third additional symbol time is the first point where both pass.'),
       retrain, ('LTSSM', 3, 'R.Idle'),
       timing='Events, not cycles. Sample offers and RL first. Counts include the shown burst; LTSSM and queue are post-event.')


# Stop with reset asserted: reception qualification and downstream transmit
# duration are different obligations. No inference about the release path.
def hot_reset(t):
    driving = hot = False
    issued = consecutive = 0
    response = '_'
    for i, start in enumerate(t['Direct']):
        assert t['Power'][i] == t['PERST#'][i] == '1'
        n = int(t['Batch'][i])
        assert n >= 0 and start in ('0', '1')
        if start == '1':
            assert not driving and not n
            driving = True
        assert not n or driving
        tx = 'TS1' if n else '_'
        reset_bit = '1' if driving and n else '_'
        # EP return action is observed in the next window after qualification.
        if hot:
            response = 'EIOS' if response == '_' else 'EI'
        if n:
            issued += n
            consecutive = consecutive + n if reset_bit == '1' else 0
            if consecutive >= 2:
                hot = True
        left = str(max(0, 1024 - issued)) if driving else '_'
        assert t['RP TX'][i] == tx and t['TS1.R'][i] == reset_bit
        assert t['Min left'][i] == left and t['EP hot'][i] == str(int(hot))
        assert t['EP TX'][i] == response
    assert driving and issued >= 1024 and hot and response == 'EI'


lesson('pcie/hot-reset', 543, 'PCIe Hot Reset: two marked TS1s at the endpoint',
       'Separate endpoint reset recognition from the Root Port’s longer signaling obligation, with board power and PERST# unchanged.',
       'PCIe LTSSM hot reset in-band Link Control Reset TS1 training sequence PERST electrical idle EIOS',
       LINK + 'An active Root Port (RP) directs Link Control Reset toward one endpoint (EP). Every marked TS1 arrives intact. The capture ends during reset, before release or retraining. Only link behavior is modeled, not which application registers reset. The 1,024-set rule is specific to this revision.',
       spec(158, '§§4.2.4.1, 4.2.4.5.2 (Hot Reset), 4.2.5.11 and 4.2.6.11 (Link Control Reset)'),
       [('Power', '1 . . . . .', 'Board observation: slot power remains valid.'),
        ('PERST#', '1 . . . . .', 'Active-low external reset at the endpoint. High means deasserted.'),
        ('Direct', '0 1 0 . . .', 'Local Root Port command to begin an in-band reset, not a received packet or a pin.'),
        ('Batch', '0 0 1 1 1 1021', 'Number of downstream training sets transferred in this observation window. Zero marks a local snapshot.'),
        ('RP TX', '_ _ TS1 TS1 TS1 TS1', 'Type of ordered set sent toward the endpoint. x = no training sets sampled.'),
        ('TS1.R', '= _ _ 1 1 1 1', 'Reset indicator carried inside each observed TS1; x when no set is sampled.'),
        ('Min left', '_ 1024 1023 1022 1021 0', 'Teaching counter: minimum downstream TS1s still owed in this revision. x before the command; zero does not mean release.'),
        ('EP hot', '0 . . 1 . .', 'Endpoint has entered Link Control Reset. This is receiver state, not the bit on the wire.'),
        ('EP TX', '_ _ _ _ EIOS EI', 'Selected return-path action: one Electrical Idle Ordered Set (EIOS), then electrical idle (EI). x omits unrelated activity.')],
       [(2, 'Start reset inside the Root Port', 'The command starts a downstream obligation of at least 1,024 marked TS1 ordered sets. The endpoint has not received one yet. Neither slot power nor PERST# changes.', 'Direct,Power,PERST#,Min left,EP hot'),
        (3, 'Read the first indicator', 'The first TS1 carries Reset = 1. It reduces the transmit obligation to 1,023, but does not by itself qualify a reset at the endpoint.', 'Batch,RP TX,TS1.R,Min left,EP hot'),
        (4, 'Qualify the second consecutive set', 'The next marked TS1 completes the receive test. The endpoint enters Hot Reset while the Root Port still owes 1,022 TS1s. A training sequence, not a Transaction Layer Packet, carried the command.', 'RP TX,TS1.R,EP hot,Min left'),
        (6, 'Follow the opposite transmitter', 'The endpoint sends one EIOS and puts its transmitter into electrical idle. Downstream, 1 + 1,021 more marked sets satisfy the Root Port minimum. The trace does not show reset removal.', 'Batch,Min left,EP hot,EP TX,PERST#')],
       ('What does Min left = 1,022 mean at the endpoint?',
        [('Reset has already qualified', 'Two consecutive marked TS1s were received. The remaining count belongs to the Root Port.'),
         ('Wait for zero to enter reset', 'That would use a transmitter minimum as a receiver threshold.'),
         ('Wait for PERST# to fall', 'This reset travels in-band. The external reset is not its trigger.')], 0),
       ('After 64 consecutive marked TS1s, how much signaling remains and what should the endpoint be doing on its return path?',
        'At least 1,024 − 64 = 960 more downstream sets remain. The endpoint qualified on set two; after its one EIOS the upstream transmitter is electrically idle, not echoing the 960 sets.'),
       hot_reset, ('EP hot', 2, '1'),
       timing='Count complete downstream sets per window. EP hot and Min left are post-window; EP TX gives ordered actions, not a latency measurement.')


def l0s(t):
    state = 'L0'
    remaining = pending = None
    updates = wakes = 0
    sent = []
    for i, reverse in enumerate(t['B to A']):
        assert reverse in ('Idle', 'U-P', 'U-NP', 'U-Cpl')
        # B remains in L0; received UpdateFC DLLPs do not need a TLP Ack.
        if reverse != 'Idle':
            updates += 1
        policy, minimum = t['Idle OK'][i], t['Min EI'][i]
        word, batch = t['Offer'][i], t['FTS span'][i]
        assert policy in ('0', '1') and minimum in ('0', '1')
        assert policy == '0' or state == 'L0'
        assert minimum == '0' or state == 'Entry'
        assert batch == '_' or (state == 'FTS' and remaining > 0)
        if word != '_':
            assert pending is None and 0 <= int(word, 16) < 2**32
            pending = word
        data = '_'
        if state == 'L0':
            if policy == '1':
                assert pending is None
                tx, state = 'EIOS', 'Entry'
            elif pending is not None:
                tx, data, pending = 'MWr', pending, None
                sent.append(data)
            else:
                tx = 'Idle'
        elif state == 'Entry':
            tx = 'EI'
            if minimum == '1':
                state = 'L0s'
        elif state == 'L0s':
            tx = 'EI'
            if pending is not None:
                state, remaining = 'FTS', 8
                wakes += 1
        elif state == 'FTS' and remaining:
            assert batch != '_' and 0 < int(batch) <= remaining
            tx = 'FTS'
            remaining -= int(batch)
        else:
            assert state == 'FTS' and remaining == 0 and batch == '_'
            tx, state, remaining = 'SKP', 'L0', None
        assert t['A to B'][i] == tx and t['A TX'][i] == state
        assert t['FTS left'][i] == ('_' if remaining is None else str(remaining))
        assert t['FC seen'][i] == str(updates) and t['MWr data'][i] == data
    assert state == 'L0' and pending is None and wakes == 1 and updates == 3
    assert sent == [w for w in t['Offer'] if w != '_'] and len(sent) == 1


lesson('pcie/l0s', 540, 'PCIe ASPM L0s: idle one direction, keep receiving',
       'Follow an endpoint transmitter into electrical idle while its receiver still collects flow-control updates, then budget the wake sequence.',
       'PCIe LTSSM ASPM L0s unidirectional electrical idle EIOS N_FTS SKP UpdateFC flow control',
       LINK + 'Active State Power Management (ASPM) L0s entry is enabled for endpoint A; Root Port B keeps its TX in L0. Both stay in D0. A has no pending TLP or Ack/Nak at entry. B advertised N_FTS = 8 and locks in time. One local write can wait; credits suffice. No programmed power transition.',
       spec(318, '§6.4.1.1 (directional L0s), §§4.2.6.5–6 (FTS and SKP), 4.3.1.10 (electrical idle)'),
       [('Idle OK', '0 1 0 . . . . . .', 'A’s idle conditions have held for its chosen entry interval. This local pulse is not a packet.'),
        ('Min EI', '0 . 1 0 . . . . .', 'Pulse at the end of the required minimum electrical-idle residence, not a cycle count.'),
        ('Offer', '_ _ _ _ 5C _ _ _ _', 'Local posted Memory Write word in hex; x means no new work.'),
        ('FTS span', '_ _ _ _ _ 3 5 _ _', 'Fast Training Sequences in this burst. x outside a burst.'),
        ('A to B', 'Idle EIOS EI . . FTS FTS SKP MWr', 'A transmitter activity. Idle is driven logical Idle; EIOS is the Electrical Idle Ordered Set; EI is electrical idle. SKP is a Skip ordered set.'),
        ('A TX', 'L0 Entry L0s . FTS . . L0 .', 'Post-event state of A’s transmitter only: Entry, L0s idle, FTS wake, or L0. It does not describe B’s transmitter.'),
        ('FTS left', '_ _ _ _ 8 5 0 _ _', 'Fast Training Sequences A still owes B. Zero still leaves SKP; x means no wake in progress.'),
        ('B to A', 'Idle . U-P U-NP U-Cpl Idle . . .', 'Reverse path: logical Idle or the receipt of an UpdateFC packet (posted, non-posted or completion). Mark its end only: packets can span windows, including the Min EI boundary.'),
        ('FC seen', '0 . 1 2 3 . . . .', 'Count of UpdateFC packets received by A, not the number of credits advertised.'),
        ('MWr data', '_ _ _ _ _ _ _ _ 5C', 'Hex write word launched from A; x means no payload.')],
       [(2, 'Signal entry on A’s transmitter', 'When the local idle policy is satisfied, A sends an EIOS while it can still drive symbols. This announces electrical idle to B’s receiver. It is not a request for B to silence its transmitter.', 'Idle OK,A to B,A TX,B to A'),
        (4, 'Keep counting reverse traffic', 'A holds electrical idle through the minimum interval. Its receiver still sees U-P and U-NP, bringing FC seen to two. These flow-control DLLPs do not themselves need a TLP acknowledgment.', 'Min EI,A to B,A TX,B to A,FC seen'),
        (5, 'Wake for a local write', 'The third update reaches A while A is still electrically idle. The new 0x5C word starts the exit process; it cannot replace the eight Fast Training Sequences requested by B.', 'Offer,A to B,FTS left,B to A,FC seen,MWr data'),
        (8, 'Finish the ordered sets', 'Three FTS leave five; another five leave zero. A sends one SKP ordered set after the FTS burst. With B locked, A returns to L0 at the end of SKP.', 'FTS span,FTS left,A to B,A TX'),
        (9, 'Use the recovered direction', 'Only now does A send the MWr carrying 0x5C. The other direction stayed in L0 throughout; no two-sided L1 agreement was involved.', 'A TX,A to B,MWr data,B to A')],
       ('What may B send while A’s transmitter is in L0s idle?',
        [('Only an L1 acknowledgment', 'ASPM L0s has no L1 request to acknowledge.'),
         ('Nothing until A sends FTS', 'FTS restores reception at B. It does not grant B permission to use its own transmitter.'),
         ('An UpdateFC DLLP', 'B’s transmitter and A’s receiver remain active in this direction.')], 2),
       ('If B had advertised N_FTS = 12, what remains after the same groups of three and five?',
        'A still owes 12 − 3 − 5 = 4 FTS, then one SKP ordered set. Even early receiver lock does not shorten the modeled transmit count. The write waits for L0.'),
       l0s, ('FTS left', 5, '4'),
       timing='Sample local events at each window’s start; Min EI marks its end. Bursts are grouped. State and counters include the window just shown.')


def l1(t):
    pending, ep_stop, rp_stop = 1, False, False
    ep, rp = 'active', 'active'
    settled = False
    for i, decide in enumerate(t['Seek L1']):
        ack, dwell = t['Ack due'][i], t['Dwell'][i]
        assert {decide, ack, dwell} <= {'0', '1'}
        if decide == '1':
            assert not ep_stop
            ep_stop = True
        if ack == '1':
            assert pending and rp == 'active'
        if ep == 'active':
            up = 'Req' if ep_stop and not pending else 'Idle'
        elif ep == 'announce':
            up = 'EIOS'
        else:
            assert ep == 'quiet'
            up = 'EI'
        if rp == 'active':
            down = 'Ack' if ack == '1' else 'Idle'
        elif rp == 'accept':
            down = 'PMack'
        elif rp == 'announce':
            down = 'EIOS'
        else:
            assert rp == 'quiet'
            down = 'EI'
        # Decode the two transmitters before either receiver advances state.
        if down == 'Ack':
            pending -= 1
        if up == 'Req' and rp == 'active':
            assert not pending and ep_stop and down == 'Idle'
            rp_stop, rp = True, 'accept'
        if down == 'PMack' and ep == 'active':
            assert up == 'Req' and rp_stop
            ep = 'announce'
        if up == 'EIOS':
            assert rp == 'accept'
            ep = 'quiet'
        if up == 'EI' and rp == 'accept':
            rp = 'announce'
        if down == 'EIOS':
            assert up == 'EI'
            rp = 'quiet'
        if dwell == '1':
            assert up == down == 'EI' and ep_stop and rp_stop
            settled = True
        assert t['EP to RP'][i] == up and t['RP to EP'][i] == down
        assert t['Unacked'][i] == str(pending)
        assert t['EP stop'][i] == str(int(ep_stop)) and t['RP stop'][i] == str(int(rp_stop))
        assert t['L1 idle'][i] == str(int(settled))
    assert settled and ep == rp == 'quiet' and pending == 0


lesson('pcie/l1', 541, 'PCIe ASPM L1: drain, negotiate, then idle both ways',
       'Distinguish the Ack for the last TLP from PM_Request_Ack and identify which transmitter enters electrical idle first.',
       'PCIe ASPM L1 entry PM_Active_State_Request_L1 PM_Request_Ack DLLP EIOS PM D0 LTSSM',
       LINK + 'Accepted ASPM L1 path, not a software-directed device power change. Both ports enable ASPM L1 and stay in D0. The endpoint (EP) has one sent TLP awaiting Ack; the Root Port (RP) has no traffic to drain. Both have sufficient flow-control credits. Entry only; no rejection, wake or L1 substates.',
       spec(322, '§6.4.1.2.1, pp. 322–324, Fig. 6-6 (accepted ASPM L1); §§4.2.6.7, 4.3.1.10'),
       [('Seek L1', '0 1 0 . . . . . . .', 'Endpoint policy decision to seek ASPM L1. This is local, not a transmitted PM packet.'),
        ('Ack due', '0 . 1 0 . . . . . .', 'Root Port scheduler releases the ordinary Data Link Ack for the last endpoint TLP.'),
        ('Dwell', '0 . . . . . . . . 1', 'Both directions have completed the required electrical-idle entry intervals. Abstract timer input.'),
        ('EP to RP', 'Idle . . Req Req EIOS EI . . .', 'Upstream activity: Req = PM_Active_State_Request_L1 DLLP. EIOS announces electrical idle (EI); Idle means driven logical Idle.'),
        ('RP to EP', 'Idle . Ack Idle PMack PMack PMack EIOS EI .', 'Downstream activity. Ack covers a TLP; PMack is the PM_Request_Ack DLLP. Repeated labels mark continuing bursts.'),
        ('Unacked', '1 . 0 . . . . . . .', 'Endpoint TLPs still awaiting a Data Link acknowledgment. Not a count of pending read Completions.'),
        ('EP stop', '0 1 . . . . . . . .', 'Endpoint blocks scheduling new TLPs, including Completions. Required link control can still run.'),
        ('RP stop', '0 . . 1 . . . . . .', 'Root Port stops scheduling new TLPs on accepting the L1 request.'),
        ('L1 idle', '0 . . . . . . . . 1', 'Combined observation: both ends have settled in L1.Idle, not merely agreed to enter.')],
       [(3, 'Drain the last link acknowledgment', 'The endpoint stops new TLPs as soon as it decides to seek L1. It waits with one TLP unacknowledged. The ordinary downstream Ack makes Unacked zero; it grants no power-state change.', 'Seek L1,EP stop,Ack due,RP to EP,Unacked'),
        (5, 'Exchange the two PM DLLPs', 'With credits sufficient, the endpoint repeats PM_Active_State_Request_L1. The Root Port accepts, blocks new TLPs and returns PM_Request_Ack. These are Data Link packets, not configuration writes or transaction Completions.', 'EP to RP,RP to EP,RP stop,Unacked'),
        (7, 'Quiet the upstream direction first', 'On receiving PMack the endpoint stops requesting, sends EIOS and enters electrical idle. The Root Port keeps its PMack burst running until it observes idle on its receiver. Its own transmitter is not quiet yet.', 'EP to RP,RP to EP,L1 idle'),
        (10, 'Wait for the second transmitter', 'The Root Port now sends its EIOS and goes electrically idle. Only after both entry intervals finish does L1 idle rise. Neither side entered by independently selecting L0s.', 'EP to RP,RP to EP,Dwell,EP stop,RP stop,L1 idle')],
       ('The Root Port has sent PM_Request_Ack but still sees the endpoint’s EIOS. What is it waiting for?',
        [('A Completion TLP', 'No non-posted transaction was used to request this transition.'),
         ('Electrical idle on its RX', 'The endpoint idles first. The Root Port observes that idle before silencing its own transmitter.'),
         ('Another ordinary Ack', 'The ordinary Ack already drained the last endpoint TLP; it was not the L1 acceptance.')], 1),
       ('With three outstanding endpoint TLPs, a cumulative Ack covers the first two. Can the endpoint send Req now, and may it issue a new Completion instead?',
        'One TLP still needs a link Ack, so the endpoint cannot start the PM request burst. New TLP scheduling, including Completions, is already blocked. Once the last Ack arrives and credits suffice, it can send Req.'),
       l1, ('L1 idle', 8, '1'),
       timing='Ordered event windows, not cycles. Decide and schedule first; each receiver updates after the shown activity. Dwell marks completed entry time.')


def correctable(t):
    # Only the RP-to-EP TLP sequence space is tracked. One retry slot.
    next_tx = expected = 0xfff
    slot = reply = None
    ready = report = False
    status = attempts = reports = 0
    delivered = []
    enabled, mask = True, 0
    for i, turn in enumerate(t['Turn']):
        offer, fault = t['Offer'][i], t['LCRC hit'][i]
        assert fault in ('0', '1') and (turn == 'RP' or fault == '0')
        assert (offer != '_') == (turn == 'Post')
        packet = seq = payload = accepted = '_'
        if turn == 'Post':
            assert slot is None and 0 <= int(offer, 16) < 2**32
            slot, ready = (next_tx, offer), True
            next_tx = (next_tx + 1) & 0xfff
        elif turn == 'RP':
            assert slot and ready and reply is None
            number, payload = slot
            packet, seq = 'MWr', f'{number:03X}'
            attempts += 1
            ready = False
            if fault == '1':
                status |= 1 << 6
                report = enabled and not (mask & (1 << 6))
                reply = 'Nak'
            else:
                assert number == expected
                accepted = payload
                delivered.append(accepted)
                expected = (expected + 1) & 0xfff
                reply = 'Ack'
        else:
            assert turn == 'EP'
            if reply:
                assert slot and not ready
                packet, reply = reply, None
                covered = (expected - 1) & 0xfff
                seq = f'{covered:03X}'
                if packet == 'Nak':
                    assert ((covered + 1) & 0xfff) == slot[0]
                    ready = True
                else:
                    assert covered == slot[0]
                    slot = None
            else:
                assert report
                packet, report = 'ERR_COR', False
                reports += 1
        assert t['Packet'][i] == packet and t['Seq'][i] == seq
        assert t['Wire data'][i] == payload and t['Retry'][i] == (slot[1] if slot else '_')
        assert t['Next RX'][i] == f'{expected:03X}' and t['To TL'][i] == accepted
        assert t['AER CES'][i] == f'{status:02X}'
    assert slot is reply is None and not ready and not report and expected == next_tx
    assert attempts == 2 and reports == 1 and status == 0x40
    assert delivered == [w for w in t['Offer'] if w != '_'] and len(delivered) == 1


lesson('pcie/correctable', 548, 'PCIe AER: a Bad TLP, one replay, one delivery',
       'Follow a corrupted link CRC from Nak through ERR_COR to successful replay, and see why the Bad TLP bit stays set.',
       'PCIe AER Advanced Error Reporting Bad TLP correctable LCRC Nak Ack DLLP replay ERR_COR sequence wrap W1C',
       LINK + 'L0 throughout. Root Port (RP) sends one posted Memory Write to an endpoint (EP). Next sequence FFF hex; retry slot empty. Only the first LCRC is corrupted, with normal END framing. EP implements AER, Device Control[0] = 1, Bad TLP Mask[6] = 0, status initially clear. No software clear. Reverse Message sequencing, header logs and host interrupt handling are omitted.',
       spec(143, '§§3.5.2–3 (retry, Ack/Nak), 5.8.4, 5.10.5–6, 7.2.3.2–7.2.5, Table 7-3 (Bad TLP)'),
       [('Turn', 'Post RP EP EP RP EP', 'Post queues a new word locally. RP or EP selects a packet opportunity in that direction; no fixed reporting latency is implied.'),
        ('Offer', 'A5 _ _ _ _ _', 'Hex payload submitted by the Transaction Layer once. x = no new submission.'),
        ('LCRC hit', '0 1 0 . . .', 'One corrupts only the received Link CRC for this attempt. This is an injected channel event, not a PCIe signal.'),
        ('Packet', '_ MWr Nak ERR_COR MWr Ack', 'MWr is a write TLP; Nak and Ack are Data Link packets. ERR_COR is an upstream error Message TLP. x = local event.'),
        ('Seq', '_ FFF FFE _ FFF FFF', 'Hex 12-bit write sequence or cumulative Ack/Nak number. x = no number in this direction’s sequence space.'),
        ('Wire data', '_ A5 _ _ A5 _', 'MWr payload on this attempt in hex; x = no write here. Seeing bytes does not prove delivery.'),
        ('Retry', 'A5 . . . . _', 'Root Port copy retained until acknowledged. x = free slot.'),
        ('Next RX', 'FFF . . . 000 .', 'Next write-direction TLP sequence expected by the endpoint, in hex, after this event.'),
        ('To TL', '_ _ _ _ A5 _', 'New payload passed to the endpoint Transaction Layer; x = none. This is not a Completion.'),
        ('AER CES', '00 40 . . . .', 'Low byte in hex of endpoint Advanced Error Reporting Correctable Error Status. Bit 6 (0x40) is Bad TLP, write one to clear.')],
       [(2, 'Discard the first copy', 'The Root Port saves 0xA5 and sends it with sequence FFF. The endpoint finds a link CRC mismatch, discards the TLP and sets Bad TLP (0x40). Next RX stays FFF. No word reaches the Transaction Layer.', 'Offer,LCRC hit,Packet,Seq,Retry,Next RX,To TL,AER CES'),
        (4, 'Separate recovery from reporting', 'Nak carries the last good number: FFF − 1 = FFE. It requests link replay. Separately the endpoint sends ERR_COR toward the Root Complex because reporting is enabled and Bad TLP is unmasked. The Message is not the retry trigger.', 'Turn,Packet,Seq,Retry,Next RX,AER CES'),
        (5, 'Accept the same sequence once', 'The replay uses the saved 0xA5 and sequence FFF, not a new transaction. The check now passes. The endpoint delivers the word once and advances its 12-bit expectation from FFF to 000.', 'Seq,Wire data,Retry,Next RX,To TL,LCRC hit'),
        (6, 'Retire the copy, keep the evidence', 'The link Ack covers FFF and frees the Root Port retry slot. It is not a transaction Completion for the posted write. Nothing has written a one to clear Bad TLP, so the status byte remains 0x40.', 'Packet,Seq,Retry,To TL,AER CES')],
       ('Immediately after the final Ack, what does the low byte of the endpoint’s AER Correctable Error Status (AER CES) show?',
        [('0x00', 'The Ack retires the sender’s copy. It does not clear receiver diagnostics.'),
         ('0x80', 'Bit 7 denotes Bad DLLP. The corrupted packet was the Memory Write TLP.'),
         ('0x40', 'Bad TLP is sticky. Replay fixed delivery, not the recorded history.')], 2),
       ('Change only Bad TLP Mask[6] to one before the fault. How does this affect the Bad TLP bit in AER Correctable Error Status (AER CES), Nak, ERR_COR and payload delivery?',
        'Only ERR_COR is suppressed. The endpoint still records 0x40 and sends Nak FFE. Replay of FFF still delivers 0xA5 once. Masking the error Message does not turn off link integrity checks.'),
       correctable, ('Next RX', 1, '000'),
       scale=4, timing='Each turn queues a word or transfers a decoded packet. Apply the LCRC fault on receipt; retry, next sequence and status are post-event.')
