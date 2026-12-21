"""RISC-V IOMMU: queue ownership, translation maintenance and request routing."""
from kit import lesson

SPEC = 'https://docs.riscv.org/reference/iommu/v20260222/'
CQ = SPEC + 'iommu_in_memory_queues.html#'
DS = SPEC + 'iommu_data_structures.html#'


def command_ring(t):
    size, base = 4, 0x8000
    head = tail = 2
    slots = [None] * size
    staged = 0
    submitted, fetched = [], []
    saw_full = tail_wrap = head_wrap = False
    for i, op in enumerate(t['Action']):
        tag = t['SW tag'][i]
        assert (tag != '_') == (op == 'Store')
        addr = result = '_'
        used = (tail - head) % size
        if op == 'Store':
            assert used + staged < size - 1 and tag not in submitted
            slot = (tail + staged) % size
            assert slots[slot] is None
            addr = f'{base + 16 * slot:X}'
            slots[slot] = tag
            submitted.append(tag)
            staged += 1
        elif op == 'Publish':
            assert staged and all(slots[(tail + j) % size] is not None for j in range(staged))
            tail_wrap |= tail + staged >= size
            tail = (tail + staged) % size
            staged = 0
        else:
            assert op == 'Fetch' and used > 0
            addr = f'{base + 16 * head:X}'
            result = slots[head]
            assert result == submitted[len(fetched)]
            fetched.append(result)
            slots[head] = None
            head_wrap |= head + 1 == size
            head = (head + 1) % size
        used = (tail - head) % size
        full = (tail + 1) % size == head
        saw_full |= full
        assert 0 <= used + staged < size
        assert used + staged == sum(v is not None for v in slots) == len(submitted) - len(fetched)
        assert (t['Slot PA'][i], t['Fetched'][i]) == (addr, result)
        assert (t['cqh'][i], t['cqt'][i]) == (str(head), str(tail))
        assert (t['Staged'][i], t['Queued'][i], t['Full'][i]) == (str(staged), str(used), str(int(full)))
    assert saw_full and tail_wrap and head_wrap and head == tail
    assert fetched == submitted and not staged and all(s is None for s in slots)


lesson('iommu/command-ring', 'new', 'RISC-V IOMMU: wrap a four-slot command queue',
       'Track a batch across slot 3, distinguish stored commands from published ones and decide when software can reuse space.',
       'CQ cqb cqh cqt producer consumer head tail wraparound ring buffer doorbell full',
       'Enabled CQ at 0x8000, four 16-byte slots (cqb.LOG2SZ-1 = 1), initially empty at index 2. One producer orders all staged stores before each cqt write. A–D label valid invalidation commands. The IOMMU advances cqh on each fetch here; execution is not shown.',
       ('RISC-V IOMMU · In-memory queue interface and Command-Queue (CQ)', CQ + 'in-memory-queue-interface'),
       [('Action', 'Store Store Publish Store Publish Fetch Store Publish Fetch Fetch Fetch', 'Store writes one slot, Publish advances cqt over the whole staged batch, Fetch reads the next published command.'),
        ('SW tag', 'A B _ C _ _ D _ _ _ _', 'Software command label on a store, not an encoded CQ field. An x means no such operation in this column.'),
        ('Slot PA', '8020 8030 _ 8000 _ 8020 8010 _ 8030 8000 8010', 'Hex physical byte address of the slot accessed. A tail register write accesses no slot.'),
        ('Fetched', '_ _ _ _ _ A _ _ B C D', 'Command label read from the queue by the IOMMU, not a completion.'),
        ('cqh', '2 . . . . 3 . . 0 1 2', 'IOMMU head: index of the next command to fetch.'),
        ('cqt', '2 . 0 . 1 . . 2 . . .', 'Software tail: first slot outside the published interval. It can already hold a staged command.'),
        ('Staged', '1 2 0 1 0 . 1 0 . . .', 'Software count of stored commands not yet covered by cqt.'),
        ('Queued', '0 . 2 . 3 2 . 3 2 1 0', 'Published, unfetched count: (cqt − cqh) modulo 4.'),
        ('Full', '0 0 0 0 1 0 0 1 0 0 0', 'Derived from published pointers: the next tail increment would make tail equal head.')],
       [(3, 'Publish two slots at once', 'A and B occupy 0x8020 and 0x8030. Neither can be fetched while both pointers still read 2. Publishing adds two modulo four: cqt becomes 0, so the consumer now owns slots 2 and 3.', 'Action,SW tag,Slot PA,Staged,cqt,Queued'),
        (5, 'Reserve the empty-slot distinction', 'C goes to slot 0. Publishing it leaves cqt = 1, one slot behind cqh = 2. Three commands fill this four-slot ring: publishing a fourth would make the pointers look empty.', 'Slot PA,cqh,cqt,Queued,Full'),
        (8, 'Spend one returned credit', 'Fetching A moves cqh to 3. Software has room for one more command, but its next store goes to the tail at slot 1, not to the slot just read. Publishing D moves cqt to 2 and fills the ring again.', 'Action,Fetched,SW tag,Slot PA,cqh,cqt,Full'),
        (11, 'Follow the head through zero', 'B comes from slot 3, then C and D from slots 0 and 1. Both indices are 2 again. No command remains to fetch; that alone says nothing about outstanding invalidations.', 'Fetched,Slot PA,cqh,cqt,Queued')],
       ('Just after fetching A, which slot can software use for its next command?',
        [('Slot 2', 'A freed space, but the producer must still append at its tail. Slot 2 becomes the reserved gap after D is published.'),
         ('Slot 1', 'The tail is 1. Publishing that slot advances it to 2, exactly one behind the new head of 3.'),
         ('Slot 3', 'The head now points to B in slot 3. It has not been fetched.')], 1),
       ('At base 0x8000 with cqb.LOG2SZ-1 = 2, cqh = 6, cqt = 1 and nothing staged, which slot addresses can software fill before another fetch? What tail publishes that batch, and what does an empty queue later prove?',
        'There are 2³ = 8 slots. Slots 6, 7 and 0 are queued. Leave slot 5 as the gap and store at 0x8010, 0x8020, 0x8030 and 0x8040. Order the stores before publishing cqt = 5. When cqh catches up, all were fetched, not necessarily completed. Use a fence for completion.'),
       command_ring, ('Fetched', 8, 'C'), timing='One ordered store, publication or fetch per position. Slot accesses use prior indices; pointers and counts show the result.')


def selective_invalidation(t):
    # Store only first-stage leaf tags. A global mapping ignores the process tag on lookup.
    cache = {}
    inserted, invalidated = set(), set()
    for i, op in enumerate(t['Event']):
        name, flags = t['Fill ID'][i], t['GAP'][i]
        gscid = int(t['GSCID'][i])
        pscid = int(t['PSCID'][i])
        vpn = int(t['VPN'][i], 16)
        assert 0 <= gscid < 2**16 and 0 <= pscid < 2**20 and 0 <= vpn < 2**26
        removed = set()
        if op == 'Fill':
            assert flags == '_' and name != '_' and name not in inserted and t['Global'][i] in ('0', '1')
            glob = t['Global'][i] == '1'
            for g, p, v, is_global in cache.values():
                assert (g, v) != (gscid, vpn) or not (glob or is_global or p == pscid)
            cache[name] = (gscid, pscid, vpn, glob)
            inserted.add(name)
        else:
            assert op == 'VMA' and name == t['Global'][i] == '_'
            assert len(flags) == 3 and set(flags) <= {'0', '1'}
            gv, av, pscv = map(int, flags)
            assert gv and (av or vpn == 0) and (pscv or pscid == 0)
            for key, (g, p, v, glob) in cache.items():
                if g != gscid or (av and v != vpn):
                    continue
                if pscv and (glob or p != pscid):
                    continue
                removed.add(key)
            for key in removed:
                del cache[key]
            invalidated.update(removed)
        assert not invalidated.intersection(cache) and inserted == set(cache) | invalidated
        assert t['Removed'][i] == (''.join(sorted(removed)) or '_')
        assert t['Resident'][i] == (''.join(sorted(cache)) or '_')
    assert invalidated and cache and all(g != gscid for g, _, _, _ in cache.values())


lesson('iommu/selective-invalidation', 'new', 'IOTINVAL.VMA: select a guest, process and page',
       'Use the three valid bits to predict which first-stage cache entries a command targets, including a global leaf.',
       'RISC-V IOMMU IOATC IOTINVAL.VMA GSCID PSCID GV AV PSCV global leaf invalidation VPN',
       'Initially empty translation cache with room for five Sv39 first-stage 4 KiB leaves under non-Bare second stages. Only required matches are evicted here; hardware may evict more. VMA uses opcode 1, func3 = 0, NL = S = 0; reserved and ignored fields are zero. No concurrent fills or device caches.',
       ('RISC-V IOMMU · IOMMU Page-Table cache invalidation commands · IOTINVAL.VMA operands and operations', CQ + 'iommu-page-table-cache-invalidation-commands'),
       [('Event', 'Fill Fill Fill Fill Fill VMA VMA VMA', 'Install a translation or apply the specified IOTINVAL.VMA command to the resident set.'),
        ('Fill ID', 'A B C D E _ _ _', 'Local name for the installed leaf, not an operand. An x indicates no applicable value or no removal.'),
        ('GSCID', '5 5 5 6 5 5 5 5', 'Guest soft-context ID on a fill or in the command. All three commands target guest 5.'),
        ('PSCID', '7 7 8 7 7 7 7 0', 'Process soft-context ID of the fill or command. Zero is ignored when PSCV is clear.'),
        ('VPN', '12 13 12 12 14 12 0 0', 'Hex IOVA page number on a fill; ADDR[63:12] on a command. Zero is ignored when AV is clear.'),
        ('Global', '0 0 0 0 1 _ _ _', 'First-stage global mapping on fill. E is shared across processes in guest 5.'),
        ('GAP', '_ _ _ _ _ 111 101 100', 'Decoded flags in table order GV, AV, PSCV: select guest, qualify by address, qualify by process. Not contiguous instruction bits.'),
        ('Removed', '_ _ _ _ _ A B CE', 'Leaf labels evicted by this command in the exact-match model.'),
        ('Resident', 'A AB ABC ABCD ABCDE BCDE CDE D', 'Cache inventory after the event, sorted by label.')],
       [(5, 'Build competing tags', 'A, C and D all cover IOVA page 0x12. C differs from A by process, D by guest. B is another page in A’s process. E was filled through process 7 but its global bit makes it shared within guest 5.', 'Fill ID,GSCID,PSCID,VPN,Global,Resident'),
        (6, 'Match all three selectors', '111 requires guest 5, page 0x12 and process 7, excluding globals. Only A qualifies. This synchronizes the targeted first-stage mapping; it is not a command to invalidate the second-stage page table.', 'GAP,GSCID,PSCID,VPN,Removed,Resident'),
        (7, 'Drop the address test', '101 clears AV, so the encoded zero does not mean page zero. Every remaining non-global leaf in guest 5, process 7 is in scope. That removes B but leaves global E even though process 7 filled it.', 'GAP,VPN,PSCID,Removed,Resident'),
        (8, 'Include global mappings', '100 also clears PSCV. Process 8’s C and global E now both match. Guest 6’s D is outside the command’s scope; keeping it is a model choice, not a guaranteed cache hit.', 'GAP,GSCID,PSCID,Removed,Resident')],
       ('With all five leaves present, which entries must a guest-5 VMA with GAP = 110 and VPN = 0x12 invalidate?',
        [('A only', 'That would also require process 7. The final zero clears PSCV, so C qualifies too.'),
         ('A, C and D', 'The shared page number is not sufficient. GV is set and D belongs to guest 6.'),
         ('A and C', 'Both are in guest 5 on page 0x12. PSCV is clear, so process ID does not distinguish them.')], 2),
       ('Immediately after the first VMA, software needs to invalidate the global leaf at 0x14000 in guest 5 without targeting other pages. Which operands work, and what remains here?',
        'Use GV = 1, GSCID = 5, AV = 1, ADDR[63:12] = 0x14 and PSCV = 0 (PSCID zero). E is included only with the process filter off. Starting from BCDE, the exact-match cache keeps BCD.'),
       selective_invalidation, ('Resident', 6, 'CD'), timing='One completed fill or invalidation per position, in the order shown. Inventory is post-event; command fetch latency is omitted.')


def fence_completion(t):
    cq = ('A', 'B', 'F')
    addr_field, data = 0x1800, 0xC0DE
    mem = {0x6000: 0}
    head, waiting, stores = 0, False, 0
    pending, committed = set(), set()
    blocked = False
    for i, event in enumerate(t['Event']):
        ack = t['Ack ID'][i]
        assert (ack != '_') == (event == 'Commit')
        fetched = poll = store = '_'
        if event == 'Fetch':
            assert head < len(cq) and not waiting
            fetched = cq[head]
            if fetched == 'F':
                waiting = True
            else:
                pending.add(fetched)
                head += 1
        elif event == 'Commit':
            assert ack in pending
            pending.remove(ack)
            committed.add(ack)
        elif event == 'Try':
            assert waiting and cq[head] == 'F'
            if pending:
                blocked = True
            else:
                assert committed == set(cq[:head])
                address = addr_field << 2
                assert address in mem and address % 4 == 0
                mem[address] = data
                store = f'{address:X}'
                stores += 1
                waiting = False
                head += 1
        else:
            assert event == 'Poll'
            poll = f'{mem[0x6000]:04X}'
        assert pending.isdisjoint(committed)
        assert pending | committed == set(cq[:head]) - {'F'}
        assert stores == int(head == len(cq))
        state = 'done' if stores else ('wait' if pending else 'ready') if waiting else 'queued'
        assert (t['CQ read'][i], t['cqh'][i]) == (fetched, str(head))
        assert (t['Open'][i], t['Fence'][i]) == (''.join(sorted(pending)) or '_', state)
        assert (t['Store PA'][i], t['Word'][i], t['Poll'][i]) == (store, f'{mem[0x6000]:04X}', poll)
    assert blocked and not pending and not waiting and stores == 1 and head == len(cq)


lesson('iommu/fence', 'new', 'IOFENCE.C: when does the completion word change?',
       'Separate fetching two invalidations from committing them, then correlate fence completion with cqh and a 32-bit memory flag.',
       'RISC-V IOMMU command queue IOFENCE.C completion store ordering AV PR PW cqh polling invalidation',
       'CQ slots 0–2 hold independent invalidations A and B, then fence F; cqh = 0, cqt = 3. F has AV = 1, ADDR[63:2] = 0x1800, DATA = 0xC0DE, PR = PW = WSI = 0. Coherent flag at 0x6000 starts at zero. No errors, other writers or timeouts. A successful Try groups the store and head update.',
       ('RISC-V IOMMU · IOMMU Command-queue Fence commands · IOFENCE.C completion and AV', CQ + 'iommu-command-queue-fence-commands'),
       [('Event', 'Fetch Fetch Fetch Commit Try Poll Commit Try Poll', 'Fetch from CQ, commit an older command, test fence readiness (Try), or read the flag in software (Poll).'),
        ('Ack ID', '_ _ _ B _ _ A _ _', 'Which invalidation finishes on a Commit event. Labels are internal annotations; x marks no event or an empty set.'),
        ('CQ read', 'A B F _ _ _ _ _ _', 'Command fetched from the current head slot.'),
        ('cqh', '1 2 . . . . . 3 .', 'Hardware head index. F holds the head at slot 2 until it completes.'),
        ('Open', 'A AB . A . . _ _ _', 'Fetched invalidations not yet committed. The fence itself is not counted.'),
        ('Fence', 'queued . wait . . . ready done .', 'Model state: in queue, waiting on predecessors, eligible for a completion attempt, or complete.'),
        ('Store PA', '_ _ _ _ _ _ _ 6000 _', 'Hex physical byte address of F’s completion store, only when issued.'),
        ('Word', '0000 . . . . . . C0DE .', 'Contents of the 32-bit flag in hex after each event; leading high zeros omitted.'),
        ('Poll', '_ _ _ _ _ 0000 _ _ C0DE', 'Hex value actually read by the software poller.')],
       [(3, 'Fetch in queue order', 'Reading A and B advances cqh to 2 although both are still open. Fetching F from slot 2 does not release that slot. The completion word is still zero.', 'Event,CQ read,cqh,Open,Fence,Word'),
        (6, 'Let the younger command finish first', 'B commits before A. The first Try still finds A open, so the IOMMU cannot complete F. No store occurs and the software poll reads zero.', 'Ack ID,Open,Fence,Store PA,Poll'),
        (7, 'Distinguish ready from complete', 'A now commits. The open set is empty, but in this implementation a separate completion attempt must run. Neither cqh nor the word has changed yet.', 'Ack ID,Open,Fence,cqh,Word'),
        (9, 'Publish the completion', 'The next Try writes 0xC0DE at 0x1800 × 4 = 0x6000 and moves cqh past F to 3. Both older commands have committed. PR and PW are clear: this is not a promise that device traffic has drained.', 'Fence,cqh,Store PA,Word,Poll')],
       ('If F instead has AV = 0, what can software observe after successful fence completion here?',
        [('cqh = 3, word = 0', 'Passing slot 2 still establishes prior command completion. AV = 0 suppresses the optional store.'),
         ('cqh = 2, word = 0', 'That fits a pending fence, but disabling the store does not pin a completed fence at the head.'),
         ('cqh = 3, word = C0DE', 'The DATA operand is ignored with AV clear. No other writer changes the word.')], 0),
       ('A driver also needs ordering of earlier device writes to main memory. What does setting PW = 1 add, and what if a write has not reached the IOMMU yet?',
        'PW requires earlier writes already processed by the IOMMU to reach a global ordering point before completion. A write still upstream is outside that guarantee. The driver needs the appropriate interconnect-specific synchronization to cover it; polling the word again cannot extend the fence’s scope.'),
       fence_completion, ('cqh', 4, '3'), timing='One fetch, commit, completion attempt or poll per position. State follows the event; these are not fixed hardware cycle counts.')


def interrupt_remap(t):
    pattern, mask, root = 0x240, 0x5, 0x80
    # Stored by physical address, not in order of arriving requests.
    table = {0x80000: 0x311, 0x80010: 0x331, 0x80020: 0x301, 0x80030: 0x321}
    ordinary = {0x242: 0x500}
    selected = set()
    g_accesses = 0
    for i, token in enumerate(t['GPA']):
        addr, data = int(token, 16), int(t['Data in'][i])
        page, offset = divmod(addr, 1 << 12)
        assert addr % 4 == 0 and 0 <= data < 2**32
        hit = (page & ~mask) == (pattern & ~mask)
        index = pte_pa = '_'
        if hit:
            assert offset == 0 and 0 < data < 64
            bits = [b for b in range(mask.bit_length()) if mask & (1 << b)]
            packed = sum(((page >> b) & 1) << k for k, b in enumerate(bits))
            slot = (root << 12) | (packed * 16)
            assert slot % 16 == 0 and slot in table
            selected.add(slot)
            index, pte_pa = str(packed), f'{slot:X}'
            ppn = table[slot]
        else:
            assert page in ordinary
            ppn = ordinary[page]
            g_accesses += 1
        spa = (ppn << 12) | offset
        assert (t['Route'][i], t['Index'][i], t['PTE PA'][i]) == ('Flat' if hit else 'G-stage', index, pte_pa)
        assert (t['PPN'][i], t['Write PA'][i]) == (f'{ppn:X}', f'{spa:X}')
        assert t['Data out'][i] == str(data) and spa % 4096 == offset
    assert selected == set(table) and g_accesses > 0


lesson('iommu/interrupt-remap', 'new', 'RISC-V IOMMU: route an MSI through a Flat table',
       'Pack two nonadjacent guest page bits into an interrupt-file index and distinguish a normal DMA write from an MSI.',
       'AIA IMSIC MSI_FLAT msiptp basic translate interrupt remapping msi_addr_mask extract guest physical page',
       'One device, first stage Bare, Sv39x4 second stage. MSI_FLAT supported, msiptp.MODE = Flat (1), PPN = 0x80. Page pattern 0x240, mask 0x5. Valid basic-translate MSI PTEs (V = 1, C = 0, M = 3, reserved bits zero) map indices 0–3 to hex pages 311, 331, 301, 321. Normal page 242 maps to 500. Aligned 32-bit writes; MSI targets are IMSIC seteipnum_le ports. No MRIF or interrupt servicing.',
       ('RISC-V IOMMU · Process to translate addresses of MSIs · extract, Flat lookup and M = 3', DS + 'MSI_TRANS'),
       [('GPA', '240000 244000 242008 241000 245000', 'Incoming guest physical byte address, hex. The first stage is Bare, so this equals the device address.'),
        ('Data in', '17 45 7 17 26', 'Decimal write value. For an MSI this is an interrupt identity, not a file index.'),
        ('Route', 'Flat Flat G-stage Flat Flat', 'Flat MSI lookup on a page-pattern match, otherwise ordinary second-stage translation.'),
        ('Index', '0 2 _ 1 3', 'Packed page bits [2,0] in that order. An x means the MSI lookup does not apply.'),
        ('PTE PA', '80000 80020 _ 80010 80030', 'Hex physical byte address of the selected 16-byte MSI PTE, not the interrupt destination.'),
        ('PPN', '311 301 500 331 321', 'Hex output page number from the chosen MSI or ordinary leaf.'),
        ('Write PA', '311000 301000 500008 331000 321000', 'Hex system physical address of the outgoing write, retaining the low 12 GPA bits.'),
        ('Data out', '17 45 7 17 26', 'Decimal payload forwarded by the bridge. Basic translation changes the destination, not the identity.')],
       [(1, 'Recognize the virtual file', 'Shift 0x240000 right by 12. Page 0x240 matches the pattern in every bit outside mask 0x5. Bits 2 and 0 are both clear, so entry 0 at 0x80000 sends identity 17 to 0x311000.', 'GPA,Route,Index,PTE PA,Write PA,Data out'),
        (2, 'Pack bits rather than masking alone', 'Page 0x244 differs only in masked bit 2. Pack page bits 2 and 0 as binary 10: the index is 2, not 4. Entry 2 is at 0x80000 OR (2 × 16) = 0x80020. Its page 0x301 receives 45.', 'GPA,Index,PTE PA,PPN,Write PA,Data out'),
        (3, 'Take the ordinary path', 'Page 0x242 differs in bit 1, which is not masked. No MSI PTE is consulted. The ordinary G-stage leaf maps the page to 0x500, so offset 8 yields 0x500008.', 'GPA,Route,Index,PTE PA,Write PA'),
        (5, 'Separate file selection from identity', 'Pages 0x241 and 0x245 pack to indices 1 and 3. Their PTEs choose different files. Identity 17 appears again, now at 0x331000 instead of 0x311000. Delivery to a hart is not shown.', 'GPA,Data in,Index,PPN,Write PA,Data out')],
       ('If the write to 0x244000 carries identity 26 instead of 45, where does it go?',
        [('0x321000', 'That is the target of index 3. Identity 26 did not select it; page 0x245 did.'),
         ('0x301000', 'The GPA still packs to index 2. The same interrupt file receives the new identity, 26.'),
         ('0x80020', 'That address is where the IOMMU reads the PTE. The device write goes to the page named by the entry.')], 1),
       ('Keep the table but change the page mask to 0x6, with pattern 0x240. For a write to 0x242000, what are the index, PTE address and target?',
        'The changed bit 1 is now masked, so the page matches. Pack bits 2 and 1 as binary 01: index 1. The entry at 0x80010 supplies PPN 0x331 and the write goes to 0x331000.'),
       interrupt_remap, ('PTE PA', 1, '80040'), timing='One complete incoming write per position. Read down for its lookup and outgoing write; internal memory transactions are not timed.')


def nested_permissions(t):
    # Page numbers and rights; aliases share storage at the final physical address.
    first = {0x10: (0x30, 'RW'), 0x11: (0x31, 'R'), 0x12: (0x31, 'RW')}
    guest = {0x30: (0x90, 'R'), 0x31: (0x91, 'RW')}
    memory = {0x90008: 0x11, 0x91008: 0x22}
    faults, written, observed = set(), set(), set()
    for i, op in enumerate(t['Op']):
        va, value = int(t['IOVA'][i], 16), t['W data'][i]
        assert op in ('R', 'W') and (value != '_') == (op == 'W') and va % 4 == 0
        page, offset = divmod(va, 4096)
        gpn, rights = first[page]
        gpa = grights = cause = bus = spa = read = '_'
        if op not in rights:
            cause = '15' if op == 'W' else '13'
        else:
            gpa = f'{gpn * 4096 + offset:X}'
            ppn, grights = guest[gpn]
            if op not in grights:
                cause = '23' if op == 'W' else '21'
            else:
                addr = ppn * 4096 + offset
                assert addr in memory
                spa, bus = f'{addr:X}', op
                if op == 'W':
                    word = int(value, 16)
                    assert 0 <= word < 2**32
                    memory[addr] = word
                    written.add(addr)
                else:
                    read = f'{memory[addr]:X}'
                    observed.add(addr)
        if cause != '_':
            faults.add(cause)
            assert spa == bus == read == '_'
        assert (t['First'][i], t['GPA'][i], t['G rights'][i]) == (rights, gpa, grights)
        assert (t['Cause'][i], t['Bus'][i], t['SPA'][i], t['R data'][i]) == (cause, bus, spa, read)
    assert faults == {'15', '23'} and written and observed == set(memory)
    assert memory[0x90008] == 0x11 and written == {0x91008}


lesson('iommu/nested-permissions', 'new', 'RISC-V IOMMU: intersect first-stage and G-stage rights',
       'Distinguish write faults 15 and 23, then use two IOVA aliases to see which write actually reached memory.',
       'nested translation Sv39 Sv39x4 IOVA GPA SPA DMA read write guest page fault cause 15 23 permission alias',
       'Untranslated user DMA, first-stage Sv39 and G-stage Sv39x4, 4 KiB leaves, V = U = A = D = 1, X = 0. Table walks permitted; MSI translation off. Hex first-stage pages 10→30 RW, 11→31 R, 12→31 RW; G-stage 30→90 R, 31→91 RW. Words at 90008 and 91008 start at 11 and 22. No other writers. Aborts shown by cause, not fault-queue timing.',
       ('RISC-V IOMMU · Process to translate an IOVA · first-stage stop, G-stage translation and abort', DS + 'P2IOVA'),
       [('Op', 'R W R W W R R', 'Requested aligned 32-bit data read or write. Each column is a new transaction.'),
        ('IOVA', '10008 10008 11008 11008 12008 11008 10008', 'Hex device byte address. The low 12 bits are the page offset.'),
        ('W data', '_ A1 _ B2 C3 _ _', 'Hex word offered by the device on writes. An x marks a value not applicable or a step not reached.'),
        ('First', 'RW RW R R RW R RW', 'Read/write rights in the first-stage leaf for this IOVA.'),
        ('GPA', '30008 30008 31008 _ 31008 31008 30008', 'Hex guest physical data address after a successful first-stage check.'),
        ('G rights', 'R R RW _ RW RW R', 'Rights of the final G-stage data leaf if reached. Implicit page-table accesses are not drawn.'),
        ('Cause', '_ 23 _ 15 _ _ _', 'Decimal IOMMU fault cause: 15 write page fault, 23 write guest-page fault. An x means no fault.'),
        ('Bus', 'R _ R _ W R R', 'Downstream data transaction issued by the bridge. Neither fault issues a data access.'),
        ('SPA', '90008 _ 91008 _ 91008 91008 90008', 'Hex system physical byte address of the downstream access.'),
        ('R data', '11 _ 22 _ _ C3 11', 'Hex word returned on a successful read. Writes and aborted requests return no read data.')],
       [(2, 'The guest mapping narrows access', 'At 0x10008 the first stage grants RW, but guest page 0x30 grants only R at the G-stage. The read returns 0x11. The write of 0xA1 reaches the G-stage check and stops with cause 23; no data write issues.', 'Op,First,GPA,G rights,Cause,Bus,R data'),
        (4, 'Stop before the final G-stage lookup', 'Reading 0x11008 reaches 0x91008 and returns 0x22. Writing through the same IOVA fails at the read-only first leaf, cause 15. The more permissive second leaf cannot grant the missing right.', 'IOVA,First,GPA,G rights,Cause,SPA,R data'),
        (5, 'Write through a different alias', 'IOVA 0x12008 also names GPA 0x31008, but this first leaf grants RW. So does the G-stage. Only this write reaches 0x91008 and replaces 0x22 with 0xC3.', 'IOVA,W data,First,GPA,G rights,Bus,SPA'),
        (7, 'Read back both locations', 'The read-only alias 0x11008 can observe 0xC3 because it shares the physical word; read-only does not mean immutable. The last read still returns 0x11 from 0x90008, where the G-stage blocked 0xA1.', 'IOVA,Bus,SPA,R data')],
       ('If G-stage page 0x31 were read-only from the start, what would the write through 0x12008 and the next read through 0x11008 produce?',
        [('Cause 15, then 0x22', 'The old word survives, but first-stage page 0x12 still grants writes. The denial comes from the G-stage.'),
         ('Success, then 0xC3', 'First-stage RW is insufficient. The shared guest page must also allow the write.'),
         ('Cause 23, then 0x22', 'The G-stage rejects 0xC3. Both aliases can still read the unchanged word.')], 2),
       ('With the original mappings, suppose first-stage page 0x11 instead starts RW. What would a read via 0x12008 immediately after the B2 write see, and what would the later read via 0x11008 see?',
        'Both leaves on the B2 path now permit writing, so 0x91008 becomes 0xB2. The extra read through page 0x12 sees B2. Its subsequent C3 write overwrites that same word, so the later page-0x11 read sees C3.'),
       nested_permissions, ('R data', 5, '22'), timing='One serialized DMA request per position, from permission checks through abort or memory completion. Later reads see earlier successful writes.')
