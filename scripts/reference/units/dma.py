from kit import lesson


def copy_words(t):
    # A fixed-latency read port feeds a one-word holding register.
    ram = bytearray(0x210)
    ram[0x100:0x10C] = bytes.fromhex('44 33 22 11 88 77 66 55 CC BB AA 99')
    ram[0x200:] = b'\xCD' * 16
    src, dst, left = 0x100, 0x200, 3
    pending = held = None
    stores = set()
    for i, ready in enumerate(t['Ready']):
        assert t['clk'][i] == 'P' and ready in ('0', '1')
        rd = ret = wr = data = '_'
        fire = False
        if pending is not None:
            assert held is None
            held = ram[pending:pending + 4]
            pending = None
            ret = f'{int.from_bytes(held, "little"):08X}'
        elif held is not None:
            wr, data = f'0x{dst:X}', f'{int.from_bytes(held, "little"):08X}'
            fire = ready == '1'
            if fire:
                assert left > 0 and dst not in stores
                stores.add(dst)
                ram[dst:dst + 4] = held
                dst += 4
                left -= 1
                held = None
        elif left:
            pending, rd = src, f'0x{src:X}'
            src += 4
        state = ('WAIT' if pending is not None else 'HOLD' if held is not None
                 else 'READ' if left else 'IDLE')
        assert src - 0x100 == dst - 0x200 + 4 * int(pending is not None or held is not None)
        assert (t['Read'][i], t['Return'][i]) == (rd, ret)
        assert (t['Write'][i], t['Word'][i], t['Store'][i]) == (wr, data, str(int(fire)))
        assert (t['Left'][i], t['State'][i]) == (str(left), state)
    assert not left and pending is None and held is None and len(stores) == 3
    assert ram[0x200:0x20C] == ram[0x100:0x10C] and ram[0x20C:] == b'\xCD' * 4


lesson('dma/copy', 496, 'DMA copy: three words and a stalled write',
       'Follow each returned word from 0x100 to its destination at 0x200. Count stores, not cycles with a write on offer.',
       'memory to memory mem2mem direct memory access transfer count increment backpressure ready',
       'Start with three 32-bit transfers. Little-endian source words at 0x100, 0x104 and 0x108 are 11223344, 55667788 and 99AABBCC hex. This local port accepts every read, returns it one cycle later and commits writes on acceptance. One holding register, no overlap or errors. The Pico example uses bytes; the word width and schedule here are illustrative.',
       ('Raspberry Pi · pico-examples, hello_dma.c · transfer size, address increments and count',
        'https://github.com/raspberrypi/pico-examples/blob/master/dma/hello_dma/hello_dma.c'),
       [('clk', 'P P P P P P P P P P P', 'Each rising edge samples one column, starting at edge 0.'),
        ('Read', '0x100 _ _ 0x104 _ _ _ 0x108 _ _ _', 'Accepted source byte address. An x on any transaction lane means no event or offer.'),
        ('Return', '_ 11223344 _ _ 55667788 _ _ _ 99AABBCC _ _', 'Hex word arriving from the previous read; captured before a write can be offered.'),
        ('Write', '_ _ 0x200 _ _ 0x204 . _ _ 0x208 _', 'Offered destination byte address. Its presence qualifies Word, even while stalled.'),
        ('Word', '_ _ 11223344 _ _ 55667788 . _ _ 99AABBCC _', 'All four bytes of the buffered word in hex, held with Write until accepted.'),
        ('Ready', '1 1 1 1 1 0 1 1 1 1 1', 'Destination can accept a write on this edge; no effect without an offer.'),
        ('Store', '0 0 1 0 0 0 1 0 0 1 0', 'One committed write when an offer meets Ready.'),
        ('Left', '3 . 2 . . . 1 . . 0 .', 'Words still to store, including any read in flight or word held.'),
        ('State', 'WAIT HOLD READ WAIT HOLD . READ WAIT HOLD IDLE .', 'Next action: wait for data, hold a write, issue a read or stay idle.')],
       [(2, 'Capture the first word', 'Edge 0 accepts a read of 0x100. Edge 1 captures 11223344 in the empty register. Left is still 3: no destination byte has changed yet.', 'Read,Return,Left,State'),
        (5, 'Advance by four bytes', 'Ready accepts the first word at 0x200 on edge 2. Left drops to 2. The next read uses 0x104, not 0x101: one transfer spans four byte addresses.', 'Store,Write,Word,Read,Return,Left'),
        (7, 'Keep one offer across two edges', 'At edge 5 the port refuses 0x204. Keep both 0x204 and 55667788 stable. Only edge 6 stores them, so there is one decrement and no duplicate word.', 'Write,Word,Ready,Store,Left'),
        (11, 'Stop at twelve bytes', 'The read at 0x108 supplies 99AABBCC for 0x208. Edge 9 commits bytes 0x208 through 0x20B. Left reaches zero; edge 10 has neither a read nor a fourth write.', 'Read,Return,Write,Word,Store,Left,State')],
       ('If Ready stays low through edge 6 and rises at edge 7, what does edge 7 accept?',
        [('Read 0x108', 'The sole register still holds the second word. The next read must wait until edge 8.'),
         ('Write 0x204', 'The pending 55667788 keeps its destination until the first ready edge.'),
         ('Write 0x208', 'The destination advances only after acceptance; a stalled cycle consumes no address.')], 1),
       ('Extend the source to five words and keep Ready high throughout. Starting at edge 0, when and where does the final store land?',
        'Each word takes a read, a return and a store. Store edges are 2, 5, 8, 11 and 14. The fifth word goes from 0x110 to 0x210 and occupies bytes through 0x213.'),
       copy_words, ('Word', 6, '99AABBCC'), unit='cycle', scale=4,
       timing='Transactions are sampled at each left rising edge. Left and State show the result just after that edge.')


def completion(t):
    unsent = list(range(0x200, 0x20C, 4))
    pending, retired = [], []
    failed = cleared = False
    for i, (fire, resp, clear) in enumerate(zip(t['W fire'], t['Bresp'], t['W1C'])):
        assert t['clk'][i] == 'P' and fire in ('0', '1') and clear in ('0', '1')
        assert resp in ('_', 'OKAY', 'SLVERR', 'DECERR')
        assert clear == '0' or (not unsent and not pending and not cleared)
        sent = ack = '_'
        # Pop only an older transaction; a new W transfer cannot answer itself.
        if resp != '_':
            assert pending
            retired.append(pending.pop(0))
            ack = f'0x{retired[-1]:X}'
            failed |= resp != 'OKAY'
        if fire == '1':
            assert unsent
            pending.append(unsent.pop(0))
            sent = f'0x{pending[-1]:X}'
        cleared |= clear == '1'
        state = ('IDLE' if cleared else 'SEND' if unsent else 'DRAIN' if pending
                 else 'FAIL' if failed else 'DONE')
        assert len(unsent) + len(pending) + len(retired) == 3
        assert (t['Submit'][i], t['Retire'][i]) == (sent, ack)
        assert (t['To send'][i], t['Open'][i]) == (str(len(unsent)), str(len(pending)))
        assert t['Status'][i] == state and t['IRQ'][i] == str(int(state == 'DONE'))
    assert cleared and len(retired) == 3 and not unsent and not pending


lesson('dma/completion', 505, 'DMA completion IRQ: wait for the last write response',
       'Separate the final data handshake from the response that lets a DMA engine report success.',
       'AXI BVALID BREADY BRESP WLAST outstanding sticky interrupt write one to clear W1C',
       'One descriptor, successful reads, three single-beat AXI writes at 0x200, 0x204 and 0x208. Addresses are already accepted in order, with one ID and BREADY high. The example wrapper latches DONE or FAIL after all responses; only DONE drives an enabled level IRQ. AXI does not specify this interrupt policy.',
       ('Alex Forencich · verilog-axi, axi_cdma.v · B-channel status FIFO and last-transfer error reporting',
        'https://github.com/alexforencich/verilog-axi/blob/master/rtl/axi_cdma.v'),
       [('clk', 'P P P P P P P P', 'Number rising edges from zero.'),
        ('W fire', '1 1 1 0 0 0 0 0', 'WVALID and WREADY together. Every beat here ends its own burst.'),
        ('Submit', '0x200 0x204 0x208 _ _ _ _ _', 'Tracker annotation for the accepted data beat, not a W-channel address field. An x means no event.'),
        ('Bresp', '_ _ OKAY OKAY _ OKAY _ _', 'Accepted write response; an x means no response. OKAY reports normal success.'),
        ('Retire', '_ _ 0x200 0x204 _ 0x208 _ _', 'Oldest submitted address matched to this response. The address is inferred, not carried on B.'),
        ('To send', '2 1 0 . . . . .', 'Data beats still awaiting submission, initially three.'),
        ('Open', '1 2 . 1 . 0 . .', 'Submitted writes awaiting a response, initially zero. Excludes address-only work.'),
        ('W1C', '0 0 0 0 0 0 0 1', 'Accepted software write of one to clear the latched result.'),
        ('Status', 'SEND . DRAIN . . DONE . IDLE', 'Wrapper state. DRAIN waits for responses. Any write error selects FAIL instead of DONE at the end.'),
        ('IRQ', '0 0 0 0 0 1 1 0', 'Completion interrupt request level after the edge, not an interrupt-handler entry.')],
       [(2, 'Build up two outstanding writes', 'Edges 0 and 1 each send a data beat. Neither has a response yet. One more beat remains to send, but two writes already need tracking.', 'W fire,Submit,Bresp,To send,Open'),
        (3, 'Submit one and retire another', 'Edge 2 sends 0x208 and accepts OKAY for 0x200. Open is 2 + 1 − 1 = 2. To send reaches zero, so the engine changes to DRAIN, not DONE.', 'Submit,Bresp,Retire,To send,Open,Status'),
        (5, 'Keep the final write open', 'The OKAY on edge 3 belongs to 0x204. Edge 4 has no response. Neither event can establish success for 0x208, so IRQ stays low.', 'Bresp,Retire,Open,IRQ'),
        (8, 'Latch success, then clear it', 'Edge 5 is three cycles after the final submission at edge 2. Its OKAY closes 0x208 and no earlier error was recorded. IRQ stays high through edge 6 until the clear on edge 7. This is not a cache-visibility guarantee.', 'Bresp,Retire,Open,Status,IRQ,W1C')],
       ('Suppose edge 3 reports SLVERR and edge 5 still reports OKAY. What is visible just after edge 5?',
        [('DONE, IRQ high', 'The last OKAY cannot erase an earlier failure in this descriptor.'),
         ('DRAIN, one open', 'An error response still retires a write. All three responses have arrived.'),
         ('FAIL, IRQ low', 'The wrapper remembers the error while draining. Its success-only IRQ remains low.')], 2),
       ('Repack the three beats into one three-beat AXI burst. The last beat transfers on edge 2 and its OKAY arrives on edge 5. How many responses are due, and when can DONE rise?',
        'One B response is due for the whole burst, not one per beat. Start tracking that completed data burst at edge 2; the sole OKAY permits DONE just after edge 5.'),
       completion, ('IRQ', 2, '1'), unit='cycle',
       timing='Sample handshakes and W1C at the left rising edge. Counts, Status and IRQ show post-edge values.')


def descriptor_ring(t):
    head, tail = 0, 2
    slots = ['A', 'B', None, None]
    staged = None
    published, taken = ['A', 'B'], []
    for i, (cpu, take) in enumerate(zip(t['CPU'], t['Take'])):
        assert take in ('0', '1') and (cpu == '_') == (take == '1')
        retired = '_'
        nxt = (tail + 1) % 4
        if take == '1':
            assert head != tail and slots[head] == published[len(taken)]
            retired = slots[head]
            taken.append(retired)
            head = (head + 1) % 4  # Old bytes may remain in a released slot.
        elif cpu == 'Pub':
            assert staged == tail and nxt != head
            published.append(slots[tail])
            tail, staged = nxt, None
        else:
            assert cpu.isalpha() and len(cpu) == 1 and staged is None
            if nxt != head:
                slots[tail] = cpu
                staged = tail
        used = (tail - head) % 4
        assert used == len(published) - len(taken) and used <= 3
        live = ['-'] * 4
        for off in range(used):
            pos = (head + off) % 4
            assert slots[pos] == published[len(taken) + off] and pos != staged
            live[pos] = slots[pos]
        prep = '_' if staged is None else f'{slots[staged]}@{staged}'
        assert (t['Staged'][i], t['Taken'][i]) == (prep, retired)
        assert (t['Head'][i], t['Tail'][i]) == (str(head), str(tail))
        assert (t['Used'][i], t['Full'][i]) == (str(used), str(int((tail + 1) % 4 == head)))
        assert t['Live'][i] == ''.join(live)
    assert taken == published and len(taken) == 5 and head == tail and staged is None


lesson('dma/ring', 736, 'DMA descriptor ring: publish, wrap and reclaim',
       'Decide when firmware may publish a descriptor and when it may reuse a slot in a four-entry ring.',
       'producer consumer head tail one empty slot circular buffer ownership queue release acquire',
       'One CPU producer and one DMA consumer share coherent descriptor memory. Head is next to consume; Tail is next to publish (opposite the Linux article’s names). Start with A and B published in slots 0 and 1, Head 0, Tail 2. Reserve one slot; no phase bit. Pointer updates here include the platform’s required ordering and are visible by the next event.',
       ('Linux kernel · Circular Buffers · What is a circular buffer? and Using memory barriers with circular buffers',
        'https://docs.kernel.org/core-api/circular-buffers.html'),
       [('CPU', 'C Pub D _ D Pub _ E Pub _ _ _', 'A letter asks to prepare that descriptor if space exists. Pub publishes the prepared entry. An x means no CPU event.'),
        ('Take', '0 0 0 1 0 0 1 0 0 1 1 1', 'DMA finishes consuming the next descriptor and releases the slot, not necessarily the payload buffer.'),
        ('Staged', 'C@2 _ _ _ D@3 _ _ E@0 _ _ _ _', 'Prepared but unpublished descriptor and slot. An x means none; firmware still owns any staged entry.'),
        ('Taken', '_ _ _ A _ _ B _ _ C D E', 'Descriptor just consumed, or x for no consumption.'),
        ('Head', '0 . . 1 . . 2 . . 3 0 1', 'Consumer index after releasing any slot on this event.'),
        ('Tail', '2 3 . . . 0 . . 1 . . .', 'Producer index; only publishing advances it.'),
        ('Live', 'AB-- ABC- . -BC- . -BCD --CD . E-CD E--D E--- ----', 'Ownership map in physical slot order 0 to 3. A letter belongs to DMA; a dash is outside the published interval, not necessarily erased.'),
        ('Used', '2 3 . 2 . 3 2 . 3 2 1 0', 'Published count: (Tail − Head) modulo 4. Excludes staged work.'),
        ('Full', '0 1 1 0 0 1 0 0 1 0 0 0', 'Set when (Tail + 1) modulo 4 equals Head. Equality of Tail and Head instead means empty.')],
       [(2, 'Write C before publishing it', 'Preparing C at slot 2 leaves Tail at 2. Pub orders the descriptor fields before Tail becomes 3. Only now may DMA use C after observing that new boundary.', 'CPU,Staged,Tail,Live,Used'),
        (4, 'Leave slot 3 out of circulation', 'At position 2 the proposed next tail is 0, equal to Head. D is not staged even though slot 3 shows a dash. Taking A releases slot 0 and advances Head to 1, opening one publication credit.', 'CPU,Staged,Full,Take,Taken,Head,Tail'),
        (6, 'Publish D across the wrap', 'Firmware retries D at the current Tail, slot 3, not the just-released slot 0. Publishing wraps Tail to 0. With Head 1 the live order is B, C, D and the ring is full again.', 'CPU,Staged,Head,Tail,Live,Full'),
        (9, 'Reuse slot 0 for E', 'After B retires, Head is 2. Firmware can prepare E in slot 0 and publish Tail 1. Read E-CD starting at Head, not from the left: C precedes D and E.', 'Taken,Staged,Head,Tail,Live,Used'),
        (12, 'Drain through slot 3', 'Taking C, D and E moves Head through 3, 0 and 1. It meets Tail at 1 with no live entries. Slot ownership follows the pointers, not leftover descriptor bytes.', 'Take,Taken,Head,Tail,Live,Used')],
       ('Immediately after D is published, when and where can E first be staged?',
        [('Slot 0 after B retires', 'Tail is 0. Once Head advances from 1 to 2, publishing Tail 1 no longer collides with Head.'),
         ('Slot 0 immediately', 'Slot 0 is currently the gap that distinguishes full from empty.'),
         ('Slot 1 after B retires', 'B releases slot 1, but preparation follows Tail, which has already wrapped to 0.')], 0),
       ('Use eight slots and reserve one. Start with Head 6 and Tail 5. Consume three descriptors, then publish two. What are the new pointers and how much room remains?',
        'Initially seven entries are live. Consuming slots 6, 7 and 0 moves Head to 1. Publishing into 5 and 6 moves Tail to 7. Six are live, so one more can be published into slot 7 before the ring is full.'),
       descriptor_ring, ('Tail', 5, '3'),
       timing='One ordered firmware or DMA event per position, not a bus cycle. Pointers and ownership show the state after that event.')


def cache_handoff(t):
    # Two private, write-back cache lines and a separate DMA-visible RAM image.
    ram = {'S': bytearray(32), 'D': bytearray(32)}
    ram['S'][5], ram['D'][5] = 0x11, 0x22
    cache = {name: contents.copy() for name, contents in ram.items()}
    dirty, stores = set(), {}
    owner, transit = 'CPU', None
    written = loaded = False

    def window(name, line):
        return f'{line[5]:02X}' if name == 'S' else f'{line[4]:02X}/{line[5]:02X}'

    for i, (op, value) in enumerate(zip(t['Event'], t['Store'])):
        dma_byte = cpu_word = '_'
        if op in ('ST.S', 'ST.D'):
            name = op[-1]
            assert owner == 'CPU' and not written and value != '_'
            stores[name] = int(value, 16)
            cache[name][5 if name == 'S' else 4] = stores[name]
            dirty.add(name)
        else:
            assert value == '_'
            if op in ('CleanS', 'CleanD'):
                name = op[-1]
                assert owner == 'CPU' and not written
                if name in dirty:
                    ram[name][:] = cache[name]
                    dirty.remove(name)
            elif op == 'Start':
                assert owner == 'CPU' and not dirty and not written
                assert all(cache[k] == ram[k] for k in ram)
                owner = 'DMA'
            elif op == 'Read':
                assert owner == 'DMA' and transit is None and not written
                transit = ram['S'][5]
                dma_byte = f'{transit:02X}'
            elif op == 'Write':
                assert owner == 'DMA' and transit is not None and not written
                ram['D'][5] = transit
                dma_byte = f'{transit:02X}'
                transit, written = None, True
            elif op == 'Done':
                assert owner == 'DMA' and written and transit is None
                owner = 'Sync'
            elif op == 'InvD':
                assert owner == 'Sync' and 'D' not in dirty
                cache['D'] = None
                owner = 'CPU'
            else:
                assert op == 'LD.D' and owner == 'CPU' and written and not loaded
                if cache['D'] is None:
                    cache['D'] = ram['D'].copy()
                cpu_word = f'{int.from_bytes(cache["D"][4:6], "little"):04X}'
                loaded = True
        for name in ('S', 'D'):
            prefix = 'D:' if name in dirty else 'C:'
            contents = 'I' if cache[name] is None else prefix + window(name, cache[name])
            assert t[name + ' CPU'][i] == contents and t[name + ' RAM'][i] == window(name, ram[name])
        assert (t['Owner'][i], t['DMA byte'][i], t['Load'][i]) == (owner, dma_byte, cpu_word)
    assert loaded and owner == 'CPU' and not dirty and cache == ram
    assert stores.keys() == {'S', 'D'} and ram['S'][5] == stores['S']
    assert ram['D'][4:6] == bytes((stores['D'], stores['S']))


lesson('dma/noncoherent', 261, 'Noncoherent DMA: clean before launch, invalidate on return',
       'Copy one byte between write-back lines without losing a dirty neighbor or reusing a stale destination.',
       'Cortex-M7 CMSIS D-cache cache maintenance DSB writeback ownership non-coherent clean invalidate barrier',
       'Example little-endian Cortex-M7 system: private write-back D-cache, no outer cache, DMA sees SRAM only. Reserve two entire 32-byte lines, S at 0x24000000 and D at 0x24000020. Both start clean: S+5 is 11, D+4/+5 are 00/22 hex. No aliases, evictions or other users. This platform orders the start register after completed maintenance and reports Done only after the DMA write reaches SRAM.',
       ('Arm CMSIS-Core · armv7m_cachel1.h · SCB_CleanDCache_by_Addr and SCB_InvalidateDCache_by_Addr',
        'https://github.com/ARM-software/CMSIS_6/blob/main/CMSIS/Core/Include/m-profile/armv7m_cachel1.h'),
       [('Event', 'ST.S ST.D CleanS CleanD Start Read Write Done InvD LD.D', 'CPU stores, whole-line clean calls, ordered launch, DMA read and write, ordered completion observation, destination invalidate call and CPU load.'),
        ('Store', 'A5 7E _ _ _ _ _ _ _ _', 'CPU byte written to S+5 then D+4, in hex. An x on a data event lane means no such transfer.'),
        ('Owner', 'CPU . . . DMA . . Sync CPU .', 'Access permission for the reserved pair. Sync permits CPU maintenance only, not ordinary buffer loads or stores.'),
        ('S CPU', 'D:A5 . C:A5 . . . . . . .', 'Cached S+5. Prefix D means dirty line, C means clean and I means invalid. Clean need not mean current after external writes.'),
        ('S RAM', '11 . A5 . . . . . . .', 'DMA-visible byte at source address 0x24000005.'),
        ('D CPU', 'C:00/22 D:7E/22 . C:7E/22 . . . . I C:7E/A5', 'Cached D+4/D+5 in increasing address order. The same line-state prefixes apply.'),
        ('D RAM', '00/22 . . 7E/22 . . 7E/A5 . . .', 'SRAM bytes 0x24000024 and 0x24000025. Only the second is a DMA target.'),
        ('DMA byte', '_ _ _ _ _ A5 A5 _ _ _', 'Byte fetched from SRAM, then separately written to SRAM. DMA never consults the CPU cache.'),
        ('Load', '_ _ _ _ _ _ _ _ _ A57E', 'CPU halfword loaded at D+4 in hex. The lower address supplies the low eight bits.')],
       [(2, 'Dirty two different bytes', 'The CPU stores A5 at S+5 and 7E at D+4. SRAM still has 11 at the source and 00 at the neighboring destination byte. Both lines now contain CPU changes.', 'Event,Store,S CPU,S RAM,D CPU,D RAM'),
        (4, 'Complete both clean operations', 'CleanS makes A5 visible to the DMA reader. CleanD preserves 7E and removes the risk of a dirty writeback over the incoming byte. Each CMSIS call covers 32 bytes at the aligned base, with a data synchronization barrier (DSB) before maintenance and DSB then ISB on exit.', 'Event,Owner,S CPU,S RAM,D CPU,D RAM'),
        (7, 'Give both lines to DMA', 'Start follows both completed cleans. No CPU code touches either buffer while DMA owns it. The engine reads A5 from S+5 and writes only D+5. SRAM is now 7E/A5, but the clean cached copy still says 7E/22.', 'Event,Owner,S RAM,DMA byte,D RAM,D CPU'),
        (9, 'Discard the stale line after completion', 'The ordered Done observation rules out further DMA writes. It does not refresh the cache. InvD invalidates the clean destination line and completes its barriers before CPU reuse. S was read only by DMA, so it needs no refresh.', 'Event,Owner,D CPU,D RAM,S CPU'),
        (10, 'Refill both bytes together', 'The load misses the invalid line and refills it from SRAM. Byte 7E remains at the lower address and A5 is now the high byte, so the little-endian halfword is A57E.', 'Event,D CPU,D RAM,Load')],
       ('Suppose the CPU instead stored 3C at D+4, with the same DMA byte A5. What halfword would the final load return?',
        [('3CA5', 'Those are the correct bytes in address order, but the low-address byte is the low half of the value.'),
         ('A53C', 'Cleaning preserves 3C, DMA changes only the next byte, and the refill brings both back.'),
         ('223C', 'That would describe the old cached pair. The completed invalidation forces a refill here.')], 1),
       ('Now copy six bytes from S+5 to D+30. Reserve the next destination line as well. Which aligned ranges must this model maintain if all involved lines may be dirty?',
        'S+5 through S+10 fit in one line: clean 32 bytes at 0x24000000. D+30 through D+35 span 0x2400003E–0x24000043: clean 64 bytes at 0x24000020 before Start, then invalidate those same 64 bytes after ordered Done. Keep all three lines exclusively reserved throughout.'),
       cache_handoff, ('D CPU', 6, 'C:7E/A5'), scale=4,
       timing='Each position ends one ordered operation, not one cycle. Cache, SRAM and ownership are post-operation snapshots; maintenance includes its barriers.')


def merge_loads(t):
    # One MSHR, fixed target slots, and one in-order response port.
    tag = line = None
    targets = [None, None]
    phase = 'FREE'
    requests, responses, fetches = {}, {}, []
    for i, (who, addr, fill) in enumerate(zip(t['Load'], t['Address'], t['Fill'])):
        assert t['clk'][i] == 'P' and (who == '_') == (addr == '_')
        fetch = reply = word = '_'
        if phase == 'QUEUED':
            fetch = f'0x{tag:X}'
            fetches.append(tag)
            phase = 'FLIGHT'
        elif phase == 'DRAIN':
            k = next(k for k, target in enumerate(targets) if target is not None)
            reply, offset = targets[k]
            targets[k] = None
            assert reply not in responses
            data = int.from_bytes(line[offset:offset + 4], 'little')
            word = f'{data:08X}'
            responses[reply] = data
            if not any(targets):
                tag, phase = None, 'FREE'
        elif fill != '_':
            assert phase == 'FLIGHT' and int(fill, 16) == tag
            line = bytes((tag + j) & 0xFF for j in range(64))
            phase = 'DRAIN'
        if fill != '_':
            assert phase == 'DRAIN' and reply == '_' and fetch == '_'
        if who != '_':
            a = int(addr, 16)
            assert a % 4 == 0 and who not in requests and phase in ('FREE', 'FLIGHT')
            base, offset = a & ~63, a & 63
            if phase == 'FREE':
                assert tag is None and line is None
                tag, phase = base, 'QUEUED'
            assert tag == base and None in targets
            targets[targets.index(None)] = (who, offset)
            requests[who] = a
        assert t['Fetch'][i] == fetch and t['Phase'][i] == phase
        assert t['MSHR'][i] == ('_' if tag is None else f'0x{tag:X}')
        for k, target in enumerate(targets):
            expected = '_' if target is None else f'{target[0]}:{target[1] // 4}'
            assert t[f'T{k}'][i] == expected
        assert (t['Reply'][i], t['Word'][i]) == (reply, word)
        assert len(requests) == len(responses) + sum(x is not None for x in targets)
    assert phase == 'FREE' and len(fetches) == 1 and len(requests) == 2
    assert responses == {who: sum(((a + j) & 255) << (8 * j) for j in range(4))
                         for who, a in requests.items()}


lesson('cache/mshr', 248, 'MSHR merging: one line fetch, two load results',
       'Match two misses by line base, then use each saved word offset and load ID to route the fill.',
       'cache miss status holding register nonblocking secondary miss coalescing waiter target refill line offset',
       'Cold cache, aligned 32-bit little-endian loads, 64-byte lines. Each backing byte equals the low eight bits of its address. One miss status holding register (MSHR) has two target slots. Compatible reads can merge until the full line arrives; otherwise new misses wait. This design issues the fetch one cycle after allocation and drains one result per cycle in arrival order, without early restart.',
       ('gem5 · The gem5 Memory System · MSHR and Write Buffer Queues',
        'https://www.gem5.org/documentation/general_docs/memory_system/gem5_memory_system/'),
       [('clk', 'P P P P P P P', 'Rising edges are numbered from zero.'),
        ('Load', 'L7 _ L2 _ _ _ _', 'Accepted CPU load ID. An x means no event, or an unused entry on state lanes.'),
        ('Address', '0x1040 _ 0x104C _ _ _ _', 'Byte address of the requested four-byte word, not a line index.'),
        ('Fetch', '_ 0x1040 _ _ _ _ _', 'One accepted request to the next level, labeled by aligned line base.'),
        ('Fill', '_ _ _ _ 0x1040 _ _', 'Base of the complete returning line. The 64 payload bytes follow the stated memory pattern.'),
        ('MSHR', '0x1040 . . . . . _', 'Line base tracked until both targets are served, not a second copy of the request bus.'),
        ('Phase', 'QUEUED FLIGHT . . DRAIN . FREE', 'Entry state: waiting to issue, waiting for the fill, returning results, or free.'),
        ('T0', 'L7:0 . . . . _ _', 'First saved target as load ID : zero-based word number within this line.'),
        ('T1', '_ _ L2:3 . . . _', 'Second saved target. Slots stay in place until their own result transfers.'),
        ('Reply', '_ _ _ _ _ L7 L2', 'Load ID served by the single ready CPU response port.'),
        ('Word', '_ _ _ _ _ 43424140 4F4E4D4C', 'Selected 32-bit result in hex. Each target reads four distinct bytes of the same fill here.')],
       [(2, 'Allocate on L7, then issue once', 'Clear the bottom six bits of 0x1040 to get line base 0x1040. L7 needs byte offset zero, so T0 saves L7:0. Edge 1 sends a single request covering 0x1040 through 0x107F.', 'Load,Address,MSHR,T0,Fetch,Phase'),
        (4, 'Match the base, retain the offset', 'L2 arrives at edge 2 while the line is missing. Its base also equals 0x1040, but 0x104C − 0x1040 is 12 bytes, or word 3. T1 records L2:3. No second fetch is needed and neither load has data yet.', 'Load,Address,MSHR,T0,T1,Fetch'),
        (5, 'Install all 64 bytes', 'Edge 4 supplies the matching line. Its first four bytes are 40, 41, 42, 43 hex; bytes 12 through 15 are 4C, 4D, 4E, 4F. Both targets survive the fill because the reply port starts next cycle.', 'Fill,Phase,T0,T1,Reply'),
        (7, 'Route each little-endian word', 'Edge 5 returns 43424140 to L7 and frees only T0. Edge 6 returns 4F4E4D4C to L2. Both target slots are now clear, so this design releases the MSHR; the filled cache line stays valid.', 'T0,T1,Reply,Word,MSHR,Phase')],
       ('If a third load of 0x107C is offered at edge 3, what can this implementation do then?',
        [('Return a cache hit', 'The line is still in flight. A matching MSHR does not contain the requested bytes yet.'),
         ('Allocate another line', '0x107C is word 15 of the same 64-byte line, and there is only one entry.'),
         ('Hold off the load', 'Both targets are occupied. The matching base saves a fetch only if the cache can also remember the requester.')], 2),
       ('Change L2 to 0x1064. Compare 64-byte and 32-byte lines for these two cold loads: how many fetches, which word index for L2, and what value?',
        'With 64-byte lines, offset 0x24 is word 9 in the same line: one fetch. With 32-byte lines, L2 needs base 0x1060 and word 1, so it waits for the sole MSHR and triggers a second fetch. Bytes 64 through 67 hex give 67666564 in both cases.'),
       merge_loads, ('Word', 6, '43424140'), unit='cycle', scale=4,
       timing='Sample loads, fetch, fill and replies at the left rising edge. MSHR, Phase and target slots show post-edge state.')
