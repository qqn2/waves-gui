from kit import lesson


CXL = 'https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-3.1-Specification.pdf'
UCIE = 'https://www.uciexpress.org/_files/ugd/0c1418_bb24a8cef1b042c0a379f47e8fb39d13.pdf'


def clean_invalidate(t):
    device, host_byte = 'S', 0x3A
    want = writable = False
    outstanding = hit = None
    stores = 0
    for i, event in enumerate(t['Event']):
        req_id, store = t['H2D ID'][i], t['Store'][i]
        request = response = reply_id = '_'
        assert (req_id != '_') == (event == 'Issue')
        assert (store != '_') == (event == 'Store')
        if event == 'Upgrade':
            assert not want and not writable
            want = True
        elif event == 'Issue':
            assert want and outstanding is None
            outstanding, request = req_id, 'SnpInv'
        elif event == 'Probe':
            assert outstanding is not None and hit is None
            assert device in ('S', 'I')
            hit, device = device, 'I'
        elif event == 'Reply':
            assert outstanding is not None and hit is not None and device == 'I'
            response = 'RspIHitSE' if hit == 'S' else 'RspIHitI'
            reply_id = outstanding
            outstanding = hit = None
            # This device was the host's only remaining coherence dependency.
            writable, want = want, False
        else:
            assert event == 'Store' and writable and outstanding is None
            host_byte = int(store, 16)
            assert 0 <= host_byte < 256
            stores += 1
        assert not writable or device == 'I'
        assert t['H2D Req'][i] == request and t['D2H Rsp'][i] == response
        assert t['D2H ID'][i] == reply_id and t['Device'][i] == device
        assert t['Pending'][i] == str(int(outstanding is not None))
        assert t['May write'][i] == str(int(writable))
        assert t['Host byte'][i] == f'0x{host_byte:02X}'
    assert stores == 1 and writable and not want and outstanding is None and hit is None


lesson('chiplets/cxl-cache', 557, 'CXL.cache: clear a clean sharer before a store',
       'Follow SnpInv from a host upgrade to the matching device response. Distinguish invalidating a copy from learning that it is gone.',
       'CXL.cache coherence host snoop SnpInv RspIHitSE H2D D2H UQID shared ownership invalidation',
       'CXL 3.1, one host-memory line. The requester already has clean data (byte 0x3A); a device holds a clean Shared copy. Its reply is the last permission check in this host model. No races, dirty data or refills. Q7 names a host tracking entry; x means no message or operand.',
       ('CXL 3.1 §3.2.4.3 and §3.2.4.3.3 (p. 123), Table 3-26 and §3.2.4.4.2 (pp. 124–125) · snoop replies and SnpInv', CXL + '#page=123'),
       [('Event', 'Upgrade Issue Probe Reply Store', 'Host intent, snoop issue, device lookup, host receipt of the response, then a local write. These are milestones, not five packets.'),
        ('H2D Req', '_ SnpInv _ _ _', 'Host-to-device request to invalidate the addressed line in the device caches.'),
        ('H2D ID', '_ Q7 _ _ _', 'UQID assigned by the host to this snoop.'),
        ('Device', 'S . I . .', 'Device copy after each event: S is clean Shared; I is Invalid.'),
        ('D2H Rsp', '_ _ _ RspIHitSE _', 'Device-to-host response: a clean hit, now invalid. This reply carries no line data.'),
        ('D2H ID', '_ _ _ Q7 _', 'Returning UQID that selects the waiting host entry.'),
        ('Pending', '0 1 1 0 0', 'Host still awaits a response to an issued snoop.'),
        ('May write', '0 0 0 1 1', 'Local host permission after all checks; not a CXL grant field.'),
        ('Store', '_ _ _ _ 0x5C', 'New byte supplied by the host requester, not by the device.'),
        ('Host byte', '0x3A . . . 0x5C', 'Tracked byte in the requester’s copy, not the contents of backing memory.')],
       [(2, 'Reserve the host entry', 'Having 0x3A lets the requester read, not overwrite, the shared line. At position 1 the host sends SnpInv with Q7. The host now waits for evidence that this device has given up its copy.', 'Event,H2D Req,H2D ID,Pending,Host byte'),
        (3, 'Invalidate at the device', 'The probe hits S and changes the copy to I. The device remembers that it hit a clean line. The host has not seen the outcome yet, so Pending remains high and May write stays low.', 'Device,Pending,May write'),
        (4, 'Match the clean-hit response', 'RspIHitSE returns Q7. The host can retire this snoop without receiving data: the device had no newer dirty bytes. In this example no other sharer is outstanding, so the local permission check now passes.', 'D2H Rsp,D2H ID,Pending,May write'),
        (5, 'Use the permission', 'Only the store at position 4 replaces 0x3A with 0x5C. The snoop removed a conflicting copy; it neither read device memory nor wrote the new byte.', 'May write,Store,Host byte,Device')],
       ('If the response is delayed after the probe, what does the host retain?',
        [('Q7 and no write permission', 'Yes. The device is already in I, but the host still needs the matching reply.'),
         ('Permission and a new byte', 'Neither follows from a remote lookup. The host must receive the reply, then perform its store.'),
         ('A request for dirty data', 'The device held a clean copy. No modified data needs to come back.')], 0),
       ('Add a second clean sharer. Q7 returns at position 3 and the other reply at 5. If a store takes a separate event, when can it first appear?',
        'Q7 leaves one snoop pending. The last reply clears that count at 5, so the first separate store event is position 6. The first reply certifies only its own device.'),
       clean_invalidate, ('May write', 2, '1'), scale=4,
       timing='Each position is one ordered event. State is shown after the event; transport and lookup latencies are not to scale.')


def tagged_reads(t):
    # Byte-replicated lines. Device service order and the host tag table are separate.
    memory = {a: bytes([b]) * 64 for a, b in ((0x1000, 0x31), (0x1040, 0x72), (0x1080, 0x9B))}
    queue, pending, received = [], {}, {}
    for i, pick in enumerate(t['Schedule']):
        addr, tag = t['M2S addr'][i], t['M2S tag'][i]
        reply = matched = fill = '_'
        if pick == 'Issue':
            op = 'MemRd'
            a = int(addr, 16)
            assert a % 64 == 0 and a in memory and tag != '_' and tag not in pending
            queue.append((tag, a))
            pending[tag] = a
        else:
            assert pick in ('Oldest', 'Newest') and queue and addr == tag == '_'
            op = 'MemData'
            reply, a = queue.pop(0 if pick == 'Oldest' else -1)
            line = memory[a]
            target = pending.pop(reply)
            assert target == a and len(line) == 64 and len(set(line)) == 1
            matched, fill = f'0x{target:X}', f'0x{line[0]:02X}'
            received[target] = line
        assert len(queue) == len(pending)
        assert t['Message'][i] == op and t['S2M tag'][i] == reply
        assert t['Line fill'][i] == fill and t['Matched'][i] == matched
        assert t['Open'][i] == str(len(pending))
    assert not queue and not pending and received == memory


lesson('chiplets/cxl-mem', 559, 'CXL.mem: match a Type 3 read and reuse its tag',
       'Route a returning MemData line to its request even when the newer read finishes first and its tag is used again.',
       'CXL.mem Type 3 expansion HDM-H M2S MemRd S2M DRS MemData tag scoreboard out of order',
       'CXL 3.1 Type 3, one HDM-H region. MemRd uses No-Op for SnpType and MetaField; success needs MemData only. This host chooses distinct live tags. Each 64-byte line repeats one byte: 0x1000 → 0x31, 0x1040 → 0x72, 0x1080 → 0x9B. No writes or poison. x means not applicable.',
       ('CXL 3.1 Tables 3-34, 3-52, 3-53 (pp. 148, 158–159) and C-6 (p. 1163) · reflected Tag and HDM-H requests', CXL + '#page=1163'),
       [('Schedule', 'Issue Issue Newest Issue Oldest Oldest', 'Model input: issue a read or service the newest or oldest outstanding one. Not a protocol field.'),
        ('Message', 'MemRd MemRd MemData MemRd MemData MemData', 'MemRd is a host M2S request; MemData is the device S2M data response (DRS).'),
        ('M2S addr', '0x1000 0x1040 _ 0x1080 _ _', 'Aligned byte address on a read request, shown in hex.'),
        ('M2S tag', 'T5 T8 _ T8 _ _', 'Host entry chosen for this request. T5 and T8 are symbolic tag names.'),
        ('S2M tag', '_ _ T8 _ T5 T8', 'Tag reflected by the responding device from the selected request.'),
        ('Line fill', '_ _ 0x72 _ 0x31 0x9B', 'One hex byte repeated 64 times to represent the full returned line.'),
        ('Matched', '_ _ 0x1040 _ 0x1000 0x1080', 'Address recovered by the host from its live tag table, not an address sent with MemData.'),
        ('Open', '1 2 1 2 1 0', 'Number of reads still waiting for data, initially zero.')],
       [(2, 'Keep two destinations', 'Record T5 → 0x1000 and T8 → 0x1040. These requests carry no read data. The host keeps both destinations until the corresponding lines arrive.', 'Message,M2S addr,M2S tag,Open'),
        (3, 'Route by tag, not age', 'The device services its newest read. T8 routes the 0x72 line to 0x1040, leaving T5 open. For this HDM-H read there is no separate no-data completion to wait for.', 'Schedule,S2M tag,Line fill,Matched,Open'),
        (4, 'Reuse the free entry', 'At position 3 the host binds T8 to 0x1080. It has two live reads again, but only T5 still refers to an address from the first pair.', 'M2S addr,M2S tag,Open'),
        (6, 'Look up the current binding', 'The older T5 response supplies 0x31 to 0x1000. The next T8 delivers 0x9B to 0x1080, not 0x1040. Each response removes just its own table entry.', 'S2M tag,Line fill,Matched,Open')],
       ('Immediately after position 3, which tag-to-address entries are live?',
        [('T8 → 0x1040 only', 'That binding retired with the first MemData. The original T5 is still outstanding.'),
         ('T5 → 0x1000; T8 → 0x1080', 'Correct. The second use of T8 starts after the first response freed it.'),
         ('T5 → 0x1080; T8 → 0x1000', 'The new address uses T8. The older read retains the T5 it was issued with.')], 1),
       ('Select Newest instead of Oldest at position 4, then drain the remaining read. Which lines arrive and how many reads remain after each?',
        'T8 first returns 64 copies of 0x9B for 0x1080, leaving one read. T5 then returns 64 copies of 0x31 for 0x1000, leaving zero. The earlier 0x72 delivery is unchanged.'),
       tagged_reads, ('Matched', 5, '0x1040'),
       scale=4, timing='One complete decoded request or response per position. The host table reflects that message; gaps and flit boundaries are omitted.')


def interleaved_memory(t):
    banks = {'A': {}, 'B': {}}
    written, read_back = set(), set()
    for i, raw in enumerate(t['HPA']):
        hpa = int(raw)
        assert 0 <= hpa < 512 * 2**20 and hpa % 64 == 0
        stripe, offset = divmod(hpa, 256)
        row, way = divmod(stripe, 2)
        port = ('A', 'B')[way]
        dpa = row * 256 + offset
        assert dpa < 256 * 2**20 and hpa == ((dpa >> 8) << 9) | (way << 8) | (dpa & 255)
        for name, value in (('Stripe', stripe), ('Within', offset), ('HPA[8]', way),
                            ('Target', port), ('Local row', row), ('DPA', dpa)):
            assert t[name][i] == str(value)
        w = t['Write'][i]
        result = '_'
        if w != '_':
            assert 0 <= int(w, 16) <= 255 and dpa not in banks[port]
            banks[port][dpa] = bytes([int(w, 16)]) * 64
            written.add(hpa)
        else:
            assert dpa in banks[port] and hpa in written
            result = f'0x{banks[port][dpa][0]:02X}'
            read_back.add(hpa)
        assert t['Read'][i] == result
    assert all(banks.values()) and written == read_back
    assert len(written) == sum(map(len, banks.values()))


lesson('chiplets/hdm', 565, 'CXL HDM: remove the stripe bit to find the local address',
       'Route 256-byte stripes to two targets, then read back distinct lines that share the same numeric device address.',
       'CXL 3.1 HDM decoder host managed device memory HPA DPA interleave granularity ways target list address map',
       'CXL 3.1, one active 512 MiB window at host address 0. A single routing level selects A then B; both endpoint decoders start at DPA 0. Two ways, 256-byte granularity, no XOR. Ordered 64-byte accesses bypass caches; each write fills a line. Addresses and offsets are decimal bytes; data is hex. x means no transfer in that direction.',
       ('CXL 3.1 §8.2.4.20 · IG/IW (p. 561), Host Bridge and Upstream Switch Port Decode Flow and Device Decode Logic (pp. 567–568)', CXL + '#page=567'),
       [('HPA', '0 256 512 832 256 0 832 512', 'Host physical byte address presented to the routing decoder.'),
        ('Stripe', '0 1 2 3 1 0 3 2', 'Global stripe number: integer quotient of HPA divided by 256.'),
        ('Within', '0 0 0 64 0 0 64 0', 'Remainder within the stripe, preserved in the endpoint address.'),
        ('HPA[8]', '0 1 0 1 1 0 1 0', 'Way selector here: bit 8 is the low bit of the stripe number.'),
        ('Target', 'A B A B B A B A', 'Downstream target selected from the ordered list [A, B].'),
        ('Local row', '0 0 1 1 0 0 1 1', 'Index of the 256-byte stripe within that target, not a DRAM row.'),
        ('DPA', '0 0 256 320 0 0 320 256', 'Device physical byte address: local row × 256 + Within.'),
        ('Write', '0x11 0x22 0x33 0x44 _ _ _ _', 'Repeated byte written into the selected line.'),
        ('Read', '_ _ _ _ 0x22 0x11 0x44 0x33', 'Repeated byte returned from the selected target and DPA.')],
       [(2, 'Select two different address spaces', 'HPA 0 selects A. HPA 256 sets bit 8 and selects B. Removing the selector gives DPA 0 in both cases, but A:0 stores 0x11 and B:0 stores 0x22.', 'HPA,HPA[8],Target,DPA,Write'),
        (3, 'Advance the local stripe', '512 divided by 256 gives stripe 2. Its even parity routes back to A. Dividing stripe 2 by two ways gives local row 1, so A receives DPA 256, not 512.', 'HPA,Stripe,Target,Local row,DPA'),
        (4, 'Preserve the low eight bits', '832 = 3 × 256 + 64. Stripe 3 maps to B, local row 1. Add the untouched 64-byte offset to 256: the 0x44 line lands at B:320.', 'HPA,Stripe,Within,Target,DPA,Write'),
        (8, 'Read by target and address', 'The first two reads both use DPA 0, but B returns 0x22 and A returns 0x11. Reads of B:320 and A:256 recover 0x44 and 0x33. Decode is part of routing each access, not a separate memory command.', 'HPA,Target,DPA,Read')],
       ('Which target and local address would an access to HPA 960 select?',
        [('A:448', 'The local address is right, but 960 is in odd stripe 3. That selects B.'),
         ('B:192', '192 is only the offset within stripe 3. Include B’s previous 256-byte stripe.'),
         ('B:448', 'Yes. Stripe 3 selects B, and local row 1 plus 192 bytes gives DPA 448.')], 2),
       ('Reverse the mapping: which HPA selects B at DPA 576, and which HPA selects A at the same DPA?',
        '576 is local row 2 plus 64 bytes. Insert the way bit: B uses global stripe 2 × 2 + 1 = 5, so HPA 1344. A uses stripe 4, so HPA 1088. The 64-byte offset survives in both.'),
       interleaved_memory, ('DPA', 3, '64'),
       timing='One completed line access per position. Routing, endpoint translation and the memory effect share a column; no bus latency is implied.')


def collect_flits(t):
    partial, stalled, completed = [], None, 0
    for i, block in enumerate(t['Slice']):
        assert t['clk'][i] == 'P'
        valid, ready = t['Valid'][i], t['Ready'][i]
        assert valid in '01' and ready in '01' and (block != '_') == (valid == '1')
        if stalled is not None:
            assert valid == '1' and block == stalled
        take = valid == ready == '1'
        stalled = block if valid == '1' and not take else None
        start = complete = '_'
        if take:
            start = str(len(partial) * 64)
            partial.append(block)
            if len(partial) * 64 == 256:
                complete = ''.join(partial)
                partial.clear()
                completed += 1
        assert 0 <= len(partial) < 4
        assert t['Take'][i] == str(int(take)) and t['Offset'][i] == start
        assert t['Partial'][i] == (''.join(partial) or '_')
        assert t['Buffered'][i] == str(len(partial) * 64) and t['Complete'][i] == complete
    assert completed == 2 and not partial and stalled is None


lesson('chiplets/ucie-flit', 569, 'UCIe 1.1: assemble a 256-byte flit across stalls',
       'Count accepted 64-byte slices of an already formatted flit. Locate the boundary even when a slice waits or the source pauses.',
       'UCIe 1.1 streaming standard 256B start header format 4 D2D adapter flit staging ready valid beats',
       'UCIe 1.1 Streaming, negotiated Standard 256B Start Header (format 4). A local capture FIFO observes formatted adapter data, including overhead. Its 64-byte ready/valid port is a model, not FDI, RDI or wire timing. It starts empty and emits immediately on slice four. Letters name whole slices in arrival order; x means empty or inactive.',
       ('UCIe Consortium · The UCIe 1.1 Specification: Future Applications of Chiplets, slides 13 and 17–18 · adapter mapping and Streaming formats', UCIE + '#page=13'),
       [('clk', 'P P P P P P P P P P P', 'Local capture clock, rising at each column’s left edge.'),
        ('Valid', '1 1 1 0 1 1 1 1 1 1 1', 'Source offers a slice and holds it through a stall.'),
        ('Ready', '1 0 1 1 1 0 1 1 1 1 1', 'Capture FIFO can accept one 64-byte slice at this edge.'),
        ('Slice', 'A B . _ C D . E F G H', 'Opaque 64-byte block offered by the source. A held letter is not a new block.'),
        ('Take', '1 0 1 0 1 0 1 1 1 1 1', 'One accepted slice when both Valid and Ready are high.'),
        ('Offset', '0 _ 64 _ 128 _ 192 0 64 128 192', 'Starting byte offset of this accepted slice in its formatted flit, before the append.'),
        ('Partial', 'A . AB . ABC . _ E EF EFG _', 'Slice labels still waiting in the partial-flit buffer after the edge.'),
        ('Buffered', '64 . 128 . 192 . 0 64 128 192 0', 'Bytes left in the partial buffer after any completed flit leaves.'),
        ('Complete', '_ _ _ _ _ _ ABCD _ _ _ EFGH', 'Ordered slice labels emitted together on completion. This is not a payload field.')],
       [(3, 'Take B just once', 'A enters at edge 0. B is offered at edge 1, but Ready is low, so the buffer stays at 64 bytes. B holds through edge 2, where it finally enters at offset 64.', 'Valid,Ready,Slice,Take,Offset,Buffered'),
        (5, 'Leave the next offset intact', 'Ready alone at edge 3 cannot append anything. C therefore starts at offset 128 on edge 4. The three accepted slices now account for 192 bytes.', 'Valid,Ready,Offset,Partial,Buffered'),
        (7, 'Close the first flit', 'D waits at edge 5. On edge 6 it occupies bytes 192 through 255, completing ABCD. The FIFO emits that flit and clears its partial count on the same edge.', 'Slice,Ready,Take,Offset,Buffered,Complete'),
        (11, 'Start again without a gap', 'E takes offset 0 at edge 7. Four consecutive accepts produce EFGH at edge 10. Both flits occupy 256 formatted bytes; their different collection times do not change that size.', 'Take,Offset,Partial,Complete')],
       ('If Ready stays low for one extra edge while D is offered, what is visible just after edge 6?',
        [('ABC buffered, no flit emitted', 'Correct. Three accepted slices occupy 192 bytes. D must remain available for a later edge.'),
         ('ABCD emitted, buffer empty', 'D being visible is insufficient. The fourth slice still needs a handshake.'),
         ('AB buffered, C discarded', 'C was accepted at edge 4. A later stall does not undo that transfer.')], 0),
       ('Use a 32-byte local port instead. Starting empty at edge 0, every edge accepts except 2 and 5. When does the first flit finish and where does its last slice start?',
        'It needs 256 / 32 = 8 accepts. They occur at edges 0, 1, 3, 4, 6, 7, 8 and 9. The final slice starts at 7 × 32 = 224 and completes the flit at edge 9.'),
       collect_flits, ('Complete', 6, 'ABDC'), unit='cycle',
       timing='Sample the local port at each left rising edge. Offset uses the old count; Partial, Buffered and Complete show the result of that edge.')


def adapter_replay(t):
    saved, transit, confirmed = {}, [], []
    issued, delivered = [], []
    retry = replay_due = None
    for i, event in enumerate(t['Event']):
        offer = t['Offer'][i]
        assert (offer != '_') == (event == 'New')
        tx = data = rx = feedback = output = '_'
        if event == 'New':
            assert replay_due is None and retry is None
            tx = chr(ord('A') + len(issued))
            saved[tx] = offer
            issued.append((tx, offer))
        elif event == 'Replay':
            assert replay_due is not None and replay_due in saved
            tx, replay_due = replay_due, None
        elif event in ('Pass', 'Reject'):
            assert transit
            rx, payload = transit.pop(0)
            assert rx == chr(ord('A') + len(delivered)) and saved[rx] == payload
            if event == 'Pass':
                output = payload
                delivered.append((rx, output))
                confirmed.append(rx)
            else:
                assert retry is None and not transit
                retry = rx
        elif event == 'NAK':
            assert retry is not None and retry in saved and len(saved) == 1
            feedback = 'From' + retry
            replay_due, retry = retry, None
        else:
            assert event == 'ACK' and confirmed
            ack = confirmed.pop(0)
            assert ack == next(iter(saved))
            feedback = 'Ack' + ack
            del saved[ack]
        if tx != '_':
            data = saved[tx]
            transit.append((tx, data))
        assert delivered == issued[:len(delivered)]
        assert t['Tx ID'][i] == tx and t['Tx data'][i] == data and t['Rx ID'][i] == rx
        assert t['Feedback'][i] == feedback and t['Retained'][i] == (''.join(saved) or '_')
        assert t['Expect'][i] == chr(ord('A') + len(delivered))
        assert t['Deliver'][i] == output
    assert issued == delivered and issued and not (saved or transit or confirmed)
    assert retry is replay_due is None


lesson('chiplets/ucie-retry', 571, 'UCIe 1.1: replay a retained flit without a second delivery',
       'Trace a retry from a CRC rejection to one successful handoff. Separate the receiver’s next expected flit from the sender’s retained copies.',
       'UCIe 1.1 Streaming D2D adapter CRC replay retry buffer ACK NAK sequence flit delivery',
       'UCIe 1.1 Streaming, Standard 256B Start Header, adapter retry enabled, not Raw. Start empty. A, B, C label consecutive flits; colors name their contents. The model reports a CRC rejection, not corrupted bits. It shows ordered acceptance and individual feedback effects, not ACK policy, header encodings, timers or retry limits. Only B is outstanding at the retry request. x means none.',
       ('UCIe Consortium · The UCIe 1.1 Specification: Future Applications of Chiplets, slides 13, 17–18 · ACK/NAK management, CRC replay and Streaming', UCIE + '#page=13'),
       [('Event', 'New New Pass ACK Reject NAK Replay Pass New ACK Pass ACK', 'New accepts and sends a flit; Pass or Reject is an RX check result. ACK and NAK are feedback processed at TX. Replay resends saved content.'),
        ('Offer', 'red blue _ _ _ _ _ _ gold _ _ _', 'New content accepted by the transmitter from its upper layer. A replay consumes no new offer.'),
        ('Tx ID', 'A B _ _ _ _ B _ C _ _ _', 'Logical identity of a transmission attempt. B is sent twice with the same identity.'),
        ('Tx data', 'red blue _ _ _ _ blue _ gold _ _ _', 'Content selected for this attempt, excluding adapter control information.'),
        ('Rx ID', '_ _ A _ B _ _ B _ _ C _', 'Trace correlation for the attempt being checked, not a decoded field trusted after a CRC failure.'),
        ('Feedback', '_ _ _ AckA _ FromB _ _ _ AckB _ AckC', 'Effect at sender: AckA releases A; FromB requests replay starting with B. These are annotations, not transmitted values.'),
        ('Retained', 'A AB . B . . . . BC C . _', 'Ordered identities whose contents the transmitter still keeps for possible replay.'),
        ('Expect', 'A . B . . . . C . . D .', 'Next logical flit needed by the receiver after this event.'),
        ('Deliver', '_ _ red _ _ _ _ blue _ _ gold _', 'Content committed upward by the receiver at this event only.')],
       [(4, 'Keep a copy after delivery', 'The sender retains A and B. At position 2 A passes the receiver’s check and red is delivered, but the sender still holds both. Only AckA at position 3 releases A.', 'Tx ID,Rx ID,Deliver,Feedback,Retained'),
        (6, 'Keep B at the head', 'The check for B reports a rejection at position 4. Nothing is delivered and Expect remains B. At position 5 the sender processes the retry request. FromB describes the recovery point, not a literal NAK field.', 'Event,Rx ID,Expect,Deliver,Feedback,Retained'),
        (8, 'Resend the saved content', 'Position 6 takes blue from the retained B entry without a new upper-layer offer. The passing check at 7 commits blue exactly once and advances Expect to C. B is still retained at the sender.', 'Offer,Tx ID,Tx data,Retained,Expect,Deliver'),
        (12, 'Retire only confirmed work', 'C can join B in the buffer before AckB arrives. AckB leaves C alone; the receiver delivers gold and AckC empties the buffer. Four transmission attempts produced three upper-layer handoffs.', 'Tx ID,Feedback,Retained,Deliver')],
       ('Just after B passes at position 7, which states coexist?',
        [('B released; receiver expects C', 'The receiver has moved on, but the sender has not yet processed AckB.'),
         ('B retained; receiver expects C', 'Yes. Delivery advances the receive side before feedback reaches the transmit side.'),
         ('B retained; receiver expects B', 'That describes the rejection. The successful replay has already delivered blue.')], 1),
       ('If AckB is processed before the offer of C instead, how does the retained set change from position 7 through the next two events? Does the number of transmissions change?',
        'It goes from B to empty to C, rather than B to BC to C. There are still four attempts: A, B, the replay of B, and C. Earlier feedback frees storage sooner but does not undo the retry.'),
       adapter_replay, ('Tx data', 6, 'red'),
       timing='Each position is an ordered adapter event, not a link cycle or standalone control packet. State follows that event; propagation gaps are omitted.')
