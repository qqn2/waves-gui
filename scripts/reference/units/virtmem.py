"""Decoded transactions and local policy models. Supporting source notes: proof/virtmem.md."""
from kit import lesson

SPEC = 'https://docs.riscv.org/reference/iommu/v20260222/'
QUEUES = SPEC + 'iommu_in_memory_queues.html#'
DATA = SPEC + 'iommu_data_structures.html#'
PAGE = 4096


def _observe(t, i, **fields):
    for lane, value in fields.items():
        assert t[lane][i] == str(value), (i, lane, value, t[lane][i])


def _range(t):
    # Warm read grants, then the current first-stage map after host-side maintenance.
    before = {p: p + 0x60 for p in range(0x3F, 0x45)}
    atc = {p: frame for p, frame in before.items() if p != 0x41}
    table = {p: p + (0x80 if p in (0x41, 0x42) else 0x60) for p in range(0x3F, 0x45)}
    phase, miss = 'idle', None
    lo = span = None
    for i, event in enumerate(t['Event']):
        va, last = t['IOVA'][i], t['Through'][i]
        assert (va != '_') == (event in ('Cover', 'Probe'))
        assert (last != '_') == (event == 'Cover')
        spa = fill = base = pages = '_'
        if event == 'Cover':
            assert phase == 'idle' and 0 <= int(va, 16) <= int(last, 16)
            changed = [p for p in table if before[p] != table[p]]
            assert changed and int(va, 16) == min(changed) * PAGE
            assert int(last, 16) == (max(changed) + 1) * PAGE - 1
            first, final = int(va, 16) // PAGE, int(last, 16) // PAGE
            span = 1 << (first ^ final).bit_length()
            lo = first & -span
            assert lo <= first <= final < lo + span and lo % span == 0
            phase, result = 'planned', 'Plan'
        elif event == 'Send':
            assert phase == 'planned'
            phase, result = 'pending', 'Sent'
        elif event == 'Drop':
            assert phase == 'pending'
            victims = {p for p in atc if lo <= p < lo + span}
            for p in victims:
                del atc[p]
            phase, result = 'purged', f'Drop{len(victims)}'
        elif event == 'Ack':
            assert phase == 'purged' and all(not lo <= p < lo + span for p in atc)
            phase, result = 'done', 'Done'
        elif event == 'Probe':
            assert phase == 'done' and miss is None
            p, off = divmod(int(va, 16), PAGE)
            assert p in table
            if p in atc:
                assert atc[p] == table[p]
                result, spa = 'Hit', f'{atc[p] * PAGE + off:X}'
            else:
                result, miss = 'Miss', p
        else:
            assert event == 'ATS' and phase == 'done' and miss is not None
            atc[miss] = table[miss]
            result, fill, miss = 'Fill', f'{atc[miss]:X}', None
        if event in ('Cover', 'Send', 'Drop', 'Ack'):
            base, pages = f'{lo * PAGE:X}', span
        mask = sum(1 << (p - 0x3F) for p in atc)
        _observe(t, i, Base=base, Pages=pages, DevATC=f'{mask:06b}', Result=result, FillPPN=fill, SPA=spa)
    assert phase == 'done' and miss is None and atc.items() <= table.items()


lesson('iommu/ats-range', 'new', 'ATS: fit two changed pages into one aligned invalidation',
       'Choose the smallest single range, count the device cache entries it actually removes and distinguish a refill from a changed mapping.',
       'PCIe ATS.INVAL DevATC ATC address translation cache aligned range over-invalidation IOVA VPN T2GPA',
       'One ATS function, no PASID, 4 KiB read grants, T2GPA=0. Hex VPNs 3F–44 originally map to system PPNs 9F–A4 in order; only 41 is cold. Pages 41 and 42 now map to C1 and C2. DMA is drained and the RISC-V IOMMU cache synchronized before this trace. Use one aligned power-of-two request, exact device eviction and no other traffic. Addresses are hex; x means absent.',
       ('RISC-V IOMMU · IOMMU PCIe ATS commands, ATS.INVAL and Invalidation Completion', QUEUES + 'iommu-pcie-ats-commands'),
       [('Event', 'Cover Send Drop Ack Probe Probe Probe ATS Probe Probe ATS Probe', 'Plan a range, send the invalidation, purge device entries and receive completion. Probe is a local lookup; ATS summarizes a successful translation exchange.'),
        ('IOVA', '41000 _ _ _ 3F008 44010 40004 _ 40004 4202C _ 4202C', 'First changed I/O virtual byte on Cover, or the byte address used for a probe.'),
        ('Through', '42FFF _ _ _ _ _ _ _ _ _ _ _', 'Inclusive last changed virtual byte, not a physical limit.'),
        ('Base', '40000 . . . _ _ _ _ _ _ _ _', 'Decoded aligned virtual byte base retained in the operation record through Ack, not the raw ATS payload.'),
        ('Pages', '4 . . . _ _ _ _ _ _ _ _', 'Number of 4 KiB pages in that record, including pages without a cached grant.'),
        ('DevATC', '111011 . 100001 . . . . 100011 . . 101011 .', 'Device address translation cache valid bits after each action. Left to right: VPN 44, 43, 42, 41, 40, 3F.'),
        ('Result', 'Plan Sent Drop3 Done Hit Hit Miss Fill Hit Miss Fill Hit', 'Local outcome; Drop counts removed entries. Done records a valid device completion, not a host fence.'),
        ('FillPPN', '_ _ _ _ _ _ _ A0 _ _ C2 _', 'System physical page number learned by the device on a successful ATS refill.'),
        ('SPA', '_ _ _ _ 9F008 A4010 _ _ A0004 _ _ C202C', 'System physical byte address computed on a hit. No memory read or returned data is shown.')],
       [(1, 'Find the common aligned block', 'The aligned pairs are 40–41 and 42–43. The changed pages straddle that boundary. The smallest single aligned block is four pages: 40000 through 43FFF. The operation covers 40 and 43 too.', 'IOVA,Through,Base,Pages'),
        (4, 'Count entries, not pages', 'Sending the request leaves 111011 intact. Drop removes 40, 42 and 43; 41 was already absent. Only after the purge does Ack close this device operation. The two outside bits remain set.', 'Event,Pages,DevATC,Result'),
        (6, 'Test both boundaries', 'Probes on 3F and 44 still hit. The second uses frame base A4000 plus offset 010, giving A4010. Retaining these neighbors is a choice of this cache, not a guarantee of minimum eviction.', 'IOVA,DevATC,Result,SPA'),
        (9, 'Refill an unchanged page', '40004 misses even though its mapping never changed. ATS restores PPN A0; the repeat probe combines it with offset 004. A miss alone cannot tell you whether software moved the page.', 'IOVA,Result,FillPPN,SPA'),
        (12, 'Refill a changed page', '4202C also misses. This time the grant supplies C2 rather than the former A2. The final hit yields C202C; the cache has not speculatively filled either 41 or 43.', 'IOVA,DevATC,FillPPN,SPA')],
       ('If only pages 42 and 43 changed, what smallest single request would cover them?',
        [('Two pages at 42000', '42 is even, so the aligned pair covers 42000 through 43FFF.'), ('Four pages at 40000', 'That covers both, but an aligned pair now suffices.'), ('One page at 42000', 'A single 4 KiB page ends at 42FFF, short of 43.')], 0),
       ('Starting from the original warm bits, what survives a single smallest request covering VPNs 3F and 40?', '3F XOR 40 is 7F: seven low page bits differ in the covering prefix calculation. The block spans 128 pages from 00 through 7F, so all five warm entries go. Two separate single-page requests would leave three warm.'),
       _range, ('DevATC', 2, '110011'), timing='One planning, device or lookup event per position. State follows the event; ATS folds request and reply together. No packet or clock timing.')


def _window(t):
    jobs = {'05': (0x20, 2), '06': (0x34, 1), '07': (0x45, 1), '08': (0x60, 3)}
    fifo, sent, received, retired = [], {}, set(), set()
    active = None
    for i, (arrival, reply) in enumerate(zip(t['Arrive'], t['Reply'])):
        if reply != '_':
            assert reply in sent and sent[reply] == jobs[reply][1] and reply != active
            retired.add(reply)
            del sent[reply]
        if arrival != '_':
            assert arrival in jobs and arrival not in received
            received.add(arrival)
            fifo.append(arrival)
        prg = vpn = last = '_'
        decision = 'Idle'
        if active is not None:
            decision = 'More'
        elif fifo:
            need = jobs[fifo[0]][1]
            if len(sent) == 2:
                decision = 'NoSlot'
            elif need > 4 - sum(jobs[g][1] for g in sent):
                decision = 'NoPages'
            else:
                active = fifo.pop(0)
                sent[active] = 0
                decision = 'Open'
        if active is not None:
            prg = active
            start, count = jobs[prg]
            vpn = f'{start + sent[prg]:X}'
            sent[prg] += 1
            assert sent[prg] <= count
            last = int(sent[prg] == count)
            if last:
                active = None
        held = sum(jobs[g][1] for g in sent)
        outstanding = sum(sent.values())
        assert len(sent) <= 2 and 0 <= outstanding <= held <= 4
        assert len(received) == len(fifo) + len(sent) + len(retired)
        _observe(t, i, Decision=decision, PRG=prg, VPN=vpn, Last=last, Queued=len(fifo),
                 FreeG=2-len(sent), FreeP=4-held, Sent=outstanding)
    assert not fifo and not sent and active is None and retired == jobs.keys()


lesson('iommu/pri-window', 'new', 'PCIe PRI: budget group slots and page requests separately',
       'Predict when the head group can start and how many reservations a matching group response releases.',
       'PRI PRG Page Request Interface Last Request in PRG credit allocation window ATS.PRGR backpressure page request queue',
       'One ATS/PRI function, no PASID, read requests, ample host queue and allocation for at least four requests. Local FIFO policy: two group slots and four page reservations, held for whole groups until Success. Jobs as group:first 4 KiB virtual page × count are 05:20×2, 06:34×1, 07:45×1 and 08:60×3. IDs and pages are hex. These are private limits, not link credits or mandated PRI sizing. x means no event or field.',
       ('RISC-V IOMMU · Page-Request-Queue, Last Request in PRG and response rules', QUEUES + 'PRQ'),
       [('Arrive', '05 06 07 08 _ _ _ _ _ _', 'New local job by group index. Arrival queues work; it does not send a Page Request.'),
        ('Reply', '_ _ _ _ 06 07 05 _ _ 08', 'Received successful Page Request Group Response by index, retiring all requests of that closed group.'),
        ('Decision', 'Open More Open NoSlot Open NoPages Open More More Idle', 'Scheduler opens a group, continues it, waits for a group slot or enough page reservations, or has no job.'),
        ('PRG', '05 05 06 _ 07 _ 08 08 08 _', 'Page Request Group index of the one message sent this turn.'),
        ('VPN', '20 21 34 _ 45 _ 60 61 62 _', 'Virtual page requested for read service, not a physical frame.'),
        ('Last', '0 1 1 _ 1 _ 0 0 1 _', 'Last Request in PRG bit. A 1 closes this read group for a response but does not free it.'),
        ('Queued', '=0 1 . 2 1 . 0 . . .', 'Jobs still waiting for admission after arbitration, excluding open groups.'),
        ('FreeG', '=1 . 0 . . 1 . . . 2', 'Unused local group slots after the decision, initially two.'),
        ('FreeP', '=2 . 1 . . 2 1 . . 4', 'Unused local page reservations, initially four. Unsent pages of an open group already occupy space.'),
        ('Sent', '=1 2 3 . . 2 1 2 3 0', 'Page Requests actually issued whose group has not yet received a response, initially zero.')],
       [(2, 'Reserve both pages before sending one', 'Opening 05 consumes one group slot and two page reservations. Only page 20 has gone out. Sending 21 with Last=1 increases Sent to two without spending or returning another reservation.', 'Arrive,PRG,VPN,Last,FreeP,Sent'),
        (4, 'Stop at the group limit', '06 sends its only page, 34. At position 3, job 07 needs just one page and FreeP is one, but both group slots are occupied. 08 waits behind it; neither sends a message.', 'Decision,PRG,Queued,FreeG,FreeP'),
        (6, 'A slot is not a page budget', 'The reply for 06 lets 07 send 45 immediately. Its reply then leaves one slot and two pages free. Group 08 needs three pages together, so the scheduler waits even though a group index could be tracked.', 'Reply,Decision,VPN,FreeG,FreeP'),
        (9, 'Return two and reserve three', 'Reply 05 returns both reservations, taking the free count from two to four before admission. Opening 08 leaves one free. Sent climbs from one to three as 60, 61 and 62 leave; only 62 has Last set.', 'Reply,PRG,VPN,Last,FreeP,Sent'),
        (10, 'Retire by group', 'One reply for 08 removes all three outstanding requests. Both group slots and all four page reservations are available again. No reply carried a physical address.', 'Reply,FreeG,FreeP,Sent')],
       ('Immediately after sending page 61, how many reservations does 08 hold and how many messages has it sent?',
        [('Two held, two sent', 'The reservation for 62 was taken at admission, not at issue.'), ('Three held, three sent', 'Page 62 has a reservation but is still waiting its turn.'), ('Three held, two sent', 'Pages 60 and 61 are out; one reserved request remains to send.')], 2),
       ('Instead let 05 reply at position 4 and 07 at position 5, leaving 06 outstanding. When can 08 start?', 'At position 4, returning two and spending one on 07 leaves two free pages. Reply 07 at position 5 makes three free, enough to send 60 immediately. Group 06 and group 08 then hold all four reservations.'),
       _window, ('FreeP', 5, '3'), timing='One local arbitration turn per position: retire the reply, enqueue the arrival, then send at most one request. Counts are post-turn, not PCIe cycle timing.')


def _pager(t):
    # Separate address spaces name the same backing object and page index.
    regions = {('A', 0x23): ('file', 3), ('B', 0x71): ('file', 3)}
    jobs, waiting, loading, resident, leaves, retryable = {}, [], set(), {}, {}, set()
    fetches, done = 0, set()
    for i, event in enumerate(t['Event']):
        src, addr, group = (t[k][i] for k in ('Source', 'JobVA', 'Index'))
        assert (src != '_') == (event in ('Arrive', 'Retry'))
        assert (addr != '_') == (group != '_') == (event == 'Arrive')
        fetch, success, spa = 0, '_', '_'
        if event == 'Arrive':
            page, offset = divmod(int(addr, 16), PAGE)
            key = src, page
            assert key in regions and src not in jobs and offset % 4 == 0
            backing = regions[key]
            jobs[src] = key, offset, group, backing
            waiting.append(src)
            if backing not in loading and backing not in resident:
                assert not loading
                loading.add(backing)
                fetches += 1
                fetch = 1
        elif event == 'Filled':
            assert len(loading) == 1 and not resident
            resident[loading.pop()] = 0xD8
        elif event in ('Map', 'Reply'):
            assert waiting
            who = waiting[0]
            key, _, group, backing = jobs[who]
            assert backing in resident and regions[key] == backing
            if event == 'Map':
                assert key not in leaves
                leaves[key] = resident[backing]
            else:
                assert leaves.get(key) == resident[backing] and (who, group) not in retryable
                waiting.pop(0)
                retryable.add((who, group))
                success = f'{who}:{group}'
        else:
            assert event == 'Retry' and src in jobs and src not in done
            key, offset, group, backing = jobs[src]
            assert (src, group) in retryable and leaves[key] == resident[backing]
            retryable.remove((src, group))
            spa = f'{leaves[key] * PAGE + offset:X}'
            done.add(src)
        state = 'Busy' if loading else f'{next(iter(resident.values())):X}'
        mapped = ''.join(sorted(device for device, _ in leaves)) or 'none'
        _observe(t, i, Fetch=fetch, Frame=state, Wait=''.join(waiting) or 'none', Mapped=mapped,
                 Success=success, SPA=spa)
    assert not waiting and not loading and not retryable and fetches == len(resident) == 1
    assert done == {dev for dev, _ in regions} and leaves.keys() == regions.keys()


lesson('iommu/demand-page', 'new', 'Demand paging: one page-in, two device mappings',
       'Merge two authorized misses by backing page, then decide when each requester can retry its own translation.',
       'IOMMU PRI shared file page residency demand paging arbitration coalesce ATS PRG read fault page-in',
       'ATS/PRI functions A (RID 0100) and B (0200), no PASID, separate Sv39 roots, G-stage Bare, T2GPA=0. Both lack read grants. A:23 and B:71 are authorized read-only aliases of file page 3. One FIFO pager fetches that absent 4 KiB page into system frame D8, then publishes each initially invalid leaf coherently. This sharing and service order are OS policy. Hex values; x means absent.',
       ('RISC-V IOMMU · PCIe ATS Page Request handling and software group response', DATA + 'ATS_PRI'),
       [('Event', 'Arrive Arrive Filled Map Reply Retry Map Reply Retry', 'A single-page PRI group reaches software, storage completes, the FIFO head gets a mapping then Success, or a device retries ATS.'),
        ('Source', 'A B _ _ _ A _ _ B', 'Origin of the incoming request or translation retry. Host actions select the queue head internally.'),
        ('JobVA', '23024 7108C _ _ _ _ _ _ _', 'Device-side byte address saved for the original word. Only the virtual page, not this offset, is in the Page Request.'),
        ('Index', '05 05 _ _ _ _ _ _ _', 'Group index on arrival. Both requests set Read and Last; requester identity distinguishes their equal indices.'),
        ('Fetch', '1 0 0 0 0 0 0 0 0', 'One starts a backing-store read. Joining an in-progress read does not start another.'),
        ('Frame', 'Busy . D8 . . . . . .', 'Backing page state: fetch in progress, then resident system physical page number. Not a device grant.'),
        ('Wait', 'A AB . . B . . none .', 'FIFO of requesters awaiting a group response, oldest first. Initially empty.'),
        ('Mapped', 'none . . A . . AB . .', 'Address spaces with a visible user-readable leaf for this backing page. Initially neither has one.'),
        ('Success', '_ _ _ _ A:05 _ _ B:05 _', 'Delivered PRI Success identified by requester and group. No frame is in the response.'),
        ('SPA', '_ _ _ _ _ D8024 _ _ D808C', 'Prospective system physical word address after an independent successful ATS retry and local offset addition; no data transfer.')],
       [(2, 'Match the file page, not the address', 'A needs page 23 and B needs 71. The pager checks each region and finds the same file and page index. B joins A behind one fetch. Group 05 is not the merge key and still needs a separate reply per requester.', 'Source,JobVA,Index,Fetch,Wait'),
        (3, 'Residence is not permission', 'Storage has filled D8, but neither address space has a valid leaf yet. Both waiters remain queued and neither has received Success.', 'Frame,Mapped,Wait,Success'),
        (6, 'Give A the first mapping', 'Map publishes A’s 23 → D8 leaf. Reply removes only A:05. A retries ATS and adds offset 024 to D8000 while B still has no mapping. The reply itself was not a translation.', 'Mapped,Success,Wait,Source,SPA'),
        (9, 'Reuse the frame, not the grant', 'B needs its own 71 → D8 leaf and B:05 response. Its independent retry keeps offset 08C, giving D808C. Two translations share one resident frame without a second storage read.', 'Fetch,Frame,Mapped,Success,SPA')],
       ('Just after A retries, which operation can the pager perform for B without another storage read?',
        [('Reuse A’s group response', 'A:05 retires only A’s group, even though the numerical index matches.'), ('Publish B’s 71 → D8 leaf', 'B is authorized and the file page is resident. Its own mapping can now precede B:05.'), ('Copy A’s offset 024', 'The shared object identifies a page; B’s job still names byte 08C within it.')], 1),
       ('If B arrived first requesting word 71FFC and A joined before the fetch completed, what addresses would the FIFO serve in order?', 'B maps first and computes D8000 + FFC = D8FFC, the last aligned word in the frame. A then computes D8024. Reversing arrival order changes the first reply but still requires one fetch and two mappings.'),
       _pager, ('Success', 4, 'B:05'), timing='Each position is a completed pager action or a device event. Map includes publication; Retry folds ATS request, grant and address calculation together. State is post-event.')


def _ports(t):
    memory = {0xA020: 0xA1}
    table = {0x3: 0xA, 0x5: 0x5}
    written, seen_elsewhere = {}, set()
    for i, (port, op, va, data) in enumerate(zip(t['Engine'], t['Op'], t['IOVA'], t['Wdata'])):
        addr = int(va, 16)
        assert 0 <= addr < 2**38 and addr % 4 == 0
        if port == 'Bare':
            path, ppn, pa = 'Direct', '_', addr
        else:
            assert port == '1LVL'
            vpn, offset = divmod(addr, PAGE)
            assert vpn in table
            ppn, pa = f'{table[vpn]:X}', table[vpn] * PAGE + offset
            path = 'Identity' if addr == pa else 'Remap'
        read = '_'
        if op == 'W':
            assert data != '_' and 0 <= int(data, 16) < 2**32
            memory[pa] = int(data, 16)
            written[pa] = port
        else:
            assert op == 'R' and data == '_'
            read = f'{memory.get(pa, 0):X}'
            if pa in written and written[pa] != port:
                seen_elsewhere.add(pa)
        _observe(t, i, Path=path, LeafPPN=ppn, SPA=f'{pa:X}', Rdata=read)
    assert seen_elsewhere and all(a in memory for a in written)
    assert {a for a in written if written[a] == '1LVL'} == seen_elsewhere


lesson('iommu/bare', 'new', 'RISC-V IOMMU: Bare bypass versus an identity mapping',
       'Trace two DMA paths into shared RAM and use the physical word, not the input address, to predict readback.',
       'ddtp.iommu_mode Bare 1LVL Sv39 translated address bypass identity alias DMA IOVA SPA Untranslated',
       'Two independent RISC-V IOMMUs have fixed global modes, Bare and 1LVL. Both receive ordinary Untranslated word requests without PASID, ATS or MSI. 1LVL uses a valid device context, PDTV=0, Sv39 user R/W leaves 3 → A and 5 → 5, G-stage Bare. Shared RAM initially holds A1 at A020 and zero elsewhere. Byte addresses and 32-bit data are hex without leading zeros; x means absent.',
       ('RISC-V IOMMU · Process to translate an IOVA, steps 1–2 and 5–20', DATA + 'P2IOVA'),
       [('Engine', 'Bare 1LVL . Bare . 1LVL Bare 1LVL', 'Which fixed engine receives the access, not a runtime register write. 1LVL counts directory levels, not page-table levels.'),
        ('Op', 'W R W R R W R R', 'Successful aligned 32-bit write or read at this position.'),
        ('IOVA', '3020 3020 3020 3020 A020 5008 5008 3020', 'Input byte address supplied by the device. Both paths start with the Untranslated request type.'),
        ('Wdata', '31 _ C7 _ _ 6E _ _', 'Value written to shared RAM on W.'),
        ('Path', 'Direct Remap Remap Direct Direct Identity Direct Remap', 'Direct skips the directory; Remap and Identity both use the Sv39 mapping, differing in whether the number changes.'),
        ('LeafPPN', '_ A A _ _ 5 _ A', 'Physical page number selected by the first-stage mapping, absent for global bypass. Not a count of table reads.'),
        ('SPA', '3020 A020 A020 3020 A020 5008 5008 A020', 'Final system physical byte address and key into shared RAM.'),
        ('Rdata', '_ A1 _ 31 C7 _ 6E C7', 'Value observed by this read after all preceding writes to the same physical word.')],
       [(2, 'Same input, different words', 'Bare forwards 3020 unchanged and writes 31 there. The other engine uses page 3 → A and offset 020, so it reads the original A1 at A020. Global Bare is not Off, which disallows inbound transactions.', 'Engine,IOVA,Wdata,LeafPPN,SPA,Rdata'),
        (5, 'Find the alias through bypass', 'The 1LVL write puts C7 at A020. A Bare read at 3020 still sees 31. Changing only that Bare address to A020 reaches the same physical word as the mapped write and returns C7.', 'Engine,Op,IOVA,SPA,Rdata'),
        (7, 'Equal addresses need not mean bypass', 'The 1LVL write uses the valid 5 → 5 leaf, including its write permission. Bare reads the same 5008 directly and sees 6E. Address equality does not establish whether a leaf participated.', 'Engine,Path,LeafPPN,SPA,Rdata'),
        (8, 'Return to the remapped page', 'The final read of 3020 through 1LVL resolves to A020 again. Neither access at 5008 changed that word, so the read returns C7.', 'IOVA,LeafPPN,SPA,Rdata')],
       ('After the trace, a Bare write puts 99 at 3020. What does a 1LVL read of 3020 return?',
        [('99', 'The new write changed physical 3020, not the mapped target.'), ('31', 'That was the earlier value at physical 3020; the mapped read never targeted it.'), ('C7', 'Page 3 still selects frame A. The last write at A020 was C7.')], 2),
       ('Which input should Bare use to observe a new 1LVL write of 4D at 3FFC, and what would Bare read at 3FFC instead?', 'Use AFFC: frame A plus offset FFC. Bare 3FFC selects a distinct, untouched word, which still contains zero.'),
       _ports, ('Rdata', 4, '31'), timing='One complete access per position, serialized across both ports. Writes are visible to the next access. This is a RAM model, not PCIe ordering or walk latency.')


def _contexts(t):
    ddt = {'12': 2, '19': 5}
    cache, paused, invalidated = {}, set(), set()
    for i, (event, did, new) in enumerate(zip(t['Event'], t['DID'], t['NewID'])):
        assert (new != '_') == (event == 'Store')
        assert did == '_' if event == 'Fence' else did in ddt
        lookup = tag = '_'
        if event == 'Read':
            assert did not in paused
            lookup = 'Hit' if did in cache else 'Miss'
            if did not in cache:
                cache[did] = ddt[did]
            tag = cache[did]
            assert tag == ddt[did]
        elif event == 'Store':
            assert did not in paused and 0 <= int(new) < 16
            paused.add(did)
            ddt[did] = int(new)
        elif event == 'DirInv':
            assert did in paused and did not in invalidated
            cache.pop(did, None)
            invalidated.add(did)
        else:
            assert event == 'Fence' and invalidated and invalidated == paused
            paused.clear()
            invalidated.clear()
        _observe(t, i, Mem12=ddt['12'], DC12=cache.get('12', '_'), DC19=cache.get('19', '_'),
                 Ready12=int('12' not in paused), Lookup=lookup, RCID=tag)
    assert cache == ddt and not paused and not invalidated


lesson('iommu/context-cache', 'new', 'IODIR.INVAL_DDT: refresh a cached device QoS tag',
       'Follow a Resource Control ID from the device directory into a cached context and distinguish invalidation from refill.',
       'RISC-V IOMMU DDT device directory cache DC IODIR.INVAL_DDT DV DID QOSID RCID ta IOTINVAL IOFENCE.C',
       'RV64, QOSID enabled with four RCID bits, 1LVL directory. Valid contexts for hex DIDs 12 and 19 initially carry decimal RCIDs 2 and 5. Both translation stages are Bare, PDTV=0, no ATS or MSI. Every Untranslated read targets byte 6020 hex unchanged. Two initially empty context slots, no prefetch or incidental eviction. Only ta.RCID changes; x means uncached or not applicable.',
       ('RISC-V IOMMU · IOMMU directory cache invalidation commands, IODIR.INVAL_DDT with DV=1', QUEUES + 'iommu-directory-cache-invalidation-commands'),
       [('Event', 'Read Read Read Store DirInv Fence Read Read Read', 'Device read, ordered context update, execution of targeted directory invalidation, or observed successful IOFENCE.C completion.'),
        ('DID', '12 19 12 12 12 _ 19 12 12', 'Device ID for each read, context store or DV=1 command. The fence itself has no DID.'),
        ('NewID', '_ _ _ 9 _ _ _ _ _', 'Replacement RCID within a single aligned 64-bit store preserving all other translation attributes.'),
        ('Mem12', '=2 . . 9 . . . . .', 'RCID in device 12’s memory-resident directory leaf after the event.'),
        ('DC12', '2 . . . _ _ _ 9 .', 'RCID in the cached device context for 12, not a cached page translation.'),
        ('DC19', '_ 5 . . . . . . .', 'Cached RCID for device 19, unaffected by this model’s precise eviction.'),
        ('Ready12', '1 1 1 0 0 1 1 1 1', 'Local admission policy: pause and drain 12 before the store, resume only after the fence succeeds.'),
        ('Lookup', 'Miss Miss Hit _ _ _ Hit Miss Hit', 'Directory cache status before each device read. A miss fetches the current valid leaf in the same position.'),
        ('RCID', '2 5 2 _ _ _ 5 9 9', 'Resource Control ID supplied to the I/O bridge for device traffic, not the tag on an IOMMU directory fetch.')],
       [(3, 'Warm two independent contexts', 'The first reads of 12 and 19 miss and fill tags 2 and 5. Reading 12 again hits tag 2. The directory still matters with both page-translation stages Bare: global mode is 1LVL.', 'DID,Lookup,DC12,DC19,RCID'),
        (4, 'Change memory without changing the cache', 'Software pauses 12, drains it and makes the atomic attribute store globally visible. Mem12 changes to 9 but DC12 still holds 2 in this implementation. Software cannot rely on either value before synchronization.', 'NewID,Mem12,DC12,Ready12'),
        (6, 'Evict the leaf, then release the pause', 'IODIR.INVAL_DDT with DV=1 and DID=12 removes the cached leaf, not the memory entry. IOTINVAL does not invalidate directory caches. The observed fence completion lets software resume; it has not fetched tag 9.', 'Event,DID,DC12,Mem12,Ready12'),
        (9, 'Observe the first use of the new tag', '19 still hits 5. The first resumed read from 12 misses, fetches the updated context and carries 9; the next hits 9. The tag changed even though every read kept the same physical address.', 'DID,Lookup,DC12,DC19,RCID')],
       ('Immediately after Fence, where is the new tag for device 12 in this model?',
        [('Only in the memory leaf', 'Invalidation removed the cached copy; there is no prefetch on fence completion.'), ('In both memory and DC12', 'The first resumed read, not the fence, refills the slot.'), ('In device 19’s slot', 'DID selects a context, not an alternate location for the updated tag.')], 0),
       ('With a global IODIR.INVAL_DDT (DV=0) instead, how would the three reads after Fence change?', 'Both slots would be empty. The lookups become miss, miss, hit, fetching 19 then 12. The tags remain 5, 9, 9 because the command changes cache residency, not the directory contents.'),
       _contexts, ('Lookup', 7, 'Hit'), timing='Each position completes one device lookup or maintenance action. Lookup describes entry state on arrival; memory, cached tags and readiness show the result.')
