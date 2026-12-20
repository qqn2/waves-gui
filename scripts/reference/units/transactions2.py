"""Non-FLIT PCIe transactions and one Linux L1 policy walk. See proof/transactions2.md."""
from kit import lesson

PG213 = ('https://www.xilinx.com/support/documents/ip_documentation/'
         'pcie4_uscale_plus/v1_3/pg213-pcie4-ultrascale-plus.pdf#page=')
CORE = 'https://github.com/alexforencich/cocotbext-pcie/blob/v0.2.16/cocotbext/pcie/core/'


def boundary(t):
    # Request inputs are the aligned address, Length and two BE masks. Build the
    # enabled byte stream first; packet lengths include padding but Byte Count does not.
    base = int(t['DW base'][0], 16)
    ndw = int(t['Length DW'][0])
    first, last = (int(x, 16) for x in t['BE'][0].split('/'))
    assert base % 4 == 0 and 2 < ndw <= 128 // 4
    assert base >> 12 == (base + 4 * ndw - 1) >> 12
    assert first in (8, 12, 14, 15) and last in (1, 3, 7, 15)
    masks = [first] + [15] * (ndw - 2) + [last]
    enabled = [base + 4*j + b for j, mask in enumerate(masks) for b in range(4) if mask & (1 << b)]
    pos = enabled[0]
    limit = enabled[-1] + 1
    assert limit - pos == len(enabled)
    delivered = []
    for i in range(len(t['TLP'])):
        assert pos < limit and t['Start'][i] == f'{pos:04X}'
        if not i:
            assert t['TLP'][i] == 'MRd'
            assert all(t[k][i] == '_' for k in ('Lower', 'Byte Count', 'Valid B'))
        else:
            assert t['TLP'][i] == 'CplD' and t['DW base'][i] == t['BE'][i] == '_'
            end = min(limit, (pos // 64 + 1) * 64)
            payload_dw = (end - (pos & ~3) + 3) // 4
            assert 0 < 4 * payload_dw <= 128 and (end == limit or end % 64 == 0)
            assert t['Length DW'][i] == str(payload_dw)
            assert t['Lower'][i] == f'{pos & 127:02X}'
            assert t['Byte Count'][i] == str(limit - pos)
            assert t['Valid B'][i] == str(end - pos)
            delivered.extend(range(pos, end))
            pos = end
        assert t['Left B'][i] == str(limit - pos)
    assert delivered == enabled and pos == limit


lesson('pcie/completion-boundary', 'new', 'PCIe RCB: split a read starting at byte 0x1035',
       'Turn a 28-DW read into three completions. Separate payload padding from requested bytes when updating Byte Count and Lower Address.',
       'PCIe read completion boundary RCB CplD byte enables first last alignment lower address padding',
       'Non-FLIT PCIe. One endpoint reads host memory; the Root Complex chooses every 64 B Read Completion Boundary (RCB) as a split point. It could combine pieces. Read and payload limits are 128 B. All replies succeed, Byte Count Modified clear. Hex addresses and masks; decimal sizes. An x means not applicable.',
       ('AMD PG213 v1.3 · pp. 159–160, 162–163, 359 · Tables 52–53 and Read Completion Boundary', PG213 + '359'),
       [('TLP', 'MRd CplD CplD CplD', 'One Memory Read request, then its Completions with Data in increasing address order.'),
        ('DW base', '1034 _ _ _', 'Request address of the first doubleword (DW, four bytes), before applying byte enables.'),
        ('BE', 'E/3 _ _ _', 'First/Last DW Byte Enable masks in hex. Bit 0 selects the lowest addressed byte in a DW.'),
        ('Length DW', '28 3 16 9', 'Request span or current completion payload in whole DW, including unused end bytes.'),
        ('Start', '1035 1035 1040 1080', 'Reconstructed full address of the first requested byte in this packet, not a second address field.'),
        ('Lower', '_ 35 40 00', 'Completion Lower Address: bits 6:0 of Start, in hex.'),
        ('Byte Count', '_ 109 98 34', 'Requested bytes still due just before this completion, including its valid bytes.'),
        ('Valid B', '_ 11 64 34', 'Useful bytes delivered in this packet, excluding leading and trailing padding.'),
        ('Left B', '109 98 34 0', 'Requester bookkeeping after this packet. Zero retires the read.')],
       [(1, 'Find the enabled interval', 'The request covers 28 × 4 = 112 bytes from 0x1034. E (1110) skips byte zero; 3 (0011) skips the last two. That leaves 109 bytes from 0x1035 through 0x10A1 inclusive.', 'DW base,BE,Length DW,Start,Left B'),
        (2, 'Stop before 0x1040', 'The first split is 0x1040 − 0x1035 = 11 useful bytes away. Three DW carry those bytes plus one leading pad byte. Byte Count says 109, not 11; the requester subtracts only 11 and still needs 98.', 'Start,Length DW,Lower,Byte Count,Valid B,Left B'),
        (3, 'Consume a whole boundary interval', 'At 0x1040, Lower is 0x40, not zero: it retains seven bits even for a 64 B RCB. The 16 DW carry 64 requested bytes. Subtract 64 from 98 to get 34.', 'Start,Lower,Length DW,Byte Count,Valid B,Left B'),
        (4, 'Retire on useful bytes', '0x1080 rolls Lower back to 0x00. The final 9 DW have space for 36 bytes, but Byte Count needs only 34. The two unused tail bytes do not belong in the destination buffer.', 'Start,Lower,Length DW,Byte Count,Valid B,Left B')],
       ('If the Root Complex combines just the first two pieces, what does the first CplD report?',
        [('19 DW, Byte Count 75', '75 is the useful part of this payload. The first Byte Count must include the remaining 34 too.'),
         ('19 DW, Byte Count 109', 'The payload runs from the DW at 0x1034 up to 0x1080: 76 bytes including a pad. All 109 requested bytes are due at its start.'),
         ('16 DW, Byte Count 109', 'Sixteen DW cover the middle interval alone. The offset first interval adds three DW.')], 1),
       ('Keep both internal split points and the same request Length, but set Last BE to F. What changes in the replies?',
        'The end moves two bytes to 0x10A3 inclusive. Byte Counts become 111, 100 and 36. Payloads stay 3, 16 and 9 DW; now every byte of the last 9 DW is useful.'),
       boundary, ('Byte Count', 2, '97'),
       timing='Each position is one decoded packet. Byte Count includes this reply; Left B is updated after it. No link timing is implied.')


def namespaces(t):
    ids = {'A': 0x0300, 'B': 0x0400}
    tag, read_bytes, rcb = 5, 128, 64
    live = {}  # (RID, Tag) -> (next host byte, bytes remaining)
    issued = dict.fromkeys(ids.values(), 0)
    received = dict.fromkeys(ids.values(), 0)
    both_partial = reused_while_partial = False
    for i, action in enumerate(t['Action']):
        owner, verb = action.split('/')
        rid = ids[owner]
        key = (rid, tag)
        # Only the service schedule and request addresses are inputs.
        if verb == 'read':
            assert key not in live and t['MRd addr'][i] != '_'
            addr = int(t['MRd addr'][i], 16)
            assert 0 <= addr < 2**32 and addr % rcb == 0
            assert addr >> 12 == (addr + read_bytes - 1) >> 12
            if issued[rid] and any(0 < due < read_bytes for _, due in live.values()):
                reused_while_partial = True
            kind, size = 'MRd', read_bytes
            count = lower = fill = '_'
            live[key] = addr, size
            issued[rid] += size
        else:
            assert verb == 'reply' and key in live and t['MRd addr'][i] == '_'
            addr, due = live[key]
            kind, size = 'CplD', min(due, rcb - addr % rcb)
            count, lower, fill = str(due), f'{addr & 0x7F:02X}', f'{addr:04X}'
            received[rid] += size
            if size == due:
                del live[key]
            else:
                assert (addr + size) % rcb == 0
                live[key] = addr + size, due - size
        assert t['TLP'][i] == kind and t['RID'][i] == f'{rid:04X}' and t['Tag'][i] == f'{tag:02X}'
        assert t['Length DW'][i] == str(size // 4) and t['Byte Count'][i] == count
        assert t['Lower'][i] == lower and t['Fill at'][i] == fill
        for name, requester in ids.items():
            remaining = live.get((requester, tag), (0, 0))[1]
            assert issued[requester] - received[requester] == remaining
            assert t[name + ' due'][i] == str(remaining)
        if len(live) == len(ids) and all(0 < due < read_bytes for _, due in live.values()):
            both_partial = True
    assert not live and both_partial and reused_while_partial


lesson('pcie/tag-namespaces', 'new', 'PCIe: interleaved split completions on Tag 05',
       'Two endpoints each have 64 bytes left on Tag 05. Use the Requester ID to place each fragment and update only its read’s remaining byte count.',
       'PCIe requester ID RID BDF tag namespace transaction ID split completion CplD scoreboard byte count interleaving reuse',
       'Non-FLIT PCIe. A (03:00.0) and B (04:00.0) are independent endpoints, not SR-IOV Virtual Functions. Each starts with Tag 05 free. Both may read host memory. Reads are 128 B, aligned to 64 B, all bytes enabled. The Root Complex chooses to split at every 64 B Read Completion Boundary (RCB); the 128 B payload limit also permits a single reply. All replies succeed in address order per read, Byte Count Modified clear. Hex IDs, tags and addresses; decimal sizes. x means not applicable.',
       ('AMD PG213 v1.3 · pp. 159–160, 186, 192, 359–360 · completion fields, tag reuse and RCB', PG213 + '160'),
       [('Action', 'A/read B/read A/reply B/reply A/reply A/read A/reply B/reply A/reply', 'Service schedule, not a header field. A/read means A issues a read; A/reply means the host returns one fragment to A. Likewise for B.'),
        ('TLP', 'MRd MRd CplD CplD CplD MRd CplD CplD CplD', 'One Memory Read request or one Completion with Data. A successful CplD need not finish the read.'),
        ('RID', '0300 0400 0300 0400 0300 0300 0300 0400 0300', 'Requester ID, copied from the read into every reply. This is not the host’s Completer ID.'),
        ('Tag', '05 05 05 05 05 05 05 05 05', 'Each endpoint chooses 05 locally. The combined monitor indexes its reads by (RID, Tag), not Tag alone.'),
        ('MRd addr', '2000 2100 _ _ _ 2200 _ _ _', 'Starting host byte address carried by the read. A CplD does not repeat it in full.'),
        ('Length DW', '32 32 16 16 16 32 16 16 16', 'Requested length on an MRd or payload length on a CplD, in four-byte doublewords. There is no padding here.'),
        ('Byte Count', '_ _ 128 128 64 _ 128 64 64', 'Bytes still owed on the matched read before accepting this CplD, including its payload.'),
        ('Lower', '_ _ 00 00 40 _ 00 40 40', 'Completion Lower Address: bits 6:0 of the first byte in this fragment. Check it against the matched entry.'),
        ('Fill at', '_ _ 2000 2100 2040 _ 2200 2140 2240', 'Full host address of the first returned byte, reconstructed from the saved base plus bytes already received for this read.'),
        ('A due', '128 . 64 . 0 128 64 . 0', 'Monitor count in bytes for (0300,05) after this packet. Zero means A’s tag is free.'),
        ('B due', '0 128 . 64 . . . 0 .', 'Independent post-packet byte count for (0400,05). Only B’s own packets change it.')],
       [(2, 'Open two 128-byte reads', 'Save 0x2000 under (0300,05) and 0x2100 under (0400,05). Each request starts its own counter at 32 × 4 = 128 bytes. A table indexed only by Tag would lose A’s address when B issues its read.', 'Action,RID,Tag,MRd addr,Length DW,A due,B due'),
        (4, 'Keep both partial reads live', 'At 2, A receives 16 × 4 = 64 bytes. A drops to 64, but B still needs 128. That is why the next CplD also reports Byte Count 128. After B takes its first 64 bytes at 3, neither tag is free.', 'RID,Length DW,Byte Count,Fill at,A due,B due'),
        (6, 'Reuse A’s tag while B waits', 'At 4, the 64 bytes from 0x2040 finish A’s first read. At 5, A reuses (0300,05) for 0x2200 and starts a fresh 128-byte count. B still needs 64 bytes starting at 0x2140.', 'TLP,RID,Tag,MRd addr,Fill at,A due,B due'),
        (7, 'Advance only the new read', 'The reply at 6 starts at 0x2200, not where A’s earlier read ended. After 64 bytes, A expects 0x2240 and B still expects 0x2140. Both addresses have Lower 0x40 and both counts are 64.', 'RID,Byte Count,Fill at,A due,B due'),
        (9, 'Distinguish the last two fragments', 'Before 7, Tag 05, Lower 0x40 and Byte Count 64 match both entries. RID 0400 at 7 selects B’s 0x2140–0x217F. Only RID 0300 at 8 consumes A’s 0x2240–0x227F and clears the last counter.', 'RID,Tag,Lower,Byte Count,Fill at,A due,B due')],
       ('After position 6, the next 16-DW CplD has RID 0400, Tag 05, Lower 0x40 and Byte Count 64. What is its first address, and how many bytes remain for (A, B) afterward?',
        [('0x2140; (64, 0)', 'RID 0400 selects B. Its first 64 bytes advanced 0x2100 to 0x2140. This payload consumes B’s last 64 bytes and leaves A untouched.'),
         ('0x2240; (0, 64)', 'That would be the result for RID 0300. The shared Lower value cannot select A’s address.'),
         ('0x2140; (0, 0)', 'The address belongs to B, but one 64-byte payload cannot satisfy both reads. A still needs its second fragment.')], 0),
       ('Move A’s second read to 0x22C0. Keep the length and service order. What are Fill at, Lower and Byte Count at positions 6–8? Does this move change either sequence of remaining byte counts?',
        'At 6: 0x22C0, 0x40, 128. At 7: 0x2140, 0x40, 64 for B as before. At 8: 0x2300, 0x00, 64. Adding 64 bytes to 0x22C0 reaches the next 64-byte boundary at 0x2300. Neither counter changes its sequence: each fragment still supplies 64 bytes to the same requester.'),
       namespaces, ('A due', 3, '0'),
       timing='One accepted packet per position, not a clock cycle. Byte Count includes the current payload; A due and B due show the state after the packet.')


def single_msi(t):
    addr = data = queued = None
    enabled = False
    raised = sent = 0
    for i, reg in enumerate(t['Setup']):
        val = t['Value'][i]
        if reg != '_':
            assert not enabled and queued is None
            v = int(val, 16)
            if reg == 'Addr':
                assert 0 <= v < 2**32 and not v % 4
                addr = v
            elif reg == 'Data':
                assert 0 <= v < 2**16
                data = v
            else:
                assert reg == 'Enable' and v == 1 and addr is not None and data is not None
                enabled = bool(v)
        else:
            assert val == '_'
        event, grant = int(t['Event'][i]), int(t['Grant'][i])
        assert event in (0, 1) and grant in (0, 1)
        tx = None
        if grant and queued is not None:
            tx, queued = queued, None
            sent += 1
        if event:
            assert enabled and queued is None
            queued = (addr, data)
            raised += 1
        assert t['MSI en'][i] == str(int(enabled))
        assert raised - sent == int(queued is not None) == int(t['Queued'][i])
        assert t['TX'][i] == ('MWr' if tx else '_')
        assert t['TX addr'][i] == (f'{tx[0]:08X}' if tx else '_')
        assert t['TX data'][i] == (f'{tx[1]:08X}' if tx else '_')
    assert enabled and queued is None and sent == raised > 0


lesson('pcie/msi', 546, 'PCIe MSI: turn a device event into a posted write',
       'Follow a single-vector MSI from configuration through a busy transmitter. Determine the write address, the payload and when the local queue clears.',
       'PCIe MSI message signaled interrupt capability message address data MME posted memory write INTx MSI-X',
       'Non-FLIT endpoint, bus mastering on. MSI starts disabled; MSI-X and legacy signaling are off. Software programs a 32-bit message address and 16-bit data, with Multiple Message Enable = 0 (one message). No extended data or masking. The local one-entry queue starts empty and cannot bypass. Values are hex; x means no setup or transmission here.',
       ('AMD PG213 v1.3 · pp. 189, 272, 274–275 · posted writes, interrupt modes and MSI address/data', PG213 + '274'),
       [('Setup', 'Addr Data Enable _ _ _ _ _', 'Effective update to the MSI capability. Configuration packets and their own responses are outside this view.'),
        ('Value', 'FEE02000 0045 1 _ _ _ _ _', 'Software-selected address, message data and MSI Enable field value, not a universal interrupt address.'),
        ('MSI en', '0 0 1 1 1 1 1 1', 'MSI Enable after the setup action. Enabling alone does not request an interrupt.'),
        ('Event', '0 0 0 1 0 0 1 0', 'A fresh notification from the endpoint. The local queue captures the programmed pair.'),
        ('Grant', '0 0 0 0 0 1 0 1', 'The modeled transmitter can commit a previously queued write now. Not an acknowledgment from the CPU.'),
        ('Queued', '0 0 0 1 1 0 1 0', 'Post-action local occupancy, not an MSI-X Pending Bit Array or an outstanding read.'),
        ('TX', '_ _ _ _ _ MWr _ MWr', 'Committed interrupt traffic only: a posted Memory Write of one DW. No Completion is due for it.'),
        ('TX addr', '_ _ _ _ _ FEE02000 _ FEE02000', 'Destination copied from Message Address, not a BAR offset or an MSI-X table index.'),
        ('TX data', '_ _ _ _ _ 00000045 _ 00000045', 'One 32-bit payload; the configured 16-bit message occupies the low half here.')],
       [(3, 'Program before enabling', 'Software supplies 0xFEE02000 and 0x0045, then sets MSI Enable. There is still no event and no write. Unlike MSI-X, this source takes its pair directly from the MSI capability, not a per-vector table.', 'Setup,Value,MSI en,Event,TX'),
        (5, 'Keep the first event locally', 'The first Event captures the pair. Grant is low both then and at the next opportunity, so Queued stays high. No Assert_INTx message substitutes for the waiting MSI.', 'MSI en,Event,Grant,Queued,TX'),
        (6, 'Commit one posted write', 'Grant consumes the entry. The endpoint sends one DW, 0x00000045, to 0xFEE02000. It clears its queue without a Completion TLP. This says nothing about whether a CPU has run the handler.', 'Grant,Queued,TX,TX addr,TX data'),
        (8, 'Use the same programmed pair again', 'Another Event fills the now-empty entry. The next Grant sends the same address and data because nothing reprogrammed this single-message function. No interrupt deassertion packet is needed.', 'Event,Grant,Queued,TX,TX addr,TX data')],
       ('If the first Grant moves one position earlier and all other inputs stay fixed, what is transmitted there?',
        [('MWr FEE02000 ← 00000045', 'The event was already queued. The earlier grant commits that pair and frees the entry.'),
         ('An Assert_INTx message', 'This enabled MSI source signals by a memory write, not the legacy assertion mechanism.'),
         ('A request to read an MSI-X table', 'The MSI capability already supplied both values. No MSI-X table participates.')], 0),
       ('In a new run software sets Message Data to 0x0082, leaving the address unchanged. After two events and two corresponding grants, how much payload is sent and how many interrupt-write Completions are due?',
        'Two one-DW writes carry 0x00000082 to 0xFEE02000, for 8 payload bytes total. Both are posted, so zero Completions are due for those writes. Configuration traffic is separate.'),
       single_msi, ('TX data', 5, '00000046'), scale=4,
       timing='Each position is a setup or local scheduling step. Grant takes an older entry before a new Event is queued. No hardware clock or CPU latency is shown.')


def switch_path(t):
    # Secondary/subordinate bus and inclusive memory base/limit, by port.
    down = {'D3': (3, 3, 0x80000000, 0x800FFFFF), 'D4': (4, 4, 0x80100000, 0x801FFFFF)}
    upstream_range = (2, 4)
    devices = {'D3': {0x24: 0xD333}, 'D4': {0x24: 0xD444}}
    live = {}
    next_tag = 6
    visited = set()
    for i, ingress in enumerate(t['In']):
        if ingress == 'U':
            addr = int(t['MRd addr'][i], 16)
            hits = [p for p, (_, _, lo, hi) in down.items() if lo <= addr and addr + 3 <= hi]
            assert len(hits) == 1 and addr % 4 == 0
            out = hits[0]
            rid, tag = 0x0008, next_tag
            next_tag += 1
            assert (rid, tag) not in live and tag < 32
            live[rid, tag] = (out, addr - down[out][2])
            visited.add(out)
            kind, lookup = 'MRd', f'{addr >> 20:03X}'
            cplid = data = lower = '_'
        else:
            assert ingress in down and t['MRd addr'][i] == '_'
            service = [key for key, (port, _) in live.items() if port == ingress]
            assert service
            rid, tag = service[0]
            _, offset = live.pop((rid, tag))
            bus = rid >> 8
            routes = [p for p, (sec, sub, _, _) in down.items() if sec <= bus <= sub]
            if not upstream_range[0] <= bus <= upstream_range[1]:
                routes.append('U')
            assert len(routes) == 1 and routes[0] != ingress
            out = routes[0]
            kind, lookup = 'CplD', f'bus{bus:02X}'
            cplid = f'{down[ingress][0] << 8:04X}'
            data, lower = f'{devices[ingress][offset]:04X}', f'{offset & 127:02X}'
        assert t['TLP'][i] == kind and t['Out'][i] == out and t['Lookup'][i] == lookup
        assert t['RID'][i] == f'{rid:04X}' and t['Tag'][i] == f'{tag:02X}'
        assert t['Cpl ID'][i] == cplid and t['Lower'][i] == lower and t['Word'][i] == data
        assert t['Open'][i] == str(len(live))
    assert not live and visited == set(down)


lesson('pcie/switch-routing', 'new', 'PCIe switch: route the read by address and the reply by ID',
       'Choose a downstream port using two memory windows, then route replies with identical Lower Address values back to the root.',
       'PCIe switch transparent bridge base limit secondary subordinate bus number requester ID address routing ID routing MRd CplD',
       'Non-FLIT transparent switch. Upstream U covers buses 02–04 below it. D3 serves bus 03 and 0x80000000–0x800FFFFF; D4 serves bus 04 and 0x80100000–0x801FFFFF. Each endpoint maps a register at offset 0x24. Root requester 00:01.0 reads one DW at a time per target, starting with Tag 06. No translation or redirect. Hex fields; x means not applicable.',
       ('cocotbext-pcie v0.2.16 · bridge.py, match_tlp_secondary, lines 279–298 · memory windows and completion IDs', CORE + 'bridge.py#L279-L298'),
       [('In', 'U U D3 D4', 'Ingress port for the chosen packet. Each endpoint services its own oldest request.'),
        ('TLP', 'MRd MRd CplD CplD', 'One Memory Read or one successful Completion with Data traversing the switch.'),
        ('MRd addr', '80100024 80000024 _ _', 'Full byte address for request routing. A completion has no corresponding full address field.'),
        ('RID', '0008 0008 0008 0008', 'Requester ID of 00:01.0 in all four packets. Its high byte is the bus number.'),
        ('Tag', '06 07 07 06', 'Allocated by the root and copied into the reply for matching at the requester, not port selection.'),
        ('Cpl ID', '_ _ 0300 0400', 'Completer ID identifies the responding endpoint, not the destination of its reply.'),
        ('Lower', '_ _ 24 24', 'Low seven address bits in each read reply. Neither a bus number nor a complete routing address.'),
        ('Word', '_ _ D333 D444', 'Returned register contents at offset 0x24: D333 on D3 and D444 on D4, leading zeros omitted.'),
        ('Lookup', '801 800 bus00 bus00', 'Routing annotation: address bits 31:20 for these 1 MiB windows, or the bus from the returning RID.'),
        ('Out', 'D4 D3 U U', 'Selected egress. U leads toward the root; D3 and D4 lead to different endpoints.'),
        ('Open', '1 2 1 0', 'Reads outstanding at the root after delivery. This is not a reverse-path table in the switch.')],
       [(1, 'Hit the upper window', '0x80100024 falls in D4’s 1 MiB window, 0x24 above its base. U forwards the read to D4. Tag 06 belongs to the root and contributes nothing to this address comparison.', 'In,MRd addr,Tag,Lookup,Out'),
        (2, 'Keep the offset and change targets', '0x80000024 has the same register offset but now the upper address bits select D3. The root has two open reads, even though the two endpoints see the same local offset.', 'MRd addr,Lookup,Out,Open'),
        (3, 'Use the destination of the reply', 'D3 answers first. Completer ID 0300 tells who produced 0xD333. Requester ID 0008 puts the destination on bus 00, outside U’s secondary-to-subordinate range 02–04, so the reply goes upstream. Tag 07 retires at the root.', 'In,Cpl ID,RID,Tag,Word,Lookup,Out,Open'),
        (4, 'Return from a different branch', 'D4 also reports Lower 0x24 and routes to bus 00 through U. Its Tag 06 places 0xD444 with the original 0x80100024 read. The switch did not reconstruct that address from the reply.', 'In,Lower,RID,Tag,Word,Out,Open')],
       ('If the root uses Tag 12 instead of 06 for its first read, which ports carry that read and its reply out of the switch?',
        [('D3 then U', 'D3 decodes 0x800xxxxx. Changing a tag does not move 0x80100024 into that window.'),
         ('D4 then U', 'The request still hits D4 and the reply still targets bus 00. Only the root’s matching key changes.'),
         ('D4 then D3', 'A completion targets the requester, not the branch that answered the other read.')], 1),
       ('Software remaps D4 and its endpoint to 0x81200000–0x812FFFFF, including the enclosing upstream window as needed. What read reaches the same register and what routing fields change on the reply?',
        'Read 0x81200024: the window key changes from 801 to 812. The reply still has RID 0008, Completer ID 0400 and Lower 24. It still goes out U because the requester is on bus 00.'),
       switch_path, ('Out', 2, 'D4'), scale=4,
       timing='One complete switch traversal per position. In and Out describe the same packet; Open is updated after delivery. Internal queues and transit time are omitted.')


def l1_budget(t):
    # Follow v6.12 pcie_aspm_check_latency from the endpoint toward the root.
    links = [('EP', 'B.D'), ('B.U', 'A.D'), ('A.U', 'RP')]
    candidate = [True] * len(links)
    budget = None
    depth = 0
    first_end = None
    for i, reg in enumerate(t['Source']):
        raw = t['Code'][i]
        assert len(raw) == 3 and set(raw) <= set('01')
        code = int(raw, 2)
        assert code < 7  # the two special code-7 conversions are outside this exercise
        us = 1 << code
        extra = total = margin = result = '_'
        if budget is None:
            assert reg == 'EP.Dev'
            budget = us
        else:
            assert depth < len(links)
            pair = links[depth]
            extra = str(depth)
            if first_end is None:
                assert reg == pair[0]
                first_end = us
            else:
                assert reg == pair[1]
                bound = max(first_end, us) + depth
                candidate[depth] &= bound <= budget
                total, margin = str(bound), str(budget - bound)
                result = 'keep' if candidate[depth] else 'drop'
                depth += 1
                first_end = None
        assert t['Decoded us'][i] == str(us) and t['Budget us'][i] == str(budget)
        assert t['Add us'][i] == extra and t['Test us'][i] == total
        assert t['Margin us'][i] == margin and t['L1'][i] == result
        assert t['Candidates'][i] == ''.join(str(int(x)) for x in candidate)
    assert first_end is None and depth == len(links) and budget is not None


lesson('pcie/power-budget', 'new', 'PCIe ASPM: which links fit the L1 exit budget?',
       'Walk from one endpoint through two switches to the root. Apply the Linux L1 latency filter to each link and find where the switch allowance changes the decision.',
       'PCIe ASPM active state power management Linux L1 exit latency acceptable budget link capabilities device capabilities switch path',
       'Linux v6.12 latency check only, non-FLIT PCIe. One D0 endpoint (EP) below switches B then A, then a root port (RP). Links: EP–B.D, B.U–A.D, A.U–RP; D/U mean downstream/upstream ports. All ends advertise L1 support. Only codes 0–6 are modeled. No L0s, L1 substates, firmware policy or Link Control writes. An x means not yet tested or not applicable.',
       ('Linux v6.12 · drivers/pci/pcie/aspm.c · calc_l1_latency, calc_l1_acceptable and pcie_aspm_check_latency', 'https://github.com/torvalds/linux/blob/v6.12/drivers/pci/pcie/aspm.c#L546-L613'),
       [('Source', 'EP.Dev EP B.D B.U A.D A.U RP', 'EP.Dev reads endpoint Device Capabilities [11:9] (acceptable L1 latency). Each port name reads its Link Capabilities [17:15] (L1 exit latency).'),
        ('Code', '011 001 011 010 001 010 011', 'Three-bit binary encoding from the named register field, not a measured time.'),
        ('Decoded us', '8 2 8 4 2 4 8', 'Linux comparison value in microseconds: 1 shifted left by the numeric code for these fields.'),
        ('Budget us', '8 . . . . . .', 'Acceptable L1 latency from the single endpoint, held for every link comparison.'),
        ('Add us', '_ 0 . 1 . 2 .', 'One microsecond per switch already crossed on this walk. Do not accumulate the exit times of earlier links.'),
        ('Test us', '_ _ 8 _ 5 _ 10', 'For the completed pair, take the larger decoded exit latency and add the switch allowance.'),
        ('Margin us', '_ _ 0 _ 3 _ -2', 'Budget minus test in microseconds. Zero passes; a negative margin removes this link’s L1 candidacy.'),
        ('L1', '_ _ keep _ keep _ drop', 'Latency-filter decision for this pair only, not an instruction to change power state.'),
        ('Candidates', '111 . . . . . 110', 'Model mask from EP toward RP. Initially all candidates; a failed test clears its bit. Not a register readback.')],
       [(1, 'Decode the endpoint’s limit', 'EP.Dev is 011 binary, or 3. The kernel compares against 1 << 3 = 8 microseconds for this endpoint. It will reuse that same budget for each link, not spend it as a running balance.', 'Source,Code,Decoded us,Budget us,Candidates'),
        (3, 'Accept equality at the leaf', 'EP and B.D advertise codes 001 and 011. The larger decoded value is 8 microseconds. No switch has been crossed, so the test is 8 + 0 = 8. A zero margin keeps the leaf candidate.', 'Source,Code,Decoded us,Add us,Test us,Margin us,L1'),
        (5, 'Cross B to test the middle link', 'For B.U and A.D the values are 4 and 2. Use the larger value, then add 1 microsecond for B. The result is 5, leaving 3 microseconds of margin against the original 8.', 'Source,Decoded us,Budget us,Add us,Test us,Margin us,L1'),
        (7, 'Reject only the root-facing candidate', 'A.U and RP give 4 and 8. Crossing B and A adds 2, so 10 exceeds the budget by 2 microseconds. The mask becomes 110. The surviving links are eligible under this check, not necessarily enabled.', 'Source,Decoded us,Add us,Test us,Margin us,L1,Candidates')],
       ('If RP advertises 010 instead of 011 and all other fields stay fixed, what is the final root-facing test?',
        [('4 us, keep', 'Both ends now decode to 4, but reaching this link still crosses two switches.'),
         ('10 us, drop', 'The two exit values are not summed. Take their maximum before adding the switch allowance.'),
         ('6 us, keep', 'max(4, 4) + 2 = 6 microseconds. The root-facing link now fits the 8-microsecond budget.')], 2),
       ('With the original port codes, change only EP.Dev to 010. What mask survives, and which link comes closest to passing?',
        'The budget becomes 4 microseconds. The tests remain 8, 5 and 10, so the mask is 000. The middle link misses by just 1 microsecond because of the allowance for B.'),
       l1_budget, ('L1', 6, 'keep'),
       timing='One field per position in a software calculation, not bus or link timing. Compare when both ends of a link are known; the mask is post-comparison state.')
