from collections import deque

from kit import lesson


AXI4 = 'https://developer.arm.com/documentation/ihi0022/h/'


def ordered_reads(t):
    # Only the front of each ID queue may contend for the R channel.
    queues = {}
    held_ar = held_r = None
    issued = retired = 0
    for edge in range(len(t['ACLK'])):
        assert t['ACLK'][edge] == 'P'
        count = sum(len(q) for q in queues.values())
        arready = count < 2
        assert t['ARREADY'][edge] == str(int(arready))
        request = (t['ARID'][edge], t['ARADDR'][edge])
        arvalid = t['ARVALID'][edge] == '1'
        if held_ar is not None:
            assert arvalid and request == held_ar
        if not arvalid:
            assert request == ('_', '_')
        held_ar = request if arvalid and not arready else None

        candidates = [q[0] for q in queues.values() if q and q[0][1] <= edge]
        response = held_r if held_r is not None else min(candidates, default=None)
        rid = data = last = '_'
        if response is not None:
            _, due, rid, address = response
            assert due <= edge and queues[rid][0] == response
            data, last = hex(address + 1), '1'
        assert t['RVALID'][edge] == str(int(response is not None))
        assert (t['RID'][edge], t['RDATA'][edge], t['RLAST'][edge]) == (rid, data, last)
        held_r = response
        if response is not None and t['RREADY'][edge] == '1':
            queues[rid].popleft()
            retired += 1
            held_r = None
        if arvalid and arready:
            key, word = request
            address = int(word, 16)
            assert key != '_' and address % 4 == 0
            delay = 6 if address == 0x10 else 1
            queues.setdefault(key, deque()).append((edge, edge + delay, key, address))
            issued += 1
        assert 0 <= issued - retired <= 2
        assert t['Open'][edge] == str(issued - retired)
    assert issued == retired > 0 and not any(queues.values())
    assert held_ar is None and held_r is None


lesson('fabric/axi-ids', 163, 'AXI4 reads: match RID, then take the oldest read of that ID',
       'Watch ID 7 finish ahead of ID 2, then see why two reads sharing ID 2 must return in order.',
       'ARID RID outstanding reads out of order completion reorder buffer same ID AXI4-Lite RLAST backpressure',
       'One AXI4 port, two initially empty read slots, independent aligned 32-bit Normal memory reads. ARLEN=0, RRESP=OKAY. Each word holds its byte address plus one. Address 0x10 takes six cycles to produce data; others take one. This target offers the oldest ready queue head across IDs and holds it until accepted. Slot count and scheduling are local choices.',
       ('Arm IHI 0022H · A5–A6: transaction IDs and ordering; B1: AXI4-Lite', AXI4),
       [('ACLK',    'P P P P P P P P', 'Read address and read data channels share this rising-edge clock.'),
        ('ARVALID', '1 1 1 . . 0 0 0', 'The manager offers an address. It must keep the offer stable until ARREADY.'),
        ('ARREADY', '1 1 0 0 1 0 0 1', 'The target has a free slot before this edge. It does not reuse a slot on the edge that frees it.'),
        ('ARID',    '2 7 2 . . _ _ _', 'Read ordering ID. An ID can have more than one request in flight.'),
        ('ARADDR',  '0x10 0x20 0x30 . . _ _ _', 'Hex byte address. An x marks an invalid channel’s unused fields.'),
        ('RVALID',  '0 0 1 . 0 0 1 1', 'The target is presenting a response, not necessarily transferring it.'),
        ('RREADY',  '1 1 0 1 1 1 1 1', 'The manager can accept read data on this edge.'),
        ('RID',     '_ _ 7 . _ _ 2 2', 'Selects the queue of accepted addresses whose oldest read owns this response.'),
        ('RDATA',   '_ _ 0x21 . _ _ 0x11 0x31', 'Returned 32-bit word in hex, with leading zeros omitted.'),
        ('RLAST',   '_ _ 1 . _ _ 1 1', 'Every read here has one beat, so every valid beat is also the last.'),
        ('Open',    '1 2 . 1 2 . 1 0', 'Post-edge outstanding read count, not an AXI signal. Count requests, not distinct IDs.')],
       [(2, 'Allocate two slots before any reply',
         'ARVALID and ARREADY coincide at edges 0 and 1. Queue 0x10 under ID 2 and 0x20 under ID 7. Both slots are occupied even though neither request has returned data.',
         'ARVALID,ARREADY,ARID,ARADDR,Open'),
        (4, 'The younger read finishes first',
         'RID 7 offers 0x21 at edge 2. RREADY is low, so even RLAST=1 frees nothing. Edge 3 accepts the held word and retires only ID 7. The waiting 0x30 address still sees ARREADY low at that edge.',
         'ARREADY,ARADDR,RVALID,RREADY,RID,RDATA,RLAST,Open'),
        (6, 'Put a second read behind ID 2',
         'Edge 4 accepts 0x30. There are now two reads but just one active ID. The 0x31 word is ready internally at edge 5; it cannot pass 0x10 in the same ID queue, so RVALID stays low.',
         'ARVALID,ARREADY,ARID,ARADDR,RVALID,Open'),
        (8, 'Use issue order within the queue',
         'RID 2 transfers 0x11 at edge 6 and 0x31 at edge 7. These are separate completions, not two beats of one burst. AXI4 permits reordering across these IDs; it does not require it. AXI4-Lite has no transaction IDs and returns reads in order even if several are outstanding.',
         'RVALID,RREADY,RID,RDATA,RLAST,Open')],
       ('At edge 5 both slots belong to ID 2. Which word can be the first ID 2 response?',
        [('0x11', 'The accepted 0x10 address is at the head of the ID 2 queue.'),
         ('0x31', 'The shorter delay makes 0x31 ready internally, but does not change its queue position.'),
         ('Either word', 'The choice across different IDs does not extend to two reads with the same ID.')], 0),
       ('Assume RREADY stays high through edge 8 after the trace ends. Change the 0x20 read to ID 2 as well. Keep the same delays, RREADY and two-slot policy. When can 0x30 enter and when does it finish?',
        'All three reads now use one queue. The first slot frees at edge 6 when 0x11 transfers. Edge 7 accepts 0x30 and simultaneously returns 0x21 for 0x20. One cycle later, edge 8 returns 0x31.'),
       ordered_reads, ('RDATA', 6, '0x31'), unit='cycle',
       timing='Sample AR and R independently at each left rising edge, starting at 0. VALID and READY must both be high. Open shows the count just after that edge.')


def interleaved_reads(t):
    ids = ('A', 'B')
    bursts = {}
    first = 0
    stalled = None
    booked = delivered = 0
    for edge in range(len(t['ACLK'])):
        assert t['ACLK'][edge] == 'P'
        priority = (ids[first], ids[1 - first])
        rid = next((key for key in priority if key in bursts and bursts[key]['due'] <= edge), None)
        word = last = '_'
        if rid is not None:
            burst = bursts[rid]
            assert 0 <= burst['index'] < burst['size']
            word = f"0x{16 * int(rid, 16) + burst['index']:02X}"
            last = str(int(burst['index'] + 1 == burst['size']))
        offer = (rid or '_', word, last)
        if stalled is not None:
            assert offer == stalled
        assert t['RVALID'][edge] == str(int(rid is not None))
        assert (t['RID'][edge], t['RDATA'][edge], t['RLAST'][edge]) == offer
        stalled = None
        if rid is not None:
            if t['RREADY'][edge] == '1':
                burst['index'] += 1
                delivered += 1
                first = 1 - ids.index(rid)
                if burst['index'] == burst['size']:
                    del bursts[rid]
            else:
                stalled = offer
        arid, length = t['ARID'][edge], t['ARLEN'][edge]
        if t['ARVALID'][edge] == '1':  # ARREADY tied high
            assert arid in ids and arid not in bursts
            size = int(length) + 1
            assert 1 <= size <= 256
            bursts[arid] = dict(size=size, index=0, due=edge + 2)
            booked += size
        else:
            assert (arid, length) == ('_', '_')
        remaining = 0
        for key in ids:
            left = bursts[key]['size'] - bursts[key]['index'] if key in bursts else 0
            assert t['Left ' + key][edge] == str(left)
            remaining += left
        assert remaining == booked - delivered
    assert booked == delivered > 0 and not bursts and stalled is None


lesson('fabric/axi-interleave', 164, 'AXI4 read interleaving: count accepted beats per RID',
       'Follow two two-beat bursts through one R channel. A stalled final beat keeps its RID, data and RLAST together.',
       'AXI4 read data interleaving INCR burst ARLEN RVALID RREADY RID RLAST backpressure beat counter',
       'Start empty with ARREADY tied high. Two 32-bit INCR reads use hex IDs A and B, one burst per ID. Their memory words start at 0xA0 and 0xB0 respectively and increment by one. Each bank can supply a beat every cycle starting two cycles after its AR transfer. This target prefers A initially, then the other eligible ID after each transfer. RRESP is always OKAY.',
       ('Arm IHI 0022H · A3: channel handshakes and burst length; A5: read data interleaving', AXI4),
       [('ACLK',    'P P P P P P P P', 'The read address and data channels use the same rising edge.'),
        ('ARVALID', '1 1 0 0 0 0 0 0', 'Every valid address transfers because ARREADY is fixed high.'),
        ('ARID',    'A B _ _ _ _ _ _', 'Ordering ID of the new burst. An x means the channel has no valid payload.'),
        ('ARLEN',   '=1 1 _ _ _ _ _ _', 'Encoded beat count minus one. Each 1 here requests two transfers.'),
        ('RVALID',  '0 0 1 1 1 . . 1', 'The selected bank is offering a beat on the shared R channel.'),
        ('RREADY',  '1 1 1 1 0 0 1 1', 'The manager can accept the offered beat. This is one shared ready signal, not one per ID.'),
        ('RID',     '_ _ A B A . . B', 'Selects which outstanding burst gets credit for an accepted beat.'),
        ('RDATA',   '_ _ 0xA0 0xB0 0xA1 . . 0xB1', 'Hex data word. A held word is one offer across several samples.'),
        ('RLAST',   '_ _ 0 0 1 . . 1', 'Marks the last beat of this RID’s burst, not the last outstanding read on the port.'),
        ('Left A',  '2 . 1 . . . 0 .', 'Post-edge model counter for ID A: requested beats not yet accepted.'),
        ('Left B',  '0 2 . 1 . . . 0', 'Post-edge model counter for ID B, independent of A’s progress.')],
       [(2, 'Load two independent counters',
         'Edges 0 and 1 accept ARID A and B. ARLEN=1 means 1 + 1 = 2 beats for each. Four beats are due, but no single four-beat burst was requested.',
         'ARVALID,ARID,ARLEN,Left A,Left B'),
        (4, 'Take one word from each bank',
         'At edge 2, RID A transfers 0xA0 and only Left A drops. At edge 3, RID B transfers 0xB0. Both counts now read one. AXI4 permits this read interleaving across IDs; alternating banks is the target’s policy, not an AXI4 schedule.',
         'RVALID,RREADY,RID,RDATA,RLAST,Left A,Left B'),
        (6, 'Keep the final offer intact',
         'Edges 4 and 5 both see A’s 0xA1 with RLAST high and RREADY low. Neither edge consumes data. Even if B is ready internally, the target must keep presenting A’s entire beat.',
         'RVALID,RREADY,RID,RDATA,RLAST,Left A,Left B'),
        (8, 'Retire two bursts on consecutive edges',
         'Edge 6 finally accepts A’s last beat. B still owes one word. At edge 7 the bus carries 0xB1 with RLAST high again, this time closing B. The two adjacent accepted last beats have different RIDs.',
         'RVALID,RREADY,RID,RDATA,RLAST,Left A,Left B')],
       ('Immediately after edge 5, how many beats still need acceptance for (A, B)?',
        [('(0, 1)', 'A’s final word has been presented but not accepted. RLAST alone cannot retire it.'),
         ('(0, 0)', 'Only the two first words have transferred. B has not even presented its last word yet.'),
         ('(1, 1)', 'Both first words transferred, and neither stalled sample of 0xA1 reduces the counts.')], 2),
       ('Give B an ARLEN of 2 instead. Keep the same stalls and leave RREADY high after edge 6. Which words now transfer with RLAST?',
        'A still ends with 0xA1 at edge 6. B needs three beats: 0xB0 at edge 3, 0xB1 without RLAST at edge 7, then 0xB2 with RLAST at edge 8. With A finished, the scheduler serves B twice in a row.'),
       interleaved_reads, ('Left A', 5, '0'), unit='cycle',
       timing='Sample at the left rising edge of each cycle, starting at 0. ARVALID books a burst; RVALID and RREADY together consume a beat. Both Left counts are post-edge.')


def beat_arbiter(t):
    prefer = 0
    pinned = 0
    waiting = 0
    sent = [0, 0]
    for edge in range(len(t['clk'])):
        assert t['clk'][edge] == 'P'
        req = int(t['req'][edge], 2)
        assert 0 <= req <= 3 and req & waiting == waiting
        heads = []
        for i in range(2):
            head = f"{'AB'[i]}{sent[i]}" if req & (1 << i) else '_'
            assert t[f'word{i}'][edge] == head
            heads.append(head)
        assert t['prefer'][edge] == str(prefer) and t['pinned'][edge] == f'{pinned:02b}'
        grant = pinned or (req & (1 << prefer)) or (req & (1 << (1 - prefer)))
        assert grant in (0, 1, 2) and grant & req == grant and bool(grant) == bool(req)
        data = heads[grant.bit_length() - 1] if grant else '_'
        take = grant if t['ready'][edge] == '1' else 0
        assert t['grant'][edge] == f'{grant:02b}' and t['take'][edge] == f'{take:02b}'
        assert t['valid'][edge] == str(int(bool(grant))) and t['data'][edge] == data
        waiting = req & ~take
        pinned = grant & ~take
        if take:
            winner = take.bit_length() - 1
            sent[winner] += 1
            prefer = 1 - winner
    assert all(sent) and not waiting and not pinned


lesson('fabric/round-robin', 286, 'Round-robin arbitration: move priority on service',
       'Distinguish a one-hot grant from an accepted word, including a stall where a preferred competitor arrives late.',
       'ready valid arbiter grant one hot mutual exclusion fairness round robin priority lock acknowledge mux backpressure',
       'Two registered source queues feed an internal one-word mux. Source 0 offers A0, A1, … and source 1 offers B0, B1, … in order, holding every pending request until taken. Initially 0 wins ties and no grant is pinned. Pin any stalled offer; after a transfer prefer the other source. These are arbitration choices, not a bus-mandated fairness rule.',
       ('PULP common_cells · rr_arb_tree.sv: LockIn and round-robin priority update',
        'https://github.com/pulp-platform/common_cells/blob/v1.37.0/src/rr_arb_tree.sv'),
       [('clk',    'P P P P P P P P P P P', 'Rising edge at which the sink may accept the mux output.'),
        ('req',    '11 . . . . 01 00 01 11 10 00', 'Request mask [1:0]. The right bit is source 0, the left bit source 1. Both may request.'),
        ('word0',  'A0 . A1 . A2 . _ A3 . _ _', 'Source 0 head word. An x means no valid word.'),
        ('word1',  'B0 . . B1 . _ _ _ B2 . _', 'Source 1 head word. Only a take for source 1 consumes it.'),
        ('ready',  '0 1 1 1 1 1 1 0 1 1 1', 'Downstream capacity. High by itself neither produces a grant nor advances priority.'),
        ('prefer', '=0 . 1 0 1 0 1 . . . 0', 'Pre-edge tie breaker, a source number, used only when no grant is pinned.'),
        ('pinned', '00 01 00 . . . . . 01 00 .', 'Pre-edge mask of an offer held from a previous stall. 00 means the choice is open.'),
        ('grant',  '01 . 10 01 10 01 00 01 . 10 00', 'Selected source mask, one-hot when busy and 00 when idle. Selection alone does not pop a word.'),
        ('valid',  '1 1 1 1 1 1 0 1 1 1 0', 'The mux has selected a valid word, including during a stall.'),
        ('data',   'A0 . B0 A1 B1 A2 _ A3 . B2 _', 'Word presented to the sink. It must not change during an unaccepted offer.'),
        ('take',   '00 01 10 01 10 01 00 00 01 10 00', 'Per-source transfer mask, equal to grant when ready and 00 otherwise. Only the acknowledged queue advances.')],
       [(2, 'Grant 01 is not yet service',
         'Both sources request at edge 0. Preference 0 selects A0, but ready=0 leaves take at 00. The arbiter pins 01 and keeps preference 0. Only edge 1 takes A0, so B0 is still waiting.',
         'req,ready,prefer,pinned,grant,data,take'),
        (5, 'Count successful transfers',
         'Edges 2, 3 and 4 take B0, A1 and B1. Including edge 1, the accepted owners are 0, 1, 0, 1. A requesting loser keeps its head word; it never gets an acknowledgment just because ready is high.',
         'req,word0,word1,prefer,grant,data,take'),
        (7, 'Distinguish idle from contention',
         'Only source 0 requests at edge 5, so A2 transfers. Edge 6 has req=00. Both grant and take are 00 even with ready high. Preference 1 survives the idle edge.',
         'req,ready,prefer,grant,valid,take'),
        (9, 'A late arrival cannot replace A3',
         'At edge 7 only source 0 requests. The mux offers A3 and stalls. Source 1 arrives with B2 at edge 8 and would win a fresh tie, but pinned=01 overrides prefer=1. The sink takes the already offered A3.',
         'req,word1,ready,prefer,pinned,grant,data,take'),
        (11, 'Reopen selection after acceptance',
         'Edge 9 serves B2, the sole remaining request. Edge 10 is idle with preference back at 0. One-hot selection prevents double service; it cannot make a stalled sink accept a word.',
         'req,prefer,pinned,grant,data,take')],
       ('If ready also stayed low at edge 8, which word would the sink see at edge 9 with both requests still pending?',
        [('B2', 'Preference 1 wins only a new selection. The mux still owes the sink its stalled offer.'),
         ('A3', 'No service at edge 8 means the pin remains 01 and source 0 keeps A3 at its head.'),
         ('A4', 'Source 0 does not pop A3 until its own take bit is high.')], 1),
       ('Start again with both queues continuously requesting. The only ready edges through edge 10 are 2, 5, 6 and 10. When is source 1 served, and what kind of wait is bounded?',
        'Accepted owners are 0 at 2, 1 at 5, 0 at 6 and 1 at 10. Each continuously requesting source waits behind at most one other accepted word. There is no fixed cycle bound without a limit on downstream stalls.'),
       beat_arbiter, ('grant', 8, '10'), unit='cycle',
       timing='Read each column at its left rising edge, starting at 0. prefer and pinned are the state entering that edge. A nonzero take updates the queues and priority for the next column.')


def packet_arbiter(t):
    sources = ('A', 'B')
    first = 'A'
    owner = None
    waiting = {}
    accepted = dict.fromkeys(sources, 0)
    in_packet = None
    for edge in range(len(t['clk'])):
        assert t['clk'][edge] == 'P'
        offers = {}
        for key in sources:
            token = t[key + ' offer'][edge]
            if token != '_':
                data = token.removesuffix('!')
                assert data == key + str(accepted[key])
                offers[key] = (data, token.endswith('!'))
            if key in waiting:
                assert offers.get(key) == waiting[key]
        pick = owner or (first if first in offers else next(iter(offers), None))
        valid = pick in offers
        data, last = offers.get(pick, ('_', False))
        take = pick if valid and t['TREADY'][edge] == '1' else None
        assert t['lock'][edge] == (owner or 'free') and t['pick'][edge] == (pick or '_')
        assert t['TVALID'][edge] == str(int(valid)) and t['TDATA'][edge] == data
        assert t['TLAST'][edge] == (str(int(last)) if valid else '_')
        assert t['take'][edge] == (take or '_')
        waiting = {key: beat for key, beat in offers.items() if key != take}
        if valid:
            owner = pick  # even an unaccepted first offer must be retained
        if take is not None:
            assert in_packet is None or in_packet == take
            accepted[take] += 1
            in_packet = None if last else take
            if last:
                owner = None
                first = 'B' if take == 'A' else 'A'
        assert in_packet is None or owner == in_packet
    assert owner is None and in_packet is None and not waiting and all(accepted.values())


lesson('fabric/packet-lock', 291, 'AXI-Stream packet mux: release the lock on accepted TLAST',
       'Keep one untagged packet intact through a source bubble and a stalled ending, then hand the next packet to the waiting source.',
       'AXI4-Stream AXIS packet arbitration transaction lock grant hold TLAST TVALID TREADY TID noninterleaving mux',
       'Two buffered input heads feed one untagged AXI-Stream output. Start unlocked with A preferred. The first offer locks its source, even if stalled. An accepted TLAST unlocks and gives the other source first choice next time. This sink requires whole packets; tagged streams that can distinguish different TIDs may support interleaving. Packet locking is this mux’s policy.',
       ('Arm IHI 0051 · AXI-Stream transfer handshake, packet boundaries and TLAST',
        'https://developer.arm.com/documentation/ihi0051/latest/'),
       [('clk',     'P P P P P P P P P P', 'Rising edge shared by the buffered sources and the sink.'),
        ('A offer', 'A0 _ A1 A2! . . A3! . . .', 'Decoded input A: word label with ! for input TLAST=1. An x is a gap with input valid low.'),
        ('B offer', 'B0 . . . . . . . B1! _', 'Same notation for B. Data without ! has input TLAST=0. A waiting source retains the whole offer.'),
        ('lock',    'free A . . . . free B . free', 'Owner stored before this edge. Free means the mux may make a new choice.'),
        ('pick',    'A . . . . . B . . A', 'Source routed this cycle, including the locked source during a bubble. Not a transfer indication.'),
        ('TVALID',  '1 0 1 1 . . 1 . 1 1', 'Output word is valid. A locked but empty source makes this low even if the other source has data.'),
        ('TREADY',  '1 1 1 0 0 1 0 1 1 1', 'Sink acceptance capability. Only a simultaneous TVALID transfers a word.'),
        ('TDATA',   'A0 _ A1 A2 . . B0 . B1 A3', 'Output data labels show provenance for the lesson, not a TID field. An x is unused.'),
        ('TLAST',   '0 _ 0 1 . . 0 . 1 1', 'Output packet boundary marker. Meaningful only with TVALID and consumed only with TREADY.'),
        ('take',    'A _ A _ _ A _ B B A', 'Derived handshake annotation: source whose head was consumed, or x for no transfer.')],
       [(1, 'Begin A’s packet',
         'Both inputs have a word. With the lock free, A wins the initial tie. Edge 0 transfers A0 without TLAST. Keep routing A even though B0 is already waiting.',
         'A offer,B offer,lock,pick,TVALID,TREADY,TLAST,take'),
        (3, 'Keep ownership through a bubble',
         'A has no word at edge 1. The sink is ready, but TVALID is low: taking B0 here would put it inside A’s untagged packet. A1 transfers at edge 2 under the same lock.',
         'A offer,B offer,lock,pick,TVALID,TREADY,TDATA,take'),
        (6, 'Wait for all three signals',
         'A2 carries TLAST at edges 3 through 5. The first two samples have TREADY low, so A2 and its marker stay put. At edge 5, TVALID, TREADY and TLAST are all high. A2 transfers once and releases A for the next cycle.',
         'lock,TVALID,TREADY,TDATA,TLAST,take'),
        (8, 'Reserve B even before its first transfer',
         'At edge 6 the mux is free. A3 is a new packet, but B has preference. B0 stalls, so the mux stores B as owner and holds B0 until edge 7 accepts it. B0 has no end marker.',
         'A offer,B offer,lock,pick,TVALID,TREADY,TDATA,TLAST,take'),
        (10, 'Switch only between packets',
         'B1 transfers with TLAST at edge 8. A3 then begins and ends a one-word packet at edge 9. The sink received A0 A1 A2, then B0 B1, then A3, with no need for source tags.',
         'lock,pick,TVALID,TREADY,TDATA,TLAST,take')],
       ('Suppose TREADY rises one edge earlier, at edge 4. Both sources have their next offers available immediately. When can B0 first transfer?',
        [('Edge 4', 'Edge 4 still belongs to A2. One output can accept only one word on that edge.'),
         ('Edge 6', 'The lock needs no extra idle cycle. B can use the first ready edge after A2 transfers.'),
         ('Edge 5', 'A2 transfers at edge 4 and releases A. With TREADY still high, B wins the next choice and transfers at edge 5.')], 2),
       ('Keep the original timing but mark B0 as a one-word packet and remove B1. When do B0 and A3 finish? Does the stall at edge 6 still matter?',
        'Yes. B0 would present TLAST at edge 6 but would not transfer until edge 7. That accepted end releases B, so A3 finishes at edge 8, one edge earlier than in the trace.'),
       packet_arbiter, ('lock', 4, 'free'), unit='cycle',
       timing='Sample the offers and output at each left rising edge, starting at 0. lock is pre-edge state; pick drives this offer. A transfer changes the source head for the next column.')
