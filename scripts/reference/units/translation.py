"""Ordered observations at a local DMA bridge, not an IOMMU pin interface."""
from kit import lesson


_SPEC = 'https://docs.riscv.org/reference/iommu/v20260222/'
_TABLES = _SPEC + 'iommu_data_structures.html'
_QUEUES = _SPEC + 'iommu_in_memory_queues.html'


def _check(t, col, inputs, observed):
    # Sparse event outputs must also be absent outside the event that owns them.
    assert not (set(observed) & inputs) and set(observed) <= t.keys()
    for name in t.keys() - inputs:
        assert t[name][col] == observed.get(name, '_'), (col, name, observed.get(name, '_'))


def _contexts(t):
    # Directory entries name an address space and a root. Collapse each tree to its leaves.
    directory = {'A': ('S3', 0x4000), 'B': ('S7', 0x6000)}
    leaves = {0x4000: {1: (8, 'R')}, 0x6000: {1: (11, 'R')}}
    ram = {0x8020: 0xA6, 0xB020: 0x5C}
    state, requests, issued, replies = 'accept', 0, 0, 0
    seen = set()
    for i, (dev, addr) in enumerate(zip(t['Device'], t['IOVA'])):
        out = {'Action': state}
        if state == 'accept':
            assert dev in directory and addr != '_' and requests == replies
            vpn, offset = divmod(int(addr, 16), 4096)
            requester = dev
            seen.add(dev)
            requests += 1
            state = 'resolve'
        else:
            assert dev == addr == '_'
            if state == 'resolve':
                space, root = directory[requester]
                ppn, rights = leaves[root][vpn]
                assert 'R' in rights and root % 4096 == 0
                base = ppn << 12
                state = 'issue'
            elif state == 'issue':
                pa = base | offset
                assert pa in ram and issued + 1 == requests
                out['DRAM PA'] = f'0x{pa:X}'
                issued += 1
                state = 'reply'
            else:
                assert state == 'reply' and issued == replies + 1
                out['Return'] = f'0x{ram[pa]:02X}'
                replies += 1
                state = 'accept'
            if out['Action'] != 'reply':
                out.update({'Space': space, 'Root PA': f'0x{root:X}', 'Page PA': f'0x{base:X}'})
        if out['Action'] != 'reply':
            out['Offset'] = f'0x{offset:03X}'
        _check(t, i, {'Device', 'IOVA'}, out)
    assert state == 'accept' and seen == directory.keys() and requests == issued == replies == 2


lesson('iommu/device-context', 258, 'IOMMU: two devices read the same IOVA',
       'Follow two local DMA engines from descriptor address 0x1020 to different DRAM bytes. Decide which request identity selects each page.',
       'DMA IOVA physical address PA device_id device directory context domain PSCID page offset isolation DRAM',
       'A and B issue serial one-byte reads through one I/O bridge. Its RISC-V IOMMU uses first-stage translation only, 4 KiB readable pages and no process ID or device translation cache. A selects S3, root 0x4000; B selects S7, root 0x6000. Their page 1 maps to frames 8 and 0xB. DRAM holds 0xA6 at 0x8020 and 0x5C at 0xB020.',
       ('RISC-V IOMMU · Data Structures · Process to translate an IOVA', _TABLES + '#P2IOVA'),
       [('Action', 'accept resolve issue reply accept resolve issue reply', 'Ordered bridge events. Resolve combines the device-directory lookup and page translation; reply returns data to the waiting engine.'),
        ('Device', 'A _ _ _ B _ _ _', 'Hardware-supplied requester identity at acceptance, not a field read from the DMA buffer.'),
        ('IOVA', '0x1020 _ _ _ 0x1020 _ _ _', 'I/O virtual byte address from the device descriptor. The device need not know the DRAM address.'),
        ('Offset', '0x020 . . _ 0x020 . . _', 'Low 12 bits saved with this request until the memory read issues.'),
        ('Space', '_ S3 . _ _ S7 . _', 'Selected address-space label. S3 and S7 stand for distinct process soft-context IDs (PSCIDs), not bus addresses.'),
        ('Root PA', '_ 0x4000 . _ _ 0x6000 . _', 'Physical address of the root page table selected by the device context.'),
        ('Page PA', '_ 0x8000 . _ _ 0xB000 . _', 'Translated, aligned physical base of the buffer page, not the table that describes it.'),
        ('DRAM PA', '_ _ 0x8020 _ _ _ 0xB020 _', 'System physical byte address on each issued payload read. Table accesses are omitted.'),
        ('Return', '_ _ _ 0xA6 _ _ _ 0x5C', 'One data byte delivered to the original requester at reply, not part of translation.')],
       [(1, 'Start at the local engine', 'Engine A fetches its work locally and presents 0x1020 for a direct memory access (DMA). The bridge supplies identity A. With 4096 bytes per page, the address splits into virtual page 1 and offset 0x020. Neither tells us the physical page yet.', 'Device,IOVA,Offset'),
        (2, 'Use the device context first', 'The input/output memory management unit (IOMMU) uses A to find S3 and its table root at 0x4000. In that tree, page 1 names frame 8. Shifting 8 left by 12 gives 0x8000, the buffer base, not an address inside the root table.', 'Device,Space,Root PA,Page PA'),
        (4, 'Issue the read, then return the byte', 'The bridge sends 0x8000 + 0x020 = 0x8020 toward DRAM. Only the later reply supplies 0xA6 to A. Resolving an address did not itself transfer the byte.', 'Action,Page PA,Offset,DRAM PA,Return'),
        (6, 'Keep the address; change the requester', 'B supplies exactly the same 0x1020. Its directory entry selects S7 and root 0x6000, so page 1 now names frame 0xB. Distinct devices can also share a space if software deliberately configures them that way.', 'Device,IOVA,Space,Root PA,Page PA'),
        (8, 'Read B’s buffer', 'The low bits are still 0x020. The second read reaches 0xB020 and returns 0x5C to B. To reconstruct the destination from an ingress trace, keep the requester with the IOVA and look up the mapping active at that time.', 'Page PA,Offset,DRAM PA,Return')],
       ('B next reads 0x10FC with these mappings. Which address goes to DRAM?',
        [('0x80FC', 'Frame 8 belongs to A’s mapping of page 1; B selected S7.'),
         ('0xB0FC', 'B still selects frame 0xB. Only the low 12 bits changed, to 0x0FC.'),
         ('0x60FC', '0x6000 locates B’s page table. The table points elsewhere for the buffer.')], 1),
       ('Add a readable mapping in S3 from 0x2000 to 0x9000. Where do A’s byte reads at 0x1FFF and 0x2034 land?',
        '0x8FFF and 0x9034. The first uses page 1 with its final offset 0xFFF. The second needs a new lookup for page 2 and keeps 0x034. Adjacent virtual pages need not have adjacent frames.'),
       _contexts, ('DRAM PA', 6, '0x8020'),
       timing='One event per column. Sample Device and IOVA at accept; show results as each event finishes. Width is not latency; x means not applicable.')


def _walk(t):
    # Physical DRAM image: three little-endian 64-bit PTEs, shown as decoded integers.
    memory = {0x10008: 0x8001, 0x20090: 0xC001, 0x30528: 0x2453}
    root, level, reads, issues = 0x10000, 2, 0, 0
    phase = 'accept'
    for i, addr in enumerate(t['IOVA']):
        if phase == 'accept':
            assert addr != '_'
            va = int(addr, 16)
            assert 0 <= va < 1 << 38
            base, offset = root, va & 0xFFF
            out = {'Action': 'accept'}
            phase = 'lookup'
        elif phase == 'lookup':
            assert addr == '_' and level >= 0 and base % 4096 == 0
            index = (va >> (12 + 9 * level)) & 0x1FF
            pte_pa = base + index * 8
            assert base <= pte_pa <= base + 4088 and pte_pa in memory
            pte = memory[pte_pa]
            reads += 1
            assert pte & 1 and not (pte >> 54)
            r, w, x = (bool(pte & mask) for mask in (2, 4, 8))
            assert r or not w
            leaf = r or x
            next_base = (pte >> 10) << 12
            out = {'Action': f'L{level}', 'Index': f'{index:X}', 'Table PA': f'{base:X}',
                   'PTE PA': f'{pte_pa:X}', 'PTE': f'{pte:X}', 'Kind': 'leaf' if leaf else 'table',
                   'Out base': f'{next_base:X}'}
            base = next_base
            if leaf:
                assert level == 0 and r and pte & 0x10 and pte & 0x40  # user, accessed
                phase = 'issue'
            else:
                assert level > 0 and not (pte & 0xD0)  # non-leaf U/A/D clear
                level -= 1
        else:
            assert phase == 'issue' and addr == '_'
            pa = base + offset
            assert pa & 0xFFF == va & 0xFFF
            out = {'Action': 'issue', 'DMA PA': f'{pa:X}'}
            issues += 1
            phase = 'done'
        out['Offset'] = f'{offset:03X}'
        _check(t, i, {'IOVA'}, out)
    assert phase == 'done' and reads == 3 and issues == 1


lesson('iommu/page-walk', 'new', 'IOMMU: walk three Sv39 page tables',
       'Compute every page-table entry address for a cold DMA read at 0x424A5034, then separate the three metadata reads from the payload read.',
       'RISC-V Sv39 radix VPN PPN page table walk PTE non-leaf leaf DMA IOVA physical address',
       'One local DMA byte read. The device context supplies an Sv39 root at physical 0x10000. Second stage is Bare (no further translation); no cached translations, superpages or PTE extensions. Valid entries have the values shown; the user read is permitted and the accessed bit is set. All numeric fields are hexadecimal without 0x.',
       ('RISC-V Privileged ISA · §11.1.4 Sv39, Addressing and Memory Protection · Figures 20–22',
        'https://docs.riscv.org/reference/isa/v20260120/priv/supervisor.html#sv39'),
       [('Action', 'accept L2 L1 L0 issue', 'Latch the IOVA, read one entry at each level from root to leaf, then issue the data read.'),
        ('IOVA', '424A5034 _ _ _ _', 'Untranslated byte address supplied by the device on acceptance.'),
        ('Offset', '034 . . . .', 'Bits 11:0 of the saved address. These bits never select a page-table entry.'),
        ('Index', '_ 1 12 A5 _', 'Current nine-bit slice of the virtual page number (VPN), expressed in hex, not a byte displacement.'),
        ('Table PA', '_ 10000 20000 30000 _', 'Aligned physical base of the current 4 KiB table, initially from the device context.'),
        ('PTE PA', '_ 10008 20090 30528 _', 'Physical byte address of the eight-byte page-table entry (PTE) fetched by the walker.'),
        ('PTE', '_ 8001 C001 2453 _', '64-bit word read from that address, leading zeros omitted. Bits 53:10 contain the physical page number (PPN).'),
        ('Kind', '_ table table leaf _', 'Valid pointer with R/W/X all clear, or a leaf with read permission here.'),
        ('Out base', '_ 20000 30000 9000 _', 'PPN shifted left 12. A pointer yields the next table base; the leaf yields the data page base.'),
        ('DMA PA', '_ _ _ _ 9034', 'Physical address issued for the original DMA read, excluding the walker’s own DRAM traffic.')],
       [(1, 'Split the saved IOVA', 'For Sv39, take bits 38:30, 29:21 and 20:12 in that order. From 0x424A5034 they give 0x1, 0x12 and 0xA5. Each selects one of 512 slots. Save bits 11:0 = 0x034 for the payload, not for any table read.', 'IOVA,Offset'),
        (2, 'L2: scale the index by eight', 'The root is 0x10000. Read 0x10000 + 8 × 1 = 0x10008. Word 0x8001 is valid with R/W/X clear, so follow a pointer. Removing the ten low flag and software bits gives PPN 0x20; shift left 12 to get 0x20000.', 'Index,Table PA,PTE PA,PTE,Kind,Out base'),
        (3, 'L1: change tables before indexing', 'Use the pointer just read, not the root again. Index 0x12 is 18 decimal, so the displacement is 144 bytes (0x90). At 0x20090, word 0xC001 supplies PPN 0x30 for the third table.', 'Table PA,Index,PTE PA,PTE,Out base'),
        (4, 'L0: recognize the leaf', '0xA5 × 8 = 0x528, so read 0x30528. In 0x2453 the low flags 0x53 set valid, read, user and accessed. Read permission makes this a leaf rather than another pointer. Its PPN is 9, hence data base 0x9000.', 'Index,PTE PA,PTE,Kind,Out base'),
        (5, 'Send one payload request', 'The bridge combines 0x9000 with 0x034 and issues the device read at 0x9034. The three preceding DRAM accesses obtained translations, not three bytes of the requested data. No read reply is shown.', 'Action,Offset,DMA PA')],
       ('For 0x424A60A0 the first two indices are unchanged. Which L0 PTE address does the walker read?',
        [('0x30528', 'That slot belongs to index 0xA5. The next virtual page has index 0xA6.'),
         ('0x300A6', '0xA6 counts entries, not bytes. An eight-byte PTE address must also be eight-byte aligned.'),
         ('0x30530', 'The L0 index increased by one, moving the PTE from 0x30528 to 0x30530. Offset 0x0A0 waits for the leaf.')], 2),
       ('Instead use 0x426A5034. The L1 entry selected now holds 0x10001. Where is the L0 entry, and can you infer the final DMA address?',
        'L2 is unchanged. L1 index 0x13 selects 0x20098; its pointer gives PPN 0x40 and table base 0x40000. L0 index 0xA5 selects 0x40528. Only the offset 0x034 is known until that entry supplies a valid, permitted frame.'),
       _walk, ('PTE PA', 2, '20098'), scale=4,
       timing='Accept samples the IOVA. Each level combines a DRAM lookup and its result in one position; issue shows the outgoing read. No cycle scale; x means not applicable.')


def _permissions(t):
    maps = {('A', 1): (8, 'R')}
    ram = {0x8020: 0xA6}
    before = ram.copy()
    state, accepted, writes, replies = 'accept', 0, 0, 0
    queue = []
    for i, (req, addr, data) in enumerate(zip(t['Req'], t['IOVA'], t['W byte'])):
        out = {'Action': state, 'Wr fire': '0'}
        if state == 'accept':
            assert req in ('A:W', 'A:R') and addr != '_'
            dev, access = req.split(':')
            va = int(addr, 16)
            vpn, offset = divmod(va, 4096)
            assert (data != '_') == (access == 'W')
            if access == 'W':
                payload = int(data, 16)
                assert 0 <= payload < 256
            accepted += 1
            state = 'check'
        else:
            assert req == addr == data == '_'
            if state == 'check':
                frame, rights = maps.get((dev, vpn), (None, 'none'))
                out['Rights'] = rights
                state = 'issue' if frame is not None and access in rights else 'log'
            elif state == 'log':
                assert len(queue) < 3 and (frame is None or access not in rights)
                cause, ttyp = (15, 3) if access == 'W' else (13, 2)
                queue.append((dev, va, cause, ttyp))
                out.update({'FQ DID': dev, 'iotval': f'0x{va:X}', 'C:T': f'{cause}:{ttyp}'})
                state = 'accept'  # abort, do not retry this transaction
            elif state == 'issue':
                assert access in rights
                pa = frame * 4096 + offset
                out['DMA PA'] = f'0x{pa:X}'
                if access == 'W':
                    out['Wr fire'] = '1'
                    ram[pa] = payload
                    writes += 1
                    state = 'accept'
                else:
                    state = 'reply'
            else:
                assert state == 'reply' and access == 'R' and pa in ram
                out['R byte'] = f'0x{ram[pa]:02X}'
                replies += 1
                state = 'accept'
        _check(t, i, {'Req', 'IOVA', 'W byte'}, out)
    assert state == 'accept' and accepted == len(queue) + writes + replies == 2
    assert len(queue) == replies == 1 and writes == 0 and ram == before


lesson('iommu/permissions', 259, 'IOMMU: report a read-only DMA write fault',
       'Attribute a denied byte store to its device, IOVA and access type, then follow an independent read of the unchanged byte.',
       'DMA IOMMU read-only permissions nonstalling fault queue FQ DID TTYP CAUSE iotval page fault write abort',
       'Device A has a valid read-only 4 KiB mapping from 0x1000 to 0x8000; DRAM[0x8020] starts at 0xA6. First-stage RISC-V translation only, no ATS or retry. Fault reporting is enabled (DTF=0), the queue has room and this bridge preserves the full IOVA in iotval. Some implementations report the offset as zero. Device-side error signaling is platform-specific and omitted.',
       ('RISC-V IOMMU · Fault/Event-Queue (FQ) · Tables 4–5 and iotval', _QUEUES + '#FAULT_QUEUE'),
       [('Action', 'accept check log accept check issue reply', 'Accept a device operation, check its leaf permissions, then either report a fault or issue the permitted access and return data.'),
        ('Req', 'A:W _ _ A:R _ _ _', 'Local device identity and operation at acceptance: W attempts a byte write, R requests a byte read.'),
        ('IOVA', '0x1020 _ _ 0x1020 _ _ _', 'Untranslated device byte address, retained internally through the permission decision.'),
        ('W byte', '0x31 _ _ _ _ _ _', 'Write payload offered by the device. Acceptance here does not mean a DRAM store occurred.'),
        ('Rights', '_ R _ _ R _ _', 'Access rights from the selected valid leaf, R=1 and W=0. Other protection checks pass.'),
        ('DMA PA', '_ _ _ _ _ 0x8020 _', 'Physical address only when a device payload operation is issued to memory.'),
        ('Wr fire', '0 . . . . . .', '1 would mark a downstream payload write accepted by memory. This excludes the IOMMU’s separate fault-record write.'),
        ('FQ DID', '_ _ A _ _ _ _', 'Device ID copied into the fault queue record, displayed using the requester label.'),
        ('iotval', '_ _ 0x1020 _ _ _ _', 'Fault record address: the offending IOVA, not a translated DRAM address.'),
        ('C:T', '_ _ 15:3 _ _ _ _', 'Two decimal fault fields: CAUSE identifies the fault class; TTYP identifies the inbound transaction type.'),
        ('R byte', '_ _ _ _ _ _ 0xA6', 'Data returned to A only for the later permitted read.')],
       [(1, 'Accept the intent, not the store', 'A presents a write of 0x31 at 0x1020. The bridge retains the identity, address and operation for checking. There is no downstream write handshake at acceptance.', 'Req,IOVA,W byte,Wr fire'),
        (2, 'Check W separately from validity', 'Page 1 exists, but this valid leaf grants R only. A store needs W, so the bridge terminates this request without issuing a payload address. This decision precedes DRAM; it is not a memory-controller error.', 'Action,Rights,DMA PA,Wr fire'),
        (3, 'Record the denied operation', 'The IOMMU logs DID A and iotval 0x1020. Decimal CAUSE 15 means write/AMO page fault; TTYP 3 means an untranslated write/AMO arrived. The captured request was a write. Writing the fault queue is separate from writing A’s buffer. No retry is pending.', 'FQ DID,iotval,C:T,Wr fire'),
        (5, 'Evaluate a new read', 'A now asks to read the same byte. This is new work, not a replay of the store. The same R-only leaf permits this direction, so there is no second fault record.', 'Req,IOVA,Rights,FQ DID'),
        (7, 'Observe the original data', 'The one issued read uses 0x8000 + 0x020 = 0x8020. The reply is still 0xA6, not 0x31. Across both operations there was one log entry, one payload read and zero payload writes.', 'DMA PA,Wr fire,R byte')],
       ('A submits another store at 0x1FFC under the same permissions. What follows the check?',
        [('Log A, 0x1FFC, 15:3', 'The offset changed, but this is still a write to the same read-only page. No payload store issues.'),
         ('Log A, 0x8FFC, 15:3', '0x8FFC would be a translated target. This record reports the untranslated address.'),
         ('Log A, 0x1FFC, 13:2', '13:2 describes a read page fault. The fault fields describe the attempted operation, not the rights the leaf grants.')], 0),
       ('A instead reads 0x2034 on an unmapped second page. With the same reporting policy, what record and payload traffic result?',
        'DID A, iotval 0x2034, CAUSE 13 (read page fault), TTYP 2 (untranslated read). No payload read issues and no data comes back from DRAM. The record class alone does not distinguish an absent leaf from all permission failures; inspect the mapping too.'),
       _permissions, ('Wr fire', 2, '1'),
       timing='Sample a request at accept. Each later position shows the result of one ordered event, not a bus cycle. x means no applicable field or transfer.')


def _iotlb(t):
    tables = {(3, 2): (9, 'R'), (3, 3): (13, 'R')}
    tag = entry = None
    state, probes, hits, walks, fills, issued = 'probe', 0, 0, 0, 0, 0
    offsets = set()
    for i, addr in enumerate(t['IOVA']):
        out = {'Action': state}
        if state == 'probe':
            assert addr != '_' and issued == probes
            vpn, off = divmod(int(addr, 16), 4096)
            key = (3, vpn)
            probes += 1
            hit = tag == key
            out['Key'] = f'S{key[0]}:{key[1]:X}'
            out['Lookup'] = 'hit' if hit else 'miss'
            if hit:
                hits += 1
                offsets.add(off)
            state = 'issue' if hit else 'walk'
        else:
            assert addr == '_'
            if state == 'walk':
                assert tag != key and key in tables
                found = tables[key]
                walks += 1
                out['Leaf'] = f'{found[0]:X}:{found[1]}'
                state = 'fill'
            elif state == 'fill':
                assert fills + 1 == walks
                tag, entry = key, found
                fills += 1
                state = 'issue'
            else:
                assert state == 'issue' and tag == key and 'R' in entry[1]
                pa = (entry[0] << 12) | off
                assert pa & 0xFFF == off
                out['DMA PA'] = f'{pa:X}'
                issued += 1
                state = 'probe'
        if tag is not None:
            out.update({'Tag': f'S{tag[0]}:{tag[1]:X}', 'Entry': f'{entry[0]:X}:{entry[1]}'})
        out['Offset'] = f'{off:03X}'
        out['Walks'] = str(walks)
        _check(t, i, {'IOVA'}, out)
    assert state == 'probe' and issued == probes == 4 and walks == fills == probes - hits
    assert walks == 2 and len(offsets) == 2


lesson('iommu/iotlb-hit', 'new', 'IOTLB: a warm translation with a new offset',
       'Count page walks and physical reads separately as four DMA requests repeat an address, change its offset and cross a page boundary.',
       'IOMMU IOTLB IOATC translation cache hit miss warm cold page walk refill PSCID VPN PPN DMA offset locality',
       'One local engine issues serial byte reads in space S3 (PSCID 3), first stage only. Its non-global 4 KiB pages 2 and 3 map to readable frames 9 and 0xD. This IOMMU has one initially empty translation entry, no prefetch or eviction except replacement, and no device-side cache. Addresses and page numbers are hex without 0x. Read replies are omitted.',
       ('RISC-V IOMMU · Caching in-memory data structures · Table 7, IOATC tags', _TABLES + '#CACHING'),
       [('Action', 'probe walk fill issue probe issue probe issue probe walk fill issue', 'Probe accepts a read. A miss needs a complete walk and a fill before the bridge can issue the physical read.'),
        ('IOVA', '2034 _ _ _ 2034 _ 20B8 _ 3034 _ _ _', 'Device byte address at the start of each lookup.'),
        ('Key', 'S3:2 _ _ _ S3:2 _ S3:2 _ S3:3 _ _ _', 'Lookup key: address space and virtual page number. Offset bits are excluded.'),
        ('Offset', '034 . . . 034 . 0B8 . 034 . . .', 'Low 12 bits of this request, carried through issue independently of the cache entry.'),
        ('Lookup', 'miss _ _ _ hit _ hit _ miss _ _ _', 'Tag comparison against the entry before this probe. A hit still requires adequate access rights.'),
        ('Leaf', '_ 9:R _ _ _ _ _ _ _ D:R _ _', 'Walk result before insertion: physical page number and read permission.'),
        ('Tag', '_ _ S3:2 . . . . . . . S3:3 .', 'Resident translation key after this event; empty until the first fill.'),
        ('Entry', '_ _ 9:R . . . . . . . D:R .', 'Cached frame and rights. This is neither a byte address nor the contents of DRAM.'),
        ('Walks', '=0 1 . . . . . . . 2 . .', 'Cumulative completed page walks, not individual PTE fetches or elapsed clocks.'),
        ('DMA PA', '_ _ _ 9034 _ 9034 _ 90B8 _ _ _ D034', 'Physical byte address on each payload read to memory, on hits as well as misses.')],
       [(2, 'Probe an empty cache', 'At 0x2034 the bridge asks for page 2 in S3. The I/O translation lookaside buffer (IOTLB) is empty. A page walk returns frame 9 with read permission. Walks becomes 1; the entry has not yet been installed.', 'IOVA,Key,Lookup,Leaf,Walks'),
        (4, 'Fill a page, not a byte', 'The fill stores S3:2 → 9:R. The bridge checks read permission and combines frame 9 with the saved 0x034 to issue 0x9034. The cache does not store that offset or the byte read from DRAM.', 'Tag,Entry,Offset,DMA PA'),
        (6, 'Repeat the exact address', 'The next 0x2034 matches S3:2 immediately. It produces another 0x9034 read with no walk. This is a translation hit, not a data-cache hit: a payload request is still required.', 'IOVA,Lookup,Walks,DMA PA'),
        (8, 'Change only the low twelve bits', '0x20B8 probes the same key. Reuse frame 9 and its rights, but take 0x0B8 from this request. The issued address changes to 0x90B8 while the walk counter stays at 1.', 'Key,Offset,Lookup,Entry,DMA PA'),
        (12, 'Change the page instead', '0x3034 has a familiar offset but key S3:3 misses. The old tag remains until the new fill replaces it with S3:3 → D:R. The fourth payload read reaches 0xD034. Four reads needed two walks; the diagram does not measure their latency.', 'Key,Lookup,Tag,Entry,Walks,DMA PA')],
       ('The same device now reads 0x30F0. What does this one-entry IOTLB produce?',
        [('Miss; walk count 3', 'S3:3 is still resident. A different offset does not evict or change the key.'),
         ('Hit; read 0xD0F0', 'The stored frame is 0xD and read permission is present. Use the new 0x0F0 offset; the counter remains 2.'),
         ('Hit; read 0xD034', 'The hit supplies a frame, not the previous request’s offset. The new read asks for byte 0x0F0.')], 1),
       ('A different device in S7 reads 0x3034, where its page 3 maps to readable frame 0xB. Then S3 reads 0x3034 again. What is the total walk count and which two addresses issue?',
        'S7:3 misses despite the matching virtual page number, installs frame 0xB and issues 0xB034. That evicts S3:3, so S3 walks again and issues 0xD034. The total rises from two walks to four. A larger cache could keep both translations.'),
       _iotlb, ('DMA PA', 7, '9034'),
       timing='Probe samples the IOVA and compares the old tag. State is shown after each event. A walk spans an unspecified time; x means absent or empty.')


def _remap(t):
    key = (3, 1)
    table, cache = {key: 8}, {key: 8}
    ram, pending = {}, []
    running, drained, published = True, False, False
    queued = []
    synced = reused = False
    issues = commits = waits = 0
    for i, (op, notice, addr, byte) in enumerate(zip(t['Driver'], t['Notice'], t['IOVA'], t['Byte'])):
        assert (addr == '_') == (byte == '_')
        assert sum(v != '_' for v in (op, notice, addr)) == 1
        out = {}
        if addr != '_':
            assert running and not pending and not queued
            vpn, off = divmod(int(addr, 16), 4096)
            request_key = (3, vpn)
            assert request_key == key and (not published or synced)
            if request_key not in cache:
                cache[request_key] = table[request_key]
            pa = cache[request_key] * 4096 + off
            payload = int(byte, 16)
            assert 0 <= payload < 256 and (not reused or pa >> 12 != 8)
            pending.append((pa, payload))
            issues += 1
            out['DMA PA'] = f'{pa:X}'
        elif notice in ('drain', 'done'):
            assert pending
            dest, value = pending.pop(0)
            ram[dest] = value
            commits += 1
            out['Commit'] = f'{dest:X}:{value:02X}'
            if notice == 'drain':
                assert not running and not pending and not published
                drained = True
            else:
                assert running and reused
        elif notice == 'past':
            assert not running and not pending and drained and waits > 0
            assert len(queued) == 2 and queued[-1][0] == 'fence'
            # This implementation retires the outstanding invalidation at the fence.
            for command, target in queued:
                if command == 'inv':
                    assert target == key
                    cache.pop(target, None)
                else:
                    assert command == 'fence' and key not in cache
                    synced = True
            queued.clear()
        elif op == 'stop':
            assert running and not published
            running = False
        elif op.startswith('map:'):
            assert not running and drained and not pending and not published
            frame = int(op.split(':')[1], 16)
            assert frame != table[key]
            table[key] = frame
            published = True
        elif op == 'inv':
            assert published and not running and not queued and not synced
            queued.append(('inv', key))
        elif op == 'fence':
            assert not running and len(queued) == 1 and queued[0][0] == 'inv'
            queued.append(('fence', None))
        elif op == 'wait':
            assert not running and queued and queued[-1][0] == 'fence' and not synced
            waits += 1
        else:
            assert op == 'reuse' and not running and drained and published and synced
            assert not pending and not queued and key not in cache and 8 not in table.values()
            reused = running = True
        assert issues - commits == len(pending) and len(pending) <= 1
        ownership = 'reused' if reused else 'safe' if synced else 'held' if published else 'mapped'
        out.update({'Run': str(int(running)), 'Open': str(len(pending)), 'PTE base': f'{table[key] << 12:X}',
                    'Old page': ownership})
        if key in cache:
            out['TLB base'] = f'{cache[key] << 12:X}'
        _check(t, i, {'Driver', 'Notice', 'IOVA', 'Byte'}, out)
    assert reused and synced and running and cache == table and not pending and not queued
    assert issues == commits == len(ram) == 2 and len({pa >> 12 for pa in ram}) == 2


lesson('iommu/remap', 'new', 'IOMMU: drain DMA and wait before page reuse',
       'Move a live IOVA from frame 8 to frame 0xB. Distinguish a stopped engine, a drained write, a published PTE and a completed invalidation.',
       'DMA IOMMU IOTLB remap quiesce drain publish invalidate IOTINVAL.VMA IOFENCE.C completion cqh reuse ordering no ATS',
       'One local engine, one IOMMU and no aliases, ATS or device translation cache. A writable non-global 4 KiB leaf in host space PSCID 3 maps page 1 to frame 8, already cached. Only that leaf changes. This platform can stop new work and drain old DMA through the fabric. PTE stores are coherent and ordered before commands; commands succeed. Addresses, frames and data are hex without 0x.',
       ('RISC-V IOMMU · In-memory queue interface · Page-Table cache invalidation and Command-queue Fence commands',
        _QUEUES + '#iommu-page-table-cache-invalidation-commands'),
       [('Driver', '_ stop _ map:B inv fence wait _ reuse _ _', 'Driver actions: quiesce, publish the new frame, enqueue invalidation then fence, poll, and finally release the old frame and resume.'),
        ('Notice', '_ _ drain _ _ _ _ past _ _ done', 'Platform observations: drain covers the stopped engine and fabric; past means the command head passed the fence successfully; done commits the later byte.'),
        ('IOVA', '1020 _ _ _ _ _ _ _ _ 1020 _', 'Device byte address presented on each new DMA write.'),
        ('Byte', '31 _ _ _ _ _ _ _ _ 72 _', 'Payload accepted with the corresponding IOVA, kept with its translated destination until commit.'),
        ('Run', '1 0 . . . . . . 1 . .', 'Whether the device may start new DMA after this event. Stopping does not retract an accepted write.'),
        ('Open', '=1 . 0 . . . . . . 1 0', 'Issued device writes not yet committed at the platform ordering point. Excludes command and table traffic.'),
        ('PTE base', '8000 . . B000 . . . . . . .', 'Physical buffer base in the in-memory page-table entry (PTE), not the PTE’s own address.'),
        ('TLB base', '8000 . . . . . . _ _ B000 .', 'Illustrative resident IOMMU translation. Here it survives until fence retirement; eviction could occur sooner. Empty means the next access must walk.'),
        ('Old page', 'mapped . . held . . . safe reused . .', 'Driver ownership of frame 8: mapped, reserved despite replacement, safe to release, then reassigned.'),
        ('DMA PA', '8020 _ _ _ _ _ _ _ _ B020 _', 'Physical address chosen at issue, not recomputed when the write reaches memory.'),
        ('Commit', '_ _ 8020:31 _ _ _ _ _ _ _ B020:72', 'DRAM address:data at the modeled global ordering point, not a completion packet from the device.')],
       [(2, 'Quiesce without losing the pending write', 'The warm mapping translates 0x1020 to 0x8020 and byte 0x31 enters the fabric. The driver stops new submissions and the engine acknowledges quiescence. Run falls, but Open is still 1: the accepted write owns its original destination.', 'Driver,IOVA,Run,Open,DMA PA'),
        (3, 'Drain the old path', 'The platform drain accounts for both the engine and interconnect. Here the last write commits 0x31 at 0x8020 and Open falls to 0. An IOMMU fence alone cannot catch a device request still upstream of the IOMMU.', 'Notice,Run,Open,Commit'),
        (4, 'Publish the replacement leaf', 'The driver atomically replaces the aligned leaf and orders the store before notifying the command queue. The table now says 0xB000. The IOTLB can still hold 0x8000, so the engine stays stopped and frame 8 remains reserved. A coherent PTE store is not a translation flush.', 'Driver,Run,PTE base,TLB base,Old page'),
        (7, 'Invalidate, then queue a fence', 'For this non-global host leaf, inv submits IOTINVAL.VMA with GV=0, PSCV=1, PSCID=3 and AV=1 targeting page 0x1000. The driver follows it with IOFENCE.C (PR=PW=1 for prior reads and writes). The poll still sees no completion. Enqueueing a command does not establish that it executed.', 'Driver,Notice,TLB base,Old page'),
        (9, 'Wait for proof before reuse', 'At past, the command-queue head (cqh) has advanced beyond the fence without error. Earlier commands have completed. Together with the drain this makes frame 8 safe to release. Only at reuse does the driver reassign it and reopen DMA. No device-side cache needs invalidation here.', 'Notice,Driver,Old page,TLB base,Run'),
        (11, 'Translate again from the new leaf', 'With the entry gone, the next 0x1020 write walks and refills from 0xB000. It issues at 0xB020 and later commits byte 0x72 there. The earlier 0x31 went to frame 8; changing a mapping never redirects a write already issued.', 'IOVA,Byte,TLB base,DMA PA,Commit,Open')],
       ('The drain succeeded and the driver sees cqh past inv but not past IOFENCE.C. What can it do with frame 8?',
        [('Release it after drain', 'Drain settled old payload traffic. It did not synchronize the IOMMU’s cached translation with the PTE.'),
         ('Release it after inv fetch', 'The command head can advance on fetch before the invalidation has committed. Passing an ordinary command is not a completion guarantee.'),
         ('Keep it until fence success', 'Keep DMA quiesced and the frame reserved. Here a successful advance past IOFENCE.C establishes completion of the preceding invalidation.')], 2),
       ('Suppose two old writes at 0x1020 and 0x10F0 are open when stop takes effect. One commits. When may this driver publish, and where would a fresh 0x10F0 write land after reuse?',
        'Open is still 1. Wait for the remaining write to commit to its old destination and for platform drain confirmation. Then publish, invalidate and wait for fence completion. After reuse a fresh write takes frame 0xB plus offset 0x0F0, giving 0xB0F0, not 0x80F0.'),
       _remap, ('DMA PA', 9, '8020'),
       timing='Each column samples one driver, device or platform event and shows its resulting state. Lookup and issue are combined. Width is not delay; x means absent or empty.')
