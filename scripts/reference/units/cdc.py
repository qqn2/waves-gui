"""Worked digital CDC traces. Stimuli and observations are separate in each replay."""
from kit import lesson


def rise(t, clk, i, first, period):
    old = t[clk][i - 1] if i else '0'
    now = t[clk][i]
    assert now in ('0', '1')
    edge = old == '0' and now == '1'
    assert edge == (i >= first and (i - first) % period == 0), (clk, i)
    return edge


def check(t, i, **outputs):
    for lane, value in outputs.items():
        assert t[lane][i] == str(value), (lane, i, t[lane][i], value)


def level(t):
    # The latency calculation in this walkthrough uses these source transitions.
    assert [i for i, bit in enumerate(t['async_en']) if i and bit != t['async_en'][i - 1]] == [2, 12]
    first = second = prior = 0
    changes = delivered = 0
    for i, raw in enumerate(t['async_en']):
        en = int(raw)
        assert en in (0, 1)
        changes += en != prior
        if rise(t, 'dst_clk', i, 1, 4):
            assert en == prior  # No input transition on a sampling boundary.
            delivered += first != second
            first, second = prior, first
        check(t, i, sync1=first, sync2=second)
        prior = en
    assert changes == delivered == 2 and first == second == prior == 0


lesson('cdc/level', 55, 'CDC: when does a two-flop level arrive?',
       'Time both edges of an enable. The same two flops take different amounts of elapsed time to pass the high and the low.',
       'clock domain crossing single bit synchronizer phase latency metastability 2ff',
       'The enable and both flops start low. The enable is stable around every destination rise. The first flop gives a possible metastable state time to settle before the second samples it; this digital example cannot predict resolution or guarantee latency.',
       ('FPGA Design Elements · CDC Bit Synchronizer · Single-Bit Synchronization Only',
        'https://fpgacpu.ca/fpga/CDC_Bit_Synchronizer.html'),
       [('dst_clk',  '0 1 . 0 . 1 . 0 . 1 . 0 . 1 . 0 . 1', 'Destination clock. Rises at steps 1, 5, 9, 13 and 17 clock both flops together.'),
        ('async_en', '0 . 1 . . . . . . . . . 0 . . . . .', 'Enable from another domain. Its current level, not the number of changes, is the information to transfer.'),
        ('sync1',    '0 . . . . 1 . . . . . . . 0 . . . .', 'First destination flop. It samples async_en and feeds only sync2.'),
        ('sync2',    '0 . . . . . . . . 1 . . . . . . . 0', 'Second destination flop. Local logic uses this copy of the previous sync1 sample.')],
       [(5, 'Start just after a sample', 'The rise at step 1 samples a low. The enable rises at 2, one step too late for that sample. Neither flop changes at the falling clock edge at 3.', 'dst_clk,async_en,sync1'),
        (9, 'Fill the first flop', 'At step 5, sync1 captures 1. The same edge clocks sync2, but its input just before the edge was 0. There is no path through both flops on one rise.', 'dst_clk,async_en,sync1,sync2'),
        (13, 'Use the second copy', 'At 9 the stored 1 reaches sync2. That took three steps waiting for the first sample plus four steps for the next rise. The source withdraws the enable at 12; the destination still sees high.', 'async_en,sync1,sync2'),
        (18, 'Compare the return trip', 'The low arrives just one step before the rise at 13. It reaches sync1 at 13 and sync2 at 17. That is five steps instead of seven, with exactly the same two sampling stages.', 'dst_clk,async_en,sync1,sync2')],
       ('What is (sync1, sync2) just after the rise at step 13?',
        [('(0, 0)', 'The low cannot pass both flops at 13. The second flop still samples the high stored at 9.'),
         ('(0, 1)', 'The first input is low, but the second input is the old high from sync1.'),
         ('(1, 1)', 'The step 12 change precedes this sample. The first flop already captures low at 13.')], 1),
       ('Move the enable rise to step 6 and its fall to 16. Continue the same clock. When is sync2 high, and which rise first lets a local register sample that high?',
        'The first flop samples high at 9 and low at 17. The second goes high at 13 and low at 21. A local register first samples the high at 17, not at the edge that produces it.'),
       level, ('sync2', 5, '1'), unit='step',
       timing='Each step shows settled levels. A left-edge clock rise samples the values just before it.')


def toggle(t):
    src = q1 = q2 = history = 0
    sent = received = 0
    for i, send in enumerate(t['send']):
        s = rise(t, 'src_clk', i, 1, 2)
        d = rise(t, 'dst_clk', i, 2, 3)
        before = t['send'][i - 1] if i else send
        assert send in ('0', '1') and (send == before or s)
        fire = s and before == '1'
        assert not (fire and d)
        if fire:
            assert sent == received and q2 == history
            src ^= 1
            sent += 1
        if d:
            q1, q2, history = src, q1, q2
            received += q2 ^ history  # Count destination intervals, not grid cells.
        assert 0 <= sent - received <= 1 and src == sent % 2
        check(t, i, src_tog=src, sync1=q1, sync2=q2, prev=history, event=q2 ^ history)
    assert sent == received == 2 and src == q1 == q2 == history == 0


lesson('cdc/toggle', 60, 'CDC: recover both edges of a toggle',
       'Turn two source events into opposite bit transitions, then recover a full destination cycle from each transition with XOR.',
       'clock domain crossing toggle pulse synchronizer parity edge detector XOR rising falling',
       'All registers start at 0. The first send is already high. Here the source waits long enough for each output pulse to finish before sending again. There is no acknowledgement: two flips between samples could cancel. This clean digital trace models neither metastability nor independent resets.',
       ('OpenTitan · prim_pulse_sync.sv · source level and destination edge detection',
        'https://github.com/lowRISC/opentitan/blob/master/hw/ip/prim/rtl/prim_pulse_sync.sv'),
       [('src_clk', '0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1', 'Source clock, rising on odd steps. Each rise with send already high inverts src_tog.'),
        ('send',    '1 0 . . . . . 1 . 0 . . . . . . . .', 'One source cycle per event. High before rises 1 and 9, then low just after each of those rises.'),
        ('src_tog', '0 1 . . . . . . . 0 . . . . . . . .', 'Registered parity of the events sent so far. It holds its new state between events.'),
        ('dst_clk', '0 . 1 0 . 1 0 . 1 0 . 1 0 . 1 0 . 1', 'Destination clock. Rises at 2, 5, 8, 11, 14 and 17. No toggle changes on those boundaries.'),
        ('sync1',   '0 . 1 . . . . . . . . 0 . . . . . .', 'First destination sample of src_tog. Only sync2 uses this stage.'),
        ('sync2',   '0 . . . . 1 . . . . . . . . 0 . . .', 'Second destination sample. Both changes carry information.'),
        ('prev',    '0 . . . . . . . 1 . . . . . . . . 0', 'Local history flop holding the previous value of sync2, not an extra crossing input.'),
        ('event',   '0 . . . . 1 . . 0 . . . . . 1 . . 0', 'Combinational sync2 XOR prev. A high interval enables one destination action at its closing rise.')],
       [(5, 'Store the first event as 1', 'The source samples send high at 1. Even after send drops, src_tog stays at 1. At 2, sync1 captures that state while sync2 still holds 0.', 'src_clk,send,src_tog,dst_clk,sync1,sync2'),
        (9, 'Detect the rising transition', 'At 5 the pair (sync2, prev) becomes (1, 0). XOR stays high until the rise at 8 copies 1 into prev. A receiver sampling event at 8 therefore acts once.', 'dst_clk,sync2,prev,event'),
        (14, 'Send the second event as 0', 'The source asserts send after 7 and samples it at 9. This time src_tog goes low. At 11, sync1 sees 0 but sync2 and prev still agree at 1.', 'src_clk,send,src_tog,dst_clk,sync1,sync2,prev'),
        (18, 'Count the falling transition too', 'At 14 the pair becomes (0, 1), so XOR is high again. At 17 prev catches up and the pulse ends. A rising-only detector on sync2 would have counted just one of the two sends.', 'dst_clk,sync2,prev,event')],
       ('Which destination rises can a local register use to count the two high event intervals?',
        [('8 and 17', 'Each closing rise sees event high just before prev catches up.'),
         ('5 and 14', 'These rises create the high intervals. The old XOR is still low at each sample.'),
         ('2 and 11', 'Those are first-stage captures. The two inputs to the detector still agree.')], 0),
       ('Delay the second send so the source samples it at 13 instead of 9. Continue both clocks. When does the destination report and consume that event?',
        'The falling toggle reaches sync1 at 14 and sync2 at 17. With prev still 1, event is high from 17 up to 20. The rise at 20 consumes it and copies 0 into prev.'),
       toggle, ('event', 14, '0'), unit='step',
       timing='Rises sample old levels. Steps show updated flops and XOR; send changes after source rises.')


def handshake(t):
    req = r1 = r2 = ack = a1 = a2 = 0
    launched = serviced = retired = 0
    pending = False
    for i, edge in enumerate(t['edge']):
        offer = int(t['offer'][i])
        assert edge in ('S', 'D') and offer in (0, 1)
        assert not pending or offer
        admit = act = 0
        if edge == 'S':
            admit = int(offer and not req and not a2)
            if admit:
                assert launched == serviced == retired and not ack
                launched += 1
                req = 1
            elif req and a2:
                assert launched == serviced
                req = 0
            pending = bool(offer and not admit)
            a1, a2 = ack, a1
        else:
            act = int(r2 and not ack)
            if act:
                assert req and launched == serviced + 1
                serviced += 1
            if ack and not r2:
                assert not req
                retired += 1
            ack, r2, r1 = r2, r1, req
        assert retired <= serviced <= launched <= retired + 1
        check(t, i, admit=admit, ready=int(not req and not a2), req=req, req1=r1,
              req2=r2, act=act, ack=ack, ack1=a1, ack2=a2)
    assert launched == 2 and serviced == retired == 1 and not pending
    assert req and not (r1 or r2 or ack or a1 or a2)


lesson('cdc/handshake', 62, 'CDC: finish a four-phase request and acknowledge',
       'Trace one destination action and decide when a waiting source can reuse the request line after the acknowledgement returns low.',
       'clock domain crossing req ack four phase return to zero RZ backpressure ready',
       'One request may be outstanding. All flops start low, so the source is ready. Two flops cross each way. The destination always accepts a new synchronized request on its next rise. This is an event handshake without a payload; the edge order illustrates clean samples, not physical latency bounds.',
       ('OpenTitan · prim_sync_reqack.sv · gen_rz_hs_protocol (return to zero)',
        'https://github.com/lowRISC/opentitan/blob/master/hw/ip/prim/rtl/prim_sync_reqack.sv'),
       [('edge',  'D S D D S D S D S S D S D D S S D S', 'Chronological rising edges: S clocks the source and D clocks the destination. Adjacent positions need not be equally spaced.'),
        ('offer', '0 1 0 . . . . . 1 . . . . . . . . .', 'Input level just before the indicated edge. Only S samples it. A waiting producer holds it until admitted.'),
        ('admit', '0 1 0 . . . . . . . . . . . . . . 1', 'Source acceptance marker for this position only. Requires S with offer and pre-edge ready high.'),
        ('ready', '1 0 . . . . . . . . . . . . . 1 . 0', 'Source permission after this edge: both its req and its synchronized ack2 must be low.'),
        ('req',   '0 1 . . . . . . . 0 . . . . . . . 1', 'Source request register. Set on admission; cleared by an S edge that sees ack2 high.'),
        ('req1',  '0 . 1 . . . . . . . 0 . . . . . . .', 'First destination sample of req. It feeds only req2.'),
        ('req2',  '0 . . 1 . . . . . . . . 0 . . . . .', 'Second destination sample. The destination controller reads its pre-edge value.'),
        ('act',   '0 . . . . 1 0 . . . . . . . . . . .', 'Destination action marker on a D edge with old req2 high and old ack low. Not a held wire.'),
        ('ack',   '0 . . . . 1 . . . . . . . 0 . . . .', 'Destination acknowledgement register. It rises with the action and stays high until a D edge sees req2 low.'),
        ('ack1',  '0 . . . . . 1 . . . . . . . 0 . . .', 'First source sample of ack. It feeds only ack2.'),
        ('ack2',  '0 . . . . . . . 1 . . . . . . 0 . .', 'Second source sample of ack. A high allows the request to drop, not a new one to start.')],
       [(2, 'Admit the first offer', 'The initial D edge leaves ready high. At position 1 the S edge sees offer and ready high together. It raises req. The low ready shown there is the result of accepting, not a reason to reject the offer.', 'edge,offer,ready,admit,req'),
        (6, 'Complete the forward path', 'D edges 2 and 3 put the high in req1 and then req2. The controller still saw the previous low at 3. At 5 it sees req2 high with ack low, acts once and raises ack.', 'edge,req,req1,req2,act,ack'),
        (10, 'Return the acknowledgement', 'At 6 and 8, S clocks the high through ack1 and ack2. D at 7 cannot repeat the action because ack is already high. S at 9 sees the returned high and drops req, leaving the new offer waiting.', 'edge,offer,ack,ack1,ack2,req,act'),
        (14, 'Return both wires to zero', 'The low request reaches req1 at 10 and req2 at 12. At 13 the destination can finally drop ack. The source still sees ack2 high, so the idle-looking req line is not yet reusable.', 'edge,req,req1,req2,ack,ack2,ready'),
        (18, 'Admit only after the low returns', 'At 14 the low reaches ack1; at 15 it reaches ack2. That makes ready high after 15. Position 16 is a D edge, so the held offer enters only at S position 17. The second request is now in flight.', 'edge,offer,ack1,ack2,ready,admit,req')],
       ('Which source edge admits the second offer?',
        [('9', 'The source drops req here, but ack2 is high. The first exchange is still returning to zero.'),
         ('15', 'This edge produces ready high. It samples the old low permission.'),
         ('17', 'This is the next S edge with both offer and ready already high.')], 2),
       ('Suppose the destination waits until D position 7 to act instead of 5. With the same edge order, can the source admit the next offer at 17?',
        'No. The high acknowledgement reaches ack1 at 8 and ack2 at 9. The request falls at 11, then req1 and req2 fall at 12 and 13. D at 16 drops ack. S at 17 only gets that low into ack1; ack2 is still high.'),
       handshake, ('act', 7, '1'), unit='position',
       timing='One rise per position. Offer is sampled before it; admit and act mark that edge. State is post-edge.')


def gray(n):
    return n ^ (n >> 1)


def decode3(g):
    return g ^ (g >> 1) ^ (g >> 2)


def bits(n):
    return f'{n:03b}'


def gray_counter(t):
    count = 5
    encoded = first = second = gray(count)
    launches = sampled = visible = 0
    skipped = wrapped = False
    for i in range(len(t['src_clk'])):
        s = rise(t, 'src_clk', i, 1, 2)
        d = rise(t, 'dst_clk', i, 2, 4)
        assert not (s and d)
        if s:
            count = (count + 1) % 8
            launches += 1
            wrapped |= count == 0
            new = gray(count)
            assert (encoded ^ new).bit_count() == 1
            encoded = new
        if d:
            skipped |= sampled - visible > 1 and (second ^ first).bit_count() > 1
            sampled, visible = launches, sampled
            first, second = encoded, first
        assert decode3(second) == (5 + visible) % 8
        check(t, i, src_bin=bits(count), src_gray=bits(encoded), gray1=bits(first),
              gray2=bits(second), dst_count=decode3(second))
    assert skipped and wrapped and launches == 8 and count == 5
    assert visible < sampled < launches


lesson('cdc/gray-counter', 67, 'CDC: why a Gray counter can skip a count',
       'Follow a three-bit counter through wrap and distinguish one-bit source transitions from the larger jumps a slower observer can see.',
       'clock domain crossing Gray code binary reflected counter wrap XOR bus skew synchronizer',
       'The source and both sample banks start at count 5 (Gray 111). The registered source advances by one modulo 8 per rise. Assume constrained bit delays and skew so successive transitions do not overlap at the sampler. This digital view omits metastability and decode transients.',
       ('dpretet/async_fifo · wptr_full.v · GRAYSTYLE2 pointer registers and binary-to-Gray conversion',
        'https://github.com/dpretet/async_fifo/blob/master/rtl/wptr_full.v'),
       [('src_clk',   '0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1', 'Counter clock. Each odd-numbered step launches the next count.'),
        ('src_bin',   '101 110 . 111 . 000 . 001 . 010 . 011 . 100 . 101', 'Three-bit local binary register. It does not cross the boundary.'),
        ('src_gray',  '111 101 . 100 . 000 . 001 . 011 . 010 . 110 . 111', 'Registered crossing word. Both source registers use the same next count b; Gray is b XOR (b shifted right by one).'),
        ('dst_clk',   '0 . 1 . 0 . 1 . 0 . 1 . 0 . 1 .', 'Slower clock. Its rising edges are steps 2, 6, 10 and 14.'),
        ('gray1',     '111 . 101 . . . 000 . . . 011 . . . 110 .', 'First bank of destination flops, one per incoming Gray bit. Only the second bank uses these samples.'),
        ('gray2',     '111 . . . . . 101 . . . 000 . . . 011 .', 'Second bank, one destination period behind gray1. Successive visible words need not be adjacent codes.'),
        ('dst_count', '=5 . . . . . 6 . . . 0 . . . 2 .', 'Decimal annotation decoded only from gray2. From the most significant bit down, each binary bit is the running XOR of the Gray bits.')],
       [(3, 'Register the code for 6', 'At 1 the binary count becomes 110. XOR with 011 gives Gray 101, one bit away from 111. The rise at 2 samples 101 into gray1, but gray2 still represents 5.', 'src_clk,src_bin,src_gray,dst_clk,gray1,gray2'),
        (7, 'Skip 7 at the sampler', 'The source visits 7 at step 3 and wraps to 0 at 5. Gray goes 101 → 100 → 000, one bit per launch even across wrap. No destination rise samples 100. At 6, gray1 gets 000 while gray2 reports 6.', 'src_bin,src_gray,dst_clk,gray1,gray2,dst_count'),
        (11, 'Decode the jump from 6 to 0', 'At 10, gray2 changes from 101 to 000. Two bits differ because the receiver is comparing samples two source increments apart. The one-bit rule applies to adjacent source launches, not these observations.', 'dst_clk,gray1,gray2,dst_count'),
        (16, 'Separate an observation from a count of events', 'At 14, gray2 gets 011 from the sample at 10. Its running XOR is 010, or 2. Meanwhile gray1 holds the code for 4. The observer sees progress, not a separate notification for every increment.', 'src_bin,gray1,gray2,dst_count')],
       ('Which decimal count is visible just after the destination rise at 10?',
        [('2', 'The new first-stage code 011 represents 2. The second stage has not captured it yet.'),
         ('0', 'The second bank takes 000, sampled at 6 after the wrap.'),
         ('7', 'The source did visit 7, but its code 100 was gone before the rise at 6.')], 1),
       ('Stop the source after step 15 and keep the destination running. What does dst_count show after rises 18 and 22?',
        'At 18, gray2 receives 110 from step 14 and decodes to 4. At the same time gray1 samples the stopped source, 111. At 22 that code reaches gray2 and decodes to 5.'),
       gray_counter, ('gray2', 10, '100'), unit='step',
       timing='A rise at the left samples old state. Steps show updated registers and the settled second-stage decode.')


def fifo_pointers(t):
    mem = [None] * 4
    written, returned = [], []
    wb = rb = wg = first = second = 0
    empty, data = 1, '_'
    waited_with_data = False
    for i, word in enumerate(t['write']):
        rd = rise(t, 'rd_clk', i, 1, 2)
        take = 0
        if word != '_':
            assert not rd and len(word) == 2 and 0 <= int(word, 16) <= 255
            assert len(written) - len(returned) < len(mem)
            mem[wb % 4] = word
            written.append(word)
            wb = (wb + 1) % 8
            assert (wg ^ gray(wb)).bit_count() == 1
            wg = gray(wb)
        if rd:
            take = 1 - empty  # The consumer always wants a word.
            if take:
                assert len(returned) < len(written)
                data = mem[rb % 4]
                assert data == written[len(returned)]
                returned.append(data)
                rb = (rb + 1) % 8
            elif returned and len(returned) < len(written):
                waited_with_data = True
            # Candidate read pointer versus PRE-edge synchronized write pointer.
            empty = int(gray(rb) == second)
            first, second = wg, first
        assert 0 <= len(written) - len(returned) <= 4
        assert empty or len(written) > len(returned)
        assert len(returned) <= decode3(second) <= len(written)  # No wrap in this burst.
        check(t, i, wbin=wb, wgray=bits(wg), wg1=bits(first), wg2=bits(second),
              seen_w=decode3(second), rbin=rb, empty=empty, take=take, rdata=data)
    assert waited_with_data and written == returned and len(returned) == 3
    assert empty and rb == wb == decode3(second) and first == second == wg


lesson('cdc/fifo-pointers', 71, 'CDC: when can an asynchronous FIFO read?',
       'Trace three bytes through a dual-clock FIFO and explain why the reader waits one more edge even with a byte already stored.',
       'clock domain crossing async FIFO synchronized Gray write pointer conservative pessimistic registered empty flag read latency',
       'Four dual-port RAM slots, three-bit pointers (two address bits plus wrap), initially empty with zero pointers and sync stages. The consumer always wants data. Only accepted writes are shown; full and the return path are outside this burst. Assume clean samples and constrained Gray paths, not a hardware timing guarantee.',
       ('dpretet/async_fifo · rptr_empty.v · rbinnext, rgraynext and registered rempty',
        'https://github.com/dpretet/async_fifo/blob/master/rtl/rptr_empty.v'),
       [('write',  '_ . A5 _ 3C _ . . 7E _ . . . . . . . .', 'Hex byte stored at an accepted write-clock rise. An x means no write at this step. Idle writer edges are omitted.'),
        ('wbin',   '=0 . 1 . 2 . . . 3 . . . . . . . . .', 'Decimal next-write pointer after each store. Its old low two bits select the slot being written.'),
        ('wgray',  '000 . 001 . 011 . . . 010 . . . . . . . . .', 'Registered Gray version of wbin crossing to the reader. Data stays in the RAM.'),
        ('rd_clk', '0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1', 'Read clock. Odd steps clock both synchronizer banks, the empty flag and the read port.'),
        ('wg1',    '000 . . 001 . 011 . . . 010 . . . . . . . .', 'First reader-side samples of the write pointer. Not used for empty or read permission.'),
        ('wg2',    '000 . . . . 001 . 011 . . . 010 . . . . . .', 'Second bank in the read domain. Its pre-edge value participates in the registered empty comparison.'),
        ('seen_w', '=0 . . . . 1 . 2 . . . 3 . . . . . .', 'Decimal decode of wg2 for inspection only. This is a delayed pointer, not the number of bytes available.'),
        ('rbin',   '=0 . . . . . . . . 1 . 2 . . . 3 . .', 'Decimal next-read pointer. On a take, read the old slot and advance by one.'),
        ('empty',  '1 . . . . . . 0 . . . 1 . 0 . 1 . .', 'Reader flag after each rise. It registers whether Gray(next rbin) equals old wg2. High blocks the following read.'),
        ('take',   '0 . . . . . . . . 1 0 1 0 . . 1 0 .', 'Acceptance marker for a read rise with empty already low. It is not a continuous enable wire.'),
        ('rdata',  '_ . . . . . . . . A5 . 3C . . . 7E . .', 'Registered hex byte read from RAM on take. An x means no prior read. A held byte is not another transfer.')],
       [(5, 'Write into slots 0 and 1', 'The writes at 2 and 4 store A5 and 3C. The next-write pointer advances to 1 then 2, encoded as 001 then 011. At 3 only wg1 has seen the first advance. The reader cannot use that first sample.', 'write,wbin,wgray,rd_clk,wg1,wg2,empty'),
        (8, 'Wait for the flag register', 'At 5, wg2 becomes 001, but empty compares the unchanged read pointer 000 with the old wg2 of 000. At 7 the comparison finally sees 001 and clears empty. Neither edge began with permission to read.', 'rd_clk,wg2,seen_w,rbin,empty,take'),
        (10, 'Read the oldest byte', 'At 8, 7E enters slot 2. The writer advances to 3, Gray 011 XOR 001 = 010. At 9 the reader sees empty low and takes A5 from slot 0. Its next pointer is 1, still short of the two writes already visible.', 'write,wgray,wg1,seen_w,rbin,take,rdata'),
        (12, 'Consume the last known byte', 'The rise at 11 takes 3C. The next read pointer is 2, Gray 011, equal to the pre-edge wg2. That sets empty even as wg2 updates to 010, advertising write pointer 3. The byte 7E is already in RAM.', 'rd_clk,wg2,seen_w,rbin,empty,take,rdata'),
        (15, 'Keep the read pointer still', 'At 13 the old empty blocks a take. With no advance, the comparison is now 011 versus 010. Empty clears, rbin stays at 2 and rdata holds 3C. The conservative flag cost a read opportunity, not a byte.', 'rd_clk,wg2,rbin,empty,take,rdata'),
        (18, 'Read slot 2 exactly once', 'At 15 the reader has permission to take 7E. The next pointer 3 matches the synchronized writer, so empty goes high after the transfer. The rise at 17 leaves the byte on display without consuming it again.', 'rd_clk,seen_w,rbin,empty,take,rdata')],
       ('Which read rise first returns 7E from slot 2?',
        [('15', 'The flag clears at 13. The next rise samples permission and reads slot 2.'),
         ('11', 'The third write becomes visible in wg2 here, but the accepted read still uses slot 1.'),
         ('13', 'The comparison notices the third write here. The pre-edge flag still blocks this read.')], 0),
       ('Move the 7E write from step 8 to 6. Which comparison changes at 11, and when can the reader take 7E?',
        'Gray 010 now enters wg1 at 7 and wg2 at 9. At 11 the candidate read pointer 011 differs from the old wg2 of 010, so empty stays low. The reader takes 7E at 13 instead of 15.'),
       fifo_pointers, ('empty', 11, '0'), unit='step',
       timing='Write and take mark edges. Read rises use old flags and samples; pointers, flag and data are post-edge.')
