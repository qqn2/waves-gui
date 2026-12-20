"""Guided crossing decisions. Reconstruct each observation from the edge stream."""
from kit import lesson


def check(t, i, **expected):
    for name, value in expected.items():
        assert t[name][i] == str(value), (i, name, t[name][i], value)


def bundled(t):
    valid = v1 = v2 = ack = a1 = a2 = 0
    bus = q = '00'
    sent, captured = [], []
    next_s, next_d = 12, 15  # Quarter-T ticks.
    launch = capture = release = None
    for i, (edge, command) in enumerate(zip(t['edge'], t['load'])):
        now = 4 * float(edge[1:])
        assert now == min(next_s, next_d) and next_s != next_d
        take = 0
        if edge.startswith('S'):
            assert now == next_s
            next_s += 2
            if command.startswith('TX:'):
                assert not (valid or a2) and sent == captured
                bus, valid, launch = command[3:], 1, now
                sent.append(bus)
            elif valid and a2:
                assert sent == captured and ack and now > capture
                valid, release = 0, now
                if command.startswith('SET:'):
                    bus = command[4:]
                else:
                    assert command == '_'
            else:
                assert command == '_'
            assert len(bus) == 2 and 0 <= int(bus, 16) <= 255
            a1, a2 = ack, a1
        else:
            assert edge.startswith('D') and now == next_d and command == '_'
            next_d += 4
            take = int(v2 and not ack)
            if take:
                assert valid and now - launch >= 8 and len(sent) == len(captured) + 1
                capture, q = now, bus
                captured.append(q)
                assert captured == sent
            v1, v2, ack = valid, v1, v2
        if valid:
            assert bus == sent[-1]
        assert len(captured) <= len(sent) <= len(captured) + 1
        check(t, i, data=bus, valid=valid, v1=v1, v2=v2, take=take,
              dst_q=q, ack=ack, a1=a1, a2=a2)
    assert sent == captured and len(sent) == 1 and launch < capture < release
    assert q == captured[-1] != bus and not (valid or v1 or v2) and ack and a2


lesson('cdc/bundled-data', 65, 'CDC: capture a held bus on synchronized valid',
       'Decide when the receiver can load A5 and when the sender can replace it with 3C. Only the handshake bits pass through synchronizers.',
       'bundled data clock domain crossing multibit bus MCP valid enable acknowledgement feedback hold',
       'All registers start at zero. S and D are unrelated; the times show one clean sampling order, not a phase guarantee. The sender holds the byte through returned ack. Constrain every data path, including launch delay and setup, to less than two minimum D periods. Assume hold is met and both synchronizers settle.',
       ('OpenTitan · prim_sync_reqack_data.sv · source-to-destination data and SyncReqAckDataHoldSrc2Dst',
        'https://github.com/lowRISC/opentitan/blob/master/hw/ip/prim/rtl/prim_sync_reqack_data.sv'),
       [('edge',  'S3 S3.5 D3.75 S4 S4.5 D4.75 S5 S5.5 D5.75 S6 S6.5 D6.75 S7 S7.5 D7.75 S8 S8.5 D8.75', 'Source (S) or destination (D) rise with time in units of T. Spacing on screen is event order, not elapsed time.'),
        ('load',  'TX:A5 _ . . . . . . . . . . SET:3C _ . . . .', 'Sender command sampled at S. TX loads and requests a transfer; SET only preloads the idle bus. An x means no load.'),
        ('data',  'A5 . . . . . . . . . . . 3C . . . . .', 'Registered source byte in hex. Its bits go directly to the enabled destination register, not through separate synchronizers.'),
        ('valid', '1 . . . . . . . . . . . 0 . . . . .', 'Source request level. It drops on the S rise that sees a2 high, not on the rise that produces a2.'),
        ('v1',    '0 . 1 . . . . . . . . . . . 0 . . .', 'First D sample of valid. Its only consumer is v2.'),
        ('v2',    '0 . . . . 1 . . . . . . . . . . . 0', 'Second D sample. A high level enables capture only while the local acknowledgement is low.'),
        ('take',  '0 . . . . . . . 1 0 . . . . . . . .', 'One-edge annotation: D sampled old v2 high and old ack low.'),
        ('dst_q', '00 . . . . . . . A5 . . . . . . . . .', 'Destination byte after the edge. It holds unless take marks a capture.'),
        ('ack',   '0 . . . . . . . 1 . . . . . . . . .', 'Destination acknowledgement register. It samples v2, so it rises with the load and prevents a repeat.'),
        ('a1',    '0 . . . . . . . . 1 . . . . . . . .', 'First S sample of ack. Only a2 uses it.'),
        ('a2',    '0 . . . . . . . . . 1 . . . . . . .', 'Returned acknowledgement after two S samples. The sender must see it fall again before another TX.')],
       [(3, 'Launch one byte, synchronize one bit', 'S3 loads A5 and raises valid. At D3.75 only v1 sees the request. The bus has started settling, but v1 cannot authorize a load of any bit.', 'edge,load,data,valid,v1,v2'),
        (8, 'Wait for a usable enable', 'D4.75 puts 1 in v2. The data register sampled the previous 0 on that same rise, so dst_q still reads 00. The sender keeps A5 in place while the enable propagates.', 'edge,data,v1,v2,take,dst_q'),
        (11, 'Load A5 exactly once', 'D5.75 sees v2 high and ack low. It loads the entire byte and raises ack. S6 samples ack into a1; S6.5 passes it to a2. Neither S edge started with a2 high.', 'edge,v2,take,dst_q,ack,a1,a2'),
        (15, 'Reuse the bus, not the request', 'At D6.75, ack already blocks a second load. S7 can now see a2 high, lower valid and preload 3C. D7.75 still shows v2 high, but the destination keeps A5 because ack is high.', 'edge,load,data,valid,v2,ack,a2,dst_q'),
        (18, 'Let the old request drain', 'At D8.75 the low reaches v2. Ack still reflects the old high. It will drop on the following D rise, then cross back to S. Preloading 3C did not send it.', 'edge,v1,v2,ack,a2,data,dst_q')],
       ('Which source rise can first replace A5 using the returned acknowledgement?',
        [('S6', 'Only the first return flop gets the high here. The source controller does not use a1.'),
         ('S6.5', 'This rise produces a high a2, but its pre-edge value is still low.'),
         ('S7', 'The source sees a2 already high. A5 is safely in dst_q, and ack prevents another capture.')], 2),
       ('If v1 first samples high at D4.75 and the preload waits for permission, when are A5 captured and the source bus released?',
        'D5.75 raises v2, so D6.75 captures A5 and raises ack. S7 and S7.5 pass the high through a1 and a2. S8 can drop valid and preload 3C. The hold interval stretches with the handshake.'),
       bundled, ('dst_q', 14, '3C'), unit='position',
       timing='One rise per position. Load is an input; take marks that edge. All registers show post-edge values.')


def gray(n):
    return n ^ (n >> 1)


def ungray(g):
    n = 0
    while g:
        n ^= g
        g >>= 1
    return n


def full_flag(t):
    w = r = rg1 = rg2 = full = 0
    ram = [None] * 8
    written, read = [], []
    held = None
    blocks = 0
    for i, (req, data, raw) in enumerate(zip(t['wr_en'], t['wdata'], t['rgray'])):
        assert t['wclk'][i] == 'P' and req in ('0', '1')
        assert (data != '_') == (req == '1') and (held is None or held == data)
        # A Gray advance at the remote boundary stands for one completed read.
        rg = int(raw, 16)
        if rg != gray(r):
            assert rg == gray((r + 1) % 16) and ram[r % 8] is not None
            read.append(ram[r % 8])
            ram[r % 8] = None
            r = (r + 1) % 16
            assert read == written[:len(read)]
        push = int(req == '1' and not full)
        slot = '_'
        if push:
            slot = w % 8
            assert ram[slot] is None and len(data) == 2 and 0 <= int(data, 16) < 256
            ram[slot] = data
            written.append(data)
        held = data if req == '1' and full else None
        blocks += held is not None
        candidate = (w + push) % 16
        code = gray(candidate)
        assert (code ^ gray(w)).bit_count() == push
        new_full = int(code == (rg2 ^ 0xC))
        estimate = (candidate - ungray(rg2)) % 16
        assert new_full == int(estimate == 8)
        assert 0 <= len(written) - len(read) == (candidate - r) % 16 <= estimate <= 8
        check(t, i, full_in=full, wbin_in=w, wgray_in=f'{gray(w):X}', rg_sync=f'{rg2:X}',
              store=slot, wg_next=f'{code:X}', full_out=new_full)
        w, full, rg1, rg2 = candidate, new_full, rg, rg1
    assert full and blocks and held is None and len(written) == 9 and len(read) == 1
    assert [ram[(r + k) % 8] for k in range(8)] == written[len(read):]


lesson('cdc/fifo-full', 72, 'Dual-clock FIFO: does the eighth write fit?',
       'Derive full from the candidate Gray pointer. Follow the ninth byte through a blocked write, a delayed read credit and reuse of slot 0.',
       'CDC asynchronous FIFO full flag wgray next Gray code wrap bit MSB inversion write pointer backpressure',
       'Eight slots, four-bit pointers, initially empty with both pointers, synchronizer and full at zero. One legal remote read of A0 occurs between W8 and W9; earlier writes are already visible to the reader. Assume clean, skew-constrained Gray transfer. The producer holds a blocked byte. Gray values are hex.',
       ('dpretet/async_fifo · wptr_full.v · wbinnext, wgraynext, wfull_val and registered wfull',
        'https://github.com/dpretet/async_fifo/blob/master/rtl/wptr_full.v'),
       [('wclk',     'P P P P P P P P P P P P P', 'Write-clock rises W0 through W12. Reader clocks are omitted.'),
        ('wr_en',    '0 1 . . . . . . . . . . .', 'Write request at this rise. It advances the pointer only when full_in is low.'),
        ('wdata',    '_ A0 A1 A2 A3 A4 A5 A6 A7 B0 . . .', 'Offered hex byte. An x means no offer; repeated B0 is one waiting byte.'),
        ('full_in',  '0 . . . . . . . . 1 . . 0', 'Full register just before the rise. This is the permission check for this write.'),
        ('wbin_in',  '0 . 1 2 3 4 5 6 7 8 . . .', 'Old write pointer in decimal. Low three bits name the slot; the high bit distinguishes laps.'),
        ('wgray_in', '0 . 1 3 2 6 7 5 4 C . . .', 'Registered write Gray code before the rise: binary pointer XOR itself shifted right one.'),
        ('rgray',    '=0 . . . . . . . . 1 . . .', 'Remote registered read Gray code at the first synchronizer input. Never compared directly for full.'),
        ('rg_sync',  '=0 . . . . . . . . . . 1 .', 'Second write-domain sample of rgray as it stood before this rise. Both synchronizer stages update at the rise.'),
        ('store',    '_ 0 1 2 3 4 5 6 7 _ . . 0', 'RAM slot actually written at this rise. An x means no store, even if the request is high.'),
        ('wg_next',  '0 1 3 2 6 7 5 4 C . . . D', 'Pre-edge Gray candidate after adding one only for an accepted write. It becomes the registered pointer at this rise.'),
        ('full_out', '0 . . . . . . . 1 . . 0 1', 'New flag after this rise: wg_next equals rg_sync with its top two bits inverted. It gates the following write.')],
       [(4, 'Select the old slot, compare the new pointer', 'W0 is idle. W1 writes A0 into slot 0 and computes Gray(1) = 1. W2 starts with pointer 1, stores A1 in slot 1 and computes Gray(2) = 3. The candidate belongs to the current decision, not the next column.', 'wclk,wr_en,wdata,wbin_in,wgray_in,store,wg_next'),
        (8, 'Build the full target', 'Full means eight positions ahead of the synchronized reader. Adding eight modulo 16 flips only binary bit 3. In Gray code that changes bits 3 and 2, so the target is rg_sync XOR C. At W7 the candidate is Gray(7) = 4, still short of C.', 'rg_sync,wbin_in,wg_next,full_out'),
        (9, 'Take the last free slot', 'W8 starts with full_in low. A7 goes into slot 7. The address wraps to 0, but the pointer is now 8: 1000 XOR 0100 = 1100, hex C. That matches the target and sets full_out without cancelling A7.', 'full_in,wdata,wbin_in,store,wg_next,full_out'),
        (12, 'Wait for the read credit', 'The reader frees slot 0 before W9. The new code 1 enters the first stage at W9 and the second at W10. W11 first compares against 1 XOR C = D. The held candidate C differs, so full clears after W11. None of these rises stores B0.', 'wdata,rgray,rg_sync,full_in,store,wg_next,full_out'),
        (13, 'Write the waiting byte', 'W12 starts with permission. Pointer 8 selects slot 0 for B0. The candidate is Gray(9) = D, exactly eight positions ahead of read pointer 1, so the FIFO ends full again.', 'wdata,full_in,wbin_in,store,wg_next,rg_sync,full_out')],
       ('Which write rise actually stores B0?',
        [('W12', 'W11 registered the low flag. W12 is the first rise that can use it.'),
         ('W9', 'A physical slot is free, but its read credit has only reached the first sample.'),
         ('W11', 'The comparison clears full here. The old flag still prevents a store.')], 0),
       ('In another eight-slot run, the synchronized read pointer is decimal 5 and the writer is at 12 with full low. Which slot and Gray comparison does one more write use?',
        'The write uses slot 12 mod 8 = 4. The new pointer is 13, Gray B. The reader is Gray(5) = 7, so the full target is 7 XOR C = B. Full sets; both next addresses are 5 on opposite laps.'),
       full_flag, ('full_out', 8, '0'), unit='cycle',
       timing='Each left rise samples inputs, old pointers and wg_next. Store marks that rise; full_out is post-edge.')


def empty_flag(t):
    r, w, empty = 2, 6, 0
    ram = ['C0', 'C1', 'B2', 'B3']
    expected = [ram[(r + offset) % 4] for offset in range((w - r) % 8)]
    delivered, data = [], '00'
    blocked = wrapped = False
    for i, req in enumerate(t['rd_en']):
        assert t['rclk'][i] == 'P' and req in ('0', '1')
        assert empty == int(not expected)
        pop = int(req == '1' and not empty)
        slot = '_'
        if pop:
            slot = r % 4
            data = ram[slot]
            ram[slot] = None
            assert data == expected.pop(0)
            delivered.append(data)
        blocked |= req == '1' and bool(empty)
        candidate = (r + pop) % 8
        wrapped |= candidate % 4 < r % 4
        code = gray(candidate)
        assert (gray(r) ^ code).bit_count() == pop
        new_empty = int(code == gray(w))
        assert (w - candidate) % 8 == len(expected) and new_empty == int(not expected)
        check(t, i, empty_in=empty, rbin_in=r, rgray_in=f'{gray(r):03b}', wg_sync=f'{gray(w):03b}',
              pop_slot=slot, rg_next=f'{code:03b}', rbin_out=candidate, empty_out=new_empty, rdata=data)
        r, empty = candidate, new_empty
    assert wrapped and blocked and len(delivered) == 4 and not any(ram)
    assert empty and r == w and data == delivered[-1]


lesson('cdc/fifo-empty', 73, 'Dual-clock FIFO: read the last word before empty',
       'Distinguish equal RAM addresses from equal pointers. Read across a wrap, pause for two rises and decide whether the final byte is delivered.',
       'CDC asynchronous FIFO read pointer registered empty flag Gray code wrap bit next address pop data',
       'Four slots, three-bit pointers. Start full: read pointer 2, write pointer 6, empty low. Slots 0–3 hold hex C0, C1, B2, B3. The writer is idle and its Gray code has settled through both read-domain samples. A successful read registers the old slot; otherwise the output holds.',
       ('dpretet/async_fifo · rptr_empty.v · rbinnext, rgraynext, rempty_val and registered rempty',
        'https://github.com/dpretet/async_fifo/blob/master/rtl/rptr_empty.v'),
       [('rclk',      'P P P P P P P P', 'Read-clock rises R0 through R7. Each column is one read decision.'),
        ('rd_en',     '1 . . 0 . 1 . .', 'Consumer request sampled on the rise. Low pauses even when a word is available.'),
        ('empty_in',  '0 . . . . . 1 .', 'Old empty register. High blocks this request, regardless of the byte still displayed.'),
        ('rbin_in',   '2 3 4 5 . . 6 .', 'Old read pointer in decimal. Its low two bits select the current slot.'),
        ('rgray_in',  '011 010 110 111 . . 101 .', 'Pre-edge registered read pointer in three-bit Gray code, including lap information.'),
        ('wg_sync',   '101 . . . . . . .', 'Pre-edge synchronized Gray write pointer. Binary 110 XOR 011 gives Gray 101.'),
        ('pop_slot',  '2 3 0 _ . 1 _ .', 'Old slot read on this rise. An x means no read took place.'),
        ('rg_next',   '010 110 111 . . 101 . .', 'Gray of the pre-edge candidate: rbin_in plus one for an accepted read, otherwise unchanged.'),
        ('rbin_out',  '3 4 5 . . 6 . .', 'Decimal read pointer after the edge. Its Gray encoding becomes rgray_in at the next rise.'),
        ('empty_out', '0 . . . . 1 . .', 'Post-edge flag. The entire rg_next must equal wg_sync, not just the address bits of their binary decodes.'),
        ('rdata',     'B2 B3 C0 . . C1 . .', 'Registered output byte in hex, updated only on a pop. A new byte and empty_out high can appear together.')],
       [(2, 'Start at the same address on different laps', 'At R0 the binary pointers 010 and 110 both address slot 2. Their Gray codes 011 and 101 differ, so the reader has data. R0 takes B2. R1 takes B3 from slot 3 and advances to pointer 4, wrapping the address to 0.', 'rbin_in,rgray_in,wg_sync,pop_slot,rbin_out,rdata'),
        (5, 'Pause one word short', 'R2 takes C0. Pointer 5 encodes as 101 XOR 010 = 111, not the writer’s 101. With rd_en low at R3 and R4, the candidate stays 111. The remaining word is still in slot 1.', 'rd_en,pop_slot,rg_next,wg_sync,rbin_out,rdata'),
        (6, 'Return C1 and set empty', 'R5 sees empty_in low and reads slot 1. The candidate pointer 6 has Gray code 101, equal to wg_sync on this very rise. The data register gets C1 and the flag register gets 1. Empty describes what remains.', 'rd_en,empty_in,pop_slot,rg_next,wg_sync,empty_out,rdata'),
        (8, 'Keep the displayed byte without rereading it', 'R6 begins with empty high. Even with a request, no slot is read and the pointer stays at 6. The next addresses again both select slot 2, but now the full pointers match. C1 at R6 and R7 is held output, not two more transfers.', 'rd_en,empty_in,rbin_in,rgray_in,wg_sync,pop_slot,rdata')],
       ('What appears just after R5?',
        [('C0, empty = 1', 'C0 was held during the pause. R5 started with permission and replaces it with C1.'),
         ('C1, empty = 1', 'The last read succeeds, and its candidate pointer sets the flag for the following rise.'),
         ('C1, empty = 0', 'The comparison uses the candidate 101, not the old 111. No further read is needed to set empty.')], 1),
       ('Start instead at read pointer 6 with synchronized write pointer 0. With no writes, which slots and Gray candidates do three consecutive requests produce?',
        'Two words remain modulo 8. Read slot 2 and advance to 7 (Gray 100), then slot 3 and advance to 0 (Gray 000). Equality sets empty on the second read. The third request reads no slot and keeps candidate 000.'),
       empty_flag, ('rg_next', 5, '111'), unit='cycle',
       timing='At each left rise, old empty gates the read and rg_next feeds the comparison. Outputs and data are post-edge.')


def watermarks(t):
    w, r = 14, 9
    r1 = r2 = gray(r)
    w1 = w2 = gray(w)
    actual = w - r
    conservative_w = conservative_r = False
    for i, (edge, req) in enumerate(zip(t['edge'], t['req'])):
        assert edge in ('W', 'R') and req in ('0', '1')
        step = int(req)
        if edge == 'W':
            assert not step or (w - ungray(r2)) % 16 < 8
            w = (w + step) % 16
            actual += step
            r1, r2 = gray(r), r1
        else:
            assert not step or (ungray(w2) - r) % 16 > 0
            r = (r + step) % 16
            actual -= step
            w1, w2 = gray(w), w1
        w_used = (w - ungray(r2)) % 16
        r_used = (ungray(w2) - r) % 16
        assert 0 <= r_used <= actual == (w - r) % 16 <= w_used <= 8
        conservative_w |= w_used >= 6 > actual
        conservative_r |= r_used <= 1 < actual
        check(t, i, wbin=w, r_seen=ungray(r2), w_used=w_used, almost_full=int(w_used >= 6),
              rbin=r, w_seen=ungray(w2), r_used=r_used, almost_empty=int(r_used <= 1), actual=actual)
    assert conservative_w and conservative_r and w_used == actual == r_used == 2
    assert r1 == r2 == gray(r) and w1 == w2 == gray(w)


lesson('cdc/watermark', 74, 'Dual-clock FIFO: why the two watermarks disagree',
       'Calculate local used-word counts from delayed pointers. See almost-full with five words stored and almost-empty with two.',
       'CDC asynchronous FIFO watermarks almost full almost empty threshold conservative occupancy Gray synchronization lag',
       'Eight slots, modulo-16 binary pointers W = 14 and R = 9, both copies initially current. Each side samples the remote Gray pointer through two flops; assume clean, skew-constrained crossings. Decode and compare immediately after stage two, without an extra decode register. The thresholds are advisory, not hard stops.',
       ('OpenTitan · prim_fifo_async.sv · g_depth_calc, wdepth_o and rdepth_o arithmetic (not pipeline latency)',
        'https://github.com/lowRISC/opentitan/blob/master/hw/ip/prim/rtl/prim_fifo_async.sv'),
       [('edge',         'W R W R W R W R W R W R W', 'One write-clock (W) or read-clock (R) rise in chronological order. Positions are numbered from 0; rises do not coincide.'),
        ('req',          '0 1 . . 0 1 0 1 . . 0 . .', 'One local request at the named rise if high. Every request here has space or data. An idle rise still advances its synchronizer.'),
        ('wbin',         '14 . 15 . . . . . 0 . . . .', 'Actual next-write pointer, decimal. Advances on a store and wraps from 15 to 0.'),
        ('r_seen',       '9 . . . 10 . 11 . 12 . 13 . 14', 'Read pointer visible to the writer, decoded after the second W sample.'),
        ('w_used',       '5 . 6 . 5 . 4 . . . 3 . 2', 'Writer estimate: (wbin minus r_seen) modulo 16. Unseen reads make this an upper bound.'),
        ('almost_full',  '0 . 1 . 0 . . . . . . . .', 'Writer warning when w_used is at least 6. A count of 5 leaves it low.'),
        ('rbin',         '9 10 . 11 . 12 . 13 . 14 . . .', 'Actual next-read pointer, decimal. Advances on a read.'),
        ('w_seen',       '14 . . . . 15 . . . . . 0 .', 'Write pointer visible to the reader, decoded after the second R sample.'),
        ('r_used',       '5 4 . 3 . . . 2 . 1 . 2 .', 'Reader estimate: (w_seen minus rbin) modulo 16. Unseen writes make this a lower bound.'),
        ('almost_empty', '0 . . . . . . . . 1 . 0 .', 'Reader warning when r_used is at most 1. A count of 2 leaves it low.'),
        ('actual',       '5 4 5 4 . 3 . 2 3 2 . . .', 'Scoreboard annotation: initial five words plus stores minus reads. Neither clock domain samples this count.')],
       [(2, 'Spend a word the writer still counts', 'Position 0 starts with both estimates at 14 − 9 = 5. The read at 1 advances rbin to 10. Four words remain, but the writer has not yet sampled that read.', 'edge,req,wbin,rbin,r_seen,w_used,actual'),
        (5, 'Assert at six, release at five', 'The store at 2 advances wbin to 15. The first W sample sees the read, but r_seen is still 9. The writer counts 15 − 9 = 6 and warns with only five words stored. At 4 the idle W rise makes 10 visible. Its count falls to 5 and the warning clears.', 'edge,wbin,r_seen,w_used,almost_full,actual'),
        (8, 'Count only writes the reader has seen', 'At 5, w_seen reaches 15 as the reader advances to 12. The count stays at 3: one newly visible write offsets one read. The read at 7 leaves 15 − 13 = 2, just above the low watermark.', 'edge,req,rbin,w_seen,r_used,almost_empty'),
        (11, 'Wrap the writer ahead of its copy', 'The store at 8 wraps wbin to 0. The reader at 9 advances to 14 but still sees 15, so it counts one word and warns. The true count is (0 − 14) mod 16 = 2. The W rise at 10 cannot update a reader-side warning.', 'edge,wbin,rbin,w_seen,r_used,almost_empty,actual'),
        (13, 'Clear on an idle read clock', 'At 11 the second R sample delivers 0. Without another read the estimate rises to 2 and almost_empty clears. At 12 the writer sees read pointer 14. Both estimates now agree with the scoreboard.', 'edge,req,w_seen,r_seen,w_used,r_used,almost_empty,actual')],
       ('Just after position 9, how many words does the reader count, and how many are stored?',
        [('2 counted, 2 stored', 'That agreement comes at 11, when the reader can finally use write pointer 0.'),
         ('1 counted, 1 stored', 'The reader counts one, but the store at 8 already put another word in RAM.'),
         ('1 counted, 2 stored', 'The reader still subtracts 14 from 15. The actual write pointer has wrapped to 0.')], 2),
       ('If the reader also requests a word at position 11, what happens to the low warning and the writer’s count at 12?',
        'One known word permits the read. At 11, rbin becomes 15 and w_seen becomes 0, so r_used is 1 and the warning stays high. At 12, r_seen is still 14, so w_used is 2 even though only one word remains.'),
       watermarks, ('almost_empty', 9, '0'), unit='position',
       timing='Request is sampled at the indicated rise. Pointers, second-stage decodes, counts and warnings are post-edge.')


def related(t):
    # Time arithmetic is in ps; pin lanes illustrate the maximum-delay corner.
    period, phase, dmin, dmax = 4000, 3000, 200, 2000
    setup, hold, uncertainty = 300, 100, 200
    src = pins = (0, '00')
    q = '00'
    last_launch = 8000  # Idle source rise before the window.
    pending = {}
    launched, taken = [], []
    prev_s = prev_d = 0
    for i, (stamp, word) in enumerate(zip(t['ns'], t['launch'])):
        now = int(stamp) * 1000
        assert now == 10000 + 1000 * i
        s, d = int(t['src_clk'][i]), int(t['dst_clk'][i])
        assert s == int(now % period < period // 2)
        assert d == int((now - phase) % period < period // 2)
        fire = 0
        if s and not prev_s:
            assert now - last_launch == period
            last_launch = now
            if word == '_':
                src = (0, '00')
            else:
                assert len(word) == 2 and 0 <= int(word, 16) <= 255
                src = (1, word)
                launched.append(word)
            pending[now + dmax] = src
        else:
            assert word == '_'
        if d and not prev_d:
            assert now - last_launch == phase
            assert last_launch + dmax <= now - setup - uncertainty
            assert last_launch + period + dmin >= now + hold + uncertainty
            assert pins == src
            fire = pins[0]
            if fire:
                q = pins[1]
                taken.append(q)
                assert taken == launched
        pins = pending.pop(now, pins)
        check(t, i, src_v=src[0], src_q=src[1], pin_v=pins[0], pin_data=pins[1], take=fire, dst_q=q)
        prev_s, prev_d = s, d
    assert not pending and taken == launched and len(taken) == 3 and q == taken[-1]


lesson('cdc/related-clock', 77, 'Related clocks: time a direct valid and data path',
       'Check both sides of a 3 ns phase offset. Decide whether the receiver can sample A5 directly, then accept two consecutive words without a handshake.',
       'CDC generated clock phase shifted related clocks static timing analysis STA setup hold slack uncertainty direct transfer',
       'Both clocks come from one root. Constrain T = 4 ns and a fixed 3 ns destination lag, with zero extra skew. For valid and every data bit, launch plus route is 0.20–2.00 ns; setup is 0.30 ns, hold 0.10 ns and uncertainty 0.20 ns per check. Show the 2 ns path case. Start idle at zero. Equal rates alone would not establish this phase.',
       ('AMD/Xilinx UG906 v2022.2 · pp. 68–70 · Setup/Recovery and Hold/Removal Relationships',
        'https://www.xilinx.com/support/documents/sw_manuals/xilinx2022_2/ug906-vivado-design-analysis.pdf#page=68'),
       [('ns',       '10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27', 'Time in nanoseconds at the left boundary of each step. The first source launch shown is at 12 ns = 3T.'),
        ('src_clk',  '0 . 1 . 0 . 1 . 0 . 1 . 0 . 1 . 0 .', 'Common-root source clock. Rises at 12, 16, 20 and 24 ns.'),
        ('dst_clk',  '0 1 . 0 . 1 . 0 . 1 . 0 . 1 . 0 . 1', 'Related destination clock. Each rise is 3 ns after a source rise and 1 ns before the next one.'),
        ('launch',   '_ . A5 _ . . . . . . 3C _ . . F0 _ . .', 'Hex input sampled only on a source rise. An x means no word: an idle source rise drives valid low and data to 00.'),
        ('src_v',    '0 . 1 . . . 0 . . . 1 . . . . . . .', 'Source valid register. Consecutive words can keep this high across a launch.'),
        ('src_q',    '00 . A5 . . . 00 . . . 3C . . . F0 . . .', 'Source byte after the launch decision, before the modeled path delay.'),
        ('pin_v',    '0 . . . 1 . . . 0 . . . 1 . . . . .', 'Valid at the destination enable pin after the illustrated 2 ns path. No synchronizer is inserted.'),
        ('pin_data', '00 . . . A5 . . . 00 . . . 3C . . . F0 .', 'Byte at the destination data pins after the illustrated 2 ns path. Timing checks also consider the earliest arrival.'),
        ('take',     '0 . . . . 1 0 . . . . . . 1 0 . . 1', 'Annotation at a destination rise that sampled pin_v high. It does not require a rising transition on valid.'),
        ('dst_q',    '00 . . . . A5 . . . . . . . 3C . . . F0', 'Captured destination byte. An idle destination rise preserves the previous byte.')],
       [(3, 'Pair the launch and capture edges', 'The destination rise at 11 ns sees idle. At 12 ns the source launches A5 and valid. The generated clock relationship selects 15 ns, or 3.75T, for capture. Both valid and data must be timed to that edge.', 'ns,src_clk,dst_clk,launch,src_v,src_q'),
        (6, 'Budget the latest arrival', 'At maximum delay the inputs settle at 12 + 2 = 14 ns. The setup deadline is 15 − 0.30 − 0.20 = 14.50 ns, leaving 0.50 ns slack. The rise at 15 samples high valid and captures A5.', 'ns,dst_clk,pin_v,pin_data,take,dst_q'),
        (10, 'Check the next launch for hold', 'Only 1 ns separates capture from the 16 ns launch. At minimum delay its first change could arrive at 16.20 ns. The old inputs must hold through 15 + 0.10 + 0.20 = 15.30 ns, leaving 0.90 ns. The drawn late path goes idle at 18; the 19 ns rise keeps A5.', 'ns,src_clk,src_v,pin_v,pin_data,dst_clk,dst_q'),
        (18, 'Accept successive valid cycles', 'Launches at 20 and 24 ns deliver 3C and F0 at the pins by 22 and 26 ns. The rises at 23 and 27 take both words without a low valid interval. That depends on a known phase and checked paths, not simply two clocks running at the same frequency.', 'ns,launch,pin_v,pin_data,dst_clk,take,dst_q')],
       ('How much setup slack remains for the capture at 15 ns?',
        [('0.50 ns', 'The 3 ns edge separation pays for 2 ns of path delay, 0.30 ns of setup and 0.20 ns of uncertainty.'),
         ('1.00 ns', 'That is the raw gap from latest arrival to capture, before setup and uncertainty.'),
         ('0.90 ns', 'That is the hold slack against the next launch, which uses the minimum path delay.')], 0),
       ('Move the destination rise to 2.75 ns after every source rise. With the same path bounds and uncertainty, what are the two slacks?',
        'Setup shrinks to 2.75 − 2.00 − 0.30 − 0.20 = 0.25 ns. The next launch is now 1.25 ns away, so hold grows to 1.25 + 0.20 − 0.10 − 0.20 = 1.15 ns. Both remain positive under these assumptions.'),
       related, ('dst_q', 17, '3C'), unit='step',
       timing='One ns per step. Rises sample prior pins or the launch input; pins show 2 ns delay and registers show new state.')
