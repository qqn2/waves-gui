from kit import lesson

ARM = 'https://documentation-service.arm.com/static/602a9df190ee6824a1e02b98#page='
PG059 = 'https://www.xilinx.com/support/documents/ip_documentation/axi_interconnect/v2_1/pg059-axi-interconnect.pdf#page='


def writes(t):
    assert set(t['ACLK']) == {'P'}
    # Separate data-order FIFO from the per-ID response queues.
    data, by_id, memory = [], {}, {}
    held_w = held_b = None
    issued = retired = 0
    for k, aw in enumerate(t['AW']):
        if aw != '_':
            ident, base, length = aw.split(':')
            base, length = int(base, 16), int(length)
            assert base % 4 == 0 and 0 <= length < 256
            assert (base >> 12) == ((base + 4 * length) >> 12)
            req = dict(ident=ident, base=base, left=length+1, ptr=base, due=None)
            data.append(req)
            by_id.setdefault(ident, []).append(req)
            issued += 1

        word, last = t['WDATA'][k], t['WLAST'][k]
        if held_w is not None:
            assert (word, last) == held_w
        held_w = None
        dest = '_'
        if word != '_':
            assert data and 0 <= int(word, 16) <= 0xffffffff
            req = data[0]
            assert last == str(int(req['left'] == 1))
            if t['WREADY'][k] == '1':
                addr = req['ptr']
                assert addr not in memory
                dest = f'{addr:02X}'
                memory[addr] = int(word, 16)
                req['ptr'] += 4
                req['left'] -= 1
                if not req['left']:
                    data.pop(0)
                    req['due'] = k + (5 if req['base'] == 0x40 else 1)
            else:
                held_w = (word, last)
        else:
            assert last == '_'
        assert t['W addr'][k] == dest

        heads = [q[0] for q in by_id.values() if q and q[0]['due'] is not None and q[0]['due'] <= k]
        pick = held_b or min(heads, key=lambda r: r['base'], default=None)
        if pick:
            assert pick in heads
            assert (t['BID'][k], t['B base'][k]) == (pick['ident'], f"{pick['base']:02X}")
            held_b = pick
            if t['BREADY'][k] == '1':
                assert by_id[pick['ident']].pop(0) is pick
                held_b = None
                retired += 1
        else:
            assert t['BID'][k] == t['B base'][k] == '_'
        assert int(t['Open'][k]) == sum(map(len, by_id.values())) == issued - retired
    assert not data and not held_w and not held_b and issued == retired and memory


lesson('fabric/axi-writes', 166, 'AXI4 writes: one W stream, separate BID queues',
       'Assign every data beat to its address, then decide which of three outstanding writes each B handshake retires.',
       'AWID AWLEN WID WLAST WREADY BVALID BID same ID ordering outstanding writes backpressure',
       'Empty AXI4 port; AW precedes W here. Aligned full-strobe 32-bit INCR writes, all OKAY. The target makes 0x40 eligible five cycles after its last W transfer, others one cycle after. Only the oldest write per ID competes; lowest eligible base wins and holds until accepted. These delays and priorities are local choices.',
       ('Arm IHI 0022H.c · A5.2.2 Write data ordering and A6.1 AXI ordering model overview, pp. 81, 84', ARM+'81'),
       [('ACLK',   'P P P P P P P P P P', 'Rising edges numbered from zero.'),
        ('AW',     '2:40:1 7:80:0 2:C0:0 _ _ _ _ _ _ _', 'Accepted AWID:hex byte address:AWLEN. Length is beats minus one; x means no transfer.'),
        ('WDATA',  '_ 11 22 . 33 44 _ _ _ _', 'Offered hex word, leading zeros omitted. A repeated value under stall is one offer; x means WVALID low.'),
        ('WLAST',  '_ 0 1 . 1 1 _ _ _ _', 'Final beat of the current burst when WVALID is high. x means no offer.'),
        ('WREADY', '1 1 0 1 1 1 1 1 1 1', 'A high level accepts the offered W beat.'),
        ('W addr', '_ 40 _ 44 80 C0 _ _ _ _', 'Inferred hex address of the transferred word, not a W channel field. x means no transfer.'),
        ('BID',    '_ _ _ _ _ 7 . _ 2 2', 'Offered response ID. x means BVALID low; adjacent 2s are distinct replies.'),
        ('BREADY', '1 1 1 1 1 0 1 1 1 1', 'A high level accepts a valid B response and retires one write.'),
        ('B base', '_ _ _ _ _ 80 . _ 40 C0', 'Scoreboard lookup for the offered BID, in hex. B carries no address; x means idle.'),
        ('Open',   '1 2 3 3 3 3 2 2 1 0', 'Accepted AW count minus accepted B count, including bursts still awaiting data.')],
       [(2, 'Queue two addresses', 'AWLEN=1 at edge 0 reserves two words starting at 0x40. Edge 1 takes the first word, 0x11, while accepting a separate write to 0x80. Both transactions still need a response.', 'AW,WDATA,W addr,Open'),
        (4, 'Keep the stalled last word with its burst', 'A third address enters at edge 2. WREADY is low, so 0x22 and WLAST stay asserted until edge 3. That word goes to 0x44, not 0xC0: AXI4 has no WID to select a different burst.', 'AW,WDATA,WLAST,WREADY,W addr'),
        (7, 'Let ID 7 finish first', 'Edges 4 and 5 drain the single-word writes to 0x80 then 0xC0 in AW order. BID 7 is already offered at 5, but only edge 6 accepts it. The older ID 2 write need not finish first.', 'W addr,WLAST,BID,BREADY,B base,Open'),
        (10, 'Look up the oldest entry for BID 2', 'The 0xC0 result is ready from edge 6, but cannot pass 0x40 on the same ID. Edge 7 is idle. At 3 + 5 = 8 the first BID 2 retires 0x40; the next retires 0xC0. Two identical IDs name two different writes.', 'BID,BREADY,B base,Open')],
       ('If BREADY stays low through edge 8 and rises at 9, which base retires at 9?',
        [('0x40', 'Its result becomes eligible at 8, but cannot replace a stalled B offer.'),
         ('0x80', 'BID 7 has been held since edge 5. Its handshake must finish before the target can present another reply.'),
         ('0xC0', 'This result is behind 0x40 in the ID 2 queue and cannot displace BID 7.')], 1),
       ('With the original ready pattern, change only the last AWID to 9. When can 0xC0 retire, and what happens to its W beat?',
        'Its result is ready at 6, when the held BID 7 transfers. ID 9 has no older entry, so it retires at 7, one edge before 0x40. The third burst’s only W beat is the fourth accepted W transfer, at edge 5.'),
       writes, ('B base', 8, 'C0'), unit='cycle',
       timing='Sample offers and READY at each left edge. W addr marks transfers; Open is post-edge.')


def exclusive(t):
    mem = {0x40: 0x2a, 0x44: 0}
    monitor = read = write = reply = None
    completed = set()
    successes = 0
    for i, event in enumerate(t['Event']):
        ident, addr, lock = (t[n][i] for n in ('AxID', 'Addr', 'AxLOCK'))
        if event in ('AR', 'AW'):
            assert ident != '_' and lock in ('0', '1')
            addr = int(addr, 16)
            assert addr in mem and addr % 4 == 0
            # LEN, SIZE, BURST, REGION, CACHE and PROT are fixed for this port.
            key = (ident, addr)
        else:
            assert ident == addr == lock == '_'
        rdata = rid = resp = '_'
        if event != 'W':
            assert t['WDATA'][i] == '_'
        if event == 'AR':
            assert read is None and lock == '1'
            monitor = key
            read = (key, mem[addr])
        elif event == 'R':
            assert read is not None
            key, val = read
            rid, rdata, resp = key[0], f'{val:02X}', 'EXOKAY'
            completed.add(key)
            read = None
        elif event == 'AW':
            assert write is None and reply is None
            if lock == '1':
                assert key in completed
            write = (key, lock == '1')
        elif event == 'W':
            assert write is not None and reply is None
            (owner, target), ex = write
            success = ex and monitor == (owner, target)
            if not ex or success:
                mem[target] = int(t['WDATA'][i], 16)
                if monitor and monitor[1] == target:
                    monitor = None
            if ex:
                completed.remove((owner, target))
                successes += int(success)
            reply = (owner, 'EXOKAY' if success else 'OKAY')
            write = None
        else:
            assert event == 'B' and reply is not None
            rid, resp = reply
            reply = None
        assert (t['RDATA'][i], t['RID/BID'][i], t['Resp'][i]) == (rdata, rid, resp)
        tag = f'{monitor[0]}:{monitor[1]:02X}' if monitor else '_'
        assert t['Monitor'][i] == tag
        for a in mem:
            assert t[f'Mem {a:02X}'][i] == f'{mem[a]:02X}'
    assert read is write is reply is monitor is None and not completed and successes == 1


lesson('fabric/axi-exclusive', 172, 'AXI4 exclusives: a reservation, not a bus lock',
       'Follow an exclusive increment through an intervening normal write and determine whether the monitored word changes.',
       'ARLOCK AWLOCK AxLOCK EXOKAY OKAY exclusive access monitor reservation read modify write atomic',
       'A supporting target monitors exactly one aligned four-byte word for ID 3, initially unreserved. Memory at 0x40/0x44 starts at 0x2A/0. All transfers reach it directly: LEN=0, SIZE=2, INCR, fixed REGION/CACHE/PROT, full strobes. The read arms on AR; the target tests and updates on W. Only one write is in flight at a time.',
       ('Arm IHI 0022H.c · A7.2.1–A7.2.5 Exclusive accesses, pp. 96–98', ARM+'96'),
       [('Event',   'AR R AW W B AW W B', 'One accepted AXI channel transfer. R and W each carry a single, final beat.'),
        ('AxID',    '3 _ 9 _ _ 3 _ _', 'ARID or AWID on an address event. x marks an absent or inapplicable field throughout.'),
        ('Addr',    '40 _ 44 _ _ 40 _ _', 'Hex byte address on AR or AW.'),
        ('AxLOCK',  '=1 _ 0 _ _ 1 _ _', 'ARLOCK or AWLOCK: 1 requests exclusive access; 0 is normal.'),
        ('WDATA',   '_ _ _ 77 _ _ 2B _', 'Hex write word with leading zeros omitted. W follows the pending AW.'),
        ('RDATA',   '_ 2A _ _ _ _ _ _', 'Hex value delivered on the read response.'),
        ('RID/BID', '_ 3 _ _ 9 _ _ 3', 'Returning ID on R or B, not a tag on W.'),
        ('Resp',    '_ EXOKAY _ _ OKAY _ _ EXOKAY', 'RRESP or BRESP. Interpret OKAY in light of the request type and target support.'),
        ('Monitor', '3:40 . . . . . _ _', 'Internal reservation shown as ID:hex address after the event; x means no reservation.'),
        ('Mem 40',  '2A . . . . . 2B .', 'Modeled word at byte address 0x40 after the event, in hex.'),
        ('Mem 44',  '00 . . 77 . . . .', 'Modeled neighboring word at 0x44, outside this monitor’s granule.')],
       [(2, 'Read and reserve 0x40', 'ID 3 requests an exclusive read. The R event returns 0x2A with EXOKAY, confirming support. The manager may now try to store 0x2B; the read result does not promise the store will succeed.', 'Event,AxID,Addr,AxLOCK,RDATA,Resp,Monitor'),
        (5, 'Let another write complete', 'ID 9 writes 0x77 to bytes 0x44–0x47 and receives OKAY. The monitored bytes are 0x40–0x43, so the reservation survives. The other manager needed no permission from ID 3.', 'Event,Addr,AxLOCK,WDATA,Mem 44,Monitor,Resp'),
        (7, 'Test the reservation at the store', 'Position 5 repeats ID 3, address 0x40, exclusive intent and the same transfer attributes. The pending AW alone does not change memory. At position 6 the monitor still matches, so W replaces 0x2A with 0x2B and clears the reservation.', 'Event,AxID,Addr,AxLOCK,WDATA,Monitor,Mem 40'),
        (8, 'Use BRESP to decide whether to retry', 'BID 3 returns EXOKAY. This is the success indication for the exclusive store. On this supporting target, OKAY for that store would mean no update, unlike OKAY for the normal write at position 4.', 'Event,RID/BID,Resp,Mem 40')],
       ('If ID 9 writes 0x77 to 0x40 instead, what does ID 3 get at the final B event?',
        [('OKAY; 0x77 stays', 'The intervening write clears the reservation. The supporting target suppresses the exclusive update.'),
         ('EXOKAY; 0x2B wins', 'Matching address and ID do not restore a reservation lost since the read.'),
         ('SLVERR; 0x77 stays', 'A lost reservation is an expected exclusive failure, not a target error.')], 0),
       ('Suppose the target instead monitors an aligned eight-byte granule. With the original ID 9 write, what should ID 3 retry after an unsuccessful store?',
        'Both words lie in 0x40–0x47, so the write to 0x44 can invalidate the reservation. Repeat the exclusive read of 0x40, recompute the increment and issue a matching exclusive write. Without another change, the reread yields 0x2A and the new candidate is 0x2B.'),
       exclusive, ('Monitor', 3, '_'), unit='position',
       timing='One handshake per position, not one cycle. Memory and monitor show the resulting state; gaps are omitted.')


def geometry(token, expected_size):
    address, length, size = token.split('/')
    address, beats, size = int(address, 16), int(length)+1, int(size)
    assert size == expected_size and 1 <= beats <= 256 and address % 16 == 0
    total = beats << size
    assert 0 < total <= 4096 - address % 4096
    return address, total


def fill_word(pair):
    assert len(pair) == 2
    return int(pair, 16) * 0x01010101


def compact(data):
    # Most significant word first. Abbreviation is lossless for the chosen fills.
    words = [(data >> shift) & 0xffffffff for shift in range(96, -1, -32)]
    assert all(w == (w & 0xff) * 0x01010101 for w in words)
    return ''.join(f'{w & 0xff:02X}' for w in words)


def upsize(t):
    assert set(t['ACLK']) == {'P'}
    base = None
    due = None
    count = data = strobes = sent = 0
    for k, aw in enumerate(t['sAW']):
        out_aw = '_'
        if due == k:
            out_aw = f'{base:X}/{total//16-1}/4'
            due = None
        assert t['mAW'][k] == out_aw
        if aw != '_':
            assert base is None
            base, total = geometry(aw, 2)
            assert total == 16
            due = k+1

        full = count == 4
        offer = (compact(data), f'{strobes:04X}', '1') if full else ('_', '_', '_')
        assert (t['mWDATA'][k], t['mWSTRB'][k], t['mWLAST'][k]) == offer
        if full and t['mWREADY'][k] == '1':
            count = data = strobes = 0
            sent += 1
        word = t['sWDATA'][k]
        if word != '_':
            assert base is not None and not full and not sent
            mask = int(t['sWSTRB'][k], 16)
            assert 0 <= mask <= 15
            offset = (base + count * 4) % 16
            data |= fill_word(word) << (8 * offset)
            strobes |= mask << offset
            count += 1
            assert t['sWLAST'][k] == str(int(4 * count == total))
        else:
            assert t['sWSTRB'][k] == t['sWLAST'][k] == '_'
        assert t['Mask'][k] == f'{strobes:04X}'
    assert not count and not strobes and not data and due is None and sent == 1


lesson('fabric/axi-upsize', 181, 'AXI4 upsizer: pack four 32-bit writes into one 128-bit beat',
       'Translate AWLEN and AWSIZE, then place each four-bit byte enable in the correct quarter of a wide WSTRB.',
       'AXI data width converter 32 to 128 INCR Modifiable AWCACHE packing WSTRB partial writes byte enables',
       'One aligned, modifiable INCR burst (AWCACHE[1]=1) to normal memory. An empty 16-byte register collects all four s-side transfers before offering mW. Both AW ports accept immediately; mAW follows sAW by one cycle. No other traffic or B phase shown. Each data pair denotes a 32-bit word filled with that byte, including lanes masked off.',
       ('AMD/Xilinx PG059 v2.1 · AXI Data Width Converter, INCR Upsize pp. 86–89 and AXI Upsizer p. 91', PG059+'86'),
       [('ACLK',    'P P P P P P P P', 'Shared clock, starting at edge 0.'),
        ('sAW',     '100/3/2 _ _ _ _ _ _ _', 'Accepted narrow request: hex address/decimal LEN/SIZE. x means no transfer or no valid field.'),
        ('mAW',     '_ 100/0/4 _ _ _ _ _ _', 'Accepted wide request in the same notation. Bytes per beat = 2 to the power SIZE.'),
        ('sWDATA',  '_ 11 22 _ 33 44 _ _', 'Accepted narrow word. For example 22 means 0x22222222. x is a gap, not a zero word.'),
        ('sWSTRB',  '_ F 5 _ A 3 _ _', 'Hex byte enables for each narrow transfer; bit 0 selects the lowest-addressed byte.'),
        ('sWLAST',  '_ 0 0 _ 0 1 _ _', 'Marks only the fourth accepted input word.'),
        ('Mask',    '0000 000F 005F . 0A5F 3A5F . 0000', 'Internal 16-bit enable register after the edge, in hex. An input advances by four lanes regardless of its mask.'),
        ('mWDATA',  '_ _ _ _ _ _ 44332211 .', 'Offered wide data as four fill bytes, most significant word first. x means mWVALID low.'),
        ('mWSTRB',  '_ _ _ _ _ _ 3A5F .', 'Offered 16-bit hex strobe, one bit per byte of mWDATA.'),
        ('mWLAST',  '_ _ _ _ _ _ 1 .', 'First and only output beat, held with data while stalled.'),
        ('mWREADY', '1 1 1 1 1 1 0 1', 'Downstream acceptance of a valid wide beat.')],
       [(2, 'Preserve the 16-byte span', 'At 0x100 the input requests (3 + 1) × 4 bytes. The modifiable attribute permits packing. One 16-byte beat covers the same span, so mAW carries LEN=0 and SIZE=4. The first 0x11 fill occupies the low word.', 'sAW,mAW,sWDATA,sWSTRB,Mask'),
        (4, 'Place a partial word without closing the holes', 'The second strobe 0x5 shifts left four positions, enabling offsets 4 and 6. OR with 0x000F to get 0x005F. Edge 3 has no input transfer, so neither the register nor the word index advances.', 'sWDATA,sWSTRB,Mask'),
        (6, 'Put the last two nibbles above the first two', 'The 0x33 fill uses strobe A at offsets 8–11; the 0x44 fill uses 3 at offsets 12–15. Edge 5 takes sWLAST. The mask is now 0x3A5F, with ten enabled bytes, not sixteen.', 'sWDATA,sWSTRB,sWLAST,Mask'),
        (8, 'Hold one complete wide offer', 'The high-to-low fill order is 44, 33, 22, 11. Edge 6 cannot consume it, so data, strobe and mWLAST remain unchanged through edge 7. Only that handshake clears the register; it is not a B response.', 'Mask,mWDATA,mWSTRB,mWLAST,mWREADY')],
       ('Which byte addresses can the second input word change?',
        [('0x101 and 0x103', 'Those are odd lanes of the first word. The second word starts at 0x104.'),
         ('0x105 and 0x107', 'Those lanes would require 0xA, not 0x5.'),
         ('0x104 and 0x106', 'Bits 0 and 2 of 0x5 select offsets 0 and 2 from the second word’s base.')], 2),
       ('If the third input strobe is zero, what mWSTRB and mWLAST reach the target? How many bytes are enabled?',
        'The third word still consumes a beat. Replace only nibble A with 0 to get 0x305F: 2 + 0 + 2 + 4 = 8 enabled bytes. The fourth word stays at offset 12, and the single wide beat still has mWLAST=1.'),
       upsize, ('mWSTRB', 7, '35AF'), unit='cycle',
       timing='Sample at left edges. sW shows accepted words; Mask is post-edge. The filled register drives mW next cycle.')


def downsize(t):
    assert set(t['ACLK']) == {'P'}
    rank = {'OKAY': 0, 'SLVERR': 1, 'DECERR': 2}
    base = due = pending = None
    received = delivered = data = 0
    status = 'OKAY'
    for k, ar in enumerate(t['sAR']):
        out_ar = '_'
        if due == k:
            out_ar = f'{base:X}/{total//4-1}/2'
            due = None
        assert t['mAR'][k] == out_ar
        if ar != '_':
            assert base is None
            base, total = geometry(ar, 4)
            assert total//4 <= 256
            due = k+1

        offer = pending or ('_', '_', '_')
        assert (t['sRDATA'][k], t['sRRESP'][k], t['sRLAST'][k]) == offer
        occupied = pending is not None
        if occupied and t['sRREADY'][k] == '1':
            delivered += 16
            pending = None
        word, code = t['mRDATA'][k], t['mRRESP'][k]
        if word == '_':
            assert t['m addr'][k] == code == t['mRLAST'][k] == '_'
            continue
        assert base is not None and due is None and out_ar == '_' and not occupied
        assert received < total and code in rank
        addr = base + received
        assert t['m addr'][k] == f'{addr:X}'
        data |= fill_word(word) << (8 * (addr % 16))
        status = max((status, code), key=rank.get)
        received += 4
        last = str(int(received == total))
        assert t['mRLAST'][k] == last
        if received % 16 == 0:
            pending = (compact(data), status, last)
            status, data = 'OKAY', 0
    assert base is not None and due is pending is None and received == delivered == total


lesson('fabric/axi-downsize', 182, 'AXI4 downsizer: rebuild a 128-bit read from 32-bit replies',
       'Expand one read burst, merge four responses per wide beat and locate the only upstream RLAST.',
       '128 to 32 read splitting downsizing ARSIZE ARLEN RRESP SLVERR DECERR RLAST merge backpressure',
       'One aligned, modifiable INCR read, one ID, no exclusives. This path requires at most 32-bit single-copy atomicity; regrouped words are not a 128-bit atomic snapshot. Both AR ports accept immediately, one cycle apart. The empty converter accepts no new narrow data while offering a full group. It forwards raw bits and selects the worst response per group: DECERR over SLVERR over OKAY. Error data is not reliable. Each hex pair abbreviates a 32-bit byte fill.',
       ('AMD/Xilinx PG059 v2.1 · INCR Downsize pp. 85, 87 and AXI Downsizer, RRESP precedence p. 90', PG059+'90'),
       [('ACLK',    'P P P P P P P P P P P P P', 'Shared clock; the first rising edge is 0.'),
        ('sAR',     '200/1/4 _ _ _ _ _ _ _ _ _ _ _ _', 'Accepted wide request as hex address/decimal LEN/SIZE. x means no transfer or no applicable field.'),
        ('mAR',     '_ 200/7/2 _ _ _ _ _ _ _ _ _ _ _', 'Accepted narrow request, same notation. One INCR burst, not eight address handshakes.'),
        ('m addr',  '_ _ 200 204 208 20C _ _ 210 214 218 21C _', 'Byte address inferred from the accepted narrow beat index, in hex. R does not carry addresses.'),
        ('mRDATA',  '_ _ 11 22 33 44 _ _ 55 66 77 88 _', 'Transferred 32-bit fills. For example 11 denotes 0x11111111. x means no transfer.'),
        ('mRRESP',  '_ _ OKAY SLVERR OKAY OKAY _ _ OKAY OKAY OKAY OKAY _', 'Target status for each transferred word. An error does not terminate the burst.'),
        ('mRLAST',  '_ _ 0 0 0 0 _ _ 0 0 0 1 _', 'Final beat of the complete narrow burst, not each group.'),
        ('sRDATA',  '_ _ _ _ _ _ 44332211 . _ _ _ _ 88776655', 'Wide offer as four fills, highest address first. x means sRVALID low.'),
        ('sRRESP',  '_ _ _ _ _ _ SLVERR . _ _ _ _ OKAY', 'Combined response over the four words of this wide offer only.'),
        ('sRLAST',  '_ _ _ _ _ _ 0 . _ _ _ _ 1', 'Final wide beat indicator, meaningful with the wide offer.'),
        ('sRREADY', '1 1 1 1 1 1 0 1 1 1 1 1 1', 'High accepts an offered wide beat at this edge.')],
       [(2, 'Expand length, not the byte range', 'Two beats of 16 bytes cover 0x200–0x21F. Dividing 32 bytes by four gives eight narrow beats, so the converter issues one mAR with LEN=7 and SIZE=2.', 'sAR,mAR'),
        (6, 'Keep the error while filling the group', 'The word at 0x204 reports SLVERR. The converter must still take 0x208 and 0x20C. Neither OKAY erases the earlier error. The fourth transfer completes a group, not the burst, so mRLAST is low.', 'm addr,mRDATA,mRRESP,mRLAST'),
        (8, 'Hold the first wide result', 'The first group appears at edge 6 with SLVERR and sRLAST=0. The fill pattern shows lane placement, not usable read data. Low sRREADY postpones the handshake to 7; the single register cannot take another group meanwhile.', 'sRDATA,sRRESP,sRLAST,sRREADY'),
        (13, 'Start a fresh response reduction', 'The four words at 0x210–0x21C all return OKAY. Edge 11 takes mRLAST, placing the 0x88 fill in the top word. At 12 the second wide beat transfers with OKAY and sRLAST=1. The first group’s error did not contaminate the second.', 'm addr,mRDATA,mRRESP,mRLAST,sRDATA,sRRESP,sRLAST')],
       ('If the word at 0x20C returns DECERR, what is offered at edge 6?',
        [('SLVERR, LAST=0', 'Remembering only the first error would miss the higher-priority decode error.'),
         ('DECERR, LAST=0', 'DECERR dominates SLVERR within the first group. Another wide beat is still owed.'),
         ('DECERR, LAST=1', 'The decode error changes status, not the original two-beat length.')], 1),
       ('Extend sARLEN to 2 without changing the start or sizes. What mARLEN is needed, and where does the final wide beat come from?',
        'Three wide beats need 48 bytes, or twelve narrow beats, hence mARLEN=11. Addresses 0x220, 0x224, 0x228 and 0x22C form the last group. Only the word at 0x22C carries mRLAST; the assembled third beat carries sRLAST.'),
       downsize, ('sRRESP', 6, 'OKAY'), unit='cycle',
       scale=4, timing='Left edges sample handshakes. mR shows transfers only; each completed group drives sR from the next cycle.')


def crossbar(t):
    assert set(t['ACLK']) == {'P'}
    # Arbitration sees only the currently presented address on each input.
    age, held, busy, pipe = {}, {}, {}, {}
    accepted = returned = 0
    latency = {'X': 3, 'Y': 2}
    for k in range(len(t['ACLK'])):
        for src in 'ABC':
            req = t['AR '+src][k]
            if src in age:
                assert age[src][1] == req
            if req != '_':
                assert src not in busy and req[0] in latency and req[1:].isdigit()
                age.setdefault(src, (k, req))
        for dst, delay in latency.items():
            heads = [(since, src) for src, (since, req) in age.items() if req[0] == dst]
            pick = held.get(dst) or (min(heads)[1] if heads else None)
            grant = '_'
            if pick:
                req = age[pick][1]
                assert req[0] == dst
                grant = pick + ':' + req
                if t[dst+' ready'][k] == '1':
                    del age[pick]
                    held.pop(dst, None)
                    busy[pick] = req
                    assert (k+delay, dst) not in pipe
                    pipe[k+delay, dst] = (pick, req)
                    accepted += 1
                else:
                    held[dst] = pick
            assert t[dst+' grant'][k] == grant

        for dst in latency:
            packet = pipe.pop((k, dst), None)
            result = '_'
            if packet:
                src, req = packet
                assert busy.pop(src) == req and dst == req[0]
                value = (0x10 if dst == 'X' else 0x20) + int(req[1:])
                result = f'{src}:{value:02X}'
                returned += 1
            assert t[dst+' R'][k] == result
        assert int(t['Open'][k]) == len(busy) == len(pipe) == accepted - returned
    assert not (age or held or busy or pipe) and accepted == returned > 0


lesson('fabric/axi-crossbar', 185, 'AXI4 read crossbar: oldest request wins at each target',
       'Arbitrate two independent address outputs, hold a stalled winner and route simultaneous replies to the right inputs.',
       'AXI crossbar contention arbitration fairness age oldest first ARVALID ARREADY RID routing target concurrency',
       'Empty 3×2 teaching crossbar. Each target selects the oldest waiting AR, ties A before B before C, and holds a stalled grant. These are local policies, not AXI requirements. Each input uses ID 0 and waits until after its single-beat reply to reissue. Targets accept pipelined reads; X replies three cycles after acceptance, Y two. All RREADY high, all responses OKAY. The fabric adds a source tag for return routing.',
       ('Arm IHI 0022H.c · A5.2.3 Interconnect use of transaction identifiers, p. 81; arbitration here is illustrative', ARM+'81'),
       [('ACLK',    'P P P P P P P P P P P P', 'Shared rising edges numbered from zero.'),
        ('AR A',    'Y0 _ _ X3 . . _ _ _ Y6 _ _', 'A’s valid address offer. Xn and Yn index 32-bit words at bases 0x100 and 0x200; x means idle.'),
        ('AR B',    'X1 . . . _ _ _ Y4 . _ _ _', 'B’s offer, held until selected and accepted. Age starts at first presentation.'),
        ('AR C',    'X2 . . . . _ _ _ X5 _ _ _', 'C’s offer. An unselected input keeps presenting the same address.'),
        ('X ready', '0 0 0 1 1 1 1 1 1 1 1 1', 'X’s ARREADY. Only the selected input sees acceptance.'),
        ('Y ready', '1 1 1 1 1 1 1 0 1 1 1 1', 'Y’s ARREADY is independent of X’s.'),
        ('X grant', 'B:X1 . . . C:X2 A:X3 _ _ C:X5 _ _ _', 'Source:address driving X’s AR output. A grant is not a handshake until ready. x means no grant.'),
        ('Y grant', 'A:Y0 _ _ _ _ _ _ B:Y4 . A:Y6 _ _', 'Source:address driving Y’s AR output, selected independently.'),
        ('X R',     '_ _ _ _ _ _ B:11 C:12 A:13 _ _ C:15', 'Routed destination:hex read value for X, whose word n holds 0x10+n. x means no response.'),
        ('Y R',     '_ _ A:20 _ _ _ _ _ _ _ B:24 A:26', 'Routed destination:hex read value for Y, whose word n holds 0x20+n.'),
        ('Open',    '1 1 0 1 2 3 2 1 2 3 2 0', 'Post-edge accepted reads still awaiting R. Waiting address offers are not outstanding reads.')],
       [(3, 'Separate grant from acceptance', 'B and C first request X together. B wins the tie but X is stalled, so neither request counts as open. Y accepts A at edge 0 and returns 0x20 at 2 while B still drives X. A busy output need not stop the other path.', 'AR A,AR B,AR C,X ready,X grant,Y grant,Y R,Open'),
        (6, 'Serve the older waiter before A', 'A joins the X queue at 3. B’s held offer transfers on that edge. C has waited since 0, so C wins at 4 even though A wins equal-age ties. A follows at 5. Later arrivals cannot overtake a waiting request if X keeps accepting.', 'AR A,AR B,AR C,X ready,X grant,Open'),
        (9, 'Route earlier reads while issuing new ones', 'X returns B, C and A at edges 6, 7 and 8, each three cycles after admission. B’s new Y4 stalls at 7. At 8, X accepts C’s X5 and Y accepts B’s Y4 together. Two admissions minus A’s return raise Open from one to two.', 'X grant,Y grant,Y ready,X R,Open'),
        (12, 'Strip the source tag on return', 'Y takes A’s Y6 at 9, then replies to B at 10. At 11, X5 goes to C and Y6 to A. Both managers used local ID 0; the saved source tags distinguish them. Separate destinations let both R transfers complete together.', 'AR A,Y grant,X R,Y R,Open')],
       ('If X remains stalled at edge 3 and becomes ready at 4, who takes its first two handshakes?',
        [('B then C', 'B keeps the stalled offer. C arrived at 0, earlier than A at 3, so C wins next.'),
         ('A then B', 'Alphabetic priority only breaks age ties. It cannot preempt an offered address.'),
         ('B then A', 'After B transfers, C still has the older waiting request.')], 0),
       ('Keep the original traffic but make Y’s return latency three cycles instead of two for reads accepted from edge 8 onward. Which responses move, and when does Open reach zero again?',
        'B’s Y4 moves from 10 to 11, alongside C’s X5. A’s Y6 moves from 11 to 12. With three reads open after edge 9, two retire at 11 and the last retires at 12. The two at 11 target different inputs.'),
       crossbar, ('X grant', 4, 'A:X3'), unit='cycle',
       timing='Sample AR grants with target READY at left edges. R shows transfers; Open includes all changes at that edge.')
