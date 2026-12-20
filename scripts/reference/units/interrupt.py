from kit import lesson


def bit(value):
    assert value in ('0', '1')
    return value == '1'


def gateways(t):
    # Require actual work while the level remains asserted, not just identical status bits.
    assert any(op == 'work' and bit(v) for op,v in zip(t['Level op'], t['Cause']))
    # Replay the same external wire twice. Neither host drives the wire.
    for mode in ('Level', 'Edge'):
        old = pending = owned = False
        forwarded = completed = 0
        for i, sample in enumerate(t['Cause']):
            high = bit(sample)
            op = t[mode + ' op'][i]
            if op == 'claim':
                assert pending and not owned
                pending, owned = False, True
            elif op == 'work':
                assert owned
            elif op == 'done':
                assert owned
                owned = False
                completed += 1
            else:
                assert op == 'idle'
            trigger = high if mode == 'Level' else high and not old
            if trigger and not (pending or owned):
                pending = True
                forwarded += 1
            old = high
            assert forwarded - completed == int(pending) + int(owned) <= 1
            assert bit(t[mode + ' IP'][i]) == pending
            assert bit(t[mode + ' svc'][i]) == owned
        assert not old and not pending and not owned and forwarded == completed > 0


lesson('firmware/level', 473, 'PLIC: a high level can request service twice',
       'Replay one device line through level and rising-edge gateways. Decide when completion can generate another request without a new edge.',
       'RISC-V PLIC level sensitive rising edge reassert retrigger gateway IP claim complete',
       'Two alternative runs of a platform-level interrupt controller (PLIC), each with one enabled source, initially low and idle. The input is an external condition, not a bit cleared by claiming. Each gateway allows one outstanding request; this edge gateway drops additional rises while busy.',
       ('RISC-V PLIC specification · Interrupt Gateways, lines 102–130',
        'https://github.com/riscv/riscv-plic-spec/blob/master/riscv-plic.adoc?plain=1#L102-L130'),
       [('Cause',     '0 1 1 1 1 0 0 0 0 1 1 0', 'Device condition shared by the two runs. High can persist through handler work.'),
        ('Level op',  'idle . claim work done idle claim done idle . claim done', 'Level run: claim reads the source ID, work services the device, done writes the ID back. Idle means no operation.'),
        ('Level IP',  '0 1 0 0 1 1 0 0 0 1 0 0', 'Interrupt-pending bit in the level run. Once accepted, a request survives a falling input.'),
        ('Level svc', '0 0 1 1 0 0 1 0 0 0 1 0', 'Software owns a level claim until completion. This is a bookkeeping annotation, not another pending bit.'),
        ('Edge op',   'idle . claim work done idle . . . . claim done', 'Same firmware operations in the rising-edge run, scheduled only for its own requests.'),
        ('Edge IP',   '0 1 0 0 0 0 0 0 0 1 0 0', 'Controller pending bit for an accepted low-to-high transition.'),
        ('Edge svc',  '0 0 1 1 0 0 0 0 0 0 1 0', 'Software owns an edge claim; no further request can pass this gateway yet.')],
       [(2, 'One rise reaches both gateways', 'Cause goes from 0 to 1 at position 1. Both gateways forward a request. The two IP bits describe alternative configurations, not two interrupts delivered to one CPU.', 'Cause,Level IP,Edge IP'),
        (4, 'Claim transfers ownership', 'Both claim reads at 2 clear IP and give the handler the ID. At 3 the line is still high, but neither gateway can forward again while its claim is in service.', 'Cause,Level op,Level IP,Level svc,Edge svc'),
        (6, 'Complete while the line is high', 'At 4 both handlers return their IDs. The level gateway sees 1 and immediately has another request to forward. The edge gateway sees no rise. At 5 the line falls, too late to withdraw the accepted level request.', 'Cause,Level op,Level IP,Edge op,Edge IP'),
        (9, 'Recheck the device', 'Only the level handler claims at 6. It finds Cause low, so there is no device work left. It still completes the claim at 7. This time the gateway stays quiet.', 'Cause,Level op,Level IP,Level svc,Edge op'),
        (12, 'A fresh transition qualifies again', 'The rise at 9 qualifies in both runs. Both handlers claim at 10 and complete with the line low at 11, leaving no work pending or in service.', 'Cause,Level IP,Edge IP,Level svc,Edge svc')],
       ('Suppose Cause falls at 3 and stays low through completion at 4. Which run has a new request at 4?',
        [('Level only', 'A level gateway tests the current level on completion. Its earlier high is not enough.'),
         ('Neither', 'Both original requests were claimed. Completion sees a low level and no rising edge.'),
         ('Both', 'Completion releases the gateways; it does not itself supply a trigger.')], 1),
       ('During work, Cause falls and rises again before done, then stays high. What would a busy edge gateway with a one-event queue change?',
        'With the drop policy shown, only the level run requests again at done. With a one-event queue, the edge gateway remembers the intervening rise and forwards one request on completion too. A steady high alone would still not fill that queue.'),
       gateways, ('Level IP', 5, '0'),
       timing='Each position applies the host operation to the prior state, then samples Cause and shows settled gateway state. Transport delays are omitted.')


def device_events(t):
    repeated = False
    raw = saved = seen = cleared = 0
    for i, incoming in enumerate(t['Events']):
        events = int(incoming, 16)
        enable = int(t['Enable'][i], 16)
        masked = bit(t['CPU mask'][i])
        op = t['Driver'][i]
        assert 0 <= events < 8 and 0 <= enable < 8
        repeated |= bool(raw & events)
        raw |= events
        seen |= events
        read = write = '_'
        if op == 'read':
            assert not saved and not masked and raw & enable
            read = f'0x{raw:02X}'
            saved = raw & enable
        elif op == 'ack':
            assert saved and not events and saved & raw == saved
            write = f'0x{saved:02X}'
            raw &= ~saved
            cleared |= saved
            saved = 0
        else:
            assert op == 'idle'
        enabled = raw & enable
        assert t['Pending'][i] == f'0x{raw:02X}'
        assert t['Readback'][i] == read and t['Ack data'][i] == write
        assert t['Requests'][i] == f'0x{enabled:02X}'
        assert bit(t['IRQ'][i]) == bool(enabled)
        assert bit(t['Eligible'][i]) == (bool(enabled) and not masked)
    assert repeated, "Illustrate a second event on a latched bit"
    assert raw == saved == 0 and seen == cleared != 0


lesson('firmware/pending', 477, 'Interrupt pending: keep a disabled cause for later',
       'Follow events 0 and 2 from raw status to CPU eligibility, then acknowledge only the enabled cause from each snapshot.',
       'interrupt pending IRQ INTR_STATE INTR_ENABLE raw status CPU mask event latch acknowledge W1C',
       'Three initially clear event bits follow OpenTitan event-register semantics. This model ORs the enabled lines into one IRQ and applies a separate CPU mask. No controller latch or trap timing is modeled. The driver saves readback AND enable for its next acknowledgment; no event coincides with that write.',
       ('OpenTitan · Comportability: Register Creation and Event Type Interrupt',
        'https://opentitan.org/book/doc/contributing/hw/comportability/index.html#register-creation'),
       [('Events',   '0x00 0x05 0x01 0x00 . . . . .', 'New device events as a bit mask. Bit 0 is 0x01 and bit 2 is 0x04. These are pulses, not stored causes.'),
        ('Enable',   '0x01 . . . . . 0x05 . .', 'Peripheral delivery mask. A one passes that pending bit toward IRQ.'),
        ('CPU mask', '1 1 1 0 0 0 0 0 0', 'One blocks CPU acceptance, not peripheral detection or the IRQ line.'),
        ('Driver',   'idle . . . read ack idle read ack', 'A read snapshots raw status. Ack writes the saved enabled subset. Idle performs neither access.'),
        ('Pending',  '0x00 0x05 . . . 0x04 . . 0x00', 'Raw sticky device status, one bit per cause regardless of how often it fired.'),
        ('Readback', '_ _ _ _ 0x05 _ _ 0x04 _', 'Value returned by a status read, including disabled causes. An x means no read.'),
        ('Ack data', '_ _ _ _ _ 0x01 _ _ 0x04', 'Write-one-to-clear mask computed by the driver. An x means no write.'),
        ('Requests', '0x00 0x01 . . . 0x00 0x04 . 0x00', 'Enabled request lines grouped as a mask: Pending AND Enable.'),
        ('IRQ',      '0 1 1 1 1 0 1 1 0', 'Combined interrupt request before the CPU mask. Any enabled cause raises it.'),
        ('Eligible', '0 0 0 1 1 0 1 1 0', 'CPU could accept this IRQ now. This does not indicate entry into a handler.')],
       [(3, 'Capture two causes behind a mask', 'At 1 both bits latch as 0x05. Only bit 0 passes Enable, so IRQ is high even with CPU mask set. Another event 0 at 2 cannot increment a one-bit latch.', 'Events,Pending,Enable,Requests,IRQ,CPU mask,Eligible'),
        (5, 'Read the raw register', 'Unmasking at 3 makes delivery possible without a fresh event. At 4 the driver sees 0x05, not the 0x01 on Requests. Reading does not clear either cause.', 'CPU mask,Eligible,Driver,Readback,Pending,Requests'),
        (6, 'Acknowledge the selected bit', 'The saved subset is 0x05 AND 0x01 = 0x01. Writing it at 5 clears only bit 0. IRQ falls even though 0x04 remains pending in the device.', 'Ack data,Pending,Enable,Requests,IRQ'),
        (9, 'Deliver the stored event', 'At 6 Enable becomes 0x05. The old bit 2 now raises IRQ by itself. The read at 7 returns 0x04 and the acknowledgment at 8 retires it.', 'Events,Enable,Pending,IRQ,Readback,Ack data')],
       ('If Enable changes to 0x05 just after the read at 4, what remains after the saved acknowledgment at 5?',
        [('0x00, IRQ low', 'The write uses the earlier enabled subset, not every bit visible at write time.'),
         ('0x04, IRQ low', 'Bit 2 does survive, but the new Enable now passes it to IRQ.'),
         ('0x04, IRQ high', 'The saved write still clears only bit 0. Bit 2 remains set and is now enabled.')], 2),
       ('Start clear with Enable = 0x04 and the CPU masked. Event 2 pulses three times and event 0 once. What can a read after unmasking tell the driver, and what survives its acknowledgment?',
        'The read returns 0x05. It proves at least one event of each kind, not three occurrences of event 2. The saved 0x04 acknowledgment leaves 0x01 pending with IRQ low. A counter or queue would be needed to recover multiplicity.'),
       device_events, ('Requests', 6, '0x00'),
       timing='One position is a settled event or driver action. Apply events and masks, perform the access, then show status and delivery. Bus cycles are omitted.')


def arbitrate(t):
    priorities = {5: 3, 2: 2}
    pending = set()
    active = None
    threshold = arrivals = returns = 0
    serviced = False
    for i, op in enumerate(t['CPU op']):
        for lane, source in (('A event', 5), ('B event', 2)):
            if bit(t[lane][i]):
                assert source not in pending and source != active
                pending.add(source)
                arrivals += 1
        data = '_'
        if op == 'claim':
            # The notification threshold is deliberately absent from arbitration.
            assert active is None and pending
            active = min(pending, key=lambda src: (-priorities[src], src))
            pending.remove(active)
            data = str(active)
            serviced = False
        elif op == 'work':
            assert active is not None
            serviced = True
        elif op == 'done':
            assert active is not None and serviced
            data = str(active)
            active = None
            returns += 1
        elif op in ('set2', 'set0'):
            threshold = int(op[-1])
        else:
            assert op == 'idle'
        assert arrivals - returns == len(pending) + int(active is not None)
        assert active not in pending and int(t['Threshold'][i]) == threshold
        assert bit(t['IP A'][i]) == (5 in pending)
        assert bit(t['IP B'][i]) == (2 in pending)
        assert bit(t['IRQ'][i]) == any(priorities[s] > threshold for s in pending)
        assert t['CC ID'][i] == data
        assert t['Serving'][i] == ('none' if active is None else str(active))
    assert not pending and active is None and arrivals == returns > 0 and threshold == 0


lesson('firmware/priority', 479, 'PLIC priority: claim A without losing B',
       'Choose the winning interrupt ID, then trace how a threshold change hides a second pending request without discarding it.',
       'RISC-V PLIC interrupt priority arbitration threshold notification IP pending claim completion tie break',
       'One PLIC target enables both sources: A is ID 5 at priority 3, B is ID 2 at priority 2. Larger priority wins; lower ID breaks ties. Both gateways start idle, each sends one event, and the notification threshold starts at 0. Firmware handles one claim at a time and returns the claimed ID.',
       ('RISC-V PLIC v1.0.0 · §7.1 Interrupt Claim Process; see also §§3.1, 6.1 and ch. 8',
        'https://docs.riscv.org/reference/plic/v1.0.0/plic-claims.html'),
       [('A event',   '0 1 0 0 0 0 0 0 0 0', 'One request from gateway A, source 5. The pulse need not last until the claim.'),
        ('B event',   '0 1 0 0 0 0 0 0 0 0', 'One independent request from gateway B, source 2.'),
        ('CPU op',    'idle . claim set2 work done set0 claim work done', 'Claim reads an ID, work services its device, done writes the ID back. Set2 and set0 write the threshold. Idle means no access.'),
        ('Threshold', '=0 . . 2 . . 0 . . .', 'Only pending priorities strictly above this target setting notify the CPU. It does not filter a claim read.'),
        ('IP A',      '0 1 0 0 0 0 0 0 0 0', 'Controller pending bit for A, cleared by a claim of ID 5.'),
        ('IP B',      '0 1 1 1 1 1 1 0 0 0', 'Controller pending bit for B, independent of the threshold and A’s completion.'),
        ('IRQ',       '0 1 1 0 0 0 1 0 0 0', 'Settled target notification, not a record of which device is in service.'),
        ('CC ID',     '_ _ 5 _ _ 5 _ 2 _ 2', 'Claim/complete register data: ID returned on claim or written on done. An x means no access to this register.'),
        ('Serving',   'none . 5 . . none . 2 . none', 'ID held by this non-nesting handler after the operation. None means no outstanding claim.')],
       [(2, 'Two inputs, one notification', 'Both requests arrive at 1. Both priorities exceed 0. The CPU sees one high IRQ, but the controller holds two independent pending bits.', 'A event,B event,IP A,IP B,Threshold,IRQ'),
        (3, 'Read the winner', 'At 2 priority 3 beats 2, so the claim returns ID 5 despite its larger ID. Only IP A clears. B still exceeds the threshold, so IRQ stays high while software owns A.', 'CPU op,CC ID,IP A,IP B,Serving,IRQ'),
        (6, 'Silence B without claiming it', 'At 3 the handler sets the threshold to 2. B equals that value, so notification stops. Software services A and writes back 5 at 5. This releases A’s gateway, not B’s pending bit.', 'CPU op,Threshold,IP B,IRQ,CC ID,Serving'),
        (10, 'Restore the threshold and serve B', 'Setting 0 at 6 exposes B again without a new pulse. The claim at 7 returns 2 and clears IP B. Work at 8 and completion at 9 finish the second request.', 'B event,Threshold,IP B,IRQ,CPU op,CC ID,Serving')],
       ('If both priorities were 3 at the first claim, which ID would the PLIC return?',
        [('2', 'With equal priority, the smaller source ID wins. A would remain pending.'),
         ('5', 'The larger priority wins, not the larger ID. Here the priorities tie.'),
         ('0', 'A tie has a deterministic winner. Zero would mean no claimable interrupt.')], 0),
       ('Instead of lowering the threshold at 6, software polls the claim register with threshold 2. What are IRQ, the read result and the required completion?',
        'IRQ is low because B’s priority equals 2. The claim read ignores the notification threshold, so it returns enabled pending ID 2 and clears IP B. After servicing B, software must still write 2 to complete it.'),
       arbitrate, ('IP B', 5, '0'),
       timing='Each position accepts gateway events, then executes one CPU action. IP, threshold and IRQ show settled results; CC ID belongs to that action.')


def batch_notifications(t):
    first = None
    irq = False
    received = retired = notices = drains = 0
    for now, event in enumerate(t['RX done']):
        rx, reap = bit(event), bit(t['Reap'][now])
        assert not (rx and irq) and (not reap or irq)
        taken = 0
        if reap:
            taken = received - retired
            assert taken > 0
            retired += taken
            first, irq = None, False
            drains += 1
        if rx:
            if first is None:
                first = now
            received += 1
        batch = received - retired
        age = None if first is None else now - first
        assert (batch == 0) == (age is None) and 0 <= batch <= 4
        if irq:
            decision = 'held'
        elif not batch:
            decision = 'idle'
        elif batch >= 4 or age >= 10:
            decision = 'count' if batch >= 4 else 'timer'
            irq = True
            notices += 1
        else:
            decision = 'wait'
        assert notices - drains == int(irq)
        assert int(t['Batch'][now]) == batch and int(t['Taken'][now]) == taken
        assert t['Age'][now] == ('_' if age is None else str(age))
        assert t['Decision'][now] == decision and bit(t['IRQ'][now]) == irq
    assert received == retired > 0 and notices == drains > 0 and first is None and not irq


lesson('firmware/coalescing', 484, 'RX coalescing: four frames or ten microseconds',
       'Find the first interrupt for a burst and for a lone frame. Measure delay from the oldest completion, not from the last arrival.',
       'RX IRQ interrupt moderation coalescing ethtool batch latency timer threshold completion',
       'An empty receive queue uses fixed limits of four frames OR 10 µs from the first unserved completion. One completion at most per step. This model holds IRQ until the driver drains the batch, with no arrivals while asserted. A simultaneous count and timeout produces one notice labeled count. No adaptive moderation.',
       ('Linux v6.12 · ethtool_coalesce, include/uapi/linux/ethtool.h lines 448–455',
        'https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/ethtool.h#L448-L455'),
       [('RX done',  '1 1 1 1 0 0 1 0 0 0 0 0 0 0 0 0 0 0', 'Each sampled one adds a completed receive frame, including adjacent ones.'),
        ('Reap',     '0 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 1', 'Driver action that retires all notified frames and acknowledges the request.'),
        ('Batch',    '=1 2 3 4 . 0 1 . . . . . . . . . . 0', 'Unreaped frame count after this step. Raising IRQ does not retire frames.'),
        ('Age',      '=0 1 2 3 4 _ 0 1 2 3 4 5 6 7 8 9 10 _', 'Elapsed microseconds since the oldest queued completion, even while IRQ is high. An x means empty.'),
        ('Decision', 'wait . . count held idle wait . . . . . . . . . timer idle', 'Model annotation: wait below both limits, count or timer on notification, held for an outstanding IRQ, idle when empty.'),
        ('IRQ',      '0 0 0 1 1 0 0 0 0 0 0 0 0 0 0 0 1 0', 'Level request to the driver. Count low-to-high transitions, not every high sample.'),
        ('Taken',    '=0 . . . . 4 0 . . . . . . . . . . 1', 'Number of frames retired by this step’s driver action, not a cumulative count.')],
       [(3, 'Start at age zero', 'The completion at 0 starts the interval. Three frames have arrived by 2, but only 2 µs have elapsed. Later arrivals increase Batch without moving the start time.', 'RX done,Batch,Age,Decision'),
        (6, 'Reach four before the deadline', 'The fourth frame at 3 raises IRQ at age 3. The high sample at 4 is the same request. At 5 the driver reaps four frames and clears the request, leaving no running batch.', 'Batch,Age,Decision,IRQ,Reap,Taken'),
        (16, 'Time a single frame', 'The next frame arrives at 6 and starts a fresh interval. At 15 its age is 15 − 6 = 9 µs. Ten displayed samples from 6 through 15 still span only nine intervals.', 'RX done,Batch,Age,Decision,IRQ'),
        (18, 'Notify without a fourth frame', 'At 16 age reaches 10, so the timer raises IRQ for just one frame. Reaping at 17 retires it. Five completions took two interrupts; the lone frame waited 10 µs for notification and another 1 µs for service.', 'Age,Decision,IRQ,Reap,Taken')],
       ('If another frame completes at 14 in the second batch, when does IRQ first rise for that batch?',
        [('14 µs', 'That brings Batch to two, below four, at an age of only eight.'),
         ('16 µs', 'The oldest frame still dates from 6. At 16 the timer wins with two queued frames.'),
         ('24 µs', 'That would restart the timer at 14. This interval is anchored to the first frame.')], 1),
       ('A fresh queue gets frames at 20, 23, 27 and 30 µs. When is the interrupt, and what is the mean wait to notification?',
        'At 30 µs both limits are met. There is one count-labeled notification for four frames. Their waits are 10, 7, 3 and 0 µs, so the mean is 20 / 4 = 5 µs. Driver service time is separate.'),
       batch_notifications, ('IRQ', 15, '1'), unit='step',
       timing='One step is 1 µs. Apply the completion or drain at the labeled instant, then evaluate both limits and show the resulting IRQ.')


def observers(t):
    finished = found = accepted = entered = None
    next_poll = 0
    for now, pulse in enumerate(t['Finish']):
        if bit(pulse):
            assert finished is None
            finished = now
        done = finished is not None
        read = found is None and now == next_poll
        value = '_'
        if read:
            value = str(int(done))
            if done:
                found = now
            else:
                next_poll += 4
        accept = done and not bit(t['CPU mask'][now]) and accepted is None
        if accept:
            accepted = now
        entry = accepted is not None and now == accepted + 2
        if entry:
            assert entered is None
            entered = now
        assert bit(t['DONE'][now]) == done and bit(t['IRQ'][now]) == done
        assert bit(t['Poll'][now]) == read and t['Value'][now] == value
        assert bit(t['Accept'][now]) == accept and bit(t['Entry'][now]) == entry
    assert None not in (finished, found, accepted, entered)
    assert 0 <= found - finished < 4 and finished <= accepted and entered - accepted == 2


lesson('firmware/polling', 748, 'DMA completion: first poll versus handler entry',
       'Measure two software response times from the same DMA finish. Separate the poll interval, CPU masking and interrupt entry cost.',
       'DMA DONE firmware polling versus interrupt IRQ ISR latency handler entry mask observation status',
       'Two alternative drivers observe the same successful transfer, initially in progress. DONE stays set; reads do not clear it. One driver polls every four steps from 0 until success. The other enables only transfer completion. Its first unmasked IRQ is accepted once, with entry two steps later. These are illustrative delays, not device guarantees. No acknowledgment is shown.',
       ('OpenTitan DMA Programmer’s Guide · Initiate a Memory transfer and Interrupt Handling',
        'https://opentitan.org/book/hw/ip/dma/doc/programmers_guide.html#initiate-a-memory-transfer'),
       [('Finish',   '0 0 0 0 0 1 0 0 0 0 0 0', 'One hardware event: the entire DMA transfer finishes. Both runs use this same instant.'),
        ('DONE',     '0 0 0 0 0 1 1 1 1 1 1 1', 'Sticky transfer-complete status, initially clear and visible to either driver.'),
        ('Poll',     '1 0 0 0 1 0 0 0 1 0 0 0', 'A completed status read in the polling run, not a request still in flight.'),
        ('Value',    '=0 _ _ _ 0 _ _ _ 1 _ _ _', 'DONE returned to the polling driver. An x means no read, not a returned zero.'),
        ('CPU mask', '0 0 0 1 1 1 1 1 1 0 0 0', 'One blocks acceptance in the interrupt run. It does not pause DMA or suppress its request.'),
        ('IRQ',      '0 0 0 0 0 1 1 1 1 1 1 1', 'Enabled device request in the interrupt run, held until software clears the cause.'),
        ('Accept',   '0 0 0 0 0 0 0 0 0 1 0 0', 'CPU starts dispatch once. Further acceptance is inhibited during entry.'),
        ('Entry',    '0 0 0 0 0 0 0 0 0 0 0 1', 'First instruction of the interrupt service routine, not completion of that routine or a status read.')],
       [(5, 'Place the reads on a grid', 'The polling driver reads 0 at steps 0 and 4. Its next opportunity is 8. The other CPU starts masking at 3; neither choice changes when the hardware finishes.', 'Finish,DONE,Poll,Value,CPU mask'),
        (8, 'Start both stopwatches at 5', 'Finish sets DONE at 5. The interrupt run asserts IRQ immediately, but CPU mask is high. There is no polling read at 5 either. Hardware completion is earlier than either software response.', 'Finish,DONE,Poll,CPU mask,IRQ,Accept'),
        (9, 'Observe DONE on the third read', 'The read at 8 returns 1, so polling latency is 8 − 5 = 3 steps. This driver stops polling. Its read cannot acknowledge the interrupt in the alternative run.', 'Poll,Value,DONE,CPU mask,IRQ'),
        (12, 'Account for entry separately', 'The first unmasked sample at 9 starts dispatch. The handler enters at 11: four steps masked after completion plus two for entry, six in all. IRQ is still high because entry is not a device acknowledgment.', 'CPU mask,IRQ,Accept,Entry,DONE')],
       ('With the same finish and polling schedule, suppose the mask instead drops at 6. Which response comes first?',
        [('Polling at 8', 'The read is still at 8, but the shorter mask brings handler entry forward to the same step.'),
         ('Handler at 6', 'The CPU accepts at 6. Two more steps are needed before the first handler instruction.'),
         ('Tie at 8', 'Acceptance at 6 plus two steps gives entry at 8, matching the first read of 1.')], 2),
       ('Now let DONE rise at 7, poll every six steps starting at 0 and leave the CPU unmasked. How many reads occur, and which path responds sooner?',
        'The reads at 0 and 6 return 0; the third at 12 returns 1, five steps after DONE. Acceptance at 7 gives handler entry at 9, a two-step delay. Entry is three steps earlier, but this does not compare the time to finish the handlers’ work.'),
       observers, ('Entry', 10, '1'), unit='step',
       timing='At each equally spaced sample, apply Finish and the mask, then sample status and IRQ. A read returns immediately; entry occurs two steps after acceptance.')
