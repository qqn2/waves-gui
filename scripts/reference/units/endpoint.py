from kit import lesson


# All hex formatting is for comparison with the decoded trace, never for stimulus.
def hx(n, width):
    return '_' if n is None else f'{n:0{width}X}'


def size_bar(t):
    cmd, bar = 0x0402, 0x90004000
    saved_cmd = saved_bar = size = None
    writable = 0xFFFFFFFF & ~(0x4000 - 1)
    probed = restored = finished = False
    for i, op in enumerate(t['Access']):
        reg, w = t['Reg'][i], t['Write'][i]
        assert not finished and reg in ('Cmd', 'BAR0')
        read = None
        if op == 'CfgRd':
            assert w == '_'
            if reg == 'Cmd':
                assert saved_cmd is None
                saved_cmd = read = cmd
            else:
                assert saved_cmd is not None and not (cmd & 2)
                read = bar
                if not probed:
                    assert saved_bar is None
                    saved_bar = read
                else:
                    assert size is None and not restored
                    mask = read & 0xFFFFFFF0
                    assert mask and (read & 0xF) == 0
                    size = (-mask) & 0xFFFFFFFF
                    assert size & (size - 1) == 0 and saved_bar % size == 0
        else:
            assert op == 'CfgWr' and w != '_' and saved_cmd is not None
            word = int(w, 16)
            if reg == 'Cmd':
                if not restored:
                    assert saved_bar is None and word == saved_cmd & ~2
                else:
                    assert bar == saved_bar and word == saved_cmd
                    finished = True
                cmd = word
            else:
                assert not (cmd & 2) and saved_bar is not None
                if not probed:
                    assert word == 0xFFFFFFFF
                    probed = True
                else:
                    assert size and not restored and word == saved_bar
                    restored = True
                bar = word & writable
        assert not (cmd & 2) or not probed or restored
        assert t['Read'][i] == hx(read, 4 if reg == 'Cmd' else 8)
        assert t['MSE'][i] == str((cmd >> 1) & 1)
        assert t['BAR0'][i] == hx(bar, 8) and t['Bytes'][i] == hx(size, 4)
    assert finished and (cmd, bar) == (saved_cmd, saved_bar) and size == 1 << 14


lesson('pcie/bar-size', 'new', 'PCIe BAR sizing: restore the base before enabling decode',
       'Follow an enumerator through a temporary BAR write and infer the aperture without leaving a new mapping behind.',
       'PCIe enumeration base address register configuration memory space enable MSE sizing mask alignment',
       'Fictitious non-FLIT endpoint, quiescent and exclusively owned by the enumerator. Command starts at 0402 (bus mastering and I/O off). BAR0 is a fixed 32-bit non-prefetchable memory BAR at 90004000; only bits 31:14 are writable. Hex throughout. No 64-bit pair, ROM, VF or live access.',
       ('Linux v6.12 · probe.c · __pci_read_base and pci_size',
        'https://github.com/torvalds/linux/blob/v6.12/drivers/pci/probe.c#L176-L256'),
       [('Access', 'CfgRd CfgWr CfgRd CfgWr CfgRd CfgWr CfgWr', 'One completed Configuration Read or Write by the enumerator, including any response.'),
        ('Reg', 'Cmd Cmd BAR0 BAR0 BAR0 BAR0 Cmd', 'Configuration target: 16-bit Command or the 32-bit BAR0 register.'),
        ('Write', '_ 0400 _ FFFFFFFF _ 90004000 0402', 'Host write operand. A blank (x) means no write.'),
        ('Read', '0402 _ 90004000 _ FFFFC000 _ _', 'Value returned to software; x on writes. Configuration still works with memory decode off.'),
        ('MSE', '1 0 . . . . 1', 'Command bit 1 after this access: Memory Space Enable gates memory decoding.'),
        ('BAR0', '90004000 . . FFFFC000 . 90004000 .', 'Device register after the access, including its hardwired low bits. This is not a bus address being accessed.'),
        ('Bytes', '_ _ _ _ 4000 . .', 'Aperture in bytes, computed by the enumerator and retained. x until the mask read.')],
       [(2, 'Keep a copy of Command', 'At 0 the enumerator saves 0402. Clearing only bit 1 gives 0400 at 1. Bit 10 (INTx Disable) stays set. Configuration Reads still work with memory decode off.', 'Access,Reg,Read,Write,MSE'),
        (4, 'Save the base before probing', 'At 2 save 90004000. The all-ones write at 3 changes the register to FFFFC000, not FFFFFFFF: the low 14 bits cannot store ones. MSE stays low so this temporary pattern cannot select memory.', 'Reg,Read,Write,BAR0,MSE'),
        (5, 'Turn a mask into a byte count', 'At 4 remove the four memory BAR attribute bits from the readback. The address mask is FFFFC000. Invert in 32 bits and add one: 00003FFF + 1 = 4000 bytes, or 16 KiB. That is also the base alignment.', 'Read,BAR0,Bytes'),
        (7, 'Restore the mapping before decode', 'At 5 the saved base goes back while MSE is still zero. Only at 6 does restoring 0402 re-enable the original range. Discovering its size did not allocate another range.', 'Write,Reg,BAR0,MSE,Bytes')],
       ('If Command originally read 0400 instead, what should the final Command be?',
        [('0402', 'That would enable a mapping the owner had left disabled.'),
         ('0400', 'Restore the saved word. Sizing grants no permission to enable decode.'),
         ('0000', 'This would also clear the unrelated saved bit 10.')], 1),
       ('Another 32-bit memory BAR returns FFFE0000. Which aligned base could fit at or above 90010000?',
        'The mask gives 00020000 bytes (128 KiB). The candidate 90010000 is halfway through an alignment unit. The next aligned base is 90020000, covering through 9003FFFF if that space is free.'),
       size_bar, ('Bytes', 4, '2000'), scale=4,
       timing='One completed configuration operation per position. Read data belongs to that operation; register and software state are shown afterward. x means not applicable or not known yet.')


def bar_window(t):
    base, span = 0x90004000, 0x4000
    assert base % span == 0
    ram = [0] * (span // 4)
    hits = misses = reads = writes = 0
    for i, op in enumerate(t['Test']):
        address = int(t['Address'][i], 16)
        enable, data = t['MSE'][i], t['Write'][i]
        assert enable in ('0', '1') and op in ('MRd', 'MWr') and address % 4 == 0
        assert (data != '_') == (op == 'MWr')
        selected = enable == '1' and base <= address and address + 4 <= base + span
        off = index = result = None
        if selected:
            hits += 1
            off = address - base
            index = off // 4
            if op == 'MWr':
                ram[index] = int(data, 16)
                writes += 1
            else:
                result = ram[index]
                reads += 1
        else:
            misses += 1
        assert t['Hit'][i] == str(int(selected)) and t['Offset'][i] == hx(off, 4)
        assert t['Word'][i] == hx(index, 3) and t['Read'][i] == hx(result, 2)
    assert hits == reads + writes and reads and writes and misses and len(ram) == 4096


lesson('pcie/bar-window', 'new', 'PCIe BAR hit: from bus address to SRAM word',
       'Check both edges of a memory window and decide when a byte offset can safely index device RAM.',
       'PCIe BAR aperture MMIO byte address comparator memory decode MSE SRAM offset word index',
       'Fictitious non-FLIT endpoint. Firmware assigned BAR0 a 16 KiB window starting at 90004000. A decoder testbench offers aligned four-byte candidates; misses are comparisons, not failed TLPs on a link. All 4096 SRAM words start at zero. Hex data omits leading zeros; no address translation or byte masks.',
       ('QEMU v9.2.0 · pci_bar_address and pci_update_mappings · memory enable and range',
        'https://github.com/qemu/qemu/blob/v9.2.0/hw/pci/pci.c#L1494-L1573'),
       [('Test', 'MRd MRd MWr MWr MRd MRd MRd MRd', 'Candidate Memory Read or Write at the decoder, not an assertion that this function owns the address.'),
        ('MSE', '0 1 . . . . . .', 'Memory Space Enable sampled for the test. Configuration changes between tests are not drawn.'),
        ('Address', '90004024 90003FFC 90004024 90007FFC 90008000 90004024 90007FFC 90004000', 'PCIe bus byte address in hex, before subtracting the base.'),
        ('Write', '_ _ 5A C3 _ _ _ _', 'Full write word, or x for a read candidate.'),
        ('Hit', '0 0 1 1 0 1 1 1', 'One when decode is enabled and BAR0 contains the whole aligned word.'),
        ('Offset', '_ _ 0024 3FFC _ 0024 3FFC 0000', 'Byte displacement from BAR0, valid only on a hit. x is not offset zero.'),
        ('Word', '_ _ 009 FFF _ 009 FFF 000', 'SRAM word index in hex: divide the byte displacement by four.'),
        ('Read', '_ _ _ _ _ 5A C3 00', 'Local SRAM output for a read hit only; x means no read result, not a zero value.')],
       [(2, 'Qualify the address first', '90004024 falls inside the range but MSE is zero at 0. At 1 MSE is high, yet 90003FFC is one word below the base. Neither test selects SRAM.', 'MSE,Address,Hit,Word'),
        (4, 'Write two different words', 'At 2, 90004024 minus 90004000 gives byte offset 24 hex, or word 009. At 3, offset 3FFC selects word FFF. Its four bytes end exactly at 90007FFF.', 'Address,Write,Hit,Offset,Word'),
        (5, 'Exclude the first byte beyond the window', '90008000 equals base plus size. Its low 14 bits are zero, just like the base, but the upper bits differ. Truncating before checking the range would alias word 000.', 'Address,Hit,Offset,Word'),
        (8, 'Read back by local index', 'At 5 and 6, words 009 and FFF return 5A and C3 from the earlier writes. At 7 the actual base hits word 000 and returns its initial 00. Unlike a miss, that zero is valid data.', 'Test,Address,Hit,Word,Read')],
       ('With MSE high, which SRAM word does 900040A0 select?',
        [('028', 'Subtract the base and divide the A0 hex byte displacement by four.'),
         ('0A0', 'A0 is a byte displacement. The SRAM is indexed in four-byte units.'),
         ('No hit', 'This address is below 90008000 and at or above the base.')], 0),
       ('Suppose only the base moves to 91000000 and SRAM is preserved. Where is C3 now, and does 90007FFC still hit?',
        'Word FFF retains C3, so its new bus address is 91000000 + 4 × FFF = 91003FFC in hex. The old address is below the new window and no longer selects this BAR.'),
       bar_window, ('Word', 3, '3FF'), scale=4,
       timing='One independent address test per position. Sample MSE and the candidate together; show the local result in that column. A write hit updates RAM before the next test. x means no applicable value.')


def peer_write(t):
    port_lo, port_hi = 0xB0200000, 0xB02FFFFF
    base, capacity = port_lo, 0x1000
    ingress = target = None
    sent = stores = upstream = held = 0
    memory = {}
    for i, action in enumerate(t['Action']):
        a, w, rr = t['Address'][i], t['Data'][i], t['ACS RR'][i]
        assert rr in ('0', '1')
        route, root, off, value = '_', 0, None, None
        if action == 'Send':
            assert ingress is None and a != '_' and w != '_'
            ingress = int(a, 16), int(w, 16)
            assert ingress[0] % 4 == 0
            sent += 1
        else:
            assert a == w == '_'
            if action == 'Try':
                assert ingress is not None
                addr, payload = ingress
                if rr == '1' or not (port_lo <= addr and addr + 3 <= port_hi):
                    route, root, ingress = 'Root', 1, None
                    upstream += 1
                elif target is not None:
                    route = 'Hold'
                    held += 1
                else:
                    route, target, ingress = 'B', (addr, payload), None
            else:
                assert action == 'Store' and target is not None
                addr, value = target
                assert base <= addr and addr + 4 <= base + capacity
                off = addr - base
                memory[off] = value
                stores += 1
                target = None
        assert sent == stores + upstream + int(ingress is not None) + int(target is not None)
        assert t['Switch'][i] == hx(ingress[0] if ingress else None, 8)
        assert t['Route'][i] == route and t['Root TX'][i] == str(root)
        assert t['B slot'][i] == hx(target[0] if target else None, 8)
        assert t['Offset'][i] == hx(off, 3) and t['Stored'][i] == hx(value, 2)
    assert ingress is target is None and sent == stores and not upstream and held and memory


lesson('pcie/peer-write', 555, 'PCIe peer write: follow a posted MWr through a switch',
       'Decide whether a switch can forward directly to peer B, then distinguish port transfer from the later memory update.',
       'PCIe P2P peer to peer DMA switch downstream port ACS request redirect posted memory write routing',
       'Fictitious non-FLIT fabric: A and B sit on sibling ports of one switch. Platform policy permits direct P2P; other ACS controls and translation do not intervene. B’s port covers B0200000–B02FFFFF; B decodes a 4 KiB BAR at B0200000. Two one-entry slots model buffering, not PCIe credits. Hex, aligned full-word writes only.',
       ('Linux v6.12 · p2pdma.c · calc_map_type_and_dist, sibling switch ports and ACS',
        'https://github.com/torvalds/linux/blob/v6.12/drivers/pci/p2pdma.c#L539-L566'),
       [('Action', 'Send Try Send Try Store Try Store', 'Send admits A’s posted Memory Write. Try schedules the switch head. Store lets B consume its slot.'),
        ('ACS RR', '0 . . . . . .', 'Effective Access Control Services P2P Request Redirect setting on this path. Zero permits the local choice; it does not create a window.'),
        ('Address', 'B0200040 _ B0200FFC _ _ _ _', 'Bus address supplied by A only on Send; x otherwise.'),
        ('Data', '5A _ E1 _ _ _ _', 'Word carried by the new write. A queued packet retains this payload along with its address.'),
        ('Switch', 'B0200040 _ B0200FFC . . _ _', 'Address in the switch ingress slot after the action. x means empty.'),
        ('Route', '_ B _ Hold _ B _', 'Try result: transfer to B, transfer toward Root, or Hold without transferring. x means no attempt.'),
        ('Root TX', '0 . . . . . .', 'Transfer of a modeled write onto the external root-facing link, not movement inside the switch.'),
        ('B slot', '_ B0200040 . . _ B0200FFC _', 'Address buffered at B after the action. Admission here does not yet change memory.'),
        ('Offset', '_ _ _ _ 040 _ FFC', 'Byte offset written within B’s BAR on Store, x otherwise.'),
        ('Stored', '_ _ _ _ 5A _ E1', 'Data actually committed by B. This is an internal observation, not a Completion to A.')],
       [(2, 'Choose the peer port', 'At 0 A sends 5A to B0200040. That address matches B’s port window. With request redirection off, the switch moves the write to B at 1 without transmitting on the root-facing link.', 'Action,ACS RR,Address,Switch,Route,Root TX,B slot'),
        (4, 'Keep the second payload queued', 'E1 arrives at 2 for B0200FFC. At 3 the route still points to B, but B’s only slot holds the first write. Hold retains the second packet; a busy local port does not change its route.', 'Action,Data,Switch,Route,B slot,Root TX'),
        (5, 'Consume only the older write', 'At 4 B stores 5A at offset 040 and frees its slot. B0200FFC is still in the switch. The posted write has no Completion TLP reporting this store to A.', 'Action,Switch,B slot,Offset,Stored'),
        (7, 'Separate forwarding from commit', 'The next Try succeeds at 5. Only Store at 6 updates B’s final word, offset FFC, with E1. Both writes stayed below the root port; neither transfer alone proved a memory update.', 'Action,Route,Root TX,B slot,Offset,Stored')],
       ('For the same address, what would effective ACS Request Redirect change at the first Try?',
        [('Store immediately', 'B’s store is a separate local action, not a switch routing decision.'),
         ('Wait for B’s slot', 'The first slot is free. Redirection changes the path, not the slot occupancy.'),
         ('Send toward Root', 'The direct shortcut is unavailable. Whether the host path can deliver the write is a separate platform question.')], 2),
       ('Would a candidate address B0201000 match both the port window and the BAR with redirection off?',
        'It matches the port, which extends through B02FFFFF. Its BAR displacement would be 1000 hex, one byte past the last valid byte FFF. Port selection alone cannot authorize a store to B’s RAM.'),
       peer_write, ('Stored', 6, '5A'), scale=4,
       timing='One scheduled action per position, not a link cycle. Route and stores describe that action; slots show the resulting contents. Both start empty. x means empty or not applicable.')


def virtual_function(t):
    pf, first, stride, count = 0x0300, 0x10, 0x08, 2
    rids = {f'VF{j}': pf + first + j * stride for j in range(count)}
    assert len(set(rids.values())) == count and all(pf < n <= 0xFFFF for n in rids.values())
    pending = {}
    peak = 0
    finished = set()
    for i, op in enumerate(t['Packet']):
        vf, addr, rx = t['Issue'][i], t['Address'][i], t['Rx RID'][i]
        tag = int(t['Tag'][i], 16)
        assert 0 <= tag < 256
        tx = original = data = None
        owner = '_'
        if op == 'MRd':
            assert vf in rids and rx == '_' and addr != '_'
            tx = rids[vf]
            address = int(addr, 16)
            assert address % 4 == 0 and (tx, tag) not in pending
            pending[tx, tag] = vf, address
        else:
            assert op == 'CplD' and vf == addr == '_' and rx != '_'
            key = int(rx, 16), tag
            assert key in pending
            owner, original = pending.pop(key)
            data = original >> 8
            finished.add(owner)
        peak = max(peak, len(pending))
        assert t['Tx RID'][i] == hx(tx, 4) and t['Deliver'][i] == owner
        assert t['For addr'][i] == hx(original, 4) and t['Data'][i] == hx(data, 2)
        assert t['Open'][i] == str(len(pending))
    assert not pending and finished == set(rids) and peak >= 2


lesson('pcie/virtual-function', 551, 'PCIe SR-IOV: two VFs, one tag number',
       'Calculate each Virtual Function’s Requester ID and route interleaved completions even when both VFs use Tag 03.',
       'PCIe SR-IOV PF VF requester routing ID RID first VF offset stride BDF completion CplD tag',
       'Fictitious non-FLIT endpoint. Enumeration reserved distinct routing IDs and enabled two VFs. Both VFs have Bus Master Enable set and permission to read the mock host addresses. Physical Function RID 0300, First VF Offset 0010 and VF Stride 0008 are hex. Independent tag pools, one aligned word per successful read, no splits. Mock host word = byte address shifted right eight bits. No guest or IOMMU mapping is inferred.',
       ('Linux v6.12 · iov.c · pci_iov_virtfn_bus and pci_iov_virtfn_devfn',
        'https://github.com/torvalds/linux/blob/v6.12/drivers/pci/iov.c#L19-L34'),
       [('Packet', 'MRd MRd CplD MRd CplD CplD', 'An outbound Memory Read or an inbound successful Completion with Data.'),
        ('Issue', 'VF0 VF1 _ VF1 _ _', 'Zero-based Virtual Function selected to issue the request; x for a reply.'),
        ('Address', '1080 2080 _ 3080 _ _', 'Hex bus byte address carried on the read, not repeated in full by a Completion.'),
        ('Tag', '03 03 03 03 03 03', 'Request tag on each packet. The returning packet echoes it within the same Requester ID.'),
        ('Tx RID', '0310 0318 _ 0318 _ _', 'Outgoing Requester ID calculated from PF RID, offset and VF index times stride.'),
        ('Rx RID', '_ _ 0318 _ 0310 0318', 'Incoming Requester ID copied from the request, not the sender’s Completer ID.'),
        ('Deliver', '_ _ VF1 _ VF0 VF1', 'Local VF selected by the outstanding entry on a successful return.'),
        ('For addr', '_ _ 2080 _ 1080 3080', 'Original full address recovered from the pending table, not a CplD field.'),
        ('Data', '_ _ 20 _ 10 30', 'Word supplied by the mock host for the matched address, shown in hex.'),
        ('Open', '=1 2 1 2 1 0', 'Count of live (Requester ID, Tag) keys after this packet, initially zero.')],
       [(2, 'Compute two identities', 'VF0 gets 0300 + 0010 + 0 × 0008 = 0310. VF1 adds one stride to get 0318. The two reads can both use 03: the keys (0310,03) and (0318,03) occupy different entries.', 'Issue,Address,Tag,Tx RID,Open'),
        (3, 'Match the younger read', 'At 2 the echoed RID is 0318. Tag 03 therefore selects VF1’s address 2080 and the returned word is 20. VF0’s older read is still open.', 'Rx RID,Tag,Deliver,For addr,Data,Open'),
        (4, 'Reuse only the released key', 'At 3 VF1 can bind (0318,03) to 3080 because its entire earlier word arrived. This does not release or overwrite (0310,03).', 'Issue,Address,Tag,Tx RID,Open'),
        (6, 'Look up the current address', 'At 4 RID 0310 delivers 10 to VF0. At 5 the reused pair now points at 3080, so VF1 gets 30, not 20. Only after that return is the table empty.', 'Rx RID,Tag,Deliver,For addr,Data,Open')],
       ('Immediately after position 2, which VF can issue another read with Tag 03?',
        [('VF0 only', 'VF0 still has the original 1080 read open under that tag.'),
         ('VF1 only', 'Its successful one-word return retired (0318,03), but not (0310,03).'),
         ('Both VFs', 'A completion frees one matching pair, not that tag number across the whole port.')], 1),
       ('A different PF has RID 0500, offset 00F8 and stride 0008, with the next bus reserved. What RIDs do VF0 and VF1 use?',
        'VF0 uses 05F8. Adding 0008 for VF1 yields 0600, not 0500: the low-byte addition carries into the bus number. The platform must reserve routing space for that carry.'),
       virtual_function, ('Deliver', 2, 'VF0'),
       timing='One decoded packet per position. A request opens a key; a complete reply removes it before the next position. Lookup results and counts are post-packet annotations. x means not applicable.')


def function_reset(t):
    phase, bme, link = 'Run', True, 'L0'
    outstanding = set()
    counters = [0, 40]
    last_ms, start, resumed = -1, None, False
    for i, action in enumerate(t['F0 event']):
        now, tag = int(t['ms'][i]), t['F0 tag'][i]
        assert now > last_ms and (tag != '_') == (action in ('MRd', 'CplD'))
        last_ms = now
        if action == 'MRd':
            assert phase == 'Run' and bme and not outstanding
            outstanding.add(tag)
        elif action == 'Stop':
            assert phase == 'Run' and bme
            bme = False
            phase = 'Drain' if outstanding else 'Quiet'
        elif action == 'CplD':
            assert phase in ('Run', 'Drain') and tag in outstanding
            outstanding.remove(tag)
            counters[0] += 1
            if phase == 'Drain' and not outstanding:
                phase = 'Quiet'
        elif action == 'FLR':
            assert phase == 'Quiet' and not bme and not outstanding and start is None
            start, phase = now, 'Hold'
            counters[0] = 0
        elif action == 'Wait':
            assert phase == 'Hold' and now - start < 100
        elif action == 'Probe':
            assert phase == 'Hold' and now - start >= 100 and not bme
            phase = 'Ready'
        else:
            assert action == 'Restore' and phase == 'Ready' and not outstanding
            phase, bme, resumed = 'Run', True, True
        assert t['F1 event'][i] == 'MRd' and link == 'L0'
        counters[1] += 1
        assert t['F1 data'][i] == str(counters[1]) and t['Link'][i] == link
        assert t['F0 state'][i] == phase and t['F0 BME'][i] == str(int(bme))
        assert t['F0 open'][i] == str(len(outstanding)) and t['F0 done'][i] == str(counters[0])
    assert resumed and phase == 'Run' and counters[0] > 0 and not outstanding
    assert counters[1] == 40 + len(t['F1 event'])


lesson('pcie/function-reset', 550, 'PCIe FLR: drain function 0 while function 1 keeps serving',
       'Separate a requester’s last pending read, the host’s reset wait and the later decision to resume DMA.',
       'PCIe FLR function level reset quiesce transactions pending BME bus master enable recovery L0 isolation',
       'Fictitious non-FLIT multifunction endpoint in L0. F0 supports Function-Level Reset, without Immediate Readiness. This host drains its one outstanding read, waits 100 ms after FLR, observes a successful configuration probe, then restores configuration and queues. No timeouts or posted traffic. F1 has an independent non-prefetchable counter, initially 40. Counts and times are decimal; tags are hex.',
       ('Linux v6.12 · pci.c · pcie_flr, pending check and readiness wait',
        'https://github.com/torvalds/linux/blob/v6.12/drivers/pci/pci.c#L4534-L4559'),
       [('ms', '0 1 2 3 43 103 104 105 106', 'Elapsed milliseconds at each observation. Equal drawing widths do not mean equal time intervals.'),
        ('F0 event', 'MRd Stop CplD FLR Wait Probe Restore MRd CplD', 'F0 issues a read or receives its complete reply. Stop blocks new work; FLR is the host trigger. Wait leaves F0 untouched, Probe checks readiness and Restore rebuilds service.'),
        ('F0 tag', '06 _ 06 _ _ _ _ 09 09', 'Read or reply tag at F0; x for a host control event.'),
        ('F0 BME', '1 0 . . . . 1 . .', 'Bus Master Enable after the event. Clearing it gates new DMA requests, not inbound completions.'),
        ('F0 open', '=1 . 0 . . . . 1 0', 'Outstanding F0 non-posted reads, initially zero. Not a count of F1 traffic.'),
        ('F0 state', 'Run Drain Quiet Hold . Ready Run . .', 'Host view after the event. Hold is the no-access interval, not a measurement of internal reset duration. Ready means configuration responded.'),
        ('F0 done', '=0 . 1 0 . . . . 1', 'Private device counter of F0 reads completed since reset. This model clears it at the trigger; the host does not read it during Hold.'),
        ('F1 event', 'MRd MRd MRd MRd MRd MRd MRd MRd MRd', 'A separate host read served by F1 in each observation interval, including the interval while F0 is held.'),
        ('F1 data', '41 42 43 44 45 46 47 48 49', 'F1 increments its own counter once per read and returns the new value. This device-specific behavior exposes continuity.'),
        ('Link', 'L0 . . . . . . . .', 'Shared link stays active in this trace. FLR targets a function, not the entire endpoint or link.')],
       [(3, 'Stop issuing, then drain', 'F0 issues Tag 06 at 0 ms. Stop clears BME at 1 ms, yet one read remains open. Its CplD at 2 ms increments F0 done and leaves the requester quiet. F1 has served three reads independently.', 'ms,F0 event,F0 tag,F0 BME,F0 open,F0 state,F1 data'),
        (5, 'Reset only F0', 'At 3 ms the host initiates FLR for F0. Its private count clears, but F1 returns 44, then 45 at 43 ms. Only 40 ms of the host wait have elapsed; L0 is not evidence that F0 is ready.', 'ms,F0 event,F0 state,F0 done,F1 event,F1 data,Link'),
        (7, 'Check readiness before restoring service', '103 − 3 = 100 ms. The successful configuration probe now moves F0 to Ready with BME still clear. At 104 ms the host finishes restoring the saved configuration and rebuilding the device queue before allowing new DMA.', 'ms,F0 event,F0 state,F0 BME,F1 data'),
        (9, 'Prove the new queue can complete work', 'Tag 09 opens at 105 ms and retires at 106 ms. F0 done reaches one again, not two. F1 has advanced continuously from 40 to 49 without a shared reset or link retrain.', 'F0 tag,F0 open,F0 done,F1 data,Link')],
       ('At 103 ms the configuration probe succeeds. What may the host conclude from that probe alone?',
        [('F0 answers configuration', 'The probe establishes reachability. The queue and DMA permission still need restoration.'),
         ('F0 can already issue DMA', 'BME remains clear and the new queue is not yet set up.'),
         ('F1 restarted at 40', 'F1 is outside this reset. Its continuing read sequence has reached 46.')], 0),
       ('If the last completion arrived at 7 ms and the host triggered FLR at 8 ms, when would this policy first probe? Would an F1 reply at 90 ms change that?',
        'At 108 ms: the 100 ms interval starts at the FLR trigger, not at Stop or the last completion. At 90 ms only 82 ms have elapsed. F1’s response demonstrates independent service, not F0 readiness.'),
       function_reset, ('F1 data', 4, '41'), scale=4,
       timing='Each position groups a timed F0 event with one independent F1 read. State follows the event; the F1 result includes its increment. Packet beats and the ordering between functions within a column are omitted. x means no tag.')
