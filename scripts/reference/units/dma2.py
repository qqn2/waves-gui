from kit import lesson


def hx(n):
    return '_' if n is None else f'0x{n:X}'


def peripheral(t):
    fifo, arrivals, ram = [], [], {}
    slot = None
    target = 2
    for i, (edge, rx, ready) in enumerate(zip(t['clk'], t['RX in'], t['W ready'])):
        assert edge == 'P' and ready in ('0', '1')
        valid = slot is not None
        put = valid and ready == '1'
        reserved = len(ram) + int(valid)
        pop = bool(fifo) and reserved < target and (not valid or put)
        dst = 0x80 + 4 * len(ram)
        assert t['Head'][i] == hx(fifo[0] if fifo else None)
        assert t['Pop'][i] == str(int(pop)) and t['Port'][i] == hx(0x40 if pop else None)
        assert t['W valid'][i] == str(int(valid))
        assert t['Dst'][i] == hx(dst if valid else None) and t['W data'][i] == hx(slot)
        if put:
            assert dst not in ram and slot == arrivals[len(ram)]
            ram[dst] = slot
            slot = None
        if pop:
            assert slot is None
            slot = fifo.pop(0)
        if rx != '_':
            word = int(rx, 16)
            assert 0 <= word < 2**32
            fifo.append(word)
            arrivals.append(word)
        assert len(ram) + int(slot is not None) + len(fifo) == len(arrivals)
        assert t['Stored'][i] == str(len(ram))
    assert not fifo and slot is None and len(ram) == target
    assert [ram[0x80 + 4*j] for j in range(target)] == arrivals


lesson('dma/peripheral', 497, 'Peripheral DMA: two words from one FIFO port',
       'Follow a receive word through a stalled RAM write and decide when the DMA can pop the next word from the same address.',
       'RX FIFO fixed source increment destination peripheral to memory pacing backpressure',
       'An empty receive FIFO feeds one empty DMA holding register. Read two 32-bit words at fixed port 0x40 into RAM starting at 0x80. A pop takes the old head; an arrival cannot bypass the FIFO. A retiring write can free the register for a pop on the same edge. This is a local handshake model, not RP2040 bus timing. An x means no word or access.',
       ('Raspberry Pi · RP2040 Datasheet · DMA addresses and data request (DREQ) pacing',
        'https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf'),
       [('clk', 'P P P P P P P', 'The left edge of each column clocks the FIFO and the DMA.'),
        ('RX in', '0x31 _ 0xA7 _ _ _ _', 'New word enqueued by the peripheral on this edge. Hex words omit leading zeros.'),
        ('Head', '_ 0x31 _ 0xA7 . _ _', 'Oldest readable word just before the edge. It stays in the FIFO until Pop.'),
        ('Pop', '0 1 0 0 1 0 0', 'Accepted FIFO read. Exactly one word moves to the holding register.'),
        ('Port', '_ 0x40 _ _ 0x40 _ _', 'Byte address of the pop, annotated only for an accepted peripheral read.'),
        ('W valid', '0 0 1 1 1 1 1', 'The holding register offers a RAM write. Its word and destination must survive a stall.'),
        ('W ready', '1 1 0 0 1 0 1', 'RAM accepts a write when this and W valid are both high.'),
        ('Dst', '_ _ 0x80 . . 0x84 .', 'Byte address offered to RAM. Each accepted word advances the destination by four.'),
        ('W data', '_ _ 0x31 . . 0xA7 .', 'Word in the holding register before this edge, not the concurrent FIFO read.'),
        ('Stored', '=0 . . . 1 . 2', 'Number of RAM writes accepted so far, including this edge.')],
       [(2, 'Read the first available head', 'The peripheral enqueues 0x31 at edge 0. At edge 1 the DMA can read it at 0x40. The word has only reached the holding register; Stored is still zero.', 'RX in,Head,Pop,Port,Stored'),
        (4, 'Keep the second word upstream', 'RAM stalls the write to 0x80 at edges 2 and 3. The new word 0xA7 reaches the FIFO at edge 2 and appears at its head at edge 3. Popping now would need a second holding slot.', 'W valid,W ready,Dst,W data,RX in,Head,Pop'),
        (5, 'Retire and refill together', 'At edge 4 RAM takes the old register value 0x31. That frees the slot for 0xA7 on the same edge. Both pops address 0x40 because reading the FIFO advances its internal head.', 'W ready,W data,Dst,Pop,Port,Head,Stored'),
        (7, 'Advance only the RAM address', 'The next offer is 0xA7 at 0x80 + 4 = 0x84. It survives the stall at edge 5 and becomes the second stored word at edge 6.', 'W valid,W ready,Dst,W data,Stored')],
       ('If W ready stays low at edge 4, what must the DMA do on that edge?',
        [('Hold 0x31 and leave 0xA7 queued', 'The only slot still owes RAM a write at 0x80. There is no room for another pop.'),
         ('Pop 0xA7 into the register', 'That register still holds 0x31 because RAM has not accepted it.'),
         ('Move the offer to 0x84', 'The destination advances on a RAM handshake, not on the arrival of another peripheral word.')], 0),
       ('Move the arrival of 0xA7 to edge 4. With W ready as drawn, when can it be popped and stored?',
        'Pop at edge 5 and store at edge 6. The new arrival misses the head sample at edge 4. At edge 5 the register is empty, so it can take the word even though RAM is stalled.'),
       peripheral, ('W data', 4, '0xA7'), unit='cycle',
       timing='Sample the FIFO head and write offer at each left rising edge. Stored includes that edge; new words appear next column.')


def gather(t):
    # The descriptor RAM is separate from the data buffers. Its links, not
    # arithmetic on descriptor addresses, select the next lookup.
    nodes = {0x60: (0x100, 2, 0x20), 0x20: (0x300, 1, None)}
    link, cursor, remaining, dst = 0x60, None, 0, 0x800
    seen, reads, ram = set(), [], {}
    holding = None
    for i, rdata in enumerate(t['R word']):
        base = count = nxt = wdata = '_'
        if not remaining:
            assert holding is None and link in nodes and link not in seen
            op, address = 'Fetch', link
            seen.add(link)
            cursor, remaining, link = nodes[address]
            assert remaining > 0 and cursor % 4 == 0
            base, count = hx(cursor), str(remaining)
            nxt = 'END' if link is None else hx(link)
        elif holding is None:
            op, address = 'Read', cursor
            assert rdata != '_'
            holding = int(rdata, 16)
            assert 0 <= holding < 2**32
            reads.append((address, holding))
        else:
            op, address, wdata = 'Write', dst, hx(holding)
            assert dst not in ram
            ram[dst] = holding
            holding = None
            cursor += 4
            dst += 4
            remaining -= 1
        assert (rdata != '_') == (op == 'Read')
        assert t['Op'][i] == op and t['Addr'][i] == hx(address)
        assert (t['Base'][i], t['Words'][i], t['Next'][i]) == (base, count, nxt)
        assert t['W word'][i] == wdata
        assert t['Unsent'][i] == str(remaining) and t['Dst next'][i] == hx(dst)
    assert link is None and not remaining and holding is None and seen == nodes.keys()
    spans = [(b, n) for b, n, _ in nodes.values()]
    assert {a for a, _ in reads} == {b + 4*j for b, n in spans for j in range(n)}
    assert len(ram) == sum(n for _, n in spans)
    assert all(ram[0x800 + 4*j] == value for j, (_, value) in enumerate(reads))


lesson('dma/scatter-gather', 502, 'Scatter/gather DMA: follow the link, skip the gap',
       'Gather noncontiguous source spans into adjacent RAM words. Decide when to follow a descriptor link instead of incrementing the source.',
       'linked list scatter gather SG traversal descriptor address span contiguous destination',
       'Start at list address 0x60. Each entry returns a source base, a positive word count and a link or END. Entry 0x60 names two words at 0x100 and links to 0x20, which names one at 0x300 and ends the list. A single empty slot pairs each 32-bit read with a write; the destination starts at 0x800. No prefetch, faults or concurrent edits. An x marks an unused field.',
       ('Linux kernel · DMAengine controller documentation · Hardware Introduction (linked lists and scatter-gather)',
        'https://docs.kernel.org/driver-api/dmaengine/provider.html#hardware-introduction'),
       [('Op', 'Fetch Read Write Read Write Fetch Read Write', 'Fetch reads a list entry. Read and Write transfer one payload word each.'),
        ('Addr', '0x60 0x100 0x800 0x104 0x804 0x20 0x300 0x808', 'Byte address of this transaction. Only Fetch addresses list storage.'),
        ('Base', '0x100 _ _ _ _ 0x300 _ _', 'Source byte address loaded from the fetched entry.'),
        ('Words', '2 _ _ _ _ 1 _ _', 'Span length in four-byte words, not bytes or a total for the whole list.'),
        ('Next', '0x20 _ _ _ _ END _ _', 'Link saved for use after all words of this span have been written.'),
        ('R word', '_ 0xA1 _ 0xB2 _ _ 0xC3 _', 'Payload returned by source memory on a Read, shown in hex without leading zeros.'),
        ('W word', '_ _ 0xA1 _ 0xB2 _ _ 0xC3', 'Word sent from the slot to the contiguous destination on a Write.'),
        ('Unsent', '2 . 1 . 0 1 . 0', 'Current span words still owed to the destination, including any word held in the slot.'),
        ('Dst next', '0x800 . 0x804 . 0x808 . . 0x80C', 'Running destination cursor after the transaction. A Fetch does not reset it.')],
       [(1, 'Separate the link from the source', 'Fetch at 0x60 supplies two addresses with different jobs. Start reading payload at 0x100. Save 0x20 for the next list lookup, not for a payload read.', 'Op,Addr,Base,Words,Next'),
        (5, 'Spend the two-word count', 'Read 0xA1 at 0x100 and write it to 0x800. Repeat with 0xB2 at 0x104 and 0x804. Only those writes reduce Unsent, so the second read alone cannot retire the span.', 'Op,Addr,R word,W word,Unsent,Dst next'),
        (6, 'Replace the source cursor', 'With Unsent at zero, follow the saved link to 0x20. The new base is 0x300, so no read is made at 0x108 or anywhere in the gap. Dst next stays at 0x808.', 'Op,Addr,Base,Words,Next,Dst next'),
        (8, 'Use the final span before stopping', 'END suppresses another fetch, not the current word. Read 0xC3 at 0x300 and store it at 0x808. The next free byte is 0x80C, twelve bytes past the original destination.', 'Op,Addr,R word,W word,Unsent,Dst next')],
       ('Which transaction follows the write to 0x804?',
        [('Read at 0x108', 'That would extend the first span past its two-word count.'),
         ('Write at 0x808', 'The destination cursor is ready, but the slot is empty and the next source is not loaded yet.'),
         ('Fetch at 0x20', 'The last write consumed the first span. Its saved link selects the next entry.')], 2),
       ('Insert a two-word span at 0x500 between the two existing spans. Where do its words and the word from 0x300 land?',
        'The inserted words go to 0x808 and 0x80C. The word from 0x300 moves to 0x810, and the next free byte is 0x814. Five writes advance the original cursor by 20 bytes.'),
       gather, ('Addr', 6, '0x108'),
       timing='Each position is one completed transaction, not one clock. Unsent and Dst next include that transaction.')


def burst(t):
    start, cap, width = 0xFF8, 4, 4
    payload = bytes(range(34))
    sent = beats = 0
    memory = {}
    for i, (edge, ready) in enumerate(zip(t['clk'], t['WREADY'])):
        assert edge == 'P' and ready in ('0', '1')
        left = len(payload) - sent
        assert left > 0
        addr = start + sent
        assert addr % width == 0
        valid = beats > 0
        aw = length = beat = strobe = word = '_'
        last = False
        if not valid:
            page_room = (4096 - addr % 4096) // width
            beats = min(cap, page_room, (left + width - 1) // width)
            assert 1 <= beats <= cap
            assert addr // 4096 == (addr + width * beats - 1) // 4096
            aw, length = hx(addr), str(beats - 1)
        else:
            n = min(left, width)
            mask = (1 << n) - 1
            value = int.from_bytes(payload[sent:sent+n], 'little')
            beat, strobe, word = hx(addr), hx(mask), f'{value:08X}'
            last = beats == 1
            assert n == width or last
            if ready == '1':
                for j in range(width):
                    if mask & (1 << j):
                        assert addr + j not in memory
                        memory[addr + j] = (value >> (8*j)) & 255
                sent += n
                beats -= 1
        assert (t['AWADDR'][i], t['AWLEN'][i]) == (aw, length)
        assert (t['WVALID'][i], t['WLAST'][i]) == (str(int(valid)), str(int(last)))
        assert (t['Beat addr'][i], t['WSTRB'][i], t['WDATA'][i]) == (beat, strobe, word)
        assert t['Left'][i] == str(len(payload) - sent)
    assert not beats and sent == len(payload)
    assert memory == dict(enumerate(payload, start))


lesson('dma/burst', 503, 'AXI4 DMA: split at 4 KiB and mask the tail',
       'Plan a 34-byte write using the page boundary, a four-beat cap and the bytes still owed. Track WLAST through a stall.',
       'AXI4 INCR burst generator AWLEN 4KB boundary WSTRB WLAST partial final beat byte enables',
       'Start at 0xFF8 with bytes 0x00 through 0x21 in order. Aligned 32-bit INCR writes use four bytes per beat (AWSIZE = 2), low address in the low byte lane. The planner chooses the smallest of four beats, whole beats to the next 4 KiB boundary and remaining bytes rounded up to beats. Each address is accepted immediately, then data starts next cycle. No overlapping data bursts; responses omitted. An x marks an inactive field. Disabled data lanes are driven to zero here.',
       ('AMD/Xilinx · AXI Protocol Checker PG101 v2.0 · Table 2-6, pp. 15–16 (AWADDR boundary, write count, WSTRB and WLAST)',
        'https://www.xilinx.com/support/documents/ip_documentation/axi_protocol_checker/v2_0/pg101-axi-protocol-checker.pdf#page=15'),
       [('clk', 'P P P P P P P P P P P P P', 'AXI transfers are sampled on the left rising edge.'),
        ('AWADDR', '0xFF8 _ _ _ 0x1000 _ _ _ _ 0x1010 _ _ _', 'Starting byte address, shown only for an accepted write address.'),
        ('AWLEN', '1 _ _ _ 3 _ _ _ _ 2 _ _ _', 'Number of beats minus one, shown with each accepted address.'),
        ('WVALID', '0 1 1 1 0 1 1 1 1 0 1 1 1', 'The DMA is presenting a data beat, including its strobes and last flag.'),
        ('WREADY', '1 1 0 1 1 1 1 1 1 1 1 1 1', 'The receiver can take data. Count a beat only when WVALID is also high.'),
        ('Beat addr', '_ 0xFF8 0xFFC . _ 0x1000 0x1004 0x1008 0x100C _ 0x1010 0x1014 0x1018', 'Inferred byte address of the offered beat, not an AXI write-data signal.'),
        ('WDATA', '_ 03020100 07060504 . _ 0B0A0908 0F0E0D0C 13121110 17161514 _ 1B1A1918 1F1E1D1C 00002120', 'Eight hex digits, with the lowest-addressed byte on the right.'),
        ('WSTRB', '_ 0xF 0xF . _ 0xF 0xF 0xF 0xF _ 0xF 0xF 0x3', 'Bit j enables byte lane j. A zero bit preserves that byte in memory.'),
        ('WLAST', '0 0 1 1 0 0 0 0 1 0 0 0 1', 'Marks the last offered beat of this burst, not necessarily the last beat of the DMA job.'),
        ('Left', '34 30 . 26 . 22 18 14 10 . 6 2 0', 'Unaccepted payload bytes after this edge. Only enabled bytes on a data handshake count.')],
       [(1, 'Check the page before applying the cap', 'Only 0x1000 − 0xFF8 = 8 bytes fit in this 4 KiB region. Two four-byte beats fit, so the first address carries AWLEN = 1 even though the engine allows four beats.', 'AWADDR,AWLEN,Left'),
        (4, 'Hold the last beat until accepted', 'The first beat spends four bytes. At edge 2 the offer at 0xFFC has WLAST high but WREADY low. Hold data, strobes and WLAST through edge 3. That one acceptance brings Left to 26.', 'WVALID,WREADY,Beat addr,WDATA,WSTRB,WLAST,Left'),
        (9, 'Use the full four-beat allowance', 'At 0x1000 there is ample page space. The engine caps the next burst at four beats, encoded as AWLEN = 3. Four handshakes through 0x100C consume 16 bytes and leave ten.', 'AWADDR,AWLEN,Beat addr,WLAST,Left'),
        (13, 'Round up beats, not bytes written', 'Ten bytes need three beats, so AWLEN = 2. At 0x1018, WSTRB = 0x3 writes 0x20 and 0x21 to 0x1018 and 0x1019. The zeros in the upper lanes do not overwrite 0x101A or 0x101B.', 'AWADDR,AWLEN,Beat addr,WDATA,WSTRB,WLAST,Left')],
       ('After six accepted data beats, what AWLEN should the DMA issue at 0x1010?',
        [('1', 'That promises only two beats. Eight bytes of capacity cannot cover the ten remaining bytes.'),
         ('2', 'Ten bytes need three four-byte beats. Encode three minus one and strobe only two lanes on the last beat.'),
         ('3', 'Four beats is the cap. The planner uses only the three needed for this tail.')], 1),
       ('Instead send ten full words from 0x2000 with the same cap. Where do bursts start, and on which accepted data beats does WLAST count?',
        'Start at 0x2000, 0x2010 and 0x2020. The bursts carry 4, 4 and 2 beats, so accepted beats 4, 8 and 10 close them. All ten strobes are 0xF, regardless of stalls.'),
       burst, ('WSTRB', 12, '0xF'), unit='cycle',
       scale=4, timing='A shown AW address transfers on the left rising edge. WVALID and WREADY transfer data there; Left is post-edge.')


def pause(t):
    pending, memory = [], {}
    issued = retired = 0
    words, capacity = 4, 2
    for i, (edge, stop, reply) in enumerate(zip(t['clk'], t['Pause'], t['Reply'])):
        assert edge == 'P' and stop in ('0', '1') and reply in ('0', '1')
        launch = stop == '0' and len(pending) < capacity and issued < words
        addr = value = ack = None
        if reply == '1':
            assert pending
            ack, data = pending.pop(0)
            assert ack not in memory and ack == 0x40 + 4 * retired
            memory[ack] = data
            retired += 1
        if launch:
            addr, value = 0x40 + 4 * issued, 0x90 + issued
            pending.append((addr, value))
            issued += 1
        assert 0 <= len(pending) == issued - retired <= capacity
        assert (t['Issue A'][i], t['Issue D'][i], t['Ack A'][i]) == (hx(addr), hx(value), hx(ack))
        assert t['Next'][i] == ('END' if issued == words else hx(0x40 + 4 * issued))
        assert t['Open'][i] == str(len(pending)) and t['Retired'][i] == str(retired)
        assert t['PauseAck'][i] == str(int(stop == '1' and not pending))
        assert t['Busy'][i] == str(int(retired < words))
    assert not pending and issued == retired == words
    assert memory == {0x40 + 4*j: 0x90 + j for j in range(words)}


lesson('dma/pause', 512, 'DMA pause: stop issuing, drain replies, resume',
       'Separate a pause request from a drained channel and a finished job. Use the issue cursor to restart without repeating a write.',
       'pause resume in flight outstanding response retire drain credits busy quiesce',
       'Four 32-bit writes start at 0x40 with values 0x90 through 0x93. Two request slots start free. Issue one complete write per enabled edge if a slot was free before the edge; every issue is accepted. Successful replies arrive in order and release slots for the next edge. Pause gates new work only. PauseAck is a local drain indicator, not an RP2040 register. An x means no transaction.',
       ('Raspberry Pi · Pico SDK 2.1.1, RP2040 DMA_CH0_CTRL_TRIG · EN stops issue; BUSY survives pause',
        'https://github.com/raspberrypi/pico-sdk/blob/2.1.1/src/rp2040/hardware_regs/include/hardware/regs/dma.h#L278-L289'),
       [('clk', 'P P P P P P P P P P', 'Left rising edges sample pause and successful replies.'),
        ('Pause', '0 0 1 1 1 1 0 0 0 0', 'Level request to inhibit new issues. It does not cancel accepted writes.'),
        ('Issue A', '0x40 0x44 _ _ _ _ 0x48 0x4C _ _', 'Byte address of an accepted write request.'),
        ('Issue D', '0x90 0x91 _ _ _ _ 0x92 0x93 _ _', 'Data in the issued request, with leading zeros omitted.'),
        ('Reply', '0 0 1 0 1 0 0 0 1 1', 'One success response for the oldest previously issued request.'),
        ('Ack A', '_ _ 0x40 _ 0x44 _ _ _ 0x48 0x4C', 'Address matched by the DMA tracking queue, not an address on the response bus.'),
        ('Open', '1 2 1 . 0 . 1 2 1 0', 'Issued writes minus retired writes after this edge.'),
        ('Next', '0x44 0x48 . . . . 0x4C END . .', 'First unissued byte address after this edge. END means all requests have launched.'),
        ('Retired', '=0 . 1 . 2 . . . 3 4', 'Number of successful replies consumed, not the number of requests sent.'),
        ('PauseAck', '0 0 0 0 1 1 0 0 0 0', 'Local indication that Pause is asserted and the post-edge request queue is empty.'),
        ('Busy', '1 1 1 1 1 1 1 1 1 0', 'The four-word job is unfinished, even if temporarily drained.')],
       [(2, 'Reserve the first two addresses', 'Edges 0 and 1 launch writes at 0x40 and 0x44. Both slots are occupied. Next has already advanced to 0x48 even though Retired is still zero.', 'Issue A,Issue D,Open,Next,Retired'),
        (4, 'Stop new work without blocking replies', 'Pause is sampled high at edge 2. The response for 0x40 still retires, leaving 0x44 outstanding. Edge 3 has a free slot but no new issue because Pause remains high.', 'Pause,Issue A,Reply,Ack A,Open,PauseAck'),
        (6, 'Distinguish drained from finished', 'The response for 0x44 at edge 4 empties the queue. PauseAck can now rise, but only two words have retired. Busy stays high and the saved cursor remains 0x48.', 'Ack A,Open,Next,Retired,PauseAck,Busy'),
        (8, 'Resume at the first unissued word', 'When Pause falls at edge 6, the DMA issues 0x92 to 0x48 and then 0x93 to 0x4C. END says nothing more can launch; two responses are still owed.', 'Pause,Issue A,Issue D,Next,Open,Busy'),
        (10, 'Retire the last pair', 'Replies at edges 8 and 9 retire 0x48 and 0x4C in order. Only the fourth retirement clears Busy. PauseAck stays low because there is no pause request.', 'Reply,Ack A,Retired,Open,PauseAck,Busy')],
       ('If the first two replies arrive at edges 4 and 5 instead, when can PauseAck first rise?',
        [('Edge 5', 'The second reply drains the last open slot on edge 5, while Pause is still asserted.'),
         ('Edge 2', 'Pause stops new requests at edge 2, but two accepted writes still need replies.'),
         ('Edge 4', 'Only the oldest request has retired by then. One slot is still occupied.')], 0),
       ('Keep the first reply at edge 2, move the second to edge 6 and release Pause at edge 4. When can the third and fourth writes launch?',
        'The third launches at edge 4 using the slot freed at edge 2. Both slots are then full. The reply at edge 6 frees a slot for edge 7, the earliest launch of the fourth write.'),
       pause, ('Issue A', 6, '0x44'), unit='cycle',
       timing='Issue uses credits available before the left rising edge. Open, Next, Retired, PauseAck and Busy show the resulting state.')


def coherent(t):
    ram = cpu = 1
    owner, directory = 'E', 'E'
    transit = response = writeback = received = None
    latest = ram
    for i, (event, store) in enumerate(zip(t['Event'], t['CPU wr'])):
        assert (store != '_') == (event == 'Store')
        if event == 'Store':
            assert owner in ('E', 'M') and directory == owner
            cpu = latest = int(store)
            owner = directory = 'M'
        elif event == 'DMAreq':
            assert owner == directory == 'M' and received is None
            directory = 'WaitData'
        elif event == 'Snoop':
            assert owner == 'M' and directory == 'WaitData' and transit is None
            transit, cpu, owner = cpu, None, 'Pend'
        elif event == 'Data':
            assert directory == 'WaitData' and owner == 'Pend' and transit is not None
            assert response is None and writeback is None
            response = writeback = transit
            transit, directory = None, 'WaitWB'
        elif event == 'DMAget':
            assert response is not None and received is None
            received, response = response, None
            assert received == latest
        elif event == 'MemAck':
            assert directory == 'WaitWB' and owner == 'Pend' and writeback is not None
            ram, writeback = writeback, None
            owner = directory = 'I'
        else:
            raise AssertionError(event)
        assert t['Owner'][i] == owner and t['Dir'][i] == directory
        for lane, value in [('CPU word', cpu), ('Return', transit), ('Reply', response),
                            ('WB', writeback), ('RAM', ram), ('DMA word', received)]:
            assert t[lane][i] == ('_' if value is None else str(value))
        assert latest in (cpu, transit, writeback, ram)
    assert received == ram == latest and directory == owner == 'I'
    assert transit is response is writeback is None


lesson('dma/coherent', 260, 'Coherent DMA read: find the dirty CPU word',
       'Trace a read through a directory when RAM still holds 1 and a CPU has stored 2. Decide whether the DMA must wait for writeback.',
       'coherence snoop cache modified owner dirty line intervention directory MESI writeback',
       'Track one word of one coherent line. RAM and the exclusive clean CPU copy start at 1. The CPU store is ordered before the DMA read in the same coherence domain; no other writers race it. This directory recalls the line, then queues a DMA reply and a writeback independently. Cache levels and final acknowledgments are collapsed. An x means no payload or no usable copy.',
       ('gem5 Ruby · MESI Two Level directory, DMA_READ from M and transitions M_DRD, M_DRDI (lines 529–546)',
        'https://github.com/gem5/gem5/blob/v24.1.0.3/src/mem/ruby/protocol/MESI_Two_Level-dir.sm#L529-L546'),
       [('Event', 'Store DMAreq Snoop Data DMAget MemAck', 'Ordered events: CPU store, DMA request, recall at owner, data at directory, reply consumption and memory acknowledgment.'),
        ('CPU wr', '2 _ _ _ _ _', 'New decimal word written by the CPU. A write-back cache need not update RAM on this store.'),
        ('Owner', 'M . Pend . . I', 'CPU-side state: M is modified, Pend blocks local use while recall finishes, I is invalid.'),
        ('CPU word', '2 . _ _ _ _', 'Word usable by the CPU from its cache. The recalled data can still be in transit after this disappears.'),
        ('Dir', 'M WaitData . WaitWB . I', 'Directory tracks a modified owner, waits for recalled data, waits for writeback, then records no cached owner (I).'),
        ('Return', '_ _ 2 _ _ _', 'Recalled word traveling from the owner toward the directory.'),
        ('Reply', '_ _ _ 2 _ _', 'Word queued at the directory for the DMA. It leaves this queue on DMAget.'),
        ('WB', '_ _ _ 2 . _', 'Pending writeback payload, retained until memory acknowledges it.'),
        ('RAM', '1 . . . . 2', 'Backing-memory word. In this model it changes at MemAck, not when writeback is queued.'),
        ('DMA word', '_ _ _ _ 2 .', 'Value latched by the DMA when it consumes the reply.')],
       [(1, 'Locate the newest copy', 'The CPU replaces 1 with 2 and holds the line modified. RAM still shows 1. The ordered read must observe 2, even though the store has not reached backing memory.', 'CPU wr,Owner,CPU word,Dir,RAM'),
        (3, 'Recall the modified line', 'At DMAreq the directory sees a modified owner and waits for its data. Snoop blocks further local use and moves 2 into Return. The absence of a usable CPU copy does not make RAM current.', 'Event,Dir,Owner,CPU word,Return,RAM'),
        (4, 'Queue two destinations for one value', 'At Data the directory accepts the recalled word and puts 2 in both Reply and WB. It still tracks the pending writeback. This path does not require a direct CPU-to-DMA connection.', 'Event,Return,Dir,Reply,WB'),
        (6, 'Deliver before RAM catches up', 'DMAget consumes 2 while RAM still holds 1. MemAck later updates RAM to 2 and closes the recall. The required result is the ordered value; another coherent implementation could write back before replying.', 'Event,Reply,DMA word,WB,RAM,Dir')],
       ('At DMAget, which word can the DMA consume before MemAck?',
        [('1 from backing memory', 'That copy predates the ordered CPU store. The directory has already obtained a newer word.'),
         ('No word until MemAck', 'The reply queue has its own copy. This directory does not gate delivery on the writeback acknowledgment.'),
         ('2 from the directory reply', 'The directory captured the modified word, so delivery need not wait for RAM to change.')], 2),
       ('Suppose MemAck occurs before DMAget. Immediately after MemAck, which queue must still hold data, and what can the DMA later consume?',
        'WB is empty and RAM is 2, but Reply must retain 2 until the DMA takes it. The directory can finish the recall without losing the queued response. The later DMA result is still 2.'),
       coherent, ('DMA word', 4, '1'),
       timing='Each position is one decoded coherence event. State and queue contents are shown just afterward; spacing is not latency.')
