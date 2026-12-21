from kit import lesson


_SPEC = 'https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf'


def arm(section, page):
    return ('Arm IHI 0022H · ' + section, _SPEC + '#page=' + str(page))


def clock(n):
    return ('ACLK', ' '.join(['P'] * n), 'AXI clock. C0 is the first rising edge, at the left of column 0.')


def cycles(t):
    for i, edge in enumerate(t['ACLK']):
        assert edge == 'P'
        yield i, {name: row[i] for name, row in t.items()}


def idle(c, *names):
    assert all(c[name] == '_' for name in names)


def fixed_fifo(t):
    fifo = [0x35 + 3 * k for k in range(6)]
    port = None
    left = 0
    for i, c in cycles(t):
        if c['ARADDR'] != '_':
            assert port is None
            port = int(c['ARADDR'], 16)
            rid = int(c['ARID'])
            requested = left = int(c['ARLEN']) + 1
            assert port == 0x60000000 and 1 <= left <= min(16, len(fifo))
            first = i + 4
        else:
            idle(c, 'ARID', 'ARLEN')
        offer = left > 0 and i >= first
        assert int(c['RVALID']) == offer and c['RREADY'] in ('0', '1')
        if offer:
            assert int(c['Beat addr'], 16) == port
            assert int(c['RID']) == rid and int(c['RDATA'], 16) == fifo[0]
            assert int(c['RLAST']) == (left == 1)
            if c['RREADY'] == '1':
                fifo.pop(0)
                left -= 1
        else:
            idle(c, 'Beat addr', 'RID', 'RDATA', 'RLAST')
        assert int(c['Queued']) == len(fifo)
    assert port is not None and left == 0 and len(fifo) == 6 - requested


lesson('fabric/axi-fixed', 155, 'AXI4 FIXED: drain a FIFO through one address',
       'Count reads of one FIFO port without counting a stalled sample twice.',
       'AXI4 ARBURST FIXED FIFO port ARID RID RLAST backpressure',
       'One accepted AR, ARBURST=FIXED and ARSIZE=2 on a 32-bit bus. The FIFO holds six words starting at hex 35 and increasing by 3. No refills. This target offers the head four clocks after AR, pops only on an R handshake and always returns OKAY. An x means no applicable field.',
       arm('A3.4.1, pp. A3-48–49 · Burst length and FIXED; A3.2.1 · Handshake process', 49),
       [clock(9),
        ('ARADDR', '60000000 _ _ _ _ _ _ _ _', 'Hex byte address shown only on the ARVALID and ARREADY handshake.'),
        ('ARID', '6 _ _ _ _ _ _ _ _', 'Read ID chosen by the manager for the whole burst.'),
        ('ARLEN', '3 _ _ _ _ _ _ _ _', 'Number of requested transfers minus one, in decimal.'),
        ('RVALID', '0 0 0 0 1 1 1 1 1', 'The FIFO target is presenting an R beat.'),
        ('RREADY', '1 1 1 1 0 1 1 1 1', 'The manager can take the presented beat at this edge.'),
        ('Beat addr', '_ _ _ _ 60000000 . 60000000 60000000 60000000', 'Derived byte address of the offered read, in hex. There is no address wire on R.'),
        ('RID', '_ _ _ _ 6 . 6 6 6', 'Returned ID of the offered beat, copied from ARID.'),
        ('RDATA', '_ _ _ _ 35 . 38 3B 3E', 'FIFO head before the edge, in hex with leading zeros omitted.'),
        ('RLAST', '_ _ _ _ 0 . 0 0 1', 'Marks the final offered beat of this request, not an empty FIFO.'),
        ('Queued', '6 . . . . 5 4 3 2', 'Target state: words left in the FIFO after the edge.')],
       [(4, 'Request four samples', 'At C0 the manager issues one AR with ID 6 and LEN 3. That reserves four reads of port 0x60000000. RREADY alone cannot consume data while the target prepares the first sample.', 'ARADDR,ARID,ARLEN,RVALID,RREADY,Queued'),
        (6, 'Consume 35 once', 'At C4 the FIFO presents 0x35 but the manager lowers RREADY. The target holds the same word, RID and RLAST through C5. Only the C5 handshake drops the level from six to five.', 'RVALID,RREADY,RID,RDATA,RLAST,Queued'),
        (8, 'Hold the port, advance the queue', 'The C6 and C7 handshakes take 0x38 and 0x3B. FIXED keeps the effective address and all four byte lanes unchanged. The different data comes from the FIFO, not a walk through memory.', 'Beat addr,RDATA,RID,Queued'),
        (9, 'Close the burst, not the FIFO', 'C8 accepts 0x3E with RID 6 and RLAST high. Four handshakes satisfy ARLEN=3 even though two words remain available for another request.', 'RVALID,RREADY,RID,RDATA,RLAST,Queued')],
       ('If RREADY also drops at C6 for just one clock, when is the final word accepted?',
        [('C8', 'That would count the C6 offer of 0x38 as a transfer despite the extra stall.'),
         ('C9', 'The four handshakes move to C5, C7, C8 and C9. The stalled head stays 0x38.'),
         ('C10', 'The C4 stall was already in the trace. Only one more edge is lost.')], 1),
       ('With the original timing but ARLEN=1, what remains after RLAST, and what would another read of the port return first?',
        'Two transfers take 0x35 at C5 and 0x38 at C6, the latter with RLAST. Four words remain. The next request to 0x60000000 sees 0x3B at the head.'),
       fixed_fifo, ('Queued', 4, '5'), unit='cycle', scale=4,
       timing='Sample at each left rising edge. AR fields show an accepted request; R is pre-edge and Queued is post-edge.')


def wrap_read(t):
    held = request = None
    visited = set()
    for i, c in cycles(t):
        assert c['ARVALID'] in ('0', '1') and c['ARREADY'] in ('0', '1')
        if c['ARVALID'] == '1':
            fields = (int(c['ARADDR'], 16), int(c['ARLEN']) + 1, 1 << int(c['ARSIZE']))
            assert request is None and held in (None, fields)
            held = fields
            if c['ARREADY'] == '1':
                request, held = fields, None
                addr, left, size = request
                assert left in (2, 4, 8, 16) and size == 4 and addr % size == 0
                span = size * left
                base = addr // span * span
                limit = base + span
                assert base // 4096 == (limit - 1) // 4096
                first = i + 2
        else:
            assert held is None
            idle(c, 'ARADDR', 'ARLEN', 'ARSIZE')
        valid = request is not None and i >= first and left > 0
        assert int(c['RVALID']) == valid
        if valid:  # RREADY tied high
            assert addr not in visited and base <= addr < limit
            lo = addr % 8
            assert c['Lanes'] == f'{lo + size - 1}:{lo}'
            assert int(c['Beat addr'], 16) == addr and int(c['R word'], 16) == addr // 4
            assert int(c['RLAST']) == (left == 1)
            visited.add(addr)
            left -= 1
            addr += size
            if addr == limit:
                addr = base
        else:
            idle(c, 'Lanes', 'Beat addr', 'R word', 'RLAST')
    assert request and not held and left == 0 and addr == request[0]
    assert visited == set(range(base, limit, size))


lesson('fabric/axi-wrap', 156, 'AXI4 WRAP: read the requested word first',
       'Find the wrap window and route each returning word to the right half of a 64-bit bus.',
       'AXI4 WRAP cache line critical word first ARADDR ARLEN ARSIZE boundary byte lanes',
       'One ID, ARBURST=WRAP, 64-bit data bus and RREADY tied high. The target offers one OKAY beat per clock starting two clocks after AR acceptance. Each 32-bit memory word contains its byte address divided by four. An x means no applicable field.',
       arm('A3.4.1, pp. A3-50–51 · WRAP and address equations; Figure A3-15 · 64-bit bus', 50),
       [clock(8),
        ('ARVALID', '1 1 1 0 0 0 0 0', 'The manager presents one read address and its controls until accepted.'),
        ('ARREADY', '0 0 1 1 1 1 1 1', 'The target accepts AR when this and ARVALID are high together.'),
        ('ARADDR', '10C . . _ _ _ _ _', 'Hex starting byte address on AR, not the base of the entire line.'),
        ('ARLEN', '3 . . _ _ _ _ _', 'Encoded beat count: WRAP permits 2, 4, 8 or 16 transfers, encoded as count minus one.'),
        ('ARSIZE', '2 . . _ _ _ _ _', 'Log base two of bytes per transfer. Code 2 selects four bytes.'),
        ('RVALID', '0 0 0 0 1 1 1 1', 'The target presents a read beat. Every such beat transfers here.'),
        ('Beat addr', '_ _ _ _ 10C 100 104 108', 'Derived hex byte address for the returning word, not a second address channel.'),
        ('Lanes', '_ _ _ _ 7:4 3:0 7:4 3:0', 'Derived RDATA byte lanes, high:low. Lane 0 is RDATA[7:0].'),
        ('R word', '_ _ _ _ 43 40 41 42', 'Selected 32-bit portion of RDATA in hex, with leading zeros omitted.'),
        ('RLAST', '_ _ _ _ 0 0 0 1', 'The target identifies the last transfer in the burst.')],
       [(3, 'Latch only at C2', 'ARVALID stays high through two waiting edges. At C2 the target accepts 0x10C once. LEN=3 gives four beats and SIZE=2 gives four bytes per beat. WRAP requires the start to be beat-aligned, not necessarily line-aligned.', 'ARVALID,ARREADY,ARADDR,ARLEN,ARSIZE'),
        (5, 'Locate the requested word', 'Round 0x10C down to the 4 × 4 = 16-byte window base, 0x100. The first return at C4 is still from 0x10C. Its offset of four on the eight-byte bus selects lanes 7:4 for word 0x43.', 'RVALID,Beat addr,Lanes,R word'),
        (6, 'Wrap at the exclusive limit', 'Adding four reaches 0x110, the first address outside the window. The target therefore reads 0x100 at C5, delivering 0x40 in lanes 3:0 without a new AR transfer.', 'ARVALID,Beat addr,Lanes,R word,RLAST'),
        (8, 'Complete the line in burst order', 'The remaining words at 0x104 and 0x108 occupy opposite halves of RDATA. C7 marks the fourth accepted beat with RLAST. The highest address came first, not last.', 'Beat addr,Lanes,R word,RLAST')],
       ('If ARADDR were 0x104 with the same length and size, which addresses would follow the first word?',
        [('108, 10C, 110', 'That continues past the 16-byte window as an INCR burst would.'),
         ('100, 108, 10C', 'The address does not drop to the base until an increment reaches the upper limit.'),
         ('108, 10C, 100', 'Two increments stay in the window. The third reaches 0x110 and wraps to 0x100.')], 2),
       ('For eight four-byte WRAP transfers starting at 0x118, what is the first address after the wrap, and where does RLAST fall?',
        'The 32-byte window is 0x100–0x11F. The first two addresses are 0x118 and 0x11C. Beat three wraps to 0x100; beats four through eight visit 0x104, 0x108, 0x10C, 0x110 and 0x114. RLAST accompanies 0x114.'),
       wrap_read, ('Beat addr', 5, '110'), unit='cycle',
       timing='Sample AR and R at each left rising edge. Beat addr, Lanes and R word decode the current accepted R beat.')


def write_stream(t, bus, count, seed):
    # The manager packs successive source bytes into legal lanes. The target
    # independently applies the observed strobe and data to its aligned bus word.
    data = bytes(range(seed, seed + count))
    mem = {}
    sent = 0
    for i, c in cycles(t):
        if i == 0:
            start = addr = int(c['AWADDR'], 16)
            size = 1 << int(c['AWSIZE'])
            left = int(c['AWLEN']) + 1
            assert 1 <= size <= bus and 1 <= left <= 256
            assert left == (start % size + count + size - 1) // size
            end = start - start % size + left * size - 1
            assert start // 4096 == end // 4096
        else:
            idle(c, 'AWADDR', 'AWLEN', 'AWSIZE')
        valid = i > 0 and left > 0
        assert int(c['WVALID']) == valid and c['WREADY'] in ('0', '1')
        if not valid:
            idle(c, 'Beat addr', 'WSTRB', 'WLAST')
            if bus == 8:
                idle(c, 'W high', 'W low')
            else:
                idle(c, 'WDATA', 'Word+')
            continue
        base = addr // bus * bus
        following = (addr // size + 1) * size
        take = min(following - addr, count - sent)
        offset = addr - base
        assert take > 0 and offset + take <= bus
        mask = ((1 << take) - 1) << offset
        word = int.from_bytes(data[sent:sent + take], 'little') << (8 * offset)
        assert int(c['Beat addr'], 16) == addr and int(c['WLAST']) == (left == 1)
        if bus == 8:
            observed = int(c['W high'], 16) << 32 | int(c['W low'], 16)
            enable = int(c['WSTRB'], 16)
        else:
            observed, enable = int(c['WDATA'], 16), int(c['WSTRB'], 2)
        assert enable == mask and observed == word
        if c['WREADY'] == '1':
            for lane in range(bus):
                if enable & (1 << lane):
                    assert base + lane not in mem
                    mem[base + lane] = observed >> (8 * lane) & 0xFF
            sent += take
            left -= 1
            addr = following
        if bus == 4:
            post = bytes(mem.get(base + lane, 0xCC) for lane in range(bus))
            assert int(c['Word+'], 16) == int.from_bytes(post, 'little')
    assert left == 0 and sent == count and mem == dict(enumerate(data, start))


def narrow(t):
    write_stream(t, bus=8, count=10, seed=0x10)


def unaligned(t):
    write_stream(t, bus=4, count=9, seed=0xA1)


_awlen = ('AWLEN', 'Write transfer count minus one. A partial beat still counts as one transfer.')
_awsize = ('AWSIZE', 'Log base two of the maximum number of bytes per transfer, not the bus width.')
_wvalid = ('WVALID', 'The manager presents a data beat with its strobes and last flag.')
_wready = ('WREADY', 'The target accepts the beat at this edge only if WVALID is also high.')
_wlast = ('WLAST', 'The manager marks the final offered beat and holds the flag through any stall.')


lesson('fabric/axi-narrow', 169, 'AXI4 narrow writes: steer halfwords on a 64-bit bus',
       'Predict WSTRB and the position of each two-byte payload as a write moves across eight lanes.',
       'AXI4 narrow INCR halfword AWSIZE WSTRB byte enable little endian WDATA',
       'One INCR write on a 64-bit bus. AW is accepted at C0; the manager schedules W from C1 with no gaps. It sends ten bytes, hex 10 through 19 in address order, filling every permitted lane and driving inactive lanes to zero. The response is omitted. An x means no applicable field.',
       arm('A3.4.4, p. A3-54 · Write strobes and narrow transfers; A3.4.1 · Byte lane equations', 54),
       [clock(7),
        ('AWADDR', '0000 _ _ _ _ _ _', 'Hex byte address on the accepted AW request. Only the starting address is sent.'),
        (_awlen[0], '4 _ _ _ _ _ _', _awlen[1]),
        (_awsize[0], '1 _ _ _ _ _ _', _awsize[1]),
        (_wvalid[0], '0 1 1 1 1 1 1', _wvalid[1]),
        (_wready[0], '1 1 0 1 1 1 1', _wready[1]),
        ('Beat addr', '_ 0000 0002 . 0004 0006 0008', 'Derived hex byte address of the offered halfword, not a W-channel signal.'),
        ('WSTRB', '_ 03 0C . 30 C0 03', 'Eight strobe bits in hex. Bit n enables WDATA byte lane n; lane 0 is the low byte.'),
        ('W high', '_ 00000000 00000000 . 00001514 17160000 00000000', 'WDATA[63:32] in hex, lanes 7 down to 4.'),
        ('W low', '_ 00001110 13120000 . 00000000 00000000 00001918', 'WDATA[31:0] in hex, lanes 3 down to 0.'),
        (_wlast[0], '_ 0 0 . 0 0 1', _wlast[1])],
       [(2, 'Size sets the stride', 'At C0, SIZE=1 requests two bytes per beat and LEN=4 requests five beats. At C1, WSTRB=0x03 enables lanes 0 and 1. The low byte 0x10 lands at address 0 and 0x11 at address 1.', 'AWADDR,AWLEN,AWSIZE,Beat addr,WSTRB,W low'),
        (4, 'Keep lanes 2 and 3 through the wait', 'Address 2 selects WDATA[31:16]. At C2 the target is not ready, so 0x1312 stays there with mask 0x0C through C3. Only the C3 handshake advances the sender to address 4.', 'WVALID,WREADY,Beat addr,WSTRB,W low'),
        (6, 'Use the upper half of WDATA', 'C4 puts bytes 0x14 and 0x15 in lanes 4 and 5, giving 0x30. C5 moves to lanes 6 and 7 with 0xC0. None of the zeros on the low half are written.', 'Beat addr,WSTRB,W high,W low'),
        (7, 'Reuse the mask at a new address', 'Address 8 modulo eight is zero. C6 therefore uses 0x03 again, now for bytes 0x18 and 0x19 of the next bus word. WLAST ends the fifth transfer. The lane numbers repeat, not the memory addresses.', 'Beat addr,WSTRB,W low,WLAST')],
       ('For the same halfword stream starting at 0x06, which two masks transfer first?',
        [('C0 then 03', 'Offset 6 selects lanes 6 and 7. Adding two reaches address 8, which selects lanes 0 and 1.'),
         ('03 then 0C', 'Those masks start at offset zero, not six.'),
         ('C0 then C0', 'The second halfword has a new offset. The 64-bit bus does not set the address stride.')], 0),
       ('Keep the bus and start at 0x04, but use AWSIZE=2 and AWLEN=2 with all allowed lanes enabled. Which addresses and masks transfer?',
        'Three four-byte transfers start at 0x04, 0x08 and 0x0C. Their offsets modulo eight are 4, 0 and 4, so WSTRB is 0xF0, 0x0F and 0xF0. Twelve bytes are written across two bus words.'),
       narrow, ('WSTRB', 4, '0C'), unit='cycle', scale=4,
       timing='Sample on left rising edges. AW fields mark acceptance; Beat addr follows the current W offer until WVALID and WREADY meet.')


lesson('fabric/axi-unaligned', 170, 'AXI4 unaligned INCR: merge a nine-byte write',
       'Pack nine bytes from 0x1001, then use WSTRB to determine exactly which old memory bytes survive.',
       'AXI4 unaligned INCR WSTRB partial write alignment first beat byte lanes WLAST',
       '32-bit INCR write, AW accepted at C0 and W scheduled from C1 without gaps. The sender uses the actual unaligned AWADDR, sends hex A1 through A9 in address order and drives inactive lanes to zero. Target memory starts at CC in every byte and updates on W handshakes. B is omitted. An x means no applicable field.',
       arm('A3.4.4, pp. A3-56–57 · Unaligned transfers and Figure A3-13; A3.4.1 · Address equations', 56),
       [clock(5),
        ('AWADDR', '1001 _ _ _ _', 'First byte address in hex on the accepted AW request. Its low two bits select the starting lane.'),
        (_awlen[0], '2 _ _ _ _', _awlen[1]),
        (_awsize[0], '2 _ _ _ _', _awsize[1]),
        (_wvalid[0], '0 1 1 1 1', _wvalid[1]),
        (_wready[0], '1 1 1 0 1', _wready[1]),
        ('Beat addr', '_ 1001 1004 1008 .', 'Derived first byte address of the W offer in hex. Only the first offer starts off the four-byte grid.'),
        ('WSTRB', '_ 1110 1111 0011 .', 'Binary enables for lanes 3 down to 0. The rightmost bit controls WDATA[7:0].'),
        ('WDATA', '_ A3A2A100 A7A6A5A4 0000A9A8 .', 'Hex bus word, highest lane on the left. A zero in a disabled lane is not a write of zero.'),
        (_wlast[0], '_ 0 0 1 .', _wlast[1]),
        ('Word+', '_ A3A2A1CC A7A6A5A4 CCCCCCCC CCCCA9A8', 'Target state after this edge: the aligned four-byte word containing Beat addr, in hex with the lowest address on the right.')],
       [(2, 'Start one lane into the word', 'At C0, AWADDR=0x1001 selects lane 1. The first four-byte slot ends at 0x1003. At C1 the sender can fit A1, A2 and A3 there, so 1110 leaves 0x1000 untouched. Word+ still ends in CC.', 'AWADDR,AWSIZE,Beat addr,WSTRB,WDATA,Word+'),
        (3, 'Advance from the aligned base', 'Round the start down to 0x1000 and add four. The next beat starts at 0x1004, not 0x1005. All four lanes now carry bytes A4 through A7, so the complete word changes at C2.', 'Beat addr,WSTRB,WDATA,Word+'),
        (4, 'Offer only the two remaining bytes', 'Seven of nine bytes have transferred. The sender chooses 0011 at 0x1008 because the payload ends at 0x1009, not because alignment limits this beat. WLAST is high, but WREADY is low and the target word still reads CCCCCCCC.', 'WVALID,WREADY,WSTRB,WLAST,Word+'),
        (5, 'Merge the tail', 'At C4 the target accepts the held final beat. A8 and A9 replace lanes 0 and 1. Addresses 0x100A and 0x100B keep CC. Three accepted beats satisfy LEN=2 while writing 3 + 4 + 2 bytes.', 'AWLEN,WREADY,WDATA,WSTRB,WLAST,Word+')],
       ('If the same nine-byte payload starts at 0x1002, which three binary masks does this sender use?',
        [('1100, 1111, 0011', 'Those lanes carry only eight bytes. Three bytes remain after the first six.'),
         ('1100, 1111, 0111', 'Two bytes fit before 0x1004, then four fit at 0x1004 and three at 0x1008.'),
         ('1110, 1111, 0011', 'That first mask starts in lane 1. The new start is in lane 2.')], 1),
       ('Start instead at 0x1003 and send just A1 through A6. What AWLEN and final memory words result?',
        'One byte fits at 0x1003, four at 0x1004–0x1007 and one at 0x1008. Three beats mean AWLEN=2. With masks 1000, 1111 and 0001, the aligned words become A1CCCCCC, A5A4A3A2 and CCCCCCA6.'),
       unaligned, ('Word+', 1, 'A3A2A100'), unit='cycle', scale=4,
       timing='Sample AW and W at left rising edges. Word+ shows the addressed target word immediately after each edge, even during a stall.')


def split_writes(t):
    addr, remaining, size = 0x0FFC, 16, 4
    state = 'address'
    issued = replies = 0
    written = {}
    for i, c in cycles(t):
        assert c['WREADY'] in ('0', '1')
        assert int(c['WVALID']) == (state == 'data')
        if state != 'address':
            idle(c, 'AWADDR', 'AWLEN')
        if state != 'data':
            idle(c, 'Beat addr', 'WDATA', 'WSTRB', 'WLAST')
        if state != 'response':
            idle(c, 'BRESP')
        if state == 'address':
            assert addr % size == remaining % size == 0 and remaining > 0
            room = 4096 - addr % 4096
            beats = min(256, remaining // size, room // size)
            final = addr + beats * size - 1
            assert beats > 0 and addr // 4096 == final // 4096
            assert int(c['AWADDR'], 16) == addr and int(c['AWLEN']) == beats - 1
            issued += 1
            state = 'data'
        elif state == 'data':
            assert int(c['Beat addr'], 16) == addr and addr + size - 1 <= final
            assert int(c['WLAST']) == (beats == 1) and int(c['WSTRB'], 16) == (1 << size) - 1
            payload = 0x90 + len(written)
            assert int(c['WDATA'], 16) == payload
            if c['WREADY'] == '1':
                assert addr not in written
                written[addr] = payload
                remaining -= size
                addr += size
                beats -= 1
                if beats == 0:
                    assert addr == final + 1
                    state = 'response'
        elif state == 'response':
            assert c['BRESP'] == 'OKAY' and issued == replies + 1
            replies += 1
            state = 'address' if remaining else 'done'
        else:
            assert state == 'done'
        assert int(c['Left']) == remaining
    assert state == 'done' and issued == replies and remaining == 0
    assert set(written) == set(range(0x0FFC, 0x0FFC + 16, size))


lesson('fabric/axi-boundary', 168, 'AXI4 INCR: split a write at the 4 KiB boundary',
       'Turn one local 16-byte job into legal AXI bursts and track each write response separately.',
       'AXI4 4KB 4096 page boundary burst splitting INCR AWLEN WLAST BRESP DMA',
       'A local writer starts with 16 bytes at 0x0FFC. It issues the longest legal aligned 32-bit INCR bursts (AWSIZE=2), one ID and one burst outstanding. Source words start at hex 90 and increase by one. AWREADY and BREADY are high; W starts one clock after each AW launch. The target responds OKAY one clock after each accepted WLAST. The writer launches the next AW one clock after B. An x means no applicable field.',
       arm('A3.4.1, p. A3-48 · Burst length and 4KB boundary; A3.3.1, p. A3-46 · Write response dependency', 48),
       [clock(9),
        ('AWADDR', '0FFC _ _ 1000 _ _ _ _ _', 'Hex starting byte address on each AW handshake. The local job is not itself an AXI burst.'),
        ('AWLEN', '0 _ _ 2 _ _ _ _ _', 'Per-request beat count minus one, in decimal. Zero encodes one beat.'),
        (_wvalid[0], '0 1 0 0 1 1 1 1 0', _wvalid[1]),
        (_wready[0], '1 1 1 1 1 0 1 1 1', _wready[1]),
        ('Beat addr', '_ 0FFC _ _ 1000 1004 . 1008 _', 'Derived hex byte address of the offered word, not another AW request.'),
        ('WDATA', '_ 90 _ _ 91 92 . 93 _', 'Source word in hex with leading zeros omitted. The source advances on W handshakes.'),
        ('WSTRB', '_ F _ _ F F . F _', 'Hex F enables all four byte lanes of this 32-bit bus.'),
        (_wlast[0], '_ 1 _ _ 0 0 . 1 _', _wlast[1]),
        ('BRESP', '_ _ OKAY _ _ _ _ _ OKAY', 'Decoded response only on a BVALID and BREADY handshake, one per burst.'),
        ('Left', '16 12 . . 8 . 4 0 .', 'Local state: bytes not yet accepted on W, in decimal after the edge. This does not count outstanding responses.')],
       [(2, 'Spend the four bytes before 0x1000', 'The next 4 KiB boundary is 0x1000, just four bytes above 0x0FFC. The writer issues AWLEN=0 at C0. Its only W beat at C1 covers 0x0FFC–0x0FFF, asserts WLAST and leaves twelve bytes of local work.', 'AWADDR,AWLEN,Beat addr,WSTRB,WLAST,Left'),
        (4, 'Open a separate burst', 'The first OKAY at C2 accounts only for the one-word burst. At C3 the writer launches the remaining twelve bytes at 0x1000. Three words fit in this region, so AWLEN=2. Waiting for B here is a local policy, not part of the boundary rule.', 'BRESP,AWADDR,AWLEN,Left'),
        (7, 'Advance on accepted words', 'C4 transfers 0x91. At C5 the target stalls 0x92 at 0x1004. Its address and payload hold, and Left stays at eight until C6 accepts the word. A stall neither consumes page space nor starts another burst.', 'WVALID,WREADY,Beat addr,WDATA,Left'),
        (9, 'Separate data completion from response', 'At C7 the final word covers 0x1008–0x100B. Left reaches zero and the second WLAST transfers, but one response is still due. C8 delivers the second OKAY and closes the job.', 'Beat addr,WLAST,Left,BRESP')],
       ('For the same 16-byte job starting at 0x0FF8, what AWLEN values would the writer issue?',
        [('0 then 2', 'Only one word fits from 0x0FFC. Starting four bytes earlier makes room for two.'),
         ('2 then 2', 'Two is the number of words in each piece, but AWLEN encodes one less.'),
         ('1 then 1', 'Eight bytes fit before 0x1000 and eight remain after it. Each two-beat request uses LEN=1.')], 2),
       ('How would this writer schedule 28 bytes from 0x1FF4? Give each AWADDR, AWLEN and inclusive last byte, and count responses.',
        'There are 0x0C bytes before 0x2000. The first request starts at 0x1FF4, uses AWLEN=2 and ends at 0x1FFF. Sixteen bytes remain: AWADDR=0x2000, AWLEN=3, last byte 0x200F. Each burst gets one B response, two in total.'),
       split_writes, ('AWLEN', 3, '3'), unit='cycle',
       timing='Sample at left rising edges. AW and B fields mark handshakes; W shows offers. Left updates just after each edge.')
