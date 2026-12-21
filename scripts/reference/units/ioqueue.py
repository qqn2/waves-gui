"""RISC-V IOMMU v1.0.1, revised 2026-02-22. All traces are decoded events."""
from kit import lesson

SPEC = 'https://docs.riscv.org/reference/iommu/v20260222/'
STRUCT = SPEC + 'iommu_data_structures.html#'
PRIV = 'https://docs.riscv.org/reference/isa/v20260120/priv/supervisor.html#'


def hx(n):
    return format(n, 'X')


def observe(t, i, fields):
    # All unassigned output fields must be inactive, including between reads.
    for lane, value in fields.items():
        assert t[lane][i] == str(value), (lane, i, value)


def device_directory(t):
    # Physical address -> (V, next PPN) or (V, PDTV, iosatp.PPN).
    links = {0x10808: (1, 0x24), 0x10810: (1, 0x39)}
    contexts = {0x24FE0: (1, 0, 0x60), 0x39000: (1, 0, 0x76)}
    root = 0x10
    phase, finished = 'Accept', 0
    for i, incoming in enumerate(t['DID']):
        fields = {'Action': phase, 'Table': '_', 'Read PA': '_', 'Bytes': '_',
                  'Next PPN': '_', 'S1 root': '_'}
        if phase == 'Accept':
            did = int(incoming, 16)
            assert 0 <= did < (1 << 16)  # 2LVL with base-format DCs
            upper, lower = divmod(did, 128)
            table, phase = root, 'Link'
        else:
            assert incoming == '_'
            nonleaf = phase == 'Link'
            stride, idx = (8, upper) if nonleaf else (32, lower)
            addr = (table << 12) + stride * idx
            assert addr % stride == 0 and (addr + stride - 1) >> 12 == table
            fields.update({'Table': hx(table), 'Read PA': hx(addr), 'Bytes': stride})
            if nonleaf:
                assert addr in links
                valid, table = links[addr]
                assert valid
                fields['Next PPN'] = hx(table)
                phase = 'DC'
            else:
                assert addr in contexts
                valid, pdtv, s1 = contexts[addr]
                assert valid and not pdtv
                fields['S1 root'] = hx(s1)
                phase = 'Accept'
                finished += 1
        fields.update({'DDI1': hx(upper), 'DDI0': f'{lower:02X}'})
        observe(t, i, fields)
    assert phase == 'Accept' and finished == 2


lesson('iommu/device-directory', 'new', 'IOMMU: follow a device-directory pointer',
       'Find two adjacent device IDs on different directory pages. Decide where the 8-byte links end and the 32-byte contexts begin.',
       'RISC-V DDT ddtp 2LVL DDI DC base format device ID MSI_FLAT directory stride PPN',
       'RISC-V IOMMU v1.0.1, 2LVL, ddtp.PPN=10, MSI_FLAT=0. Two uncached lookups. Links at 10808 and 10810 name pages 24 and 39. Valid base-format device contexts at 24FE0 and 39000 have PDTV=0 and Sv39 roots 60 and 76. Hex except byte counts; x means inactive.',
       ('RISC-V IOMMU v1.0.1 · Process to locate the Device-context; DDI split in Process to translate an IOVA', STRUCT + 'GET_DC'),
       [('Action', 'Accept Link DC Accept Link DC', 'Accept a device ID, read a non-leaf entry, then fetch the device context (DC).'),
        ('DID', '80FF _ _ 8100 _ _', 'Device ID presented at acceptance. It indexes the directory, not the DMA buffer.'),
        ('DDI1', '101 . . 102 . .', 'Saved upper device-directory index, DID[15:7] for this two-level base format.'),
        ('DDI0', '7F . . 00 . .', 'Saved leaf index DID[6:0]. Each leaf page has 128 contexts.'),
        ('Table', '_ 10 24 _ 10 39', 'Physical page number (PPN) of the directory being read, before applying the index.'),
        ('Read PA', '_ 10808 24FE0 _ 10810 39000', 'Starting physical byte address of the logical metadata read.'),
        ('Bytes', '_ 8 32 _ 8 32', 'Decimal size of the selected structure, not a required bus transfer width.'),
        ('Next PPN', '_ 24 _ _ 39 _', 'Page number obtained from a valid link. Shift left 12 to get the leaf table base.'),
        ('S1 root', '_ _ 60 _ _ 76', 'First-stage page-table PPN from the checked DC. No payload address has been translated yet.')],
       [(1, 'Cut the ID after seven low bits', 'A 4 KiB page fits 128 base-format contexts. DID 80FF therefore selects slot 7F, with 101 left for the root index. Splitting it into two bytes would pick the wrong link.', 'DID,DDI1,DDI0'),
        (2, 'Read the link at 10808', 'The root starts at 10 shifted left 12, or 10000. Add 101 × 8 = 808. The entry returns PPN 24, not byte address 24.', 'DDI1,Table,Read PA,Bytes,Next PPN'),
        (3, 'Change the stride at the leaf', 'Slot 7F starts at 24000 + 7F × 32 bytes = 24FE0. Its last byte is 24FFF. The DC supplies first-stage root 60, which is distinct from directory page 24.', 'DDI0,Table,Read PA,Bytes,S1 root'),
        (5, 'Carry into the root index', 'Incrementing the DID to 8100 wraps DDI0 to 00 and increments DDI1 to 102. Return to the root: the next link is eight bytes farther on at 10810.', 'DID,DDI1,DDI0,Read PA,Next PPN'),
        (6, 'Start at slot zero on page 39', 'The second link selects 39000, not the byte after 24FFF. Slot zero adds nothing. The valid context supplies root 76 for a later translation.', 'Table,DDI0,Read PA,S1 root')],
       ('With the same links, where would a cold lookup of DID 8101 read its DC?',
        [('39008', 'Eight bytes is the stride between links. A base-format DC occupies 32 bytes.'),
         ('39020', 'DDI1 stays 102. Slot 01 on page 39 adds 0x20 bytes.'),
         ('25020', 'Page 25 would follow page 24 in memory, but the root link selects page 39.')], 1),
       ('On a different IOMMU, extended DCs occupy 64 bytes and DDI0 uses six bits. For DID 40FF and root PPN 10, which link and DC addresses are read if the link returns PPN 40?',
        '40FF splits into 103 and 3F. The link is at 10000 + 103 × 8 = 10818. The DC starts at 40000 + 3F × 0x40 = 40FC0 and ends at 40FFF.'),
       device_directory, ('Read PA', 5, '25000'),
       timing='Each position accepts an ID or completes one logical directory read. Results appear in that position; no bus latency is implied.')


def process_directory(t):
    # The device context is already selected. PC memory: V, mode, PSCID, root.
    dc = dict(valid=True, pdtv=True, dpe=True, mode='PD8', ppn=0x50)
    memory = {0x502A0: (1, 'Sv39', 0x45, 0x91), 0x50000: (1, 'Sv39', 0x83, 0xB8)}
    phase, bindings = 'Select', {}
    for i, (has_pid, pid) in enumerate(zip(t['Has PID'], t['PID'])):
        fields = {'Action': phase, 'PC PA': '_', 'PC.V': '_', 'PSCID': '_', 'S1 root': '_'}
        if phase == 'Select':
            assert dc['valid'] and dc['pdtv'] and dc['mode'] == 'PD8'
            if has_pid == '1':
                index = int(pid, 16)
            else:
                assert has_pid == '0' and pid == '_' and dc['dpe']
                index = 0
            assert 0 <= index < (1 << 8)
            phase = 'Read'
        else:
            assert has_pid == pid == '_'
            if phase == 'Read':
                addr = (dc['ppn'] << 12) + index * 16
                assert (addr + 15) >> 12 == dc['ppn'] and addr in memory
                pc = memory[addr]
                fields.update({'PC PA': hx(addr), 'PC.V': pc[0]})
                phase = 'Bind'
            else:
                valid, mode, tag, ppn = pc
                assert valid and mode == 'Sv39' and 0 <= tag < 1 << 20
                assert bindings.setdefault(tag, ppn) == ppn
                fields.update({'PSCID': hx(tag), 'S1 root': hx(ppn)})
                phase = 'Select'
        fields['PDI0'] = f'{index:02X}'
        observe(t, i, fields)
    assert phase == 'Select' and len(bindings) == 2


lesson('iommu/process-directory', 'new', 'IOMMU: index a PD8 process directory',
       'Use a device context to locate a 16-byte process context, first with an explicit process ID and then with the default enabled.',
       'RISC-V PDT PDTV DPE PD8 pdtp PDI process_id PID PSCID default process context iosatp',
       'RISC-V IOMMU v1.0.1. One valid device context has PDTV=1, DPE=1, pdtp.MODE=PD8 and pdtp.PPN=50. Second stage Bare. Two unprivileged untranslated reads miss the process-context cache. Slots 2A and 00 are valid Sv39 contexts with (PSCID, root PPN) = (45, 91) and (83, B8). Hex; x means absent.',
       ('RISC-V IOMMU v1.0.1 · Process to translate an IOVA (PDTV, DPE) and Process to locate the Process-context (PD8)', STRUCT + 'P2IOVA'),
       [('Action', 'Select Read Bind Select Read Bind', 'Choose the effective process ID, fetch one process context (PC), then hand off its checked fields.'),
        ('Has PID', '1 _ _ 0 _ _', 'On Select, 1 means the request carries a process ID. A zero here is not an explicit PID of zero.'),
        ('PID', '2A _ _ _ _ _', 'Request-supplied process ID only. The default is internal and does not appear here.'),
        ('PDI0', '2A . . 00 . .', 'Effective eight-bit process-directory index saved through the handoff.'),
        ('PC PA', '_ 502A0 _ _ 50000 _', 'Physical address of the 16-byte PC. The second stage does not remap this directory.'),
        ('PC.V', '_ 1 _ _ 1 _', 'Validity bit returned in the process translation attributes. The other configuration checks also pass.'),
        ('PSCID', '_ _ 45 _ _ 83', 'Software-assigned address-space identifier from PC.ta, not the incoming directory index.'),
        ('S1 root', '_ _ 91 _ _ B8', 'Sv39 root PPN supplied by PC.fsc to the first-stage walker, not by the device’s directory pointer.')],
       [(1, 'Use the request’s ID', 'PDTV=1 makes the device’s first-stage context field a directory pointer. PD8 uses the entire eight-bit PID, so this request selects 2A. DPE does not override a supplied ID.', 'Has PID,PID,PDI0'),
        (2, 'Fetch one complete context', 'PD8 has no non-leaf link. Page 50 starts at 50000; 2A × 16 bytes adds 2A0. The PC at 502A0 returns V=1.', 'PDI0,PC PA,PC.V'),
        (3, 'Separate the slot from the translation tag', 'The checked PC supplies PSCID 45 and root PPN 91. Neither value is derived by shifting PID 2A. A later page walk starts at 91000.', 'PDI0,PSCID,S1 root'),
        (5, 'Select the default only when needed', 'The next request supplies no PID. DPE=1 substitutes index 00, so the IOMMU reads the PC at 50000. Missing PID does not mean that the previous index persists.', 'Has PID,PID,PDI0,PC PA,PC.V'),
        (6, 'Hand off the default address space', 'The valid default PC selects PSCID 83 and root PPN B8. This result identifies how to translate a request; it does not establish permission to read its target.', 'PDI0,PSCID,S1 root')],
       ('With the same device configuration except DPE=0, how is a request without a PID handled?',
        [('Use slot 00', 'Replacing a missing PID with zero requires DPE=1.'),
         ('Reuse slot 2A', 'A prior request’s process ID is not inherited by a later request.'),
         ('First stage Bare', 'With PDTV=1, DPE=0 and no PID, the IOMMU bypasses the PDT and uses Bare for the first stage.')], 2),
       ('Move the PD8 directory to PPN 64. Which bytes contain the PC for PID FF? How many such contexts fit on that page?',
        'FF × 16 bytes = FF0 in hex. The PC occupies 64FF0 through 64FFF. The 4096-byte page holds 256 contexts, exactly the eight-bit index space.'),
       process_directory, ('PDI0', 3, '2A'),
       timing='Each position is one selection, completed PC read or handoff. Bind uses the previous read; positions are not clock cycles.')


def superpage(t):
    # L2 index zero has already resolved to this L1 table. Decode the actual PTE.
    table = 0x18000
    memory = {table + 2 * 8: 0x20800053}
    pending, reads = None, []
    for i, token in enumerate(t['IOVA']):
        fields = {'L1 PA': '_', 'PTE': '_', 'Low 21': '_', 'PA page': '_', 'Read PA': '_'}
        if pending is None:
            va = int(token, 16)
            assert 0 <= va < 1 << 30 and va % 4 == 0
            slot = table + ((va >> 21) & 0x1FF) * 8
            assert slot in memory
            pte = memory[slot]
            assert pte & 0x53 == 0x53  # Valid, readable user leaf; A is already set.
            ppn = pte >> 10
            assert ppn & 0x1FF == 0
            pending = (va, ppn)
            fields.update({'Action': 'Leaf', 'L1 PA': hx(slot), 'PTE': hx(pte)})
        else:
            assert token == '_'
            va, ppn = pending
            offset = va & ((1 << 21) - 1)
            pa = (ppn << 12) | offset
            assert (pa + 3) >> 21 == ppn >> 9 and (pa ^ va) & 0x1FFFFF == 0
            fields.update({'Action': 'Issue', 'Low 21': f'{offset:06X}',
                           'PA page': hx(pa >> 12), 'Read PA': hx(pa)})
            reads.append(pa)
            pending = None
        fields.update({'VPN0': f'{va >> 12 & 0x1FF:03X}', 'Low 12': f'{va & 0xFFF:03X}'})
        observe(t, i, fields)
    assert pending is None and len(set(reads)) == 3 and len({p >> 21 for p in reads}) == 1


lesson('iommu/superpage', 'new', 'Sv39 IOMMU: compose a 2 MiB leaf address',
       'See why a level-one leaf copies nine VPN bits into the physical page number instead of fetching a level-zero PTE.',
       'RISC-V IOMMU Sv39 megapage superpage PPN VPN0 2 MiB leaf 21 bit offset alignment DMA',
       'RISC-V IOMMU v1.0.1, Sv39 first stage, Bare second stage. Three aligned user word reads. L2[0] already points to L1 at 18000; L1[2] holds 20800053 (V, R, U, A set). No extensions, MSI remapping or leaf caching. Hex; x means inactive.',
       ('RISC-V Privileged ISA v20260120 · §§11.1.4 Sv39 and 11.1.3.2 Virtual Address Translation Process (superpage composition)', PRIV + 'sv39'),
       [('Action', 'Leaf Issue Leaf Issue Leaf Issue', 'Resolve the level-one leaf, then issue one physical four-byte read.'),
        ('IOVA', '40123C _ 49B23C _ 5FFFFC _', 'Incoming byte address sampled on Leaf. The selected address is saved for Issue.'),
        ('L1 PA', '18010 _ 18010 _ 18010 _', 'Address of the eight-byte entry: L1 base plus eight times IOVA[29:21].'),
        ('PTE', '20800053 _ 20800053 _ 20800053 _', 'Raw page-table entry. Bits 53:10 encode the aligned base PPN; R=1 makes this a leaf.'),
        ('VPN0', '001 . 09B . 1FF .', 'IOVA[20:12], normally a level-zero index. This leaf turns it into part of the offset.'),
        ('Low 12', '23C . 23C . FFC .', 'IOVA[11:0], the byte offset within a 4 KiB subpage.'),
        ('Low 21', '_ 00123C _ 09B23C _ 1FFFFC', 'Combined displacement within the 2 MiB region, shown on Issue.'),
        ('PA page', '_ 82001 _ 8209B _ 821FF', 'Resulting physical 4 KiB page number, including the nine bits supplied by VPN0.'),
        ('Read PA', '_ 8200123C _ 8209B23C _ 821FFFFC', 'First physical byte of the issued word. This is a payload access, unlike the L1 read.')],
       [(1, 'Stop at the readable L1 entry', 'IOVA 40123C selects L1 slot 2 at 18000 + 2 × 8 = 18010. Shift PTE 20800053 right ten bits to get PPN 82000. Its low nine bits are zero, as required for a 2 MiB leaf.', 'IOVA,L1 PA,PTE'),
        (2, 'Copy VPN0 into the page number', 'The physical base is 82000000. VPN0=001 supplies 1000 and the byte offset adds 23C, giving 8200123C. There is no L0 lookup.', 'VPN0,Low 12,Low 21,PA page,Read PA'),
        (4, 'Hold the low twelve bits fixed', '49B23C still hits slot 2 and still ends in 23C. VPN0 is now 09B, so the target page is 8209B rather than 82001. Keeping just twelve offset bits would alias these reads.', 'IOVA,L1 PA,VPN0,Low 12,PA page,Read PA'),
        (6, 'Reach the last word', '1FF concatenated with FFC gives displacement 1FFFFC. The four-byte read ends at 821FFFFF, exactly the last byte covered by this leaf.', 'VPN0,Low 12,Low 21,Read PA')],
       ('The next word starts at IOVA 600000. Which metadata address must this uncached lookup use next, given the resolved L2 entry?',
        [('L1 at 18018', 'The 21-bit displacement rolled over. L1 index 3 selects 18000 + 3 × 8. Its contents determine the next mapping.'),
         ('L1 at 18010', 'Slot 2 stops at IOVA 5FFFFF; it cannot authorize the next word.'),
         ('L0 at 82000000', 'The current PTE is a leaf. Its PPN identifies mapped memory, not a lower-level table.')], 0),
       ('For IOVA 543ABC under the same leaf, what are VPN0, the resulting 4 KiB PPN and the word’s physical address?',
        'VPN0 is 143 and the byte offset is ABC. Put 143 into the low nine bits of 82000 to form PPN 82143. The resulting address is 82143ABC.'),
       superpage, ('Read PA', 3, '8200023C'), scale=4,
       timing='Leaf pairs one accepted IOVA with its completed L1 lookup. Issue shows the resulting payload request, not its completion. No cycle latency is modeled.')


def page_split(t):
    frames = {4: 0x19, 5: 0xB}
    beat, cap = 16, 64
    cursor = remaining = total = None
    flight, received = None, []
    for i, (start, size, done) in enumerate(zip(t['Start'], t['Length'], t['Return'])):
        fields = {'Read VA': '_', 'Read PA': '_', 'Beats': '_', 'Dest': '_'}
        if start != '_':
            assert cursor is None and done == '0'
            origin = cursor = int(start, 16)
            total = remaining = int(size)
            assert total > 0 and total % beat == cursor % beat == 0
            fields['Action'] = 'Load'
        else:
            assert size == '_' and cursor is not None
            if done == '1':
                assert flight is not None
                addr, count, dest = flight
                assert dest == len(received)
                received.extend(range(addr, addr + count))
                fields.update({'Action': 'Retire', 'Dest': dest})
                flight = None
            else:
                assert done == '0' and flight is None and remaining
                vpn, offset = divmod(cursor, 4096)
                count = min(remaining, cap, 4096 - offset)
                assert vpn in frames and count > 0 and count % beat == 0
                pa = frames[vpn] * 4096 + offset
                assert (pa + count - 1) >> 12 == frames[vpn]
                fields.update({'Action': 'Issue', 'Read VA': hx(cursor),
                               'Read PA': hx(pa), 'Beats': count // beat})
                flight = pa, count, cursor - origin
                cursor += count
                remaining -= count
        outstanding = flight[1] if flight else 0
        assert remaining + outstanding + len(received) == total
        fields.update({'Left': remaining, 'In flight': outstanding, 'Copied': len(received)})
        observe(t, i, fields)
    assert flight is None and remaining == 0 and cursor == origin + total
    # Reconstruct the complete byte stream independently of the request boundaries.
    assert received == [frames[v >> 12] * 4096 + (v & 0xFFF) for v in range(origin, cursor)]


lesson('iommu/page-split', 'new', 'DMA: split one buffer across nonadjacent frames',
       'Turn a 96-byte descriptor into three page-local reads. Track which bytes are still unissued, in flight or already copied.',
       'RISC-V IOMMU DMA descriptor page boundary 4 KiB request split burst beat frame noncontiguous scatter gather',
       'Local DMA engine, RISC-V IOMMU v1.0.1, first stage only. Readable 4 KiB IOVA pages 4 and 5 map to physical frames 19 and B. This engine issues one read at a time, with 16-byte beats, a 64-byte limit and no page crossing. Those are engine rules, not an IOMMU splitting service. Addresses and page numbers hex; counts decimal; x means inactive.',
       ('RISC-V IOMMU v1.0.1 · Process to translate an IOVA, per-transaction first and second stages (steps 17–19)', STRUCT + 'P2IOVA'),
       [('Action', 'Load Issue Retire Issue Retire Issue Retire', 'Load one descriptor, issue an accepted page-local read or retire its complete response.'),
        ('Start', '4FF0 _ _ _ _ _ _', 'First I/O virtual byte of the descriptor. Later reads advance this virtual cursor.'),
        ('Length', '96 _ _ _ _ _ _', 'Descriptor length in bytes, not the transfer size of any single read.'),
        ('Return', '0 0 1 0 1 0 1', 'A 1 delivers all bytes of the sole outstanding read in order; individual data beats are condensed.'),
        ('Read VA', '_ 4FF0 _ 5000 _ 5040 _', 'Starting IOVA of each separate read submitted for translation.'),
        ('Read PA', '_ 19FF0 _ B000 _ B040 _', 'Translated starting physical address of that read, not a second DMA request.'),
        ('Beats', '_ 1 _ 4 _ 1 _', 'Number of complete 16-byte beats requested at Issue.'),
        ('Left', '96 80 . 16 . 0 .', 'Bytes not yet issued after the event. Zero does not imply completion.'),
        ('In flight', '0 16 0 64 0 16 0', 'Bytes issued but not yet delivered after the event.'),
        ('Dest', '_ _ 0 _ 16 _ 80', 'First byte offset written into the linear destination by this response.'),
        ('Copied', '0 . 16 . 80 . 96', 'Cumulative bytes delivered to the destination after this event.')],
       [(1, 'Start with 96 unissued bytes', 'The descriptor is a logical range, not a bus request. Its first byte is at offset FF0 of page 4, leaving only 0x1000 − 0xFF0 = 16 bytes on that page.', 'Start,Length,Left'),
        (3, 'Use the last beat of frame 19', 'The smallest limit is 16 bytes. Read 19FF0 through 19FFF, then place that one beat at destination offset 0. There are still 80 bytes to issue.', 'Read VA,Read PA,Beats,In flight,Dest,Left'),
        (5, 'Translate the next virtual page', 'The cursor reaches 5000. Its mapping restarts at B000, not 1A000. This time the 64-byte cap wins: four beats fill destination offsets 16 through 79.', 'Read VA,Read PA,Beats,Dest,Copied'),
        (6, 'Distinguish issued from delivered', 'At 5040 the engine requests the final 16 bytes from B040. Left is zero but Copied is only 80. The outstanding beat still belongs to this descriptor.', 'Read VA,Read PA,Left,In flight,Copied'),
        (7, 'Close the buffer on return', 'The last response fills offsets 80 through 95. Only now are all 96 bytes present. At every position Left + In flight + Copied equals 96.', 'Return,Dest,Left,In flight,Copied')],
       ('If page 5 instead maps to frame 32, what is the second read’s physical start and size?',
        [('1A000, 64 bytes', 'That continues physically from frame 19 rather than looking up virtual page 5.'),
         ('32000, 64 bytes', 'The virtual offset is zero, and the engine can issue four beats out of the remaining 80 bytes.'),
         ('32000, 80 bytes', 'The frame is right, but five beats exceed the engine’s four-beat limit.')], 1),
       ('Keep the original mappings. For 112 bytes starting at 4FE0, give every physical start, beat count and destination offset.',
        '19FE0: two beats at offset 0 consume the final 32 bytes of page 4. B000: four beats at offset 32 consume 64 more. B040: one beat at offset 96 finishes the 112 bytes.'),
       page_split, ('Read PA', 3, '1A000'),
       timing='Each position is a descriptor load, one accepted read with its translation, or its entire return. Counts are post-event, not clock samples.')


def fault_queue(t):
    size, base = 4, 0x80000
    head = tail = 3
    slots, pending, fetched = {}, None, 0
    produced, processed = [], []
    unmapped = {0x21: {2, 7}, 0x37: {5}}
    for i, (op, dma, va) in enumerate(zip(t['Action'], t['DMA'], t['IOVA'])):
        fields = dict.fromkeys(('FQ PA', 'DID', 'TTYP', 'CAUSE', 'iotval'), '_')
        used = (tail - head) % size
        record = None
        if op == 'Log':
            assert pending is None and used < size - 1 and tail not in slots
            access, did, address = dma[0], int(dma[1:], 16), int(va, 16)
            assert access in ('R', 'W') and address >> 12 in unmapped[did]
            kind, cause = (2, 13) if access == 'R' else (3, 15)
            record = (did, kind, cause, address)
            index = pending = tail
            slots[index] = record
            produced.append(record)
        else:
            assert dma == va == '_'
            if op == 'Post':
                assert pending == tail and tail in slots and used < size - 1
                tail = (tail + 1) % size
                pending = None
            elif op == 'Fetch':
                assert fetched < used
                index = (head + fetched) % size
                assert index != pending and index in slots
                record = slots[index]
                processed.append(record)
                fetched += 1
            else:
                assert op == 'Ack' and 0 < fetched <= used
                for j in range(fetched):
                    del slots[(head + j) % size]
                head = (head + fetched) % size
                fetched = 0
        if record is not None:
            did, kind, cause, address = record
            fields.update({'FQ PA': hx(base + 32 * index), 'DID': hx(did),
                           'TTYP': kind, 'CAUSE': cause, 'iotval': hx(address)})
        used = (tail - head) % size
        assert 0 <= fetched <= used < size and len(slots) == used + int(pending is not None)
        fields.update({'fqh': head, 'fqt': tail, 'Used': used})
        observe(t, i, fields)
    assert pending is None and not slots and head == tail and not fetched
    assert len(produced) == size - 1 and processed == produced


lesson('iommu/fault-queue', 510, 'IOMMU: publish and drain a wrapped fault queue',
       'Follow three unmapped DMA requests into a four-slot fault queue. Decide when software may read a record and when hardware may reuse a slot.',
       'RISC-V IOMMU fault event queue FQ ring fqb fqh fqt DTF iotval DID TTYP CAUSE page fault producer consumer wrap',
       'RISC-V IOMMU v1.0.1. Active four-slot FQ at 80000, initially empty at index 3 after earlier traffic. First-stage pages 2 and 7 for DID 21 and page 5 for DID 37 are unmapped. These untranslated byte requests abort without payload access. DTF=0; each fault is logged with its full offset, no PID. Software polls with ordered reads. Hex IDs and addresses; decimal codes and counts. x means inactive.',
       ('RISC-V IOMMU v1.0.1 · In-memory queue interface and Fault/Event-Queue (FQ), Tables 4–5 and iotval', SPEC + 'iommu_in_memory_queues.html#FAULT_QUEUE'),
       [('Action', 'Log Post Log Post Log Post Fetch Fetch Ack Fetch Ack', 'Log writes a record; Post publishes the new tail. Software processes one record per Fetch and releases the processed batch on Ack.'),
        ('DMA', 'W21 _ R37 _ W21 _ _ _ _ _ _', 'Faulting access type and hexadecimal device ID at Log: W for write or R for read.'),
        ('IOVA', '2040 _ 5008 _ 7070 _ _ _ _ _ _', 'Offending byte address. The payload is not forwarded to memory.'),
        ('FQ PA', '80060 _ 80000 _ 80020 _ 80060 80000 _ 80020 _', 'Physical start of a 32-byte record written or fetched. This is not the faulting DMA address.'),
        ('DID', '21 _ 37 _ 21 _ 21 37 _ 21 _', 'Device ID stored or recovered from the record.'),
        ('TTYP', '3 _ 2 _ 3 _ 3 2 _ 3 _', 'Record transaction code: 2 for untranslated read, 3 for untranslated write/AMO.'),
        ('CAUSE', '15 _ 13 _ 15 _ 15 13 _ 15 _', 'First-stage page-fault code: 13 for read, 15 for write/AMO.'),
        ('iotval', '2040 _ 5008 _ 7070 _ 2040 5008 _ 7070 _', 'Reported IOVA. This bridge preserves the offset; some bridges supply only the page.'),
        ('fqh', '3 . . . . . . . 1 . 2', 'Software-owned head: first slot not yet released, even while software scans a batch.'),
        ('fqt', '3 0 . 1 . 2 . . . . .', 'IOMMU-owned tail: next producer slot after publication. It wraps modulo four.'),
        ('Used', '0 1 . 2 . 3 . . 1 . 0', 'Published but unreleased records, (fqt − fqh) modulo four. A pending Log is excluded.')],
       [(2, 'Write before publishing', 'The write from DID 21 faults at 2040. Slot 3 starts at 80000 + 3 × 32 bytes = 80060. Log stores the record but Used remains zero. Post wraps fqt to 0; observing that update makes the record available.', 'Action,DMA,FQ PA,CAUSE,iotval,fqt,Used'),
        (4, 'Wrap the producer, not the fault address', 'DID 37’s read gets TTYP 2 and CAUSE 13. Its record goes at 80000, while iotval retains 5008. Advancing the tail to 1 publishes the second record.', 'DMA,FQ PA,DID,TTYP,CAUSE,iotval,fqt'),
        (6, 'Recognize a full ring', 'After the write fault at 7070 is published, tail 2 is one slot behind head 3 modulo four. The ring holds three records. The fourth slot distinguishes full from empty; no further fault arrives here.', 'IOVA,FQ PA,fqh,fqt,Used'),
        (8, 'Scan with a private cursor', 'Software processes slots 3 and 0 in order, recovering 2040 and 5008. Its local cursor advances, but fqh is still 3. Hardware cannot count those two slots as released yet.', 'Action,FQ PA,DID,iotval,fqh,Used'),
        (9, 'Release two records together', 'Software writes (3 + 2) modulo 4 = 1 to fqh. Tail stays 2, so one record remains at slot 1. Ack is a head write, not a retry of either DMA.', 'Action,fqh,fqt,Used'),
        (11, 'Drain the last entry', 'Slot 1 at 80020 returns the 7070 fault. Advancing fqh to 2 makes it equal to fqt. The ring is empty without clearing any record bytes.', 'Action,FQ PA,iotval,fqh,fqt,Used')],
       ('Right after the two-record Ack, how many more records can be published before another head update?',
        [('Two', 'One of three usable places is occupied. Publishing at slots 2 and 3 leaves tail 0 one behind head 1.'),
         ('Three', 'Three physical slots are unused, but advancing the tail all the way to head 1 would encode empty.'),
         ('One', 'The producer can wrap from slot 3 to 0. The end of memory does not stop the ring.')], 0),
       ('An eight-slot FQ at 90000 has head 6 and tail 1. Which record addresses should software process in order, and what head releases them all?',
        'There are (1 − 6) modulo 8 = 3 records in slots 6, 7 and 0. At 32 bytes each their addresses are 900C0, 900E0 and 90000. Write head 1 after processing all three.'),
       fault_queue, ('iotval', 7, '7070'),
       timing='Each position completes one named producer or software action. Register values and occupancy are post-action; Log and Post express ordering, not a required delay.')
