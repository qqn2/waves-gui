"""Decoded IOMMU events. State and cache annotations are not additional TLP fields."""
from kit import lesson


SPEC = 'https://docs.riscv.org/reference/iommu/v20260222/'
DATA = SPEC + 'iommu_data_structures.html'
PAGE = 4096


def identifier(text, width):
    assert text and all(c in '0123456789abcdefABCDEF' for c in text)
    value = int(text, 16)
    assert value < (1 << width)
    return value


def hx(n):
    return '_' if n is None else f'{n:X}'


def check(t, i, **observations):
    for lane, expected in observations.items():
        assert t[lane][i] == str(expected), (lane, i, expected, t[lane][i])


# The first-stage walk has reached level 0. The PTE is stored at an SPA, but
# the pointer inherited from the level above is a GPA. No combined TLB hit.
def nested_walk(t):
    guest = 7
    leaf_table = 0x30000
    gmap = {(7, 0x30000): (0xA0000, 'RW'), (7, 0x76000): (0xC1000, 'R')}
    ptes = {0xA0200: (0x76000, 'RW')}
    words = {0xC15A8: 0x6AC1}
    va = gpa = spa = leaf = None
    s1 = s2 = access = '_'
    target, finished = 'data', False
    for i, event in enumerate(t['Event']):
        assert not finished
        word = None
        if event == 'Read':
            assert va is None
            va = int(t['GVA'][i], 16)
            assert va % 4 == 0 and va >> 21 == 0
        elif event == 'Index':
            assert va is not None and gpa is None
            target = 'PTE'
            gpa = leaf_table + 8 * ((va >> 12) & 0x1FF)
        elif event == 'MapG':
            assert gpa is not None and spa is None
            base, off = divmod(gpa, PAGE)
            key = (guest, base * PAGE)
            assert key in gmap
            frame, s2 = gmap[key]
            spa = frame + off
            if target == 'data':
                assert leaf is not None
                access = ''.join(p for p in s1 if p in s2)
        elif event == 'LoadPTE':
            assert target == 'PTE' and 'R' in s2 and spa in ptes and leaf is None
            leaf, s1 = ptes[spa]
        elif event == 'Apply':
            assert target == 'PTE' and leaf is not None and 'R' in s1
            target, gpa, spa, s2 = 'data', leaf + va % PAGE, None, '_'
        elif event == 'Fetch':
            assert target == 'data' and 'R' in access and spa in words
            word, finished = words[spa], True
        else:
            assert False, event
        check(t, i, GVA=hx(va), Object=target, GPA=hx(gpa), SPA=hx(spa),
              Leaf=hx(leaf), S1=s1, S2=s2, Effective=access, Word=hx(word))
    assert finished and access == 'R' and spa % PAGE == va % PAGE


lesson('iommu/two-stage', 'new', 'Two-stage IOMMU: translate the page-table read too',
       'Follow a guest virtual read through two different guest physical addresses: one locates a PTE and one locates the word.',
       'nested DMA guest virtual address GVA GPA SPA hypervisor VS-stage G-stage Sv39 Sv39x4 leaf PTE permissions',
       'A RISC-V IOMMU serves one unprivileged 4-byte read for guest GSCID 7, process context PSCID 3. Guest Sv39 and hypervisor Sv39x4 use 4 KiB leaves. Upper levels are resolved: the guest level-0 table starts at GPA 0x30000. Valid user mappings have A/D bits set; no ATS, MSI or combined cache hit. Addresses and data are hex; x means not applicable or not yet known.',
       ('RISC-V IOMMU · Process to translate an IOVA, steps 17–19 (Two-Stage Address Translation)', DATA + '#P2IOVA'),
       [('Event', 'Read Index MapG LoadPTE Apply MapG Fetch', 'One logical operation. MapG applies the hypervisor’s second stage to the current GPA.'),
        ('GVA', '405A8 . . . . . .', 'Guest virtual byte address saved from the untranslated DMA read.'),
        ('Object', 'data PTE . . data . .', 'What the walker is locating: guest page-table entry (PTE) or requested data.'),
        ('GPA', '_ 30200 . . 765A8 . .', 'Guest physical byte address for this object, before the hypervisor mapping.'),
        ('SPA', '_ _ A0200 . _ C15A8 .', 'System physical byte address after the G-stage lookup (supervisor physical in RISC-V terminology).'),
        ('Leaf', '_ _ _ 76000 . . .', 'Decoded guest frame base from the stage-one leaf, not the raw 64-bit PTE.'),
        ('S1', '_ _ _ RW . . .', 'Read/write rights that the guest leaf grants for the original data access.'),
        ('S2', '_ _ RW . _ R .', 'Hypervisor rights for the current object. Reading a PTE and reading the data are separate accesses.'),
        ('Effective', '_ _ _ _ _ R .', 'Intersection of both data mappings’ read/write rights, not the rights of the page-table page.'),
        ('Word', '_ _ _ _ _ _ 6AC1', '32-bit word returned for the DMA read, leading zeros omitted.')],
       [(2, 'Index the guest’s last table', 'Split 0x405A8 into virtual page 0x40 and byte offset 0x5A8. Bits 20:12 select slot 0x40. Each Sv39 entry occupies 8 bytes, so its guest address is 0x30000 + 0x200 = 0x30200.', 'Event,GVA,Object,GPA'),
        (4, 'Translate the pointer before loading the entry', 'The table belongs to the guest. G-stage maps GPA page 0x30000 to system page 0xA0000 with read permission. The walker reads at 0xA0200 and finds a read/write leaf pointing to guest frame 0x76000. No application data has returned.', 'Object,GPA,SPA,S2,Leaf,S1'),
        (5, 'Restore the data offset', 'The PTE’s offset 0x200 has served its purpose. Add the original 0x5A8 to 0x76000 instead. The result 0x765A8 still belongs to guest 7, not to the system address space.', 'GVA,Leaf,Object,GPA'),
        (7, 'Check the second mapping for the word', 'In guest 7 the hypervisor maps 0x76000 to 0xC1000 read-only. RW intersected with R permits the read at 0xC15A8. Only this access returns 0x6AC1. Another guest’s mapping of the same GPA need not agree.', 'GPA,SPA,S1,S2,Effective,Word')],
       ('Just after LoadPTE, which address must next go through the hypervisor’s data mapping?',
        [('0x765A8', 'The guest frame 0x76000 takes the original byte offset 0x5A8.'),
         ('0xA0200', 'This system address held the entry the walker just read.'),
         ('0x76200', '0x200 is the slot offset within the table, not the offset within the data page.')], 0),
       ('The guest moves its level-0 table to GPA 0x31000, backed at SPA 0xB4000. The leaf is unchanged. For a read at GVA 0x405BC, where are the PTE and the word?',
        'Slot 0x40 is unchanged: the PTE moves to GPA 0x31200, SPA 0xB4200. The data follows GPA 0x765BC to SPA 0xC15BC. Moving the table did not move the mapped frame.'),
       nested_walk, ('SPA', 5, 'C1200'),
       timing='Each position completes one walk operation. State is shown afterward; MapG hides a whole second-stage walk, not one clock.')


# Requests supply identities and VAs. Only the outstanding table recovers
# ownership at completion; the PASID is not a second namespace for PCIe tags.
def process_reads(t):
    contexts = {(0x300, 0x11): 'A', (0x300, 0x22): 'B'}
    maps = {('A', 4): 0x91000, ('B', 4): 0xC2000}
    memory = {0x91034: 0xA011, 0x91038: 0xA012, 0xC2034: 0xB022}
    pending, received, freed = {}, set(), set()
    reused = False
    for i, event in enumerate(t['TLP']):
        rid, tag = (int(t[k][i], 16) for k in ('RID', 'Tag'))
        key = (rid, tag)
        addr = word = None
        if event == 'MRd':
            assert key not in pending and 0 <= tag < 32
            binding = (rid, int(t['PASID'][i], 16))
            assert binding in contexts
            owner = contexts[binding]
            va = int(t['VA'][i], 16)
            vpn, off = divmod(va, PAGE)
            assert off % 4 == 0 and (owner, vpn) in maps
            addr = maps[owner, vpn] + off
            assert addr in memory
            pending[key] = (owner, addr)
            reused |= key in freed
        else:
            assert event == 'CplD' and key in pending
            check(t, i, PASID='_', VA='_')
            owner, saved = pending.pop(key)
            word = memory[saved]
            freed.add(key)
            received.add((owner, saved))
        check(t, i, Owner=owner, SPA=hx(addr), Word=hx(word), Open=len(pending))
    assert reused and not pending and len(received) == len(memory)


lesson('iommu/pasid', 553, 'PASID: two processes share one PCIe function',
       'Translate the same VA for two processes, then route their returning words even when a freed tag changes owners.',
       'SVA shared virtual addressing process address space ID PASID prefix PCIe RID tag completion DMA context',
       'Function 03:00.0 (RID 0x0300) has two live process bindings, PASID 0x11 → A and 0x22 → B. Unprivileged, untranslated reads use 4 KiB process mappings with no guest stage or device cache. Each aligned 4-byte read gets one successful CplD. IDs, addresses and words are hex; Open is a count. x means absent here.',
       ('Linux x86 SVA with ENQCMD · Shared Hardware Workqueues and Process Address Space Tagging',
        'https://docs.kernel.org/arch/x86/sva.html#shared-hardware-workqueues'),
       [('TLP', 'MRd MRd CplD MRd CplD CplD', 'Memory Read request or Completion with Data, in observed packet order.'),
        ('RID', '0300 0300 0300 0300 0300 0300', 'Requester ID of the same function, repeated in its completions.'),
        ('PASID', '11 22 _ 11 _ _', 'Process Address Space ID supplied with the request. The return path here needs no PASID.'),
        ('VA', '4034 4034 _ 4038 _ _', 'Process virtual byte address supplied by the device, not echoed in full by a CplD.'),
        ('Tag', '05 09 09 09 05 09', 'Read identifier allocated within this requester and returned by the completer.'),
        ('Owner', 'A B B A A A', 'Internal job owner selected by the binding on MRd or recovered from the tag table on CplD.'),
        ('SPA', '91034 C2034 _ 91038 _ _', 'System physical target computed by the IOMMU for each read, not an extra TLP field.'),
        ('Word', '_ _ B022 _ A011 A012', '32-bit read data on a completion, omitting leading zeros.'),
        ('Open', '1 2 1 2 1 0', 'Number of live (RID, Tag) entries after this packet, initially zero.')],
       [(2, 'Hold function and VA constant', 'A maps page 0x4000 to 0x91000; B maps it to 0xC2000. Adding the same 0x034 offset sends the reads to 0x91034 and 0xC2034. Save A under tag 05 and B under 09. Their PASIDs select mappings, not independent tag pools.', 'RID,PASID,VA,SPA,Tag,Open'),
        (3, 'Resolve the younger read first', 'The pair (0300, 09) finds B, so deliver 0xB022 there. All four bytes arrived. Free only tag 09; the read using 05 is still outstanding.', 'TLP,RID,Tag,Owner,Word,Open'),
        (4, 'Give the released tag to A', 'A now reads 0x4038. Its binding still selects frame 0x91000, even though tag 09 last belonged to B. Record the new target 0x91038 under (0300, 09).', 'PASID,VA,Tag,Owner,SPA,Open'),
        (6, 'Look up both A jobs separately', 'Tag 05 returns 0xA011 for 0x4034; the new 09 returns 0xA012 for 0x4038. Both go to A, but each entry identifies a different destination in A’s work queue. The table is empty again.', 'Tag,Owner,Word,Open')],
       ('After the third MRd, what would a CplD for (0300, 09) deliver if it arrived before tag 05?',
        [('0xB022 to B', 'That lifetime of tag 09 ended when the earlier complete word reached B.'),
         ('0xA011 to A', 'A owns this word too, but it is outstanding under 05.'),
         ('0xA012 to A', 'The new 09 entry points to A’s 0x91038, independent of arrival order.')], 2),
       ('Both processes next read VA 0x4FEC, with A using 09 and B using 05. Which physical addresses and return keys should the scoreboard record?',
        'A: 0x91000 + 0xFEC = 0x91FEC under (0300, 09). B: 0xC2000 + 0xFEC = 0xC2FEC under (0300, 05). The page offset comes from the VA; neither tag changes the translation.'),
       process_reads, ('Owner', 5, 'B'),
       timing='Each position samples one TLP. MRd includes its resolved target; Owner and Open reflect processing that packet, not link latency.')


# Translation and memory responses use distinct kinds of pending request.
def ats_reads(t):
    mapping = {0x2A000: (0x9D000, 'R')}
    memory = {0x9D05C: 0x1357, 0x9DF10: 0xCAFE}
    atc, pending = {}, {}
    job = None
    hits = fills = retired = 0
    for i, event in enumerate(t['Event']):
        address = word = None
        attr = grant = lookup = '_'
        tag = t['Tag'][i]
        if tag != '_':
            tag = identifier(tag, 8)  # Conventional, non-extended tag field in this model.
        if event == 'Read':
            assert job is None and not pending and tag == '_'
            job = int(t['VA'][i], 16)
            assert job % 4 == 0
            page, offset = job & -PAGE, job % PAGE
            lookup = 'hit' if page in atc else 'miss'
            hits += int(page in atc)
        else:
            assert job is not None and tag != '_'
            check(t, i, VA='_')
            if event == 'ATreq':
                assert not pending and page not in atc and page in mapping
                attr, address = '01', page
                pending[tag] = ('ATS', address)
            elif event == 'ATcpl':
                assert tag in pending and pending[tag][0] == 'ATS'
                _, asked = pending.pop(tag)
                frame, rights = mapping[asked]
                assert 'R' in rights and not frame % PAGE
                atc[asked] = frame, rights
                grant = f'{hx(frame)}/{rights}'
                fills += 1
            elif event == 'MRd':
                assert not pending and page in atc and 'R' in atc[page][1]
                address = atc[page][0] + offset
                assert address in memory
                attr = '10'
                pending[tag] = ('DMA', address)
            else:
                assert event == 'CplD' and tag in pending and pending[tag][0] == 'DMA'
                _, saved = pending.pop(tag)
                word = memory[saved]
                job = None
                retired += 1
        state = 'empty' if not atc else hx(atc[page][0])
        check(t, i, Lookup=lookup, AT=attr, Address=hx(address), Grant=grant,
              ATC=state, Open=len(pending), Word=hx(word))
    assert not pending and job is None and fills == hits == 1 and retired == 2


lesson('iommu/ats', 552, 'PCIe ATS: fill the ATC, then read the word',
       'Distinguish a translation completion from read data and use one cached grant for two offsets on the same page.',
       'PCIe address translation services ATC DevATC device TLB translated DMA translation agent request AT field R W',
       'ATS is enabled for one trusted function and one address space, without PASID. The RISC-V IOMMU returns a system address (T2GPA=0), one 4 KiB entry, read-only, translated access allowed. Page 0x2A000 maps to 0x9D000. The ATC starts empty and stays coherent; each 4-byte read gets one completion. Hex except binary AT and count Open; x means no such field or event.',
       ('RISC-V IOMMU · PCIe ATS translation request handling and translation control (tc)', DATA + '#ATS_FAULTS'),
       [('Event', 'Read ATreq ATcpl MRd CplD Read MRd CplD', 'Local work arrival, ATS request/completion, or actual PCIe Memory Read and its data completion.'),
        ('VA', '2A05C _ _ _ _ 2AF10 _ _', 'Original virtual byte address on entry to the device, retained with the job.'),
        ('Lookup', 'miss _ _ _ _ hit _ _', 'Result of checking the device Address Translation Cache (ATC) for the arriving job.'),
        ('Tag', '_ 06 06 07 07 _ 08 08', 'Request tag and corresponding completion tag for this one function.'),
        ('AT', '_ 01 _ 10 _ _ 10 _', 'Request Address Type in binary: 01 asks for translation; 10 marks a translated memory access.'),
        ('Address', '_ 2A000 _ 9D05C _ _ 9DF10 _', 'Decoded page base on an ATS request or system byte address on a translated MRd.'),
        ('Grant', '_ _ 9D000/R _ _ _ _ _', 'Translation completion metadata: translated page and granted permission. R permits reads only.'),
        ('ATC', 'empty . 9D000 . . . . .', 'Cached target base for virtual page 0x2A000 after the event; R is retained alongside it.'),
        ('Open', '0 1 0 1 0 0 1 0', 'Outstanding non-posted requests, excluding jobs that have not issued a packet.'),
        ('Word', '_ _ _ _ 1357 _ _ CAFE', 'Application data from the memory read, not the bytes that encode an ATS entry.')],
       [(2, 'Save the offset on a miss', 'The device needs the word at 0x2A05C. It saves 0x05C with the job and uses tag 06 to ask the translation agent about page 0x2A000. AT=01 identifies a lookup, not a fetch of that word.', 'Event,VA,Lookup,Address,AT,Tag'),
        (3, 'Retire only the translation request', 'Tag 06 brings back an entry: page 0x9D000, 4 KiB, read allowed. Store it under the original virtual page. Open reaches zero, yet the job has no word. The completion carried translation metadata.', 'Event,Tag,Grant,ATC,Open,Word'),
        (5, 'Issue the actual read', 'The device checks R and adds 0x05C to the cached base. The MRd at 0x9D05C uses AT=10 and tag 07. The matching CplD, not the ATcpl, supplies 0x1357.', 'ATC,AT,Address,Tag,Word'),
        (8, 'Reuse the mapping, not the data', '0x2AF10 is still in page 0x2A000. An ATC hit eliminates another translation exchange. A new read at 0x9D000 + 0xF10 = 0x9DF10 still has to return the second word, 0xCAFE.', 'VA,Lookup,AT,Address,Tag,Word')],
       ('A third read arrives at VA 0x2AFFC with this entry still valid. What goes out next?',
        [('AT=01 for 0x2A000', 'The existing readable entry already covers all four bytes.'),
         ('AT=10 for 0x9DFFC', '0xFFC is the last aligned word offset in this 4 KiB translation.'),
         ('AT=10 for 0x9DF10', 'The ATC stores a page mapping, not the previous read’s offset.')], 1),
       ('Two consecutive 4-byte jobs start at 0x2AFFC and 0x2B000. With no prefetch and an initially valid 0x2A000 entry only, how many requests are needed if the next translation also succeeds?',
        'Three: an MRd at 0x9DFFC, an ATS request for 0x2B000, then an MRd at the newly granted base plus zero. Adjacent virtual pages do not imply adjacent system frames.'),
       ats_reads, ('Word', 2, '1357'),
       timing='Sample a local job or one decoded packet per position. Cache and outstanding count update after it; packet spacing is not latency.')


# Model two independently tagged caches. The two fences are successful software-
# observed completions, not submissions. The device is quiesced throughout.
def invalidate(t):
    rid, victim, other, page = 0x300, 0x11, 0x22, 0x4000
    pscid = {victim: 3, other: 4}
    pte = {(3, page): 0x91000, (4, page): 0xC2000}
    io = pte.copy()
    dev = {(rid, pid, page): pte[ctx, page] for pid, ctx in pscid.items()}
    a, da, db = (pscid[victim], page), (rid, victim, page), (rid, other, page)
    old = pte[a]
    active = {(rid, 5): old + 0x34}
    stopped = first = acked = last = reused = False
    outstanding = {}
    for i, event in enumerate(t['Event']):
        scope, va, token = t['Scope'][i], t['Page'][i], t['InvID'][i]
        if event not in ('Stop', 'Clear', 'VMA', 'InvReq'):
            assert scope == '_'
        if event not in ('Clear', 'VMA', 'InvReq'):
            assert va == '_'
        if event not in ('InvReq', 'InvCpl'):
            assert token == '_'
        if event == 'Stop':
            assert not stopped and scope == f'P{victim:X}'
            stopped = True
        elif event == 'RdCpl':
            assert stopped and (rid, 5) in active
            active.pop((rid, 5))
        elif event == 'Clear':
            assert stopped and not active and scope.startswith('P')
            pid = int(scope[1:], 16)
            assert pid in pscid and (pscid[pid], int(va, 16)) == a and a in pte
            del pte[a]
        elif event == 'VMA':
            assert scope.startswith('S') and a not in pte
            key = int(scope[1:], 16), int(va, 16)
            assert key in io and key not in pte
            del io[key]
        elif event == 'F1':
            assert a not in pte and a not in io and not outstanding and not first
            first = True
        elif event == 'InvReq':
            assert first and not acked and not outstanding and scope.startswith('P') and token.startswith('req')
            key = rid, int(scope[1:], 16), int(va, 16)
            itag = identifier(token[3:], 5)
            assert 0 <= itag < 32 and key == da and key in dev
            outstanding[rid, itag] = key
        elif event == 'Evict':
            assert len(outstanding) == 1
            key = next(iter(outstanding.values()))
            assert key in dev and not active
            del dev[key]
        elif event == 'InvCpl':
            assert token.startswith('ack')
            cookie = rid, identifier(token[3:], 5)
            assert cookie in outstanding and outstanding[cookie] not in dev
            outstanding.pop(cookie)
            acked = True
        elif event == 'F2':
            assert first and acked and not outstanding and not last
            last = True
        else:
            assert event == 'Reuse' and not reused and last and stopped and not active
            assert all(old not in store.values() for store in (pte, io, dev))
            reused = True
        safe = stopped and not active and first and not outstanding and acked and last
        assert db in dev and (pscid[other], page) in io
        check(t, i, Reads=len(active), PTE_A=hx(pte.get(a)), IOTLB_A=hx(io.get(a)),
              ATC_A=hx(dev.get(da)), ATC_B=hx(dev[db]), Wait=len(outstanding),
              Frame='used' if reused else 'safe' if safe else 'hold')
    assert reused and not outstanding and not active


lesson('iommu/device-invalidation', 'new', 'Device-TLB invalidation: when can the frame be reused?',
       'Retire one mapping from the IOMMU and the device, then identify the first software-visible point at which reuse is safe.',
       'ATS.INVAL IOTINVAL.VMA IOFENCE.C IOTLB IOATC ATC DevATC PCIe invalidation completion PASID PSCID drain unmap',
       'One RISC-V IOMMU, one segment, ATS function 03:00.0. Non-global 4 KiB leaves, second stage Bare. At VA 0x4000, A (PASID 11, PSCID 03) maps 0x91000 and B (22, 04) maps 0xC2000. Both caches are warm and evict precisely here. Only A can reach the old frame: one read outstanding, no writes, pending ATS lookups or other users. IDs and addresses are hex. x means absent, including an empty mapping.',
       ('RISC-V IOMMU · Device Address Translation Cache invalidations; see also IOFENCE.C and ATS.INVAL',
        SPEC + 'iommu_sw_guidelines.html#device-address-translation-cache-invalidations'),
       [('Event', 'Stop RdCpl Clear VMA F1 InvReq Evict InvCpl F2 Reuse', 'Ordered actions. VMA executes IOTINVAL.VMA; F1 and F2 are successfully observed IOFENCE.C completions.'),
        ('Scope', 'P11 _ P11 S03 _ P11 _ _ _ _', 'P identifies the function’s PASID, S the IOMMU process context ID (PSCID). They name A in different namespaces.'),
        ('Page', '_ _ 4000 4000 _ 4000 _ _ _ _', 'Virtual page base for the PTE change or invalidation, not the system frame being retired.'),
        ('InvID', '_ _ _ _ _ req3 _ ack3 _ _', 'Decoded ATS invalidation tag 3 and matching acknowledgement for this function. One response suffices here; not a read tag.'),
        ('Reads', '1 0 . . . . . . . .', 'Old DMA reads still in flight. Stop blocks new work but does not retire a request.'),
        ('PTE_A', '91000 . _ _ _ _ _ _ _ _', 'Frame in A’s published page-table entry. Clear includes making the invalid PTE visible to the IOMMU.'),
        ('IOTLB_A', '91000 . . _ _ _ _ _ _ _', 'A’s cached translation inside the IOMMU (IOATC), a possible source for an ATS refill.'),
        ('ATC_A', '91000 . . . . . _ _ _ _', 'A’s copy in the endpoint’s device TLB, independent of the IOMMU cache.'),
        ('ATC_B', 'C2000 . . . . . . . . .', 'B’s device entry for the same virtual page. This implementation retains unrelated entries.'),
        ('Wait', '0 . . . . 1 . 0 . .', 'ATS invalidations awaiting their matching device response, not the command queue head.'),
        ('Frame', 'hold . . . . . . . safe used', 'Software’s state for system frame 0x91000: reserved, eligible for release, then reassigned.')],
       [(2, 'Stop new work and drain the old read', 'The driver quiesces A’s DMA and translation requests. Its last read at 0x91034 still has to return. RdCpl retires it. This platform has no other traffic to drain; a command fence alone cannot catch requests still upstream of the IOMMU.', 'Event,Scope,Reads,Frame'),
        (5, 'Make the IOMMU stop supplying the old page', 'Publish A’s cleared PTE before issuing IOTINVAL.VMA for PSCID 03, VA 0x4000 (GV=0, PSCV=AV=1). The IOTLB copy disappears. Wait for F1 before sending the device invalidation: an ATS refill must not recover the old translation from the IOMMU.', 'Event,Scope,Page,PTE_A,IOTLB_A,ATC_A'),
        (7, 'Address the endpoint copy separately', 'ATS.INVAL targets RID 0300, PASID 11 (PV=1), page 0x4000. The device drops A’s entry, not B’s. Even with the entry gone locally, tag 3 is still outstanding at the IOMMU. Software cannot infer completion from command fetch.', 'Scope,Page,InvID,ATC_A,ATC_B,Wait'),
        (9, 'Match the response and observe the fence', 'The device’s Invalidation Completion covers tag 3, taking Wait to zero. F2 is a successful IOFENCE.C with prior reads and writes ordered (PR=PW=1), no timeout. Now software knows its earlier ATS command finished and the old frame can be released.', 'Event,InvID,Wait,Reads,Frame'),
        (10, 'Return just one frame', 'The allocator reassigns 0x91000. A remains stopped and unmapped. B’s retained 0xC2000 entry never pointed to the released storage; clearing the same VA in every process was unnecessary.', 'PTE_A,IOTLB_A,ATC_A,ATC_B,Frame')],
       ('In this driver, which observation first authorizes reuse of 0x91000?',
        [('Successful F2', 'The old read is drained, both invalidations finished, and software has observed the final ordering point.'),
         ('Successful F1', 'Only the IOMMU side has been synchronized. A’s device copy is still present.'),
         ('Local Evict', 'The acknowledgement is still outstanding. Device-internal state is not the driver’s completion indication.')], 0),
       ('Suppose a second ATS function also cached A’s mapping. Both functions are quiescent and share the same IOMMU context. After F1, how many targets and responses are needed if each takes one request and returns one acknowledgement?',
        'Send two scoped invalidations, one per function with its own binding. The first matching response leaves one outstanding; the second leaves zero. A successful final fence covering both commands can then authorize reuse under the same drain assumptions.'),
       invalidate, ('Frame', 7, 'safe'),
       timing='Each position ends one action or observed completion. Cache rows show post-action contents; columns do not set queue or fabric latency.')


# A missing leaf produces a successful translation response without rights.
# The service path updates memory, never the endpoint ATC or its payload.
def page_service(t):
    rid, pid = 0x300, 0x11
    backing = {(rid, pid, 0x6E000): (0xD8000, 'R')}
    memory = {0xD8124: 0x5A3C}
    table, visible, atc, tags, groups = {}, {}, {}, {}, {}
    state, job, tries = 'idle', None, 0
    for i, event in enumerate(t['Event']):
        tag, group = t['Tag'][i], t['Group'][i]
        if tag != '_':
            tag = identifier(tag, 8)
        if group != '_':
            group = identifier(group, 9)
        address = word = None
        last = result = '_'
        if event not in ('ATreq', 'ATcpl', 'MRd', 'CplD'):
            assert tag == '_'
        else:
            assert tag != '_'
        if event not in ('PageReq', 'PRGresp'):
            assert group == '_'
        if event == 'Read':
            assert state == 'idle'
            job = int(t['Address'][i], 16)
            assert job % 4 == 0
            key = rid, pid, job & -PAGE
            assert key in backing
            address, state = job, 'need'
        elif event == 'ATreq':
            assert state in ('need', 'retry') and not tags and not groups and key not in atc
            address, state = key[2], 'ATS'
            tags[rid, tag] = ('ATS', key)
            tries += 1
        elif event == 'ATcpl':
            assert state == 'ATS' and tags.get((rid, tag)) == ('ATS', key)
            tags.pop((rid, tag))
            entry = visible.get(key)
            if entry and 'R' in entry[1]:
                atc[key] = entry
                result, state = 'SC:' + entry[1], 'ready'
            else:
                result, state = 'SC:--', 'page'
        elif event == 'PageReq':
            assert state == 'page' and not groups and group != '_'
            groups[rid, pid, group] = key
            address, last, state = key[2], '1', 'group'
        elif event == 'Install':
            assert state == 'group' and key in groups.values() and key not in table
            table[key] = backing[key]
        elif event == 'Sync':
            assert state == 'group' and key in table and key not in visible
            visible[key] = table[key]
        elif event == 'PRGresp':
            cookie = rid, pid, group
            assert state == 'group' and groups.get(cookie) == key and key in visible and not atc
            groups.pop(cookie)
            result, state = 'Success', 'retry'
        elif event == 'MRd':
            assert state == 'ready' and not tags and not groups and 'R' in atc[key][1]
            address = atc[key][0] + job % PAGE
            assert address in memory
            tags[rid, tag] = ('DMA', address)
            state = 'DMA'
        else:
            assert event == 'CplD' and state == 'DMA' and (rid, tag) in tags
            kind, saved = tags.pop((rid, tag))
            assert kind == 'DMA'
            word, result, state = memory[saved], 'SC', 'done'
        check(t, i, Address=hx(address), Last=last, Result=result,
              PTE=hx(table[key][0]) if key in table else 'none',
              ATC=hx(atc[key][0]) if key in atc else 'empty', Job=state, Word=hx(word))
    assert state == 'done' and tries == 2 and not tags and not groups and visible == atc


lesson('iommu/pri', 554, 'PCIe PRI: service a page, retry ATS, then fetch data',
       'Keep one read parked across a Page Request Group response and identify the separate events that grant access and return its word.',
       'PRI page request interface PRG response PASID last request ATS page fault retry translation DMA read demand paging',
       'PCIe function 03:00.0 and a RISC-V IOMMU enable ATS and PRI. PASID 0x11 identifies the request and is required on the group response. One read, one missing 4 KiB user page, one request in group 06. The OS can supply read-only frame 0xD8000. T2GPA=0, empty ATC, no negative caching here. Numbers are hex; x means no relevant field or value.',
       ('RISC-V IOMMU · PCIe ATS Page Request handling and preceding translation request handling', DATA + '#ATS_PRI'),
       [('Event', 'Read ATreq ATcpl PageReq Install Sync PRGresp ATreq ATcpl MRd CplD', 'Job arrival, ATS packets, PRI Page Request, host service, Page Request Group Response, then retry and data packets.'),
        ('Address', '6E124 6E000 _ 6E000 _ _ _ 6E000 _ D8124 _', 'Original job VA, requested virtual page for ATS or PRI, or translated byte address on the MRd.'),
        ('Tag', '_ 02 02 _ _ _ _ 03 03 04 04', 'Non-posted transaction tag. Each completion matches a request of the same kind under RID 0300.'),
        ('Group', '_ _ _ 06 _ _ 06 _ _ _ _', 'PRI Page Request Group index carried by the request and response, separate from Tag.'),
        ('Last', '_ _ _ 1 _ _ _ _ _ _ _', 'Last Request in PRG. This single read request closes group 06 for a response.'),
        ('Result', '_ _ SC:-- _ _ _ Success _ SC:R _ SC', 'SC is successful completion. ATS suffix -- grants neither read nor write; R grants read. Success is the PRI group status.'),
        ('PTE', 'none . . . D8000 . . . . . .', 'Software’s first-stage leaf for page 0x6E000. Sync makes the update usable by the translation agent.'),
        ('ATC', 'empty . . . . . . . D8000 . .', 'Readable system frame cached at the device. A reply without rights supplies no usable translation.'),
        ('Job', 'need ATS page group . . retry ATS ready DMA done', 'Device job after the event: needs translation, waiting for ATS, needs service, waiting for group, retry eligible, ready to issue, awaiting data or complete.'),
        ('Word', '_ _ _ _ _ _ _ _ _ _ 5A3C', 'Application word delivered by the data completion only, omitting leading zeros.')],
       [(3, 'Distinguish packet success from permission', 'Keep the read at 0x6E124 parked with offset 0x124. Tag 02 asks about page 0x6E000. The missing leaf produces a successful ATS completion with R=W=0. Its address is unspecified, so the device has no readable ATC entry.', 'Address,Tag,Result,ATC,Job'),
        (4, 'Ask for page service, not data', 'The endpoint sends a read Page Request for 0x6E000 under PASID 11 and group 06. Last=1 ends this one-request group. The IOMMU queues it for software; no Memory Read has issued.', 'Event,Address,Group,Last,Job'),
        (7, 'Close the group after host service', 'The OS installs frame 0xD8000 and synchronizes the mapping, including required IOMMU maintenance. The endpoint matches Success by function, PASID and group 06. This releases the job to retry. The response did not deliver a frame or fill the ATC.', 'Event,PTE,Group,Result,ATC,Job'),
        (9, 'Obtain permission on a fresh lookup', 'The device asks again for 0x6E000 under tag 03. Only this translation completion supplies 0xD8000 with R set. The job is ready to issue, but Word is still empty.', 'Address,Tag,Result,ATC,Job,Word'),
        (11, 'Return the original word', 'Add the saved offset: 0xD8000 + 0x124 = 0xD8124. The translated MRd (AT=10) uses tag 04. Its successful CplD delivers 0x5A3C and finally retires the job.', 'Event,Address,Tag,Job,Word')],
       ('Immediately after group 06 reports Success, which transaction advances this parked read?',
        [('MRd at 0xD8124', 'The host knows the frame, but the endpoint still lacks a readable translation.'),
         ('Another Page Request for 06', 'The group has finished. A new service request is not the next step on this path.'),
         ('ATS lookup of 0x6E000', 'A new translation request obtains the current page and rights before the device issues DMA.')], 2),
       ('Suppose the OS instead supplies frame 0xE3000 and the retry grants R. Which address changes on the wire, and how many non-posted requests did this one word cost?',
        'Both ATS requests and the Page Request still name 0x6E000. The retry returns the new frame, so the translated MRd targets 0xE3124. There were three non-posted requests: two ATS lookups and one MRd. The PRI message pair uses group 06, not a fourth read tag.'),
       page_service, ('ATC', 6, 'D8000'),
       timing='Each position ends a local action or decoded packet. State updates then; host service and synchronization may each take many cycles.')
