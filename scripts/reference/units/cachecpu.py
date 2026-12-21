from kit import lesson


CLK = ('CLK', 'P P P P P', 'Rising edges at the left of each numbered column.')
HPD = 'https://openhw-group-cv-hpdcache.readthedocs-hosted.com/architecture.html'


def clock(n):
    return ('CLK', ' '.join(['P'] * n), CLK[2])


def edges(t):
    for i, values in enumerate(zip(*t.values())):
        row = dict(zip(t, values))
        assert row['CLK'] == 'P'
        yield i, row


def check(i, row, **expected):
    for name, value in expected.items():
        assert row[name] == value, (i, name, row[name], value)


def masked(old, be, data):
    assert be in ('01', '10', '11') and 0 <= data < 65536
    select = (0xff if be[1] == '1' else 0) | (0xff00 if be[0] == '1' else 0)
    return (old & ~select) | (data & select)


def word(line, addr):
    assert addr % 2 == 0
    return (line >> (8 * (addr & 2))) & 0xffff


def put(line, addr, be, data):
    shift = 8 * (addr & 2)
    value = masked(word(line, addr), be, data)
    return (line & ~(0xffff << shift)) | (value << shift)


def allocate(t):
    pending = base = line = None
    dirty = False
    hits = fills = 0
    for i, r in edges(t):
        fetch = result = '_'
        if r['OP'] != '_':
            assert pending is None and r['FILL'] == '_'
            a = int(r['ADDR'], 16)
            assert a % 2 == 0
            if r['OP'] == 'ST':
                assert line is None and r['BE'] in ('01', '10')
                pending = (a, r['BE'], int(r['WDATA'], 16))
                fetch = f'{a & ~3:04X}'
            else:
                assert r['OP'] == 'LD' and a & ~3 == base and line is not None
                result = f'{word(line, a):04X}'
                hits += 1
        else:
            assert r['ADDR'] == '_'
        if r['OP'] != 'ST':
            assert r['BE'] == r['WDATA'] == '_'
        if r['FILL'] != '_':
            assert pending is not None and line is None
            a, be, data = pending
            base = a & ~3
            incoming = int(r['FILL'], 16)
            assert 0 <= incoming < 2**32
            line = put(incoming, a, be, data)
            assert word(line, a ^ 2) == word(incoming, a ^ 2)
            dirty, pending = True, None
            fills += 1
        check(i, r, FETCH=fetch, WAIT=str(int(pending is not None)),
              LINE='_' if line is None else f'{line:08X}', DIRTY=str(int(dirty)), RDATA=result)
    assert pending is None and dirty and fills == 1 and hits == 2


lesson('cache/write-allocate', 239, 'Write-allocate: merge a byte into a missing line',
       'Follow a store to 0042 through a line fetch at 0040, then read both words to check which bytes survived.',
       'D-cache write miss masked store byte enable write-back little endian read for allocation',
       'One empty write-back slot, one blocking miss, no other writers. Addresses and data are hex. A four-byte line holds two little-endian 16-bit words, lowest address at the right. The fetch is accepted immediately; x means no event or no valid data.',
       ('Cornell CS 3410 · Caches · Handling Stores (write-allocate and write-back)',
        'https://www.cs.cornell.edu/courses/cs3410/2024fa/notes/caches.html#handling-stores'),
       [CLK,
        ('OP', 'ST _ _ LD LD', 'Accepted CPU store or load. The two loads are new requests.'),
        ('ADDR', '0042 _ _ 0042 0040', 'Byte address of the aligned CPU word.'),
        ('BE', '01 _ _ _ _', 'Store enables in binary: bit 0 selects the lower-addressed byte within the word.'),
        ('WDATA', '00AB _ _ _ _', 'Store data in its word lanes. The disabled high byte is ignored.'),
        ('FETCH', '0040 _ _ _ _', 'Outgoing read of the aligned four-byte line, not just the modified word.'),
        ('FILL', '_ _ 1234CDEF _ _', 'Whole line returned for the one outstanding fetch, before the store is applied.'),
        ('WAIT', '1 . 0 . .', 'A pending register holds the store address, mask and data after this edge.'),
        ('LINE', '_ _ 12ABCDEF . .', 'Installed line after merging, shown as high word followed by low word.'),
        ('DIRTY', '0 . 1 . .', 'The slot holds modified data that has not been written back.'),
        ('RDATA', '_ _ _ 12AB CDEF', 'Word returned on a load hit. The fill itself does not return a CPU load result.')],
       [(1, 'Keep the word offset', 'At edge 0 the store misses. Clearing the low two address bits gives FETCH = 0040. Keep ADDR = 0042 in the pending register: the mask alone cannot say which of the two words to edit.', 'ADDR,BE,WDATA,FETCH,WAIT'),
        (2, 'Wait for the untouched bytes', 'At edge 1 the controller still has AB, but it cannot infer the byte at 0043 or either byte at 0040–0041. WAIT stays high and there is no readable line yet.', 'WAIT,FILL,LINE'),
        (3, 'Merge before making the line visible', 'At edge 2 the upper word of the fill is 1234. BE = 01 replaces 34 at 0042 with AB and leaves 12 at 0043. Install 12ABCDEF and set DIRTY: the lower level supplied the old image.', 'FILL,LINE,DIRTY,WAIT'),
        (5, 'Read both sides of the merge', 'The load at edge 3 hits on 0042 and returns 12AB. Edge 4 reads the other word, CDEF. Neither load causes another fetch or pays back the dirty data.', 'OP,ADDR,FETCH,DIRTY,RDATA')],
       ('With the same fill and address, what would BE = 10 and WDATA = CD00 return on the first load?',
        [('12CD', 'That would replace the lower byte. Bit 1 selects address 0043.'),
         ('CD34', 'CD replaces 12 in the high byte of 1234. The low byte 34 survives.'),
         ('CD00', 'The zero in the disabled low lane cannot overwrite 34.')], 1),
       ('Move the original store to 0040 with BE = 01 and WDATA = 0056. What are FETCH, LINE and a subsequent load at 0042?',
        'FETCH is still 0040. CDEF becomes CD56, so LINE is 1234CD56. The word at 0042 still reads 1234, even though the line is dirty.'),
       allocate, ('LINE', 2, '1234CDAB'), unit='cycle',
       timing='Sample CPU and fill events on each left rising edge. FETCH and RDATA are edge events; WAIT, LINE and DIRTY show the resulting state.', scale=4)


def through(t):
    l1 = lower = 0x1234
    q = None
    accepted = drained = stalls = 0
    for i, r in edges(t):
        assert r['READY'] in ('0', '1')
        offer = q
        if offer is not None:
            a, be, data = offer
            if r['READY'] == '1':
                lower = masked(lower, be, data)
                q = None
                drained += 1
            else:
                stalls += 1
        if r['STORE'] != '_':
            assert q is None and int(r['STORE'], 16) == 0x0082
            q = (r['STORE'], r['BE'], int(r['WDATA'], 16))
            l1 = masked(l1, q[1], q[2])
            accepted += 1
        else:
            assert r['BE'] == r['WDATA'] == '_'
        assert accepted - drained == int(q is not None)
        assert l1 == (lower if q is None else masked(lower, q[1], q[2]))
        check(i, r, L1=f'{l1:04X}', OUT_ADDR=offer[0] if offer else '_',
              OUT_BE=offer[1] if offer else '_', OUT_DATA=f'{offer[2]:04X}' if offer else '_',
              FULL=str(int(q is not None)), LOWER=f'{lower:04X}')
    assert q is None and accepted == drained == 2 and stalls and l1 == lower


lesson('cache/write-through', 240, 'Write-through: drain a store while accepting the next',
       'Distinguish a local store hit from a downstream transfer when a one-entry write buffer stalls and refills.',
       'D-cache write through backpressure byte strobes posted stores enqueue dequeue ready valid',
       'The four-byte line at 0080 stays resident. Its word at 0082 starts at 1234 in L1 and the lower level. Hex words, binary byte enables. One registered entry, no coalescing or bypass. Acceptance updates the modeled lower copy, not necessarily DRAM. An x means no offer or store.',
       ('OpenHW HPDcache User Guide · Architecture · Write-buffer (decoupling writes)', HPD + '#write-buffer'),
       [clock(7),
        ('STORE', '0082 _ _ 0082 _ _ _', 'Address of each accepted CPU store. A full entry can be replaced on its drain edge.'),
        ('BE', '10 _ _ 01 _ _ _', 'CPU byte mask, high byte on the left and low byte on the right.'),
        ('WDATA', 'B700 _ _ 005E _ _ _', 'CPU word with store bytes in their enabled positions.'),
        ('L1', 'B734 . . B75E . . .', 'Resident word at 0082 after the CPU update.'),
        ('OUT_ADDR', '_ 0082 . . 0082 . _', 'Buffered word address before the edge. A non-x address means the output is valid.'),
        ('OUT_BE', '_ 10 . . 01 . _', 'Mask belonging to the offered entry, not to the new CPU store.'),
        ('OUT_DATA', '_ B700 . . 005E . _', 'Held output payload. Only enabled bytes reach the lower copy.'),
        ('READY', '0 . . 1 0 1 .', 'The lower level accepts an offered entry when high.'),
        ('FULL', '1 . . . . 0 .', 'Write-buffer occupancy after any drain and new store.'),
        ('LOWER', '1234 . . B734 . B75E .', 'Word at 0082 after accepted downstream writes only.')],
       [(1, 'Update L1 and save the write', 'Edge 0 replaces the high byte of 1234 with B7. L1 already reads B734, but the new entry cannot drive OUT_ADDR until the next edge. No eviction is needed.', 'STORE,BE,WDATA,L1,FULL,LOWER'),
        (3, 'Hold one offer for two stalls', 'At edges 1 and 2, READY is low. The buffer keeps offering 0082, mask 10 and data B700. These are two samples of one pending write; neither changes LOWER.', 'OUT_ADDR,OUT_BE,OUT_DATA,READY,LOWER'),
        (4, 'Exchange entries without going empty', 'Edge 3 transfers B700 with mask 10, making LOWER = B734. The incoming store replaces the low byte in L1 with 5E and takes the vacated entry. FULL stays high although its owner changed.', 'STORE,WDATA,OUT_DATA,READY,FULL,L1,LOWER'),
        (7, 'Catch up without replacing the line', 'Mask 01 and data 005E wait at edge 4 and transfer at edge 5. LOWER now matches B75E in L1. READY remains high at edge 6, but there is no third write to accept.', 'OUT_BE,OUT_DATA,READY,FULL,L1,LOWER')],
       ('If READY first rises at edge 4 instead of 3, when can the waiting second store first enter this buffer?',
        [('Edge 3', 'The sole entry still holds the unaccepted high byte. This buffer cannot coalesce the writes.'),
         ('Edge 5', 'A registered output delays transmission of the next entry, not its admission on the drain edge.'),
         ('Edge 4', 'The first offer transfers at edge 4, freeing space for the low-byte store on that same edge.')], 2),
       ('Keep both CPU stores as drawn but hold READY high from edge 1 onward. When does each byte reach LOWER, and what is FULL just after edge 3?',
        'B7 reaches LOWER at edge 1. The buffer is empty until edge 3 accepts 5E, so FULL is 1 just afterward. With no bypass the low byte transfers at edge 4, producing B75E.'),
       through, ('LOWER', 3, 'B75E'), unit='cycle',
       timing='At each left rising edge, sample the old output and READY, then admit a store if space permits. L1, FULL and LOWER are post-edge state.')


def refill(t):
    base = pending = held = None
    slots = {}
    published = False
    stalls = replies = 0
    for i, r in edges(t):
        fetch = dst = reply = '_'
        assert r['RV'] in ('0', '1') and r['RR'] in ('0', '1')
        if pending is not None and published:
            assert r['LD'] == '_'
            reply = slots[pending]
            replies += 1
            pending = None
        if r['LD'] != '_':
            a = int(r['LD'], 16)
            assert a % 2 == 0 and pending is None
            if published:
                assert a & ~7 == base
                reply = slots[a]
            else:
                assert base is None and r['RV'] == '0'
                base, pending = a & ~7, a
                fetch = f'{base:04X}'
        if held is not None:
            assert r['RV'] == '1' and held == (r['BEAT'], r['WORD'])
        if r['RV'] == '1':
            assert pending is not None and not published
            assert int(r['BEAT']) == len(slots) and 0 <= int(r['WORD'], 16) < 65536
            if r['RR'] == '1':
                target = base + 2 * len(slots)
                assert target not in slots
                slots[target] = r['WORD']
                dst = f'{target:04X}'
                held = None
            else:
                held = (r['BEAT'], r['WORD'])
                stalls += 1
        else:
            assert r['BEAT'] == r['WORD'] == '_'
        mask = sum(1 << ((a - base) // 2) for a in slots)
        published = mask == 0b1111
        check(i, r, BASE=fetch, PUT=dst, MASK=f'{mask:04b}', VALID=str(int(published)), RDATA=reply)
    assert published and len(slots) == 4 and held is None and pending is None and replies == 1 and stalls


lesson('cache/refill', 244, 'Blocking refill: count accepted beats, not offers',
       'Place four 16-bit returns into an eight-byte line and find the first edge that can answer a waiting load.',
       'D-cache fill buffer ready valid handshake stalled beat received mask critical word early restart',
       'One invalid line, one blocking load. Hex byte addresses and words. The response stream starts at the line base and holds a stalled beat. No early restart or errors; the mask remains visible after installation. An x means no event. The handshake and one-edge reply delay are model choices.',
       ('lowRISC Ibex · Instruction Cache · Fill buffers (tracking returned data before allocation)',
        'https://github.com/lowRISC/ibex/blob/master/doc/03_reference/icache.rst#fill-buffers'),
       [clock(10),
        ('LD', '0104 _ _ _ _ _ _ 0100 0102 0106', 'Address of a new CPU load. The waiting load is not issued twice.'),
        ('BASE', '0100 _ _ _ _ _ _ _ _ _', 'Aligned line read sent to memory on the miss.'),
        ('RV', '0 1 . . . . 0 . . .', 'The response source offers a word.'),
        ('RR', '1 . . 0 1 . . . . .', 'The fill buffer can accept a word. A transfer requires both RV and RR.'),
        ('BEAT', '_ 0 1 2 . 3 _ _ _ _', 'Zero-based sequence number of the offered word, shown as a trace annotation.'),
        ('WORD', '_ 1010 2020 3A5B . 4040 _ _ _ _', 'Response word held stable until accepted.'),
        ('PUT', '_ 0100 0102 _ 0104 0106 _ _ _ _', 'Byte address written in the fill buffer on this edge, derived from the accepted count.'),
        ('MASK', '0000 0001 0011 . 0111 1111 . . . .', 'Received positions in binary, bit 0 on the right for the word at BASE.'),
        ('VALID', '0 . . . . 1 . . . .', 'The complete line is installed after this edge.'),
        ('RDATA', '_ _ _ _ _ _ 3A5B 1010 2020 4040', 'CPU reply to the pending load or a subsequent hit, not the raw response stream.')],
       [(1, 'Save offset four', 'The load at 0104 misses. Align down to 0100 for the line read but remember the requested word index: four bytes divided by two bytes per word gives index 2.', 'LD,BASE,MASK'),
        (3, 'Walk by two bytes', 'Edges 1 and 2 accept 1010 and 2020. The first two write addresses are 0100 and 0102, so MASK grows from 0001 to 0011. Neither word belongs to the waiting load.', 'RV,RR,WORD,PUT,MASK'),
        (5, 'Hold the requested word', 'At edge 3, RV is high but RR is low. There is no PUT. The same beat 2 transfers at edge 4 to 0104. MASK becomes 0111, so even with 3A5B present this blocking design waits.', 'RV,RR,BEAT,WORD,PUT,MASK,VALID'),
        (7, 'Publish, then answer', 'Beat 3 writes 4040 to 0106 at edge 5. All four bits are set, so VALID rises. Edge 6 returns the saved index 2 word, 3A5B, rather than the final beat.', 'WORD,PUT,MASK,VALID,RDATA'),
        (10, 'Check the other positions', 'The next three loads hit on 0100, 0102 and 0106. Their replies are 1010, 2020 and 4040. The stalled offer consumed neither an extra slot nor an extra read.', 'LD,BASE,VALID,RDATA')],
       ('Defer subsequent hits until after the waiting reply. If RR also stays low at edge 4 and then stays high, when does the waiting load receive 3A5B?',
        [('Edge 7', 'Beat 2 transfers at 5, beat 3 at 6, and the pending load reads the complete line at 7.'),
         ('Edge 5', 'This is when the requested word arrives, but the last position is still missing.'),
         ('Edge 6', 'This is the installation edge. The saved load reads the installed line one edge later.')], 0),
       ('Defer subsequent hits until after the waiting reply. Instead start with a load at 0100 and stall only beat 3 for two edges. What mask holds during the stall, and when is 1010 returned?',
        'Beats 0–2 transfer at edges 1–3. MASK holds at 0111 on edges 4 and 5. Beat 3 completes the line at edge 6, so 1010 returns at edge 7 even though it arrived at edge 1.'),
       refill, ('MASK', 3, '0111'), unit='cycle',
       timing='Sample offers and readiness on the left rising edge. PUT and RDATA are edge events. MASK and VALID include that edge; a pending load replies one edge after installation.')


def nonblocking(t):
    live = {}
    cache = {}
    issued = set()
    done = set()
    used = set()
    peak = reuse = 0
    for i, r in edges(t):
        tag = fetch = wake = value = '_'
        if r['LD'] != '_':
            assert r['RSP'] == '_' and len(live) < 2
            a = int(r['LD'], 16)
            dest = r['DEST']
            assert a % 2 == 0 and dest != '_' and dest not in issued
            base = a & ~3
            assert base not in cache and all(rec[0] != base for rec in live.values())
            tag = next(key for key in ('T0', 'T1') if key not in live)
            fetch = f'{base:04X}'
            live[tag] = (base, a - base, dest)
            issued.add(dest)
            reuse += int(tag in used)
            used.add(tag)
        else:
            assert r['DEST'] == '_'
        if r['RSP'] != '_':
            assert r['RSP'] in live
            base, offset, wake = live.pop(r['RSP'])
            assert wake not in done and base not in cache
            cache[base] = int(r['LINE'], 16)
            assert 0 <= cache[base] < 2**32
            value = f'{word(cache[base], offset):04X}'
            done.add(wake)
        else:
            assert r['LINE'] == '_'
        peak = max(peak, len(live))
        assert issued - done == {entry[2] for entry in live.values()}
        def slot(key):
            return f'{live[key][0]:04X}' if key in live else '_'
        check(i, r, REQ=tag, BASE=fetch, M0=slot('T0'), M1=slot('T1'), WAKE=wake, VALUE=value)
    assert not live and issued == done and peak == 2 and reuse and len(cache) == len(issued)


lesson('cache/nonblocking', 246, 'Nonblocking cache: match reverse-order fills by ID',
       'Track two different line misses and reuse the younger request’s freed slot while the older load still waits.',
       'MSHR miss status holding register out of order returns non-blocking cache miss under miss wakeup tags',
       'Two initially free miss status holding registers (MSHRs); lowest free slot wins. Three absent four-byte lines have space to install. Reads are accepted immediately and each returns a complete line by ID. Hex data, low-addressed 16-bit word on the right. An x means no event or free slot. No merging, retries or retirement model.',
       ('OpenHW HPDcache User Guide · Architecture · Miss Handler · Multiple-entry MSHR', HPD + '#multiple-entry-mshr'),
       [clock(7),
        ('LD', '0202 0300 _ _ 0402 _ _', 'Byte address of an accepted word load, all to distinct lines.'),
        ('DEST', 'R5 R8 _ _ R9 _ _', 'Destination token provided by the CPU, saved with the requested word offset.'),
        ('REQ', 'T0 T1 _ _ T1 _ _', 'Outgoing memory ID allocated from the free MSHRs.'),
        ('BASE', '0200 0300 _ _ 0400 _ _', 'Aligned base address sent with the line read.'),
        ('RSP', '_ _ _ T1 _ T0 T1', 'Memory response ID naming the record to complete.'),
        ('LINE', '_ _ _ 7788BEEF _ A55A1234 CAFE0099', 'Whole response payload, high word followed by low word.'),
        ('M0', '0200 . . . . _ _', 'Post-edge line base tracked under T0; destination and offset are saved internally.'),
        ('M1', '_ 0300 . _ 0400 . _', 'Post-edge line base tracked under T1.'),
        ('WAKE', '_ _ _ R8 _ R5 R9', 'Destination that receives data at this edge, not an instruction retirement signal.'),
        ('VALUE', '_ _ _ BEEF _ A55A CAFE', 'Word selected from LINE using the offset saved for the responding ID.')],
       [(1, 'Remember more than the line', 'At edge 0, T0 records base 0200, offset 2 and R5. The memory request carries the aligned base. The saved offset will select the upper half of the response.', 'LD,DEST,REQ,BASE,M0'),
        (3, 'Overlap an independent read', 'Edge 1 allocates T1 for 0300, offset 0, destination R8. Both records remain occupied at edge 2. A third unrelated miss would need a slot to free first.', 'LD,DEST,REQ,M0,M1'),
        (4, 'Return the younger word first', 'The response at edge 3 says T1. Its saved offset is zero, so BEEF goes to R8. Only M1 clears. M0 still owns the unfinished read for R5.', 'RSP,LINE,M0,M1,WAKE,VALUE'),
        (5, 'Reuse an ID after its reply', 'At edge 4, T1 is free to represent 0400 with offset 2 and destination R9. The previous T1 transaction finished in full; there is no remaining beat for R8.', 'LD,DEST,REQ,M0,M1'),
        (7, 'Complete the two remaining loads', 'T0 selects A55A for R5 at edge 5. T1 now selects CAFE for R9 at edge 6, not the low word that the former T1 needed. Both records are free. Wakeup order says nothing about retirement order.', 'RSP,LINE,M0,M1,WAKE,VALUE')],
       ('Suppose the first reply at edge 3 is T0 carrying A55A1234 instead. Which destination wakes and which line still waits?',
        [('R5 gets 1234; 0300 waits', 'The ID is right, but 0202 selected the upper word, not the lower one.'),
         ('R5 gets A55A; 0300 waits', 'T0 remembers offset 2 and R5. The record for T1 is untouched.'),
         ('R8 gets A55A; 0200 waits', 'R8 belongs to T1. Only a T1 response can free its slot.')], 1),
       ('Keep the original return order but change the third load to 0400 for R9. Which ID is issued, and what does each of the last two replies deliver?',
        'T1 is free at edge 4, so it records offset 0 for R9. T0 still gives R5 the upper word A55A at edge 5. T1 gives R9 the lower word 0099 at edge 6.'),
       nonblocking, ('WAKE', 3, 'R5'), unit='cycle',
       timing='Loads and replies are sampled at left rising edges. REQ and WAKE are same-edge events; M0 and M1 show state after allocation or release.', scale=4)


def forward(t):
    base, line = 0x0060, 0x33445566
    q = []
    serial = reads = 0
    for i, r in edges(t):
        tag = result = hi = lo = '_'
        if r['OP'] == 'POP':
            assert q and r['ADDR'] == r['BE'] == r['DATA'] == '_'
            tag, a, be, data = q.pop(0)
            line = put(line, a, be, data)
        else:
            a = int(r['ADDR'], 16)
            assert a & ~3 == base and a % 2 == 0
            if r['OP'] == 'ST':
                assert len(q) < 3 and r['BE'] in ('01', '10', '11')
                data = int(r['DATA'], 16)
                assert 0 <= data < 65536
                tag = f'S{serial}'
                serial += 1
                q.append((tag, a, r['BE'], data))
            else:
                assert r['OP'] == 'LD' and r['BE'] == '11' and r['DATA'] == '_'
                reads += 1
                value = word(line, a)
                owners = ['L1', 'L1']
                for byte in (0, 1):
                    shift = 8 * byte
                    for owner, saved, be, data in reversed(q):
                        if saved == a and int(be, 2) & (1 << byte):
                            owners[byte] = owner
                            value = (value & ~(255 << shift)) | (data & (255 << shift))
                            break
                lo, hi = owners
                result = f'{value:04X}'
        check(i, r, ENTRY=tag, COUNT=str(len(q)), LINE=f'{line:08X}', HI=hi, LO=lo, RDATA=result)
    assert not q and serial == 3 and reads > 0


lesson('cache/forward', 249, 'Store-to-load forwarding: choose a writer per byte',
       'Build a load from two older stores, then watch each byte switch to L1 as the queue drains.',
       'store queue RAW dependency bypass byte mask newest older store load value axiom partial overlap',
       'One core, no other writers. The L1 line at 0060 starts at 33445566 in hex, with the lower-addressed word on the right. Three initially empty FIFO slots; addresses and data are known, and stores drain in order. This byte bypass is one implementation, not an ISA requirement. An x means no applicable field.',
       ('RISC-V Unprivileged ISA · RVWMO §17.1.1.4.1 · Load Value Axiom',
        'https://docs.riscv.org/reference/isa/v20260120/unpriv/rvwmo.html#ax-load'),
       [clock(11),
        ('OP', 'ST ST ST LD POP LD POP LD LD POP LD', 'ST queues a store, LD reads a word, POP drains the oldest store into L1.'),
        ('ADDR', '0060 0060 0062 0060 _ 0060 _ 0060 0062 _ 0062', 'Aligned word byte address. A drain uses the saved address.'),
        ('BE', '11 01 11 11 _ 11 _ 11 11 _ 11', 'Binary byte enables, high then low. A word load requests both bytes.'),
        ('DATA', '1122 00AA BEEF _ _ _ _ _ _ _ _', 'Store payload in place; a disabled lane supplies no byte.'),
        ('ENTRY', 'S0 S1 S2 _ S0 _ S1 _ _ S2 _', 'Trace label assigned at enqueue and repeated when that store drains.'),
        ('COUNT', '1 2 3 . 2 . 1 . . 0 .', 'Number of undrained stores after the edge.'),
        ('LINE', '33445566 . . . 33441122 . 334411AA . . BEEF11AA .', 'L1 image after drains, excluding all queued writes.'),
        ('HI', '_ _ _ S0 _ L1 _ L1 S2 _ L1', 'Source of bits 15:8 of a load: the newest matching enabled store or L1.'),
        ('LO', '_ _ _ S1 _ S1 _ L1 S2 _ L1', 'Independently selected source of bits 7:0.'),
        ('RDATA', '_ _ _ 11AA _ 11AA _ 11AA BEEF _ BEEF', 'Assembled CPU load result, high byte followed by low byte.')],
       [(3, 'Queue overlapping writes', 'S0 writes both bytes at 0060. S1 updates only the low byte, so its high zero is not a write. S2 is newer still but targets 0062. At edge 2 L1 still holds the initial line.', 'ADDR,BE,DATA,ENTRY,COUNT,LINE'),
        (4, 'Search from youngest to oldest', 'For 0060 at edge 3, skip S2 because its address differs. S1 supplies AA but does not cover the high byte. Continue to S0 for 11. The combined word is 11AA before any store drains.', 'ADDR,HI,LO,RDATA,LINE'),
        (6, 'Take just one byte from L1', 'At edge 4 S0 drains, changing the L1 word to 1122. The next load takes 11 from L1 and AA from S1. The source of the high byte changed, but the returned word did not.', 'OP,ENTRY,LINE,HI,LO,RDATA'),
        (9, 'Distinguish two words in one line', 'S1 drains at edge 6. Both bytes of 0060 now come from L1 at edge 7. The load of 0062 at edge 8 instead takes both bytes from S2, even though L1 still holds 3344 there.', 'ADDR,LINE,COUNT,HI,LO,RDATA'),
        (11, 'Retire the last queue entry', 'The final POP writes BEEF into the upper word without changing 11AA. At edge 10 the queue is empty, so L1 alone supplies the same BEEF seen at edge 8.', 'ENTRY,COUNT,LINE,HI,LO,RDATA')],
       ('If S1 also enabled both bytes and carried 77AA, where would the edge 3 load get its bytes?',
        [('Both from S1', 'S1 would be the youngest 0060 writer for both bytes. The result would be 77AA.'),
         ('High from S0, low from S1', 'That split applies only while S1 leaves the high byte disabled.'),
         ('Both from S2', 'S2 is younger but targets 0062, not either byte of the requested word.')], 0),
       ('Instead let S1 write only the high byte with BE = 10 and DATA = A000. What do the loads at edges 3 and 5 return, and which source changes?',
        'Both return A022. S1 supplies A0 each time. At edge 3 the low byte 22 comes from S0; after S0 drains at edge 4, L1 supplies that byte at edge 5.'),
       forward, ('HI', 5, 'S0'), unit='cycle',
       timing='One operation per left rising edge. Loads search older queued stores before falling back to L1. COUNT and LINE show post-edge state; HI and LO annotate each load.', scale=4)
