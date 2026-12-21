from kit import lesson


def clock(width):
    return ('clk', ' '.join(['P'] * width), 'Common rising-edge clock. C0 is the first column.')


def samples(t, lane):
    assert t['clk'] == ['P'] * len(t[lane])
    return enumerate(t[lane])


def bit(value):
    return '1' if value else '0'


def show_ahead(t):
    fifo = []
    written, read, delivered = [], [], []
    response = None
    for i, wr in samples(t, 'wr'):
        word, pop = t['din'][i], t['pop'][i] == '1'
        assert t['space'][i] == bit(len(fifo) < 2)
        assert t['valid'][i] == bit(fifo)
        assert t['dout'][i] == (fifo[0] if fifo else '_')
        # Consume the previous read before capturing this edge's popped word.
        assert t['rsp_valid'][i] == bit(response is not None)
        assert t['rsp_data'][i] == (response if response is not None else '_')
        if response is not None:
            delivered.append(response)
        assert (wr == '1') == (word != '_')
        assert not pop or fifo
        assert wr == '0' or len(fifo) < 2
        response = fifo.pop(0) if pop else None
        if pop:
            read.append(response)
        if wr == '1':
            written.append(word)
            fifo.append(word)
        assert t['used'][i] == str(len(fifo))
        assert written == read + fifo
    assert written and written == read == delivered and not fifo and response is None


lesson('logic/show-ahead', 86, 'FIFO reads: show-ahead vs. registered response',
       'Compare the word visible before a pop with the word returned one cycle after a read, even when storage is empty.',
       'first word fall through FWFT peek pop read enable synchronous FIFO empty registered read response latency',
       'Compare two read interfaces with identical writes and pops. Each FIFO starts empty with two slots and no bypass. A write needs pre-edge space; a pop needs a stored word. Show-ahead exposes the head before the pop. In the registered model here, each pop returns its word one cycle later. The receiver always consumes that response. An x marks inactive data.',
       ('Amaranth 0.5.5 · SyncFIFO: r_data, r_rdy and r_en (show-ahead interface)',
        'https://amaranth-lang.org/docs/amaranth/v0.5.5/stdlib/fifo.html#amaranth.lib.fifo.SyncFIFO'),
       [clock(10),
        ('wr',    '0 1 0 0 0 1 1 0 0 0', 'Write strobe. Each high sample stores one din word.'),
        ('din',   '_ A5 _ _ _ B6 D2 _ _ _', 'Input word sampled with wr, in hexadecimal.'),
        ('space', '1 1 1 1 1 1 1 0 1 1', 'At least one slot is free before the edge.'),
        ('valid', '0 0 1 1 1 0 1 1 1 0', 'A stored head is available now, independently of pop.'),
        ('dout',  '_ _ A5 . . _ B6 . D2 _', 'Current head, not a delayed response to the read strobe.'),
        ('pop',   '0 0 0 0 1 0 0 1 1 0', 'Remove the oldest word now. This takes the show-ahead word or issues a read in the registered design.'),
        ('rsp_valid', '0 0 0 0 0 1 0 0 1 1', 'The registered receiver takes one response on each high sample, regardless of the current pop.'),
        ('rsp_data',  '_ _ _ _ _ A5 _ _ B6 D2', 'Registered response to the preceding edge’s pop, meaningful only with rsp_valid.'),
        ('used',  '0 1 . . 0 1 2 1 0 .', 'Stored words after this edge in either FIFO. A pending response does not occupy a FIFO slot.')],
       [(2, 'Write into an empty queue', 'C1 samples A5 with wr and space high. Neither design can pop A5 on its write edge. The write alone does not request a registered response.', 'wr,din,space,valid,pop,rsp_valid,used'),
        (5, 'See A5 before requesting it', 'A5 is visible on dout at C2, C3 and C4. Only C4 has pop high. The show-ahead receiver takes A5 then, while the registered design captures A5 for the next edge. Both queues are now empty.', 'valid,dout,pop,rsp_valid,used'),
        (6, 'Receive A5 from an empty FIFO', 'C5 starts with no stored head, so valid is low. Yet rsp_valid is high: the registered receiver takes A5 from the C4 read. The B6 write fills a slot at C5 without changing that response.', 'valid,dout,pop,rsp_valid,rsp_data,din,used'),
        (8, 'Request B6', 'C6 shows B6 at the head while D2 fills the second slot. With no pop at C6 there is no response at C7. The C7 pop takes B6 in the show-ahead design and requests B6 in the registered design.', 'din,dout,pop,rsp_valid,used'),
        (10, 'Return one word while reading the next', 'At C8 the show-ahead receiver takes D2 while the registered receiver takes B6 from C7. The C8 pop leaves zero stored words, but its D2 response still arrives at C9. Consecutive reads produce consecutive responses.', 'valid,dout,pop,rsp_valid,rsp_data,used')],
       ('At C8, which words do the show-ahead and registered receivers take, respectively?',
        [('B6, D2', 'B6 was removed at C7. It is now the registered response, not the stored head.'),
         ('D2, B6', 'The C8 pop takes the current head D2. The response at C8 belongs to the C7 pop of B6.'),
         ('D2, D2', 'The registered receiver cannot take D2 until C9, one cycle after the C8 read.')], 1),
       ('Move only the C4 pop to C5. Keep all writes and later pops as drawn. Which words are valid on dout and rsp_data at C5 and C6? How many slots are occupied after C6?',
        'C5 shows A5 on dout and no response because C4 had no pop. C5 removes A5 and writes B6 into the free slot. At C6, dout shows B6 while rsp_data returns A5. The D2 write fills the second slot, so used is two.'),
       show_ahead, ('rsp_data', 8, 'D2'), unit='cycle',
       timing='Sample the interface just before each left rising edge. Only used shows the count just after that edge.')


def elastic_pair(t):
    rear = front = held = None
    accepted, delivered = [], []
    for i, valid in samples(t, 'in_valid'):
        incoming = t['in_data'][i]
        assert (incoming != '_') == (valid == '1')
        assert held is None or incoming == held
        take = front is not None and t['out_ready'][i] == '1'
        move = rear is not None and (front is None or take)
        room = rear is None or move
        assert t['in_ready'][i] == bit(room)
        assert t['rear'][i] == (rear or '_') and t['move'][i] == bit(move)
        assert t['out_valid'][i] == bit(front is not None)
        assert t['out_data'][i] == (front or '_')
        if take:
            delivered.append(front)
            front = None
        if move:
            front, rear = rear, None
        held = None
        if valid == '1':
            if room:
                rear = incoming
                accepted.append(incoming)
            else:
                held = incoming
        stored = [word for word in (front, rear) if word is not None]
        assert accepted == delivered + stored
        assert t['used'][i] == str(len(stored))
    assert accepted and accepted == delivered and held is None and not stored


lesson('logic/elastic-two', 92, 'Two elastic registers: advance both on one edge',
       'Track three words across a full two-stage pipeline when the receiver restarts. Count which words the pipeline actually owns.',
       'two entry elastic buffer ready valid pipeline register chain backpressure simultaneous refill',
       'Two initially empty one-word registers in series, rear then front. Neither bypasses data. Each accepts when empty or advancing, so ready propagates backward combinationally. Unlike a single skid slot with registered backpressure, both full stages can refill on the drain edge. An x means no valid word.',
       ('Chisel 7.17.0 · Queue.scala, lines 74–124 · two instances with entries=1, pipe=true, flow=false',
        'https://github.com/chipsalliance/chisel/blob/v7.17.0/src/main/scala/chisel3/util/Queue.scala#L74-L124'),
       [clock(11),
        ('in_valid',  '1 1 1 1 1 0 0 0 0 0 0', 'The producer offers a word and holds it through any stall.'),
        ('in_ready',  '1 1 0 0 1 0 0 0 1 1 1', 'The rear register is empty or will pass its old word forward.'),
        ('in_data',   'H0 A1 A2 . . _ _ _ _ _ _', 'Producer-owned word until in_valid and in_ready coincide.'),
        ('rear',      '_ H0 A1 . . A2 . . . _ _', 'Valid contents of the input register before the edge.'),
        ('move',      '0 1 0 0 1 0 0 0 1 0 0', 'Internal handshake: the front accepts the old rear word.'),
        ('out_valid', '0 0 1 1 1 1 1 1 1 1 0', 'The front register holds a word.'),
        ('out_ready', '0 0 0 0 1 0 0 0 1 1 1', 'The receiver permits a transfer of the valid front word.'),
        ('out_data',  '_ _ H0 . . A1 . . . A2 _', 'Front register contents before any move or refill.'),
        ('used',      '1 2 . . . . . . 1 0 .', 'Number of occupied registers just after the edge; excludes any stalled producer word.')],
       [(2, 'Fill two distinct registers', 'H0 enters the rear at C0. C1 moves it to the empty front while A1 enters the rear. Neither input can cross both registers in one edge, so the first valid output is at C2.', 'in_data,in_ready,rear,move,out_valid,used'),
        (4, 'Keep A2 at the source', 'At C2 and C3 the blocked front holds H0, so A1 cannot move. Both registers are occupied. A2 is visible on the input but the producer still owns it.', 'in_data,in_ready,rear,out_data,out_ready,used'),
        (5, 'Use the vacancy on the same edge', 'At C4 out_ready lets the front release H0. That permits A1 to advance and raises in_ready for A2. Three handshakes occur, yet only one word enters and one leaves the pipeline. The count stays at two.', 'out_ready,out_data,move,rear,in_ready,in_data,used'),
        (8, 'Hold the new pair', 'At C5 the front presents A1 and the rear holds A2. Through C7 neither moves. A1 cannot be replaced just because the producer has stopped offering words.', 'out_data,out_ready,rear,move,in_valid'),
        (11, 'Drain in order', 'C8 delivers A1 and moves A2 forward without a refill. C9 delivers A2, taking used from one to zero. The receiver is ready at C10, but all three words have already left.', 'out_valid,out_ready,out_data,move,used')],
       ('Immediately after C4, which words occupy the front and rear, respectively?',
        [('H0, A1', 'Those are the contents before C4. H0 leaves on that edge.'),
         ('A2, empty', 'A2 cannot bypass A1 or traverse two registers on one edge.'),
         ('A1, A2', 'The old rear word advances first in queue order. The new word takes its place.')], 2),
       ('Instead let out_ready rise at C3 and stay high. Keep the producer sequence H0, A1, A2. When does each word leave, and when is A2 accepted?',
        'C3 sends H0, advances A1 and accepts A2 into the rear. C4 sends A1 and advances A2. C5 sends A2. Once full, the two-stage pipeline can sustain one delivery per edge.'),
       elastic_pair, ('in_ready', 4, '0'), unit='cycle',
       timing='Read both registers and all handshakes before the left rising edge. All moves occur together; used is post-edge.')


FRAME_RTL = 'https://github.com/alexforencich/verilog-axis/blob/48ff7a7e2ef782cf778d47910cf85835c64b1bce/rtl/axis_fifo.v'


def check_head(t, i, committed):
    word, last = committed[0] if committed else ('_', False)
    assert t['out_data'][i] == word and t['out_eop'][i] == bit(last)
    return bool(committed) and t['out_ready'][i] == '1'


def packet_commit(t):
    visible, partial, received, sent = [], [], [], []
    held = None
    for i, valid in samples(t, 'in_valid'):
        beat = t['in_data'][i], t['in_eop'][i] == '1'
        assert (beat[0] != '_') == (valid == '1') and (not beat[1] or valid == '1')
        assert held is None or held == beat
        room = len(visible) + len(partial) < 3
        assert t['in_ready'][i] == bit(room)
        assert t['out_valid'][i] == bit(visible)
        if check_head(t, i, visible):
            sent.append(visible.pop(0))
        held = None
        if valid == '1':
            if not room:
                held = beat
            else:
                received.append(beat)
                partial.append(beat)
                if beat[1]:
                    visible.extend(partial)
                    partial.clear()
        assert not visible or visible[-1][1]
        assert received == sent + visible + partial
        assert t['used'][i] == str(len(visible) + len(partial))
        assert t['readable'][i] == str(len(visible))
    assert received and sent == received and sent[-1][1]
    assert not partial and not visible and held is None


lesson('logic/packet-fifo', 96, 'Packet FIFO: commit on the accepted EOP',
       'Separate occupied space from readable data. Follow the end-of-packet marker through a stall and a simultaneous packet handoff.',
       'store and forward packet FIFO frame commit pointer EOP TLAST sideband ready valid',
       'An empty three-beat store-and-forward FIFO. Each packet fits on its own. Both ports transfer on valid AND ready. A full queue gives no same-edge write credit for a read. The model uses the cited frame commit rule, not the RTL’s RAM latency. An x means no valid payload; idle EOP is drawn low.',
       ('verilog-axis · axis_fifo.v, FRAME_FIFO write path and wr_ptr_commit_reg, lines 271–306',
        FRAME_RTL + '#L271-L306'),
       [clock(16),
        ('in_valid',  '0 1 0 1 0 0 0 1 1 1 0 0 1 0 0 0', 'Source offers a data and end-of-packet (EOP) pair.'),
        ('in_ready',  '1 1 1 1 1 1 1 1 0 1 0 1 1 1 1 1', 'A storage slot is free before this edge.'),
        ('in_data',   '_ A0 _ A1 _ _ _ A2 B0 . _ _ B1 _ _ _', 'Letter identifies the packet; digit indexes its beat, starting at zero.'),
        ('in_eop',    '0 0 0 0 0 0 0 1 0 0 0 0 1 0 0 0', 'Final beat of the offered packet. Only its acceptance commits the packet.'),
        ('out_valid', '0 0 0 0 0 0 0 0 1 1 1 1 1 1 1 0', 'At least one committed beat is available before the edge.'),
        ('out_ready', '1 1 1 1 1 1 1 1 1 0 1 0 1 1 1 1', 'The receiver can take a valid beat at this edge.'),
        ('out_data',  '_ _ _ _ _ _ _ _ A0 A1 . A2 . B0 B1 _', 'Oldest committed beat; stable while blocked.'),
        ('out_eop',   '0 0 0 0 0 0 0 0 0 0 0 1 1 0 1 0', 'Stored EOP bit of out_data, held with the payload until the handshake.'),
        ('used',      '0 1 . 2 . . . 3 2 3 2 . . 1 0 .', 'All occupied slots after the edge, including incomplete packets.'),
        ('readable',  '0 . . . . . . 3 2 . 1 . 2 1 0 .', 'Committed, unread beats after the edge. The difference from used is the uncommitted tail.')],
       [(7, 'Reserve space without publishing a head', 'A0 enters at C1 and A1 at C3. Two slots are occupied, but neither beat carries EOP. Even a continuously ready receiver sees out_valid low through C6.', 'in_data,in_eop,used,readable,out_valid,out_ready'),
        (9, 'Release all three beats at once', 'C7 accepts A2 with EOP. Readable jumps from zero to three. C8 takes A0, but that edge begins full, so B0 must wait at the input. The output never borrows B0’s data.', 'in_data,in_ready,in_eop,readable,out_data,out_ready'),
        (11, 'Keep the next packet private', 'B0 enters at C9 while A1 is stalled. Now used is three but only two beats belong to a complete packet. C10 takes A1, leaving A2 readable and B0 hidden.', 'in_data,in_ready,out_data,out_ready,used,readable'),
        (13, 'Hold the marker with A2', 'C11 presents A2 with EOP high, but out_ready is low. C12 takes that same pair exactly once and accepts B1 with its own EOP. One beat leaves and one enters, so used stays two. Both remaining beats are now readable.', 'out_data,out_eop,out_ready,in_data,in_eop,used,readable'),
        (16, 'Drain the new packet', 'C13 transfers B0 without EOP. C14 transfers B1 with EOP, reducing both counts to zero. C15 shows no pending output or separate marker beat.', 'out_valid,out_data,out_eop,used,readable')],
       ('If B1 arrives at C14 instead of C12, what is visible to the receiver at C13?',
        [('No valid beat', 'A2 was consumed at C12. B0 occupies space but cannot be offered until B1 commits it.'),
         ('B0 without EOP', 'That would expose a partial packet. Its last beat has not arrived yet.'),
         ('A2 with EOP', 'The C12 output handshake still consumes A2 even if the input is idle.')], 0),
       ('Keep B1 at C12 but hold out_ready low for C12 as well as C11. If ready then stays high, what are the counts after C12 and which edges transfer an EOP?',
        'There is room for B1. A2 stays in front of the newly committed B0 and B1, so used and readable both become three. A2 transfers with EOP at C13, B0 at C14, and B1 with EOP at C15.'),
       packet_commit, ('out_eop', 11, '0'), unit='cycle',
       timing='Sample both ports at each left rising edge. Counts include that edge’s transfers; newly committed data can first appear next column.')


def drop_packet(t):
    committed = [('G0', False), ('G1', True)]
    staged = []
    dropping, in_packet = False, False
    remaining = None
    rejected = rolled_back = False
    for i, word in samples(t, 'in_data'):
        tag, eop = t['length'][i], t['in_eop'][i] == '1'
        free = 4 - len(committed) - len(staged)
        take = check_head(t, i, committed)
        if take:
            committed.pop(0)
        action = '_'
        if word == '_':
            assert tag == '_' and not eop
        else:
            first = not in_packet
            if first:
                assert tag != '_' and not staged and not dropping
                remaining = None if tag == 'unk' else int(tag)
            else:
                assert tag == '_'
            refuse = first and remaining is not None and remaining > free
            if remaining is not None:
                assert remaining > 0 and eop == (remaining == 1)
                remaining -= 1
            if refuse or dropping or not free:
                if eop:
                    action = 'undo' if staged else 'discard'
                    rolled_back |= bool(staged)
                    staged.clear()
                elif dropping:
                    action = 'skip'
                else:
                    action = 'reject' if refuse else 'full'
                rejected |= refuse
                dropping = not eop
            else:
                staged.append((word, eop))
                action = 'commit' if eop else 'stage'
                if eop:
                    committed.extend(staged)
                    staged.clear()
            in_packet = not eop
        assert len(committed) + len(staged) <= 4
        assert not committed or committed[-1][1]
        assert t['action'][i] == action and t['dropping'][i] == bit(dropping)
        assert t['pending'][i] == str(len(staged)) and t['readable'][i] == str(len(committed))
    assert rejected and rolled_back and not (in_packet or dropping or staged or committed)


lesson('logic/overflow', 97, 'Packet overflow: reject up front or roll back at EOP',
       'Compare a known length with free space, then protect older packets when an unannounced frame exhausts the same FIFO.',
       'packet drop overflow admission length rollback committed pointer speculative writes discard EOP frame FIFO',
       'Four slots initially hold the complete packet G0, G1. Input cannot stall: each named beat is consumed, not necessarily written. This design adds an optional length check to frame rollback. It uses pre-edge space, never writes when full and discards through EOP. An x means no beat, length or action as applicable.',
       ('verilog-axis · axis_fifo.v, lines 271–300 · DROP_WHEN_FULL and restoring wr_ptr_reg at TLAST',
        FRAME_RTL + '#L271-L300'),
       [clock(15),
        ('in_data',  '_ X0 X1 X2 B0 B1 _ _ U0 U1 U2 U3 Z0 _ _', 'Each named arrival is one beat. The letter identifies the packet.'),
        ('length',   '_ 3 _ _ 2 _ _ _ unk _ _ _ 1 _ _', 'Total beats declared with the first beat, including that beat. The tag unk means no advance length.'),
        ('in_eop',   '0 0 0 1 0 1 0 0 0 0 0 1 1 0 0', 'End of the arriving packet, including a packet being discarded.'),
        ('action',   '_ reject skip discard stage commit _ _ stage stage full undo commit _ _', 'Input decision at this edge. Reject or full starts a drop; skip ignores a beat. Discard ends a rejected packet; undo also reclaims its staged prefix. Stage saves a beat privately; commit publishes the whole packet.'),
        ('dropping', '0 1 1 0 0 0 0 0 0 0 1 0 0 0 0', 'After the edge, ignore further beats of this packet until its EOP.'),
        ('pending',  '0 . . . 1 0 . . 1 2 . 0 . . .', 'Slots reserved by the uncommitted prefix after the edge. These beats cannot be read.'),
        ('readable', '2 . . . . 4 3 2 . . 1 . 2 1 0', 'Committed, unread beats after the edge. Free slots equal four minus readable minus pending.'),
        ('out_ready','0 0 0 0 0 0 1 1 0 0 1 0 0 1 1', 'Take the displayed committed beat on a high sample, if present.'),
        ('out_data', 'G0 . . . . . . G1 B0 . . B1 . . Z0', 'Head before this edge; a named word denotes a valid offer.'),
        ('out_eop',  '0 0 0 0 0 0 0 1 0 0 0 1 1 1 1', 'Packet boundary attached to the offered word, not a pulse for every high column.')],
       [(4, 'Reject three beats with only two free', 'G0 and G1 already occupy two slots. X0 declares three beats at C1, so no X beat gets a slot. X1 is ignored and X2 ends the discard at C3. The drop state clears without touching G.', 'length,in_data,in_eop,action,dropping,pending,readable'),
        (8, 'Use the exact fit', 'C4 stages B0 because two beats fit. C5 accepts B1 with EOP and makes both readable behind G. The receiver takes G0 and G1 at C6 and C7, leaving two slots free again.', 'length,action,pending,readable,out_data,out_ready'),
        (11, 'Run out of slots partway through U', 'U has no declared length. C8 and C9 reserve both remaining slots. C10 starts full: U2 is consumed without a write. B0 leaves on that same edge, but this design cannot credit that read in advance.', 'in_data,length,pending,readable,action,out_data,out_ready'),
        (12, 'Undo only the private prefix', 'One slot is now free, but U2 was lost. Saving U3 would leave a hole. Its EOP at C11 ends the drop and releases U0 and U1 together. The committed head is still B1.', 'in_eop,action,dropping,pending,readable,out_data'),
        (15, 'Resume at a packet boundary', 'Z0 is a whole packet at C12, so it commits behind B1. C13 delivers B1 and C14 delivers Z0. Both end packets. No rejected or rolled-back beat reached the receiver.', 'in_data,in_eop,action,out_ready,out_data,out_eop,readable')],
       ('How many slots are free just after C11, before Z0 arrives?',
        [('One', 'That was the space after B0 left at C10. The rollback has now reclaimed two more slots.'),
         ('Three', 'Only committed B1 remains. The two staged U beats are no longer allocated.'),
         ('Four', 'Rollback restores the last commit boundary. It does not erase the unread end of B.')], 1),
       ('If U0 declared four beats at C8, with all other arrivals and reads unchanged, what would be reserved at C9 and released at C11?',
        'Four exceeds the two free slots at C8, so U is rejected before storage. Pending stays zero at C9. C11 clears the discard state but releases no prefix. B0 still left at C10, so B1 is the only occupied slot.'),
       drop_packet, ('pending', 11, '2'), unit='cycle',
       timing='Each left rising edge samples the arrival and old output head. Action names that decision; dropping and both counts show its result.')


def cut_through(t):
    fifo = []
    forwarding = complete = False
    arrivals, departures = [], []
    early = False
    for i, valid in samples(t, 'in_valid'):
        word, last = t['in_data'][i], t['in_eop'][i] == '1'
        assert (word != '_') == (valid == '1') and (not last or valid == '1')
        assert t['used'][i] == str(len(fifo)) and t['open'][i] == bit(forwarding)
        offered = fifo[0] if forwarding and fifo else None
        assert t['head'][i] == (offered[0] if offered else '_')
        sent = offered is not None and t['request'][i] == '1'
        assert t['sent'][i] == (offered[0] if sent else '_')
        assert t['sent_eop'][i] == bit(sent and offered[1])
        if sent:
            early |= not complete
            departures.append(fifo.pop(0))
            if offered[1]:
                assert complete and not fifo
                forwarding = complete = False
        if valid == '1':
            assert not complete and len(fifo) < 4
            arrivals.append((word, last))
            fifo.append((word, last))
            complete = last
            if len(fifo) >= 2 or complete:
                forwarding = True
        assert arrivals == departures + fifo
    assert early and arrivals == departures and departures[-1][1]
    assert not (fifo or forwarding or complete)


lesson('logic/cut-through', 99, 'Cut-through FIFO: start after two beats',
       'Find the first legal departure before the input packet ends. Separate the start threshold from the decision to send each later beat.',
       'cut through forwarding threshold watermark packet FIFO latency store and forward underrun EOP',
       'An empty four-slot FIFO handles one packet at a time. All valid arrivals fit. This example opens after two buffered beats or an earlier EOP, not a vendor-specific threshold. It stays open through the final departure. The sink tolerates gaps; there is no empty bypass. An x means no applicable word.',
       ('Xilinx PG080 v4.1 · AXI4-Stream FIFO, chapter 3, p. 36 · cut-through transmission and under-run',
        'https://www.xilinx.com/support/documents/ip_documentation/axi_fifo_mm_s/v4_1/pg080-axi-fifo-mm-s.pdf#page=36'),
       [clock(10),
        ('in_valid', '0 1 0 1 0 1 0 0 0 0', 'A valid beat enters the FIFO at this edge.'),
        ('in_data',  '_ P0 _ P1 _ P2 _ _ _ _', 'Input beats of packet P, numbered from zero.'),
        ('in_eop',   '0 0 0 0 0 1 0 0 0 0', 'End-of-packet marker stored with the last incoming beat.'),
        ('used',     '0 . 1 . 2 1 2 1 . 0', 'Stored beats before the edge, whether or not forwarding is open.'),
        ('open',     '0 0 0 0 1 1 1 1 1 0', 'Latched permission to offer beats from this packet. An empty queue still cannot send.'),
        ('head',     '_ _ _ _ P0 P1 . P2 . _', 'Word offered when forwarding is open and storage is nonempty.'),
        ('request',  '0 0 1 0 1 0 1 0 1 0', 'The downstream port can accept one offered beat on this edge.'),
        ('sent',     '_ _ _ _ P0 _ P1 _ P2 _', 'Transfer log, not a held data bus. Only a request with an offered head records a departure.'),
        ('sent_eop', '0 0 0 0 0 0 0 0 1 0', 'Transfer event: the departing beat carries EOP. This is not the raw marker on a stalled offer.')],
       [(3, 'Decline the first request', 'P0 arrives at C1. The C2 request finds one stored beat, below the two-beat threshold. No head is offered yet, and P0 stays in the FIFO.', 'in_data,used,open,request,sent'),
        (5, 'Start before the tail arrives', 'P1 enters at C3, bringing the count to two. At C4 the gate is open and the request takes P0. The input has not supplied an EOP, so this departure distinguishes cut-through from store-and-forward.', 'in_data,in_eop,used,open,request,sent'),
        (7, 'Keep forwarding below the threshold', 'C5 starts with only P1 buffered. It stays eligible because the threshold starts a packet, not each beat. P2 enters with EOP at C5. C6 sends P1 without a marker: the new EOP belongs to P2.', 'used,open,head,in_data,in_eop,sent,sent_eop'),
        (10, 'Close on the final departure', 'P2 is offered at C7, but no request arrives. C8 takes P2 and records the only sent_eop event. By C9 the FIFO is empty and the gate is closed for the next packet.', 'request,head,sent,sent_eop,open,used')],
       ('Keep the requests unchanged but raise the start threshold to three beats. When does P0 leave?',
        [('C4', 'Only P0 and P1 have arrived by C4. Two beats no longer open the gate.'),
         ('C5', 'C5 accepts P2. The gate changes after sampling, and there is no request on this edge.'),
         ('C6', 'C5 supplies the third beat and EOP. The next request is C6, and the oldest word is still P0.')], 2),
       ('Return to the two-beat threshold. If P2 arrives at C9 instead of C5 and requests continue on even edges, which request first goes unserved after forwarding starts, and when does EOP leave?',
        'C4 takes P0 and C6 takes P1. The gate stays open, but C8 finds no data. P2 enters at C9 and leaves with EOP at C10. A two-beat start cannot guarantee uninterrupted service if the input pauses.'),
       cut_through, ('open', 5, '0'), unit='cycle',
       timing='Read used, open and head before the left rising edge. Sent and sent_eop log transfers at that edge; state changes appear next column.')
