"""AXI-Stream: sample the bus at the marked rise, then update the observer."""
from kit import lesson


def arm(page, section):
    return ('Arm IHI 0051B · AXI-Stream · ' + section,
            'https://documentation-service.arm.com/static/64819f1516f0f201aa6b963c#page=' + str(page))


clock = 'Common AXI-Stream clock. Column numbers identify rising edges, starting at 0.'
valid = 'The transmitter offers a beat. It must keep the offer valid until accepted.'
ready = 'The receiver can take a beat. A transfer requires both TVALID and TREADY.'
last = 'The offered beat ends its packet only when it transfers.'


def edges(t):
    for i, clk in enumerate(t['ACLK']):
        assert clk == 'P'
        yield i


def bit(t, name, i):
    value = t[name][i]
    assert value in ('0', '1')
    return int(value)


def check(t, i, **values):
    for name, value in values.items():
        assert t[name][i] == str(value), (name, i, t[name][i], value)


def offer(t, i, held, fields, v='TVALID'):
    # The example sources hold the entire word, even the unused byte lanes.
    word = tuple(t[name][i] for name in fields)
    presented = bit(t, v, i)
    if held is not None:
        assert presented and word == held
    if not presented:
        assert all(x == '_' for x in word)
        return None
    assert '_' not in word and word[-1] in ('0', '1')
    return word


def octets(word, n):
    assert len(word) == 2 * n and all(c in '0123456789ABCDEF' for c in word)
    return [word[j-2:j] for j in range(2 * n, 0, -2)]


def mask(text, width):
    assert len(text) == width and set(text) <= set('01')
    return int(text, 2)


def positions(t):
    slots, held, packets = [], None, 0
    for i in edges(t):
        beat = offer(t, i, held, ('TDATA', 'TKEEP', 'TSTRB', 'TLAST'))
        take = bit(t, 'TREADY', i)
        held = beat if not take else None
        new, end = [], False
        if beat:
            word, k, s, eop = beat
            keep, strobe = mask(k, 4), mask(s, 4)
            assert not (strobe & ~keep)  # 01 is reserved, even on a pending offer.
            for lane, byte in enumerate(octets(word, 4)):
                flag = 1 << lane
                if take and keep & flag:
                    new.append(byte if strobe & flag else 'P')
            end = take and eop == '1'
        slots.extend(new)
        check(t, i, append=':'.join(new) or '_', span=len(slots),
              values=sum(x != 'P' for x in slots))
        if end:
            packets += 1
            slots.clear()
    assert held is None and not slots and packets > 0


lesson('streams/position-bytes', 198, 'AXI-Stream: keep the position, not the byte value',
       'Use TKEEP and TSTRB together to recover byte offsets when a packet contains both holes that must stay and padding that can go.',
       'AXI4-Stream position byte null data byte qualifier TSTRB TKEEP sparse offset packing TLAST',
       'One 32-bit stream. The receiver supports position and null bytes. It starts at offset 0, removes nulls and counts positions without inventing data. This source holds even unused bits during a stall. An x in append means no new slots.',
       arm(25, '§§2.4.1–2.4.2, 2.5.3 Table 2-3 · byte locations and qualifications'),
       [('ACLK', 'P P P P P P', clock),
        ('TVALID', '1 1 1 1 1 1', valid),
        ('TREADY', '1 0 0 1 1 1', ready),
        ('TDATA', '33EEAA11 6655BB44 . . CCCC8877 FFFF22CC', 'Hex, lane 0 at the right. Read the low byte first; not every visible value is data.'),
        ('TKEEP', '1011 1101 . . 0011 0011', 'Bits 3 through 0. A set bit preserves one logical slot; a clear bit marks a null lane.'),
        ('TSTRB', '1001 0101 . . 0011 0010', 'On kept lanes, 1 means valid data and 0 means position only. The pair (TKEEP,TSTRB) = (0,1) is reserved.'),
        ('TLAST', '0 0 0 0 1 1', last),
        ('append', '11:P:33 _ _ 44:55:P 77:88 P:22', 'Observer: slots accepted in stream order. P reserves a position; it is not a zero byte.'),
        ('span', '3 . . 6 8 2', 'Observer: packet length in slots including positions, through this edge. The next packet starts at zero.'),
        ('values', '2 . . 4 6 1', 'Observer: count of actual data bytes in that same packet, excluding positions and nulls.')],
       [(1, 'Read each pair from the right', 'At edge 0, lane 0 carries 11. Lane 1 has (keep, strobe) = (1,0): reserve offset 1 but ignore AA. Lane 2 has (0,0), so EE vanishes. Lane 3 places 33 at offset 2. Three slots hold two data values.', 'TDATA,TKEEP,TSTRB,append,span,values'),
        (3, 'Do not allocate on a stall', 'The next word is visible at 1 and 2, but TREADY is low. Neither the data nor the position in this word advances the packet. The source holds the masks with the word.', 'TVALID,TREADY,TDATA,TKEEP,TSTRB,span'),
        (4, 'Keep the trailing position', 'Edge 3 accepts 44, skips BB, accepts 55 and reserves a position in place of 66. The counts rise by three slots but only two values. Dropping that last position would shift the next word left by one byte.', 'TREADY,TDATA,TKEEP,TSTRB,append,span,values'),
        (6, 'Restart the offset after TLAST', 'Edge 4 adds 77 and 88 at offsets 6 and 7, closing an eight-slot packet with six values. Edge 5 accepts another TLAST, this time for a new packet. Its first slot is a position, so 22 lands at offset 1.', 'TLAST,append,span,values')],
       ('In the first packet, what is the zero-based offset of 77?',
        [('4', 'Four data values precede 77, but the two position bytes also consume space.'),
         ('6', 'Both accepted words before 77 contribute three slots each. Null lanes add nothing.'),
         ('8', 'That counts every bus lane in two words, including the removable EE and BB lanes.')], 1),
       ('Suppose lane 2 of the first word must reserve a position instead of disappearing. What masks would you send, and how would the first packet change?',
        'Use TKEEP=1111 and TSTRB=1001. EE still has no data meaning, but now reserves offset 2. The packet spans nine slots with six data bytes; 77 and 88 move to offsets 7 and 8.'),
       positions, ('append', 0, '11:33'), unit='cycle', scale=4,
       timing='Sample the bus at each left ACLK rise. append, span and values include that transfer, before clearing a finished packet.')


def route(t):
    partial, held = [[], []], None
    accepted = [0, 0]
    for i in edges(t):
        beat = offer(t, i, held, ('TDEST', 'TDATA', 'TLAST'))
        rd = [bit(t, 'ready0', i), bit(t, 'ready1', i)]
        dest = mask(beat[0], 1) if beat else None
        v = [int(dest == p) for p in range(2)]
        upstream = rd[dest] if beat else 0
        handshakes = [p for p in range(2) if rd[p] and v[p]]
        assert len(handshakes) == upstream
        held = beat if not upstream else None
        closed = '_'
        for p in handshakes:
            assert p == dest
            partial[p].extend(octets(beat[1], 1))
            accepted[p] += 1
            if beat[2] == '1':
                closed = str(p) + ':' + ''.join(partial[p])
                partial[p].clear()
        check(t, i, TREADY=upstream, valid0=v[0], valid1=v[1], closed=closed)
    assert held is None and all(accepted) and not any(partial)


lesson('streams/routing', 200, 'AXI-Stream: route TREADY back from the selected port',
       'Follow a stalled TLAST through a two-way TDEST demultiplexer and decide which receiver, if any, accepts each byte.',
       'AXI4-Stream TDEST demux routing backpressure selected TREADY destination TLAST',
       'An unbuffered 1-to-2 demultiplexer maps TDEST directly to port 0 or 1. One fixed TID, one data byte per beat. The selected port sees the input payload and TLAST unchanged. Only its ready matters; no input queue can absorb a stall.',
       arm(27, '§§2.2, 2.6–2.7 · handshake, packet boundaries and TDEST'),
       [('ACLK', 'P P P P P P P', clock),
        ('TVALID', '1 1 1 1 1 1 1', valid),
        ('TDEST', '1 1 1 1 1 0 0', 'Input routing bit. This design does not remap it.'),
        ('TDATA', 'A0 . A1 . . B0 .', 'One hex byte on the input and on the selected output.'),
        ('TLAST', '0 0 1 1 1 1 1', last),
        ('ready0', '1 0 1 1 1 0 1', 'TREADY driven by receiver 0, independent of receiver 1.'),
        ('ready1', '0 1 0 0 1 1 1', 'TREADY driven by receiver 1, independent of receiver 0.'),
        ('valid0', '0 0 0 0 0 1 1', 'Output 0 TVALID: an input offer addressed to 0, whether ready or not.'),
        ('valid1', '1 1 1 1 1 0 0', 'Output 1 TVALID: an input offer addressed to 1, whether ready or not.'),
        ('TREADY', '0 1 0 0 1 0 1', 'Ready returned to the input transmitter by the selected route.'),
        ('closed', '_ _ _ _ 1:A0A1 _ 0:B0', 'Receiver log: port and concatenated hex bytes of the packet completed here. An x means no completion.')],
       [(2, 'Only port 1 can take A0', 'At 0, TDEST=1 makes valid1 high even though ready1 is low. Port 0 has ready but no valid. At 1 the selected receiver raises ready1, so A0 crosses both interfaces on that edge.', 'TDEST,TDATA,ready0,ready1,valid0,valid1,TREADY'),
        (4, 'Keep the route with the tail', 'At 2 and 3, port 0 has room again, but A1 belongs to port 1. ORing the ready bits would let the source retire a byte that neither output received. Keep A1, TDEST and TLAST together until port 1 accepts.', 'TDATA,TDEST,TLAST,ready0,ready1,valid1,TREADY'),
        (5, 'Two ready ports, one delivery', 'Both ports are ready at 4. Only valid1 is asserted, so A1 completes A0A1 at port 1. There is no second copy at port 0.', 'ready0,ready1,valid0,valid1,closed'),
        (7, 'Switch after acceptance', 'B0 can now target port 0. At 5 the ready from port 1 no longer helps. At 6 the selected port takes B0 as a one-byte packet. TLAST stayed high across the change, but the accepted beats belong to different streams.', 'TDEST,TDATA,TLAST,ready0,valid0,TREADY,closed')],
       ('At edge 5, suppose ready0 were also high. Where would B0 transfer?',
        [('Both ports', 'Ready indicates capacity. Only port 0 has a matching valid.'),
         ('Port 1 only', 'Port 1 took the preceding packet. The new offer has TDEST=0.'),
         ('Port 0 only', 'TDEST selects valid0 and returns ready0. The B0 handshake would close its packet at 5.')], 2),
       ('If port 1 accepted A1 one edge earlier at 3, and the source immediately offered B0 next, when could each receiver finish? Keep ready0 as drawn.',
        'Port 1 would finish A0A1 at 3. At 4 the new TDEST=0 would select ready0=1, so port 0 could finish B0 there, before its low-ready interval.'),
       route, ('TREADY', 2, '1'), unit='cycle',
       timing='Each left ACLK rise samples both sides of the route together. closed records a completed packet just after that edge.')


def contexts(t):
    pending, held, finished = {}, None, set()
    for i in edges(t):
        beat = offer(t, i, held, ('TDEST', 'TID', 'TDATA', 'TLAST'))
        take = bit(t, 'TREADY', i)
        held = beat if not take else None
        result = '_'
        if beat:
            dest, ident, byte, eop = beat
            key = (dest, ident)
            assert dest == '3' and ident in ('2', '5')
            if take:
                pending.setdefault(key, []).extend(octets(byte, 1))
                if eop == '1':
                    result = ident + ':' + ''.join(pending.pop(key))
                    finished.add(key)
        def opened(ident):
            return ''.join(pending.get(('3', ident), [])) or '_'
        check(t, i, open2=opened('2'), open5=opened('5'), closed=result)
    assert held is None and not pending and len(finished) == 2


lesson('streams/id', 201, 'AXI-Stream: reassemble interleaved TIDs',
       'Track four packets on two interleaved streams that share a destination. Watch which packet each accepted TLAST closes.',
       'AXI4-Stream TID TDEST stream identity interleaving packet context TLAST ordering reassembly',
       'The receiver supports two interleaved streams, both initially empty. TDEST stays 3; TID is 2 or 5. Each transfer carries one data byte. This is not the continuous-packets profile. An x in the receiver log means empty or no completion.',
       arm(40, '§§2.6–2.7 and 4.1 · stream identity, packets and transfer interleaving'),
       [('ACLK', 'P P P P P P P P', clock),
        ('TVALID', '1 1 1 1 1 1 1 1', valid),
        ('TREADY', '1 0 1 1 1 1 0 1', ready),
        ('TDEST', '3 . . . . . . .', 'Destination. The pair (TID, TDEST) identifies a stream on this interface.'),
        ('TID', '2 5 . 2 5 2 5 .', 'Stream identifier. A new packet may reuse the same ID after the preceding one ends.'),
        ('TDATA', 'A0 B0 . A1 B1 A2 B2 .', 'One hex byte. The prefixes make the trace readable; the receiver uses the ID pair, not the data, to choose storage.'),
        ('TLAST', '0 1 1 1 0 1 1 1', last),
        ('open2', 'A0 . . _ _ _ _ _', 'Receiver log: accepted bytes still awaiting the end of the packet for (2,3).'),
        ('open5', '_ _ _ _ B1 . . _', 'Receiver log: accepted bytes still awaiting the end of the packet for (5,3).'),
        ('closed', '_ _ 5:B0 2:A0A1 _ 2:A2 _ 5:B1B2', 'Completion log: TID followed by that packet’s hex bytes in acceptance order.')],
       [(1, 'Open the first context', 'At 0, A0 transfers with TID=2 and TLAST low. Store it under (2,3). There is no separate start flag: this is the first transfer for that pair.', 'TID,TDEST,TDATA,TLAST,open2'),
        (3, 'Finish the younger packet first', 'B0 is the entire packet for (5,3). Its TLAST is visible at 1, but the stall postpones acceptance until 2. Record 5:B0 then. The A0 byte remains in open2.', 'TREADY,TID,TDATA,TLAST,open2,closed'),
        (4, 'Resume rather than restart', 'At 3, look up (2,3) before appending A1. Its TLAST closes A0A1 in that order. B0 appeared between these bytes on the bus but never entered this packet.', 'TDEST,TID,TDATA,open2,closed'),
        (6, 'Reuse IDs after their own boundaries', 'B1 at 4 starts a fresh packet for ID 5. A2 at 5 starts and ends another packet for ID 2. Reusing 2 does not recover A0 or A1; that context was cleared at 3.', 'TID,TDATA,TLAST,open5,closed'),
        (8, 'Drain only the selected context', 'At 6, B2 waits without entering the buffer. At 7 it appends to B1 and closes the second ID 5 packet. Both contexts are now empty.', 'TREADY,TID,TDATA,open5,closed')],
       ('Immediately after edge 5, what remains in the unfinished packets?',
        [('Only B1 for ID 5', 'A2 closed ID 2 immediately. ID 5 has accepted B1 but not its tail.'),
         ('B1 and A2 together', 'A common destination does not collapse different TID values into one stream.'),
         ('Nothing', 'The accepted TLAST at 5 closes only (2,3); it cannot clear (5,3).')], 0),
       ('If B0 carried TLAST=0 throughout its offer at 1 and 2, what would the receiver report for ID 5? Would ID 2 change?',
        'ID 5 would complete once, at 7, with B0B1B2. Neither intervening ID 2 boundary applies to it. ID 2 would still complete A0A1 at 3 and A2 at 5.'),
       contexts, ('closed', 3, '2:A1'), unit='cycle',
       timing='Each left ACLK rise samples one offer. open2, open5 and closed show receiver state and events after that edge.')


def downsize(t):
    fragments, held = [], None
    incoming, outgoing, packet_in, packet_out = [], [], [], []
    for i in edges(t):
        beat = offer(t, i, held, ('sTDATA', 'sTKEEP', 'sTLAST'), 'sTVALID')
        # Non-lookahead storage: readiness is based on occupancy before this edge.
        can_load, can_send = not fragments, bit(t, 'mTREADY', i)
        held = None if can_load else beat
        data, keep, last_bit = fragments[0] if fragments else ('_', '_', '_')
        check(t, i, sTREADY=int(can_load), mTVALID=int(bool(fragments)),
              mTDATA=data, mTKEEP=keep, mTLAST=last_bit)
        if fragments and can_send:
            fragments.pop(0)
            packet_out.extend(octets(data, 2)[:keep.count('1')])
            if last_bit == '1':
                outgoing.append(packet_out)
                packet_out = []
        if beat:
            word, k, eop = beat
            m = mask(k, 4)
            assert m and m & (m + 1) == 0 and (eop == '1' or m == 15)
            payload = octets(word, 4)[:m.bit_count()]
            if can_load:
                assert not fragments
                packet_in.extend(payload)
                if eop == '1':
                    incoming.append(packet_in)
                    packet_in = []
                for start in range(0, len(payload), 2):
                    pair = payload[start:start+2]
                    out_word = ''.join(reversed(pair + ['00'] * (2 - len(pair))))
                    out_mask = format((1 << len(pair)) - 1, '02b')
                    end = eop == '1' and start + len(pair) == len(payload)
                    fragments.append((out_word, out_mask, str(int(end))))
    assert held is None and not fragments and not packet_in and not packet_out
    assert incoming and outgoing == incoming


lesson('streams/width', 209, 'AXI-Stream: split a 32-bit word and place TLAST',
       'Downsize a packed seven-byte packet to 16 bits, retain the odd byte through a stall and locate the next packet’s first transfer.',
       'AXI4-Stream 32 to 16 downsizer width conversion packed TKEEP partial beat tail TLAST fragment',
       'One initially empty word register. Load only when empty before the edge; no bypass or simultaneous replacement. One fixed stream, low lanes first. Full nonfinal words, nonempty low-packed tails, no position bytes. Null output lanes are driven to zero here. Empty TLAST transfers are legal but outside this model. An x means no offer.',
       arm(22, '§2.4 pp. 2-22–2-23 · downsizing; §§2.5–2.6 · TKEEP and TLAST'),
       [('ACLK', 'P P P P P P P P P P P', clock),
        ('sTVALID', '1 1 1 1 1 1 1 1 1 0 0', 'Upstream source offers a 32-bit word to the converter.'),
        ('sTREADY', '1 0 0 0 1 0 0 0 1 0 1', 'The converter has room to load that word at this edge.'),
        ('sTDATA', '44332211 AA776655 . . . DDCCBB88 . . . _ _', 'Input hex word, lane 0 at the right. Each kept byte is data.'),
        ('sTKEEP', '1111 0111 . . . 0001 . . . _ _', 'Input byte mask, lane 3 to lane 0. Unkept high lanes are padding.'),
        ('sTLAST', '0 1 1 1 1 1 1 1 1 _ _', 'Marks the last input word of its packet.'),
        ('mTVALID', '0 1 1 1 0 1 1 1 0 1 0', 'A 16-bit output fragment is available from the register.'),
        ('mTREADY', '1 1 0 1 1 1 0 1 1 1 1', 'Downstream permission to take a fragment; high alone does not consume anything.'),
        ('mTDATA', '_ 2211 4433 . _ 6655 0077 . _ 0088 _', 'Output hex halfword, low byte first. Ignore any lane with its keep bit clear.'),
        ('mTKEEP', '_ 11 11 . _ 11 01 . _ 01 _', 'Two output mask bits: 11 carries both bytes, 01 just the low byte.'),
        ('mTLAST', '_ 0 0 0 _ 0 1 1 _ 1 _', 'A packet ends on the accepted final fragment of a final input word.')],
       [(1, 'Load before sending', 'At 0 the empty register takes 44332211. Output ready is already high, but the converter has no bypass, so the first output transfer must wait.', 'sTVALID,sTREADY,sTDATA,mTVALID,mTREADY'),
        (4, 'Drain the lower half first', 'At 1, 2211 sends bytes 11 then 22. The upper half 4433 stalls at 2 and transfers at 3. The input source holds AA776655 throughout: the converter was still occupied at the start of edge 3.', 'sTDATA,sTREADY,mTVALID,mTREADY,mTDATA,mTLAST'),
        (6, 'Split the mask with the data', 'At 4 the converter loads AA776655 with TKEEP=0111 and TLAST=1. The first fragment at 5 is 6655 with mask 11. Byte 77 still belongs to this packet, so this handshake cannot carry TLAST.', 'sTREADY,sTDATA,sTKEEP,sTLAST,mTDATA,mTKEEP,mTLAST'),
        (8, 'Preserve the odd byte and endpoint', 'Input lanes 3:2 have mask 01: discard AA and put 77 in output lane 0. Hold 0077, mask 01 and TLAST through edge 6. Edge 7 accepts the tail. The packet delivered 2 + 2 + 2 + 1 = 7 data bytes.', 'mTVALID,mTREADY,mTDATA,mTKEEP,mTLAST'),
        (11, 'Do not emit an empty upper half', 'The pending next packet enters at 8 with mask 0001. Its only fragment, 0088 with mask 01, carries TLAST at 9. The converter is empty at 10; it does not emit another fragment for DDCC.', 'sTREADY,sTDATA,sTKEEP,mTVALID,mTDATA,mTKEEP,mTLAST')],
       ('If AA776655 were offered with TKEEP=0011 and TLAST=1, what output would that word require here?',
        [('6655/11, then 0077/01', 'Mask 0011 excludes 77 as well as AA. Only the lower half has data.'),
         ('6655/11 with TLAST', 'Both kept lanes fit in the first fragment. It is also the last fragment, so it carries the endpoint.'),
         ('6655/11, then 0000/00 with TLAST', 'This converter puts the endpoint on the last nonempty fragment of a nonempty word. It adds no empty transfer.')], 1),
       ('Keep the original input queue and mTREADY through edge 5 as drawn. Extend the stall at 6 through 7, then keep mTREADY high from 8 onward. When can the 88 packet enter and leave?',
        'The 77 tail waits until 8. The register was occupied just before that edge, so 88 can enter only at 9. With no bypass, its first and only output transfer is at 10.'),
       downsize, ('mTKEEP', 7, '11'), unit='cycle', scale=4,
       timing='Sample s (input) and m (output) at each left ACLK rise. A load or fragment retirement changes the offers seen at the next rise.')


def limit(t):
    capacity, held, pending_out = 2, None, None
    balance, delivered, packet = capacity, [], []
    for i in edges(t):
        beat = offer(t, i, held, ('sTDATA', 'sTLAST'), 'sTVALID')
        ready_out = bit(t, 'mTREADY', i)
        allowed = balance > 0
        forward = beat if allowed else None
        if pending_out is not None:
            assert forward == pending_out
        upstream = allowed and ready_out
        spend = int(bool(forward) and ready_out)
        assert spend == int(bool(beat) and upstream)
        held = beat if not upstream else None
        pending_out = forward if not ready_out else None
        if spend:
            packet.extend(octets(forward[0], 1))
            delivered.append(forward)
            balance -= 1
            if forward[1] == '1':
                packet.clear()
        assert 0 <= balance <= capacity and balance + len(delivered) == capacity
        data, eop = forward or ('_', '_')
        check(t, i, sTREADY=int(upstream), mTVALID=int(bool(forward)),
              mTDATA=data, mTLAST=eop, spend=spend, tokens=balance)
    # Capture ends under backpressure: no implicit third debit or packet closure.
    assert balance == 0 and held and held[1] == '1' and packet and not pending_out


lesson('streams/rate', 214, 'AXI-Stream: spend one token per transferred beat',
       'Distinguish an output stall from an empty token budget and decide whether the receiver has seen the packet end.',
       'AXI4-Stream token bucket rate limiter throughput backpressure credit debit TVALID TREADY TLAST',
       'Local rate policy, not an AXI requirement: start with two tokens, no refill during capture. One token buys one accepted beat, not a packet. This unbuffered gate serves a single byte-wide stream. It may pause mid-packet. An x marks no valid output offer.',
       arm(18, '§§2.2 and 2.6 · handshake and packet boundaries; token policy is local'),
       [('ACLK', 'P P P P P P', clock),
        ('sTVALID', '1 1 1 1 1 1', 'The source offers a beat to the limiter, independently of the budget.'),
        ('sTREADY', '0 1 1 0 0 0', 'The gate returns downstream ready only while a token is available.'),
        ('sTDATA', 'A0 . A1 A2 . .', 'One input byte in hex. The source retains an unaccepted byte.'),
        ('sTLAST', '0 0 0 1 1 1', 'The source marks A2 as the final byte of this packet.'),
        ('mTVALID', '1 1 1 0 0 0', 'The gate offers the source beat when a token is available, without waiting for mTREADY.'),
        ('mTREADY', '0 1 1 1 0 1', 'Receiver capacity. Ready alone neither spends a token nor refills the budget.'),
        ('mTDATA', 'A0 . A1 _ _ _', 'Output byte of the eligible beat, unchanged.'),
        ('mTLAST', '0 0 0 _ _ _', 'Packet-end marker passed with the eligible beat, meaningful only with mTVALID.'),
        ('spend', '0 1 1 0 0 0', 'Accounting event: one token for mTVALID and mTREADY sampled high together.'),
        ('tokens', '2 1 0 . . .', 'Balance after this edge. The decision at the edge uses the preceding balance, initially two.')],
       [(1, 'Offer A0 without debiting it', 'Two tokens make A0 eligible at 0. The gate asserts output valid even though the receiver is stalled. No transfer occurs, so the gate must retain the offer and both tokens.', 'sTDATA,mTVALID,mTREADY,mTDATA,spend,tokens'),
        (2, 'Pay once for the held byte', 'At 1 the receiver raises ready. A0 now crosses both sides of the gate. Two visible cycles of A0 cost just one token because they contain one handshake.', 'sTREADY,mTVALID,mTREADY,mTDATA,spend,tokens'),
        (3, 'Use the last available token', 'The balance entering 2 is one. That is enough to transfer A1, despite the zero shown in the post-edge balance. A1 has no TLAST, so the packet remains open.', 'sTDATA,mTDATA,mTLAST,spend,tokens'),
        (6, 'Hold the endpoint upstream', 'A2 arrives with TLAST at 3. The receiver is ready at 3 and 5, but the empty gate offers nothing and keeps sTREADY low. The source retains A2. The receiver has A0 and A1, not a complete packet.', 'sTVALID,sTREADY,sTDATA,sTLAST,mTVALID,mTREADY,tokens')],
       ('Suppose the initial budget were one token instead of two. Which byte would still be at the input at edge 2?',
        [('A0', 'A0 would already have transferred at 1. The stall at 0 did not spend the token.'),
         ('A2', 'Reaching A2 would require a second accepted beat. The token was consumed by A0.'),
         ('A1', 'The source can advance after A0 transfers at 1, but the gate now lacks a token for A1.')], 2),
       ('With the original two tokens, add one refill just after edge 3, usable from 4. When would the receiver see a valid TLAST, and when would it close the packet?',
        'A2 and TLAST would be valid at 4, but mTREADY is low there. Hold that offer and the new token. At 5, ready returns, so A2 transfers, the packet closes and the balance returns to zero.'),
       limit, ('tokens', 0, '1'), unit='cycle',
       timing='At each left ACLK rise, sample both interfaces using the pre-edge budget. spend marks that transfer; tokens shows the post-edge balance.')
