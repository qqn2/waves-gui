from kit import lesson


ACE = 'https://documentation-service.arm.com/static/602a9df190ee6824a1e02b98'
CHI = 'https://documentation-service.arm.com/static/69e73291379d3e7aaa33ab54'


def check(t, i, fields):
    for name, expected in fields.items():
        assert t[name][i] == str(expected), (i, name, t[name][i], expected)


def mask(peers):
    return format(sum(1 << n for n in peers), '04b')


def filter_walk(t):
    addr = {'X': 0x1000, 'Y': 0x1400}
    bucket = lambda a: (a >> 6) & 15
    tags = [set() for _ in range(4)]
    directory = [set() for _ in range(16)]
    target = active = None
    pending, found, visited = set(), set(), set()
    for i, op in enumerate(t['Action']):
        line, fill = t['Line'][i], t['Fill at'][i]
        peer = reply = '_'
        if op == 'Fill':
            assert target is None and line in addr and fill in {'C0', 'C1', 'C2', 'C3'}
            n = int(fill[1])
            tags[n].add(addr[line])
            directory[bucket(addr[line])].add(n)
        elif op == 'Lookup':
            assert target is None and line == 'X' and fill == '_'
            target = addr[line]
            pending = directory[bucket(target)].copy()
        else:
            assert line == fill == '_' and target is not None and pending
            if op == 'Probe':
                assert active is None
                active = min(pending)
                peer = f'C{active}'
            else:
                assert op == 'Return' and active in pending and active not in visited
                peer = f'C{active}'
                hit = target in tags[active]
                reply = 'Hit' if hit else 'Miss'
                if hit:
                    found.add(active)
                visited.add(active)
                pending.remove(active)
                active = None
        possible = directory[bucket(addr['X'])]
        actual = {n for n, cache in enumerate(tags) if addr['X'] in cache}
        assert actual <= possible and found <= actual
        if target is not None:
            assert not visited & pending and visited | pending == possible
            assert actual - found <= pending
        check(t, i, {'Bucket': mask(possible), 'Holds X': mask(actual), 'Peer': peer,
                     'Reply': reply, 'Pending': mask(pending) if target is not None else '_',
                     'Found': mask(found) if target is not None else '_',
                     'Done': int(target is not None and not pending)})
    assert target is not None and active is None and not pending and found == actual
    assert visited - found and found


lesson('coherence/snoop-filter', 272, 'Snoop filter: a candidate is not a cache hit',
       'Use a coarse directory to skip two peers, then distinguish a harmless extra probe from a missed holder.',
       'snoop filter conservative positive alias tag directory sharer mask cache coherence',
       'Conceptual tag survey, not ACE signals. Four empty peers C0–C3, 64-byte lines, no evictions or races. A bucket records every peer with a line at index (address >> 6) & 15. X = 0x1000 and Y = 0x1400 both index 0. The survey checks all candidates in ascending order without changing tags. Arm specifies coverage, not this hash or search policy.',
       ('Arm IHI 0022H.c · D10.1–D10.3, external snoop filtering and allocation coverage, pp. 306–309', ACE + '#page=306'),
       [('Action', 'Fill Fill Lookup Probe Return Probe Return', 'One cache fill, directory lookup, tag probe or reply. An x means no field or event here.'),
        ('Line', 'Y X X _ _ _ _', 'Full line identity for a fill or lookup. Probes use the saved lookup key.'),
        ('Fill at', 'C1 C3 _ _ _ _ _', 'Peer installing this line. No fill occurs during the survey.'),
        ('Bucket', '0010 1010 . . . . .', 'Candidate bits C3 C2 C1 C0 in index 0. A set bit permits a tag match but does not promise one.'),
        ('Holds X', '0000 1000 . . . . .', 'Ground truth from full tags, for comparison only. The probe scheduler cannot see this mask.'),
        ('Peer', '_ _ _ C1 C1 C3 C3', 'Probe destination or responding peer. Only one probe is in flight.'),
        ('Reply', '_ _ _ _ Miss _ Hit', 'Full-tag result at that peer, not a directory result.'),
        ('Pending', '_ _ 1010 . 1000 . 0000', 'Candidates still owing an answer, including the peer currently being probed.'),
        ('Found', '_ _ 0000 . . . 1000', 'Confirmed holders from replies so far, using the same bit order.'),
        ('Done', '0 . . . . . 1', 'Survey complete: a lookup has started and no candidate is outstanding.')],
       [(2, 'Two tags share one bucket', 'C1 fills Y and sets bit 1. C3 fills X and sets bit 3. The filter sees 1010, but only bit 3 appears in Holds X. Every real holder must be covered; an extra bit just costs a probe.', 'Line,Fill at,Bucket,Holds X'),
        (4, 'Copy the candidates, not the answer', 'The X lookup copies 1010 to Pending. C0 and C2 are safe to skip. Probing C1 leaves its bit set until the reply, so a delayed answer cannot make the survey finish early.', 'Action,Peer,Bucket,Pending'),
        (5, 'Retire only the negative reply', 'C1 compares the complete tag and finds Y, not X. Its Miss clears bit 1 in Pending, leaving 1000. Bucket stays 1010 because Y is still resident.', 'Reply,Peer,Pending,Bucket,Done'),
        (7, 'Confirm C3 before closing', 'C3 returns Hit. Found gains bit 3 and Pending falls to 0000. Only now is the answer complete. A survey of tags alone neither invalidates X nor grants write permission.', 'Peer,Reply,Found,Pending,Done')],
       ('After C1 returns Miss, which peer still needs a probe?',
        [('None', 'A negative reply excludes only C1. Bit 3 is still pending.'),
         ('C3', 'Bit 3 was possible at lookup and has not yet answered.'),
         ('C0 and C2', 'Their bits were clear in a filter that covers every resident tag.')], 1),
       ('Suppose C0 also fills Z = 0x1800 before lookup. How many probes and hits now?',
        'Z also indexes 0, so the mask becomes 1011. Probe C0, C1 and C3: two misses and one hit. Found still ends at 1000; the collision changes traffic, not ownership.'),
       filter_walk, ('Pending', 4, '0000'),
       timing='One abstract event per position. Masks show the result after that event; spacing is not latency.')


def acquire(t):
    width, size, base = 32, 64, 0x2000
    peer_line = bytes([0x3A]) * width + bytes([0x6B]) * width
    requester, peer = 'I', 'SC'
    pending = snooped = responded = ack = False
    buffered, local = bytearray(), bytearray()
    for i, op in enumerate(t['Event']):
        snoop = cr = rr = last = data = '_'
        if op == 'AR':
            assert not pending and requester == 'I' and base % size == 0
            pending = True
            snoop = '0111'
        elif op == 'AC':
            assert pending and not snooped and peer == 'SC'
            snooped = True
            snoop = '0111'
        elif op == 'CR':
            assert snooped and not responded and peer == 'SC'
            # This clean responder elects to supply the line; it retains no copy.
            cr = format(1, '05b')
            responded, peer = True, 'I'
        elif op == 'CD':
            assert responded and len(buffered) < size and not local
            beat = peer_line[len(buffered):len(buffered) + width]
            buffered.extend(beat)
            last, data = int(len(buffered) == size), f'{beat[0]:02X}'
        elif op == 'R':
            assert peer == 'I' and len(buffered) == size and len(local) < size
            beat = buffered[len(local):len(local) + width]
            local.extend(beat)
            last, data = int(len(local) == size), f'{beat[0]:02X}'
            rr = '0000'  # IsShared=PassDirty=0, OKAY
            if last:
                requester = 'UC'
        elif op == 'RACK':
            assert not ack and requester == 'UC' and local == peer_line
            ack = True
        else:
            assert op == 'Store' and ack and requester == 'UC' and peer == 'I'
            local[0] = 0xE1
            data, requester = f'{local[0]:02X}', 'UD'
        check(t, i, {'Snoop': snoop, 'CRRESP': cr, 'RRESP': rr, 'Last': last,
                     'Data': data, 'Peer': peer, 'Local': requester, 'Filled B': len(local),
                     'Byte 0': '_' if requester == 'I' else f'{local[0]:02X}'})
    assert ack and requester == 'UD' and peer == 'I' and local == b'\xe1' + peer_line[1:]


lesson('coherence/read-unique', 278, 'ACE ReadUnique: fetch a line for a one-byte store',
       'Track a clean peer’s invalidation, both halves of a line fill and the later store that makes the requester dirty.',
       'AMBA ACE ReadUnique ARSNOOP ACSNOOP RACK RLAST unique clean invalidation partial store',
       'ACE, IHI 0022H.c. One aligned 64-byte line at 0x2000, Inner Shareable, Modifiable, normal non-exclusive access. AR uses INCR, ARLEN=1, ARSIZE=5; R and CD are 256 bits. Requester starts Invalid, sole peer SharedClean. No races or errors. The peer supplies clean data; this interconnect buffers the line before forwarding it. Local policy waits for RACK before storing 0xE1 at byte 0.',
       ('Arm IHI 0022H.c · D3.1.6, D3.2–3, D4.5.6 Table D4-11, D5.3.3 Table D5-9, D6.3–4', ACE + '#page=215'),
       [('Event', 'AR AC CR CD CD R R RACK Store', 'Accepted channel transfer, requester acknowledgement pulse or local store. An x means the field does not apply.'),
        ('Snoop', '0111 0111 _ _ _ _ _ _ _', 'ARSNOOP on AR and ACSNOOP on AC. Both encode ReadUnique here.'),
        ('CRRESP', '_ _ 00001 _ _ _ _ _ _', 'Peer response [4:0]: WasUnique, IsShared, PassDirty, Error, DataTransfer.'),
        ('RRESP', '_ _ _ _ _ 0000 0000 _ _', 'Requester response [3:0]: IsShared, PassDirty, then the two-bit AXI status. 0000 means unique, clean, OKAY.'),
        ('Last', '_ _ _ 0 1 0 1 _ _', 'CDLAST for snoop data or RLAST for read data. Each channel ends its own burst.'),
        ('Data', '_ _ _ 3A 6B 3A 6B _ E1', 'On CD and R the hex byte repeats across all 32 bytes. Store writes only the single shown byte.'),
        ('Peer', 'SC . I . . . . . .', 'Peer cache state after the event: SharedClean or Invalid. A response buffer can still supply CD.'),
        ('Local', 'I . . . . . UC . UD', 'Installed requester state: Invalid, UniqueClean or UniqueDirty. A partial fill is not installed.'),
        ('Filled B', '=0 . . . . 32 64 . .', 'Bytes accepted on R for the requester, not bytes collected by the interconnect on CD.'),
        ('Byte 0', '_ _ _ _ _ _ 3A . E1', 'First byte of the installed local line in hex. Hidden until the full fill is installed.')],
       [(2, 'Get data as well as permission', 'The requester lacks the other 63 bytes it must preserve. AR asks for the full line with ReadUnique. The interconnect sends the matching ReadUnique snoop on AC to the only possible peer.', 'Event,Snoop,Local,Peer'),
        (3, 'Drop the peer copy', 'The peer goes SC → I. CRRESP 00001 promises data but passes no dirty responsibility and retains no copy. A clean hit may supply data; this peer chooses to do so.', 'Event,CRRESP,Peer,Local'),
        (5, 'Collect two halves on CD', 'The snoop starts at the line base, so the implicit two-beat WRAP carries the 3A half then the 6B half. CDLAST closes that burst. The requester has still accepted zero bytes.', 'Event,Last,Data,Filled B'),
        (7, 'Install on the second R transfer', 'The two R transfers both report IsShared=0 and PassDirty=0. The first fills just 32 bytes. RLAST brings the count to 64; this cache installs UniqueClean with byte 0 still equal to 3A.', 'RRESP,Last,Data,Filled B,Local,Byte 0'),
        (9, 'Separate acknowledgement from modification', 'The requester pulses RACK for one cycle after the final R handshake. RACK acknowledges the read, not a write. The later local store changes byte 0 to E1 and moves UC → UD without another ownership request.', 'Event,Peer,Local,Byte 0')],
       ('With CR and both CD beats finished but only one R beat accepted, what can this cache do?',
        [('Store immediately', 'The chosen fill policy still lacks the upper 32 bytes.'),
         ('Pulse RACK', 'RACK cannot precede the cycle after the last R handshake.'),
         ('Keep 32 bytes pending', 'Only one R transfer has reached the requester. Wait for the second before installation.')], 2),
       ('Keep CD at 256 bits but narrow R to 128 bits. What changes in the request and acknowledgement?',
        'Keep the two CD beats. Use four 16-byte R beats, so ARLEN=3 and ARSIZE=4. RLAST is on beat four. The earliest RACK is the cycle after that beat handshakes, even if CD finished much earlier.'),
       acquire, ('Local', 5, 'UC'),
       timing='One transfer or local action per position; states are post-event. RACK occupies a later cycle than RLAST. Idle cycles are omitted.')


def snoop_port(t):
    cache = {'A': 'I', 'B': 'UD'}
    line = bytes([0xC4]) * 32 + bytes([0xD5]) * 32
    open_line = held_ac = None
    response, remaining = None, b''
    finished = set()
    for i, ac in enumerate(t['AC']):
        assert t['clk'][i] == 'P'
        ardy, crdy, drdy = (t[k][i] for k in ('ACREADY', 'CRREADY', 'CDREADY'))
        assert {ardy, crdy, drdy} <= {'0', '1'}
        if held_ac is not None:
            assert ac == held_ac
        held_ac = None
        # Sample the two output channels independently, from pre-edge state.
        check(t, i, {'CR': '_' if response is None else format(response, '05b'),
                     'CD': f'{remaining[0]:02X}' if remaining else '_',
                     'CDLAST': int(len(remaining) == 32) if remaining else '_'})
        if ac != '_':
            assert ac in cache and ac not in finished and open_line is None
            if ardy == '0':
                held_ac = ac
            else:
                open_line = ac
                old = cache[ac]
                dirty, unique = old == 'UD', old == 'UD'
                response = (int(unique) << 4) | (int(dirty) << 2) | int(dirty)
                remaining = line if dirty else b''
                cache[ac] = 'I'
        elif open_line is not None:
            if response is not None and crdy == '1':
                response = None
            if remaining and drdy == '1':
                remaining = remaining[32:]
            if response is None and not remaining:
                finished.add(open_line)
                open_line = None
        check(t, i, {'Open': open_line or '_', 'CD left': len(remaining)})
    assert finished == set(cache) and set(cache.values()) == {'I'}
    assert held_ac is open_line is response is None and not remaining


lesson('coherence/snoop-channels', 280, 'ACE snoops: separate AC, CR and CD handshakes',
       'Compare a miss with a dirty hit and count data transfers even when the snoop response is stalled.',
       'AMBA ACE CRRESP DataTransfer PassDirty WasUnique ACVALID CRREADY CDLAST backpressure',
       'ACE, IHI 0022H.c. Two serialized ReadUnique snoops (ACSNOOP=0111), no errors. A = 0x3000 is absent; B = 0x3040 is UniqueDirty. Each line is 64 bytes; CD is 256 bits, implicit WRAP from the base. This cache offers CR and any CD starting one cycle after AC acceptance, invalidating into a response buffer. No overlapping snoops.',
       ('Arm IHI 0022H.c · D3.6–D3.9, Table D3-21 and Fig. D3-1; D5.2.1 and D5.3.3', ACE + '#page=201'),
       [('clk', 'P P P P P P P P', 'Rising edge at the left of each cycle. Each channel transfers only with its own VALID and READY both high.'),
        ('AC', 'A _ B . _ _ _ _', 'ACVALID with address label from the interconnect. An x on AC, CR or CD means that channel’s VALID is low.'),
        ('ACREADY', '1 . 0 1 . . . .', 'Cache can accept the snoop address on this edge.'),
        ('CR', '_ 00000 _ _ 10101 . _ _', 'CRVALID with CRRESP[4:0] from the cache: WasUnique, IsShared, PassDirty, Error, DataTransfer.'),
        ('CRREADY', '1 . . . 0 1 . .', 'Interconnect can accept a snoop response, independent of the data handshake.'),
        ('CD', '_ _ _ _ C4 D5 . .', 'CDVALID with a hex byte repeated across the 32-byte beat. A held value is not another accepted transfer.'),
        ('CDREADY', '1 . . . . 0 . 1', 'Interconnect can accept one snoop data beat.'),
        ('CDLAST', '_ _ _ _ 0 1 . .', 'Marks the final offered CD beat. Meaningful only with CDVALID.'),
        ('Open', 'A _ _ B . . . _', 'Post-edge local tracker, not an ACE ID. Clears after CR and all required CD handshakes.'),
        ('CD left', '=0 . . 64 32 . . 0', 'Post-edge bytes the cache still owes on CD, counted from its own tag lookup.')],
       [(2, 'A needs a response but no data', 'AC accepts A on edge 0. On edge 1 the cache returns CRRESP 00000 for the miss. DataTransfer is clear, so the CR handshake alone closes A. CDREADY high does not create data.', 'AC,ACREADY,CR,CRREADY,CD,Open'),
        (4, 'Hold B until AC accepts it', 'At edge 2 ACREADY is low. The interconnect keeps B valid and unchanged through edge 3. Only that handshake opens B. The dirty line must supply 64 bytes; neither CR nor CD could precede acceptance.', 'AC,ACREADY,Open,CD left'),
        (5, 'Accept data while CR waits', 'On edge 4, CRRESP 10101 reports WasUnique, PassDirty and DataTransfer. CRREADY is low, but C4 transfers on CD. The cache still owes the response and 32 bytes. CDVALID does not wait for CRREADY.', 'CR,CRREADY,CD,CDREADY,CD left'),
        (7, 'Finish CR while CD waits', 'CR transfers on edge 5. CDREADY is low on edges 5 and 6, so D5 and CDLAST remain asserted and stable. Neither the response nor a stalled last beat clears the remaining 32 bytes.', 'CR,CRREADY,CD,CDREADY,CDLAST,CD left'),
        (8, 'Count the last beat once', 'Edge 7 finally accepts D5 with CDLAST. Both halves have now transferred and CR was already accepted. The tracker can retire B.', 'CD,CDREADY,CDLAST,Open,CD left')],
       ('What has crossed the interface by the end of edge 4 for B?',
        [('One CD beat, no CR', 'CDREADY accepts C4; CRREADY holds off the response.'),
         ('CR and one CD beat', 'CRVALID is high but its own READY is low.'),
         ('Only the AC request', 'A pending CR does not block an independently accepted CD beat.')], 0),
       ('If CDREADY stays high but CRREADY stays low through edge 6 and rises on edge 7, when can B retire?',
        'C4 and D5 transfer on edges 4 and 5, leaving zero CD bytes. CRRESP 10101 must stay valid and stable through edge 7. Only that CR handshake closes B; no further CD beat is needed.'),
       snoop_port, ('CD left', 5, '0'), unit='cycle',
       timing='Each column samples channel inputs and offers on its left rising edge. Open and CD left show state immediately after that edge.')


def home_read(t):
    width, size = 16, 64
    missing, received = set(), {}
    key = base = None
    for i, channel in enumerate(t['Channel']):
        if channel == 'REQ':
            assert key is None
            base = int(t['Address'][i], 16)
            assert base % size == 0
            key = ('R2', t['TxnID'][i])
            assert 0 <= int(key[1], 16) < 4096
            missing = set(range(0, size, width))
            check(t, i, {'Opcode': 'RdNoSnp', 'Route': f'{key[0]}>H7', 'Resp': '_',
                         'DataID': '_', 'Bytes': '_'})
        else:
            assert channel == 'DAT' and key and missing
            offset = min(missing)  # This Home sends ascending offsets, not a universal rule.
            address = base + offset
            did = (address >> 4) & 3
            block = bytes((address + n) & 255 for n in range(width))
            check(t, i, {'Opcode': 'CompData', 'Route': f'H7>{key[0]}', 'TxnID': key[1],
                         'Address': '_', 'Resp': '010', 'DataID': f'{did:02b}',
                         'Bytes': f'{block[0]:02X}-{block[-1]:02X}'})
            assert did not in received
            received[did] = block
            missing.remove(offset)
        check(t, i, {'Missing': mask({o // width for o in missing}), 'Done': int(not missing)})
    assert key and not missing and len(received) == size // width
    assert b''.join(received[k] for k in sorted(received)) == bytes((base + n) & 255 for n in range(size))


lesson('coherence/chi-read', 281, 'CHI ReadNoSnp: one completion, four DAT packets',
       'Match a Home response by TxnID and use DataID to decide when the entire 64-byte read has arrived.',
       'AMBA CHI CompData ReadNoSnp DAT REQ RSP DataID Order ExpCompAck ReadReceipt Home',
       'CHI Issue G, Fig. B2.2 alternative 1. RN-F R2 reads 64 aligned bytes of Normal non-snoopable memory from HN-F H7. Initially Invalid; SnpAttr=0, MemAttr=0000, Order=00, ExpCompAck=Excl=LikelyShared=0, AllowRetry=1, PCrdType=0. Successful Home response, 128-bit DAT, ascending addresses, no elision or retry. Each byte equals its address low byte. Link timing is omitted.',
       ('Arm IHI 0050G · B2.3.1.2 Fig. B2.2, B2.5.1.4, B2.8.4 Table B2.17, Tables B4.1 and B4.37', CHI + '#page=57'),
       [('Channel', 'REQ DAT DAT DAT DAT', 'One request packet followed by data packets. No standalone RSP packet is needed in this flow.'),
        ('Opcode', 'RdNoSnp CompData CompData CompData CompData', 'RdNoSnp abbreviates ReadNoSnp. CompData carries the combined completion and read data across multiple packets.'),
        ('Route', 'R2>H7 H7>R2 H7>R2 H7>R2 H7>R2', 'Decoded SrcID > TgtID. The Home itself returns the data, not a forwarding node.'),
        ('TxnID', '2A 2A 2A 2A 2A', 'Hex transaction ID chosen by R2, repeated on each packet returning to R2.'),
        ('Address', '4040 _ _ _ _', 'Hex byte address on REQ. An x marks a field not present or not applicable.'),
        ('Resp', '_ 010 010 010 010', 'CompData_UC encoding. For ReadNoSnp the requester ignores the cache state and assumes Invalid.'),
        ('DataID', '_ 00 01 10 11', 'Binary address bits [5:4] for a 128-bit data path, selecting a 16-byte slot within the line.'),
        ('Bytes', '_ 40-4F 50-5F 60-6F 70-7F', 'Inclusive hex payload range in increasing byte-address order. Each packet carries all 16 bytes.'),
        ('Missing', '1111 1110 1100 1000 0000', 'Local outstanding slots, high to low: 11, 10, 01, 00. A one means that slot is still needed.'),
        ('Done', '0 . . . 1', 'Local completion indication after all expected slots have arrived. Not a DAT last signal.')],
       [(1, 'Reserve four slots for R2:2A', 'ReadNoSnp targets a non-snoopable region. A 128-bit packet holds 16 bytes, so a 64-byte read opens four slots. Order=00 needs no ReadReceipt here, and ExpCompAck=0 selects no CompAck.', 'Channel,Opcode,Route,TxnID,Address,Missing'),
        (2, 'Identify the combined response', 'H7 targets R2 with TxnID 2A. CompData already carries the response on DAT; no separate Comp is pending. DataID 00 fills bytes 40–4F. The UC encoding does not grant coherent ownership for ReadNoSnp.', 'Opcode,Route,TxnID,Resp,DataID,Bytes'),
        (4, 'Use the slot number, not another completion', 'The same TxnID returns with DataIDs 01 and 10. Those put 50–5F and 60–6F into different slots. Missing is now 1000: 48 bytes are here, but one quarter is still owed.', 'TxnID,DataID,Bytes,Missing,Done'),
        (5, 'Close on complete coverage', 'DataID 11 supplies addresses 0x4070–0x407F. The mask becomes zero and R2 can retire the read. This is one multi-packet response, not four independent completions or a request for a final RSP.', 'Channel,DataID,Bytes,Missing,Done')],
       ('Immediately after DataID 10, what is still due?',
        [('A separate Comp on RSP', 'The selected Home path already carries the completion in CompData.'),
         ('Sixteen bytes on DAT', 'Mask 1000 names the remaining slot 11. It covers 0x4070 through 0x407F.'),
         ('A CompAck from R2', 'ExpCompAck is zero and the read payload is not yet complete.')], 1),
       ('With a 256-bit DAT path and the same aligned 64-byte read, which DataIDs carry which bytes?',
        'Two packets now carry 32 bytes each. DataID is address bit 5 followed by zero: 00 for 40–5F and 10 for 60–7F. The second packet is not numbered 01. Both still carry TxnID 2A.'),
       home_read, ('DataID', 3, '01'),
       scale=4, timing='One decoded packet per position at R2. Missing and Done update after each packet. Link credits and elapsed cycles are not shown.')


def retry_queue(t):
    # (original TxnID, address); only one requester and one unmapped Home.
    reads = {'A': ('0A', 0x5000), 'B': ('0B', 0x5040)}
    live, needs, resent = {}, {}, {}
    bank = {('H7', kind): 0 for kind in (3, 5)}
    link = 4
    grants = 0
    for i, new in enumerate(t['New']):
        rsp, rxid, kind = (t[k][i] for k in ('RSP', 'RxID', 'RxType'))
        txid = allow = use = '_'
        eligible = [tid for tid, pool in needs.items() if bank[pool]]
        if new != '_':
            assert new in reads and not eligible
            txid, address = reads[new]
            assert txid not in live and address % 64 == 0
            live[txid] = address
            allow, use = 1, 0
        elif eligible and link:
            txid = eligible[0]
            pool = needs.pop(txid)
            assert txid in live and txid not in resent and bank[pool] > 0
            bank[pool] -= 1
            allow, use = 0, pool[1]
            resent[txid] = live[txid]
        if txid != '_':
            assert link > 0 and rsp == '_'
            link -= 1
        if rsp == '_':
            assert rxid == kind == '_'
        else:
            assert kind in {'3', '5'}
            pool = ('H7', int(kind))
            if rsp == 'RetryAck':
                assert rxid in live and rxid not in needs and rxid not in resent
                needs[rxid] = pool
            else:
                assert rsp == 'Grant' and rxid == '00'
                bank[pool] += 1
                grants += 1
        assert sum(bank.values()) == grants - len(resent) and min(bank.values()) >= 0
        ready = next((tid for tid, pool in needs.items() if bank[pool]), '_')
        check(t, i, {'ReqID': txid, 'AllowRetry': allow, 'ReqType': use,
                     'P bank': f"{bank['H7', 3]}:{bank['H7', 5]}", 'Eligible': ready, 'REQ L': link})
    assert not needs and not sum(bank.values()) and not link
    assert live == resent == dict(reads.values()) and grants == len(reads)


lesson('coherence/chi-retry', 282, 'CHI retry: match RetryAck with a protocol credit',
       'Follow two ReadOnce requests through opposite response orders and spend the correct credit exactly once per retry.',
       'AMBA CHI RetryAck PCrdGrant PCrdType AllowRetry P-Credit L-Credit protocol credit ReadOnce reissue',
       'CHI Issue G. RN-F R2 sends two aligned 64-byte ReadOnce requests to one HN-F H7, no remapping. Snoopable Normal memory, SnpAttr=1, MemAttr=0101, Order=00, ExpCompAck=Excl=LikelyShared=0. R2 holds neither line (both Invalid); no competing local allocation during retry. H7 uses types 3 and 5. R2 starts with four REQ link credits, no returns in this interval and an empty protocol bank. It keeps the same TxnIDs and retries at the next position once eligible. No cancellation; the trace ends before data returns.',
       ('Arm IHI 0050G · B2.5.5 Fig. B2.33, B2.9–B2.9.3 Fig. B2.46, Tables B4.1, B4.37 and B14.2.1', CHI + '#page=170'),
       [('New', 'A B _ _ _ _ _ _', 'New read A at 0x5000 or B at 0x5040. An x means no event, field or eligible request in that lane.'),
        ('RSP', '_ _ RetryAck Grant Grant _ RetryAck _', 'Incoming response from H7 to R2. Grant abbreviates PCrdGrant. These are arrivals, not necessarily send order.'),
        ('RxID', '_ _ 0A 00 00 _ 0B _', 'Hex RSP TxnID. RetryAck identifies the refused attempt; PCrdGrant uses zero, not a request tag.'),
        ('RxType', '=_ _ 3 5 3 _ 5 _', 'RSP PCrdType: required class on RetryAck, supplied class on PCrdGrant.'),
        ('ReqID', '0A 0B _ _ _ 0A _ 0B', 'Outgoing ReadOnce TxnID, hex. The original request is saved and its ID reused here by choice.'),
        ('AllowRetry', '1 1 _ _ _ 0 _ 0', 'Outgoing REQ bit. One permits RetryAck; zero marks the credited reissue in this flow.'),
        ('ReqType', '=0 0 _ _ _ 3 _ 5', 'Outgoing PCrdType, zero for each first attempt and the matching type on each credited retry.'),
        ('P bank', '0:0 . . 0:1 1:1 0:1 . 0:0', 'Unspent H7 protocol credits after this event, shown as type 3 count : type 5 count.'),
        ('Eligible', '_ _ _ _ 0A _ 0B _', 'Saved TxnID with both RetryAck and an available matching H7 credit after this event. Not a link signal.'),
        ('REQ L', '=3 2 . . . 1 . 0', 'Remaining REQ link credits at R2. Each outgoing request flit spends one; incoming RSP traffic uses a different channel.')],
       [(2, 'Send two first attempts', 'A and B each use AllowRetry=1 and PCrdType=0. Their REQ flits consume two of four link credits. The remaining two can transport requests but cannot authorize a protocol retry.', 'New,ReqID,AllowRetry,ReqType,REQ L'),
        (4, 'A waits despite an available grant', 'RetryAck for 0A asks for type 3. A type 5 grant arrives next with TxnID zero. R2 saves it under H7 and type 5, not under an inferred request ID. Bank 0:1 cannot satisfy A, and B has not received its RetryAck.', 'RSP,RxID,RxType,P bank,Eligible,REQ L'),
        (6, 'Spend the type 3 credit', 'The type 3 grant moves the bank to 1:1. A is eligible. R2 reissues A with AllowRetry=0 and PCrdType=3, spending one protocol credit and one REQ link credit. H7 must accept the credited retry; that does not mean data has returned.', 'RxType,Eligible,ReqID,AllowRetry,ReqType,P bank,REQ L'),
        (8, 'Use the earlier grant for B', 'RetryAck for 0B names type 5. That pool already holds one grant, so no second grant is needed. Reissuing B spends it and the last REQ link credit. Both reads still await completion.', 'RSP,RxID,RxType,P bank,Eligible,ReqID,ReqType,REQ L')],
       ('Just after the first grant at position 3, which read may R2 retry?',
        [('A, because it saw RetryAck', 'A needs a type 3 grant from H7. Two free REQ link credits cannot substitute.'),
         ('B, because type 5 arrived', 'The grant has no transaction association. B still needs its own RetryAck.'),
         ('Neither read', 'A lacks the right credit and B lacks RetryAck. Save the type 5 credit.')], 2),
       ('If both RetryAcks instead specify type 3 and only one type 3 grant has arrived, how many reads can be retried with two REQ link credits?',
        'Only one. R2 may choose either acknowledged read of that class. The reissue spends the sole H7 type 3 credit and one link credit. The other read still needs a second matching protocol grant.'),
       retry_queue, ('ReqType', 5, '5'),
       timing='One received RSP or transmitted REQ per position at R2. Balances and eligibility are post-event. Positions do not imply cycle latency.')
