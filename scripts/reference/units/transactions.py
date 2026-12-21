"""Decoded, non-FLIT PCIe transactions and local requester/target bookkeeping."""
from kit import lesson


PG213 = ('https://www.xilinx.com/support/documents/ip_documentation/'
         'pcie4_uscale_plus/v1_3/pg213-pcie4-ultrascale-plus.pdf#page=')


def addr(n):
    return f'0x{n:04X}'


def check(t, i, fields):
    for lane, value in fields.items():
        expected = '_' if value is None else str(value)
        assert t[lane][i] == expected, (lane, i, t[lane][i], expected)


def tag_window(t):
    # Inputs: the local offer and the accepted completion's tag and DW count.
    live = {}  # tag -> (next byte address, bytes still due)
    held = None
    issued = received = requests = 0
    for i, offer in enumerate(t['Offer']):
        size = t['Want B'][i]
        assert (offer == '_') == (size == '_')
        request = None if offer == '_' else (int(offer, 16), int(size))
        if held is not None:
            assert request == held
        free = sorted({0, 1} - live.keys())
        tx = free[0] if request and free else None  # snapshot before RX
        held = request if request and not free else None
        if request:
            base, n = request
            assert base % 128 == 0 and 0 < n <= 256 and n % 4 == 0
            assert (base & 4095) + n <= 4096
        rx, dw = t['RX tag'][i], t['RX DW'][i]
        assert (rx == '_') == (dw == '_')
        fill = count = None
        if rx != '_':
            tag, n = int(rx), 4 * int(dw)
            assert tag in live
            start, count = live.pop(tag)
            assert 0 < n <= min(128, count)
            fill = addr(start)
            if n < count:
                assert (start + n) % 128 == 0
                live[tag] = (start + n, count - n)
            received += n
        if tx is not None:
            assert tx not in live
            live[tx] = request
            issued += request[1]
            requests += 1
        assert issued - received == sum(n for _, n in live.values())
        check(t, i, {'Stall': int(held is not None), 'MRd tag': tx,
                     'MRd DW': request[1] // 4 if tx is not None else None,
                     'Byte Count': count, 'Fill at': fill,
                     'T0 due': live.get(0, (0, 0))[1], 'T1 due': live.get(1, (0, 0))[1]})
    assert not live and held is None and requests == 3 and issued == received


lesson('pcie/tag-window', 525, 'PCIe: a third read waits for a free tag',
       'Trace a two-entry requester through a stall, a partial return and the first opportunity to reuse Tag 0.',
       'nonposted MRd backpressure outstanding split CplD scoreboard allocation retirement credits',
       'Non-FLIT PCIe. Requester 0x0300 starts with Tags 0 and 1 free and chooses the lowest free tag. This is a local pool size, not a PCIe limit. Credits and buffers suffice. All bytes are enabled; reads may request 256 B. Successful Completions with Data (CplDs) use a 128 B payload limit and 128 B Read Completion Boundary, with Byte Count Modified clear. An x means no applicable field.',
       ('AMD/Xilinx PG213 v1.3 · pp. 185–186, 192 · non-posted tag management and Request Completed', PG213 + '186'),
       [('Offer', '0x2000 0x2400 0x2800 . . . _ _', 'Byte address at the head of the local read queue. Hold the same offer until issued.'),
        ('Want B', '256 64 32 . . . _ _', 'Requested bytes for the offered descriptor, not a transmitted payload.'),
        ('RX tag', '=_ _ _ 0 0 _ 1 0', 'Tag in an accepted CplD for Requester 0x0300. The two adjacent zeros are separate packets.'),
        ('RX DW', '_ _ _ 32 32 _ 16 8', 'Length of this returning payload in four-byte doublewords (DW).'),
        ('Byte Count', '_ _ _ 256 128 _ 64 32', 'Bytes owed on this tag before consuming the current CplD, including this payload.'),
        ('Stall', '0 0 1 1 1 0 0 0', 'Local issue is blocked: an offer is present but neither tag was free at entry.'),
        ('MRd tag', '=0 1 _ _ _ 0 _ _', 'Tag assigned to a transmitted Memory Read (MRd). An x means no MRd was transmitted at this position. A queued request can still be waiting.'),
        ('MRd DW', '64 16 _ _ _ 8 _ _', 'Length requested by this MRd in DW. A stalled offer has no transmitted Length.'),
        ('Fill at', '_ _ _ 0x2000 0x2080 _ 0x2400 0x2800', 'Full first byte address reconstructed locally from the matched entry, not carried in full by the CplD.'),
        ('T0 due', '256 . . 128 0 32 . 0', 'Bytes outstanding for Tag 0 after this position. Zero means the slot is free.'),
        ('T1 due', '0 64 . . . . 0 .', 'Same post-event count for the independent Tag 1 slot.')],
       [(2, 'Spend both tags', 'At 0, save 0x2000 and 64 × 4 = 256 bytes under Tag 0. At 1, the 64-byte read at 0x2400 takes Tag 1. Neither MRd carries data. Both reserve a place to route future replies.', 'Offer,Want B,MRd tag,MRd DW,T0 due,T1 due'),
        (3, 'Hold the third address', 'At 2, the queue offers 0x2800. The link could carry a request, but the requester has no unused identifier for the reply. Stall rises; the empty MRd fields mean nothing was sent or charged to a new tag.', 'Offer,Want B,Stall,MRd tag,T0 due,T1 due'),
        (4, 'Consume data without freeing a slot', 'At 3, Tag 0 returns 32 DW at 0x2000–0x207F. Byte Count includes this piece: 256 − 128 = 128 bytes still due. Keep the entry and advance its address to 0x2080. The queue still holds 0x2800.', 'RX tag,RX DW,Byte Count,Fill at,T0 due,Stall'),
        (6, 'Retire first, then issue', 'At 4, another 128 bytes cover 0x2080–0x20FF. Tag 0 reaches zero only after the issue decision. At 5 the allocator can finally send 0x2800 with Tag 0 and Length 8 DW. That one-position separation is a design choice, not a PCIe delay.', 'Offer,Stall,MRd tag,MRd DW,Fill at,T0 due'),
        (8, 'Route replies using the current entries', 'At 6, the 16 DW for Tag 1 finish 0x2400–0x243F. At 7, the 8 DW for Tag 0 belong at 0x2800–0x281F, not after the old 0x20FF. Both slots are free again.', 'RX tag,RX DW,Fill at,T0 due,T1 due')],
       ('When can this allocator first transmit the 32-byte read at 0x2800?',
        [('At 3', 'The first 32 DW leave another 128 bytes due on Tag 0. Neither slot is free.'),
         ('At 4', 'Tag 0 becomes free at the end of 4. This allocator does not forward a retiring tag into the same issue decision.'),
         ('At 5', 'The free list now includes Tag 0. Its new entry records 0x2800 and 32 bytes.')], 2),
       ('Instead, let Tag 1 return all 64 bytes at 3 and Tag 0 return its two pieces at 4 and 5. When does the queued read issue, and what is still owed just after 4?',
        'Issue at 4 with Tag 1, free since the end of 3. The first 128 bytes for Tag 0 arrive at 4 as well. Tag 0 still owes 128 bytes and the new Tag 1 owes 32, for 160 bytes total.'),
       tag_window, ('MRd tag', 4, '0'),
       timing='One local scheduling opportunity per position, not a link cycle. Decide issue from entry state, then record any accepted CplD and new MRd. Due counts show the result.')


def byte_enables(t):
    # Expand a single request in ascending address order; no serial bus implied.
    header = ('Base', 'Length DW', 'First BE', 'Last BE')
    assert all(len(set(t[name])) == 1 for name in header)
    base = int(t['Base'][0], 16)
    words = int(t['Length DW'][0])
    first, last = (int(t[name][0], 2) for name in ('First BE', 'Last BE'))
    assert base % 4 == 0 and words == 2 and 0 < first < 16 and 0 < last < 16
    assert (base & 4095) + 4 * words <= 4096
    before = bytes(int(x, 16) for x in t['Old'])
    payload = bytes(int(x, 16) for x in t['Payload'])
    assert len(before) == len(payload) == 4 * words
    mem = bytearray(before)
    writes = 0
    for i, byte in enumerate(payload):
        word, bit = divmod(i, 4)
        mask = first if word == 0 else last
        enable = (mask >> bit) & 1
        if enable:
            mem[i] = byte
            writes += 1
        check(t, i, {'Address': addr(base + i), 'Select': ('F' if word == 0 else 'L') + str(bit),
                     'Enable': enable, 'After': f'{mem[i]:02X}'})
    assert writes == first.bit_count() + last.bit_count()
    assert bytes(mem) == bytes.fromhex(' '.join(t['After']))


lesson('pcie/byte-enables', 531, 'PCIe: which four bytes change in a two-DW write?',
       'Apply First BE 1100 and Last BE 0011 to eight payload positions and reconstruct the target bytes at 0x1000–0x1007.',
       'memory write MWr byte enables mask strobe lanes doubleword first last partial unaligned',
       'One non-FLIT PCIe posted Memory Write (MWr) to ordinary byte-addressable RAM. Length is in four-byte doublewords (DW). Binary masks are printed bit 3 to bit 0; each data cell is one hex byte. The target honors the enables and no other writer intervenes.',
       ('AMD/Xilinx PG213 v1.3 · pp. 21, 145, 177 · first_be, last_be and memory write payload bytes', PG213 + '145'),
       [('Base', '0x1000 . . . . . . .', 'DW-aligned request address, not necessarily the first byte to change.'),
        ('Length DW', '2 . . . . . . .', 'Header Length counts both complete payload DWs, including disabled positions.'),
        ('First BE', '1100 . . . . . . .', 'First DW Byte Enable. Bit n selects address Base + n.'),
        ('Last BE', '0011 . . . . . . .', 'Last DW Byte Enable. Here bit n selects Base + 4 + n.'),
        ('Address', '0x1000 0x1001 0x1002 0x1003 0x1004 0x1005 0x1006 0x1007', 'Address corresponding to this payload position, even if its enable is zero.'),
        ('Select', 'F0 F1 F2 F3 L0 L1 L2 L3', 'Local mask lookup: F or L for first or last, followed by the bit index.'),
        ('Payload', 'A0 A1 A2 A3 A4 A5 A6 A7', 'Eight example byte values in the packet. The target ignores values in disabled positions.'),
        ('Old', '10 11 12 13 14 15 16 17', 'RAM byte before applying the write, in increasing address order.'),
        ('Enable', '0 0 1 1 1 1 0 0', 'Selected mask bit. One stores the payload byte; zero preserves the old byte.'),
        ('After', '10 11 A2 A3 A4 A5 16 17', 'Resulting byte at this address once the target applies the write.')],
       [(2, 'Start at the low bit, not the left digit', 'The header starts at 0x1000. The rightmost two bits of 1100 are bits 0 and 1, both zero. Payload positions A0 and A1 exist, but 0x1000 and 0x1001 keep 10 and 11.', 'Base,First BE,Address,Select,Old,After'),
        (4, 'Keep the payload indexed by address', 'Bits 2 and 3 are set. Store A2 at 0x1002 and A3 at 0x1003. Skipping two stores did not slide A0 and A1 into those addresses.', 'First BE,Select,Payload,Enable,After'),
        (6, 'Restart the bit index at 0x1004', 'The second DW uses Last BE. Its 0011 selects bits 0 and 1, so A4 and A5 go to 0x1004 and 0x1005. The enabled run continues across the DW boundary even though the mask changes.', 'Last BE,Address,Select,Payload,Enable,After'),
        (8, 'Count stores separately from Length', 'Bits 2 and 3 of Last BE are clear. Preserve 16 and 17 at the high end. The packet carried 2 × 4 = 8 bytes; only the four at 0x1002–0x1005 changed. A posted request does not return a count of stores.', 'Length DW,Last BE,Old,Enable,After')],
       ('Which lookup determines the byte at 0x1004, and what is its final value?',
        [('L0 → A4', 'Offset 4 begins the last DW. Bit 0 of 0011 selects its first payload byte.'),
         ('F0 → 14', 'F0 protects 0x1000. At 0x1004 the bit number restarts under a different mask.'),
         ('L0 → A2', 'L0 is set, but disabled positions do not compress the payload. A2 belongs at 0x1002.')], 0),
       ('Use the same data and initial RAM, but update only 0x1003 and 0x1004. Which masks, Length and final eight bytes do you need?',
        'First BE = 1000 selects bit 3; Last BE = 0001 selects bit 0. Keep Length = 2 DW because the two adjacent bytes straddle a DW boundary. RAM becomes 10 11 12 A3 A4 15 16 17.'),
       byte_enables, ('After', 6, 'A6'),
       timing='Each position indexes one byte of the same packet, not a beat or a separate write. Read Old and After at the indicated address before and after target application.')


def payload_limit(t):
    # The staging buffer drains when full or on the descriptor's final chunk.
    base, total = 0x8000, 320
    limit = int(t['MPS B'][0])
    assert limit in (128, 256, 512) and len(set(t['MPS B'])) == 1
    source, pending, sent = bytearray(), bytearray(), bytearray()
    for i, token in enumerate(t['Chunk']):
        assert t['Last'][i] in ('0', '1')
        last = t['Last'][i] == '1'
        block = bytes([int(token, 16)]) * 64
        source.extend(block)
        pending.extend(block)
        assert len(source) <= total and last == (len(source) == total)
        assert len(pending) <= limit
        why = 'MPS' if len(pending) == limit else 'End' if last else None
        start = dw = n = runs = None
        if why:
            p, n = base + len(sent), len(pending)
            assert p % 4 == n % 4 == 0 and (p & 4095) + n <= 4096
            start, dw = addr(p), n // 4
            runs = ':'.join(f'{b:02X}' for b in pending[::64])
            sent.extend(pending)
            pending.clear()
        check(t, i, {'Flush': why, 'MWr addr': start, 'Length DW': dw, 'Data B': n,
                     'Payload': runs, 'Held B': len(pending), 'Unsent B': total - len(sent)})
        assert sent + pending == source
    assert not pending and sent == source and len(sent) == total


lesson('pcie/payload-limit', 532, 'PCIe MPS: pack 320 bytes into three posted writes',
       'Follow five 64-byte chunks into two full Memory Writes and one short tail under a 128-byte Maximum Payload Size.',
       'MPS maximum payload size segmentation packetizer MWr posted DMA length MRRS',
       'Non-FLIT PCIe. An empty packetizer takes one 320-byte DMA job at page-aligned 0x8000. Each input chunk contains 64 copies of the indicated hex byte. All bytes are enabled; credits suffice. This design emits the largest available write at the limit or job end. Smaller legal packets are possible. An x means no write or flush at that position.',
       ('AMD/Xilinx PG213 v1.3 · pp. 51, 174, 177 · Max_Payload_Size, Dword Count and requester memory writes', PG213 + '177'),
       [('MPS B', '128 . . . .', 'Configured Maximum Payload Size in bytes per data-bearing packet. Header bytes do not consume it.'),
        ('Chunk', 'A0 B1 C2 D3 E4', 'Local source data: A0 denotes 64 consecutive bytes of value 0xA0, and likewise for the others.'),
        ('Last', '0 0 0 0 1', 'Local descriptor ends with this input chunk. This is not a PCIe header bit.'),
        ('Flush', '_ MPS _ MPS End', 'Why this packetizer emits now: full payload or end of input.'),
        ('MWr addr', '_ 0x8000 _ 0x8080 0x8100', 'Starting byte address of the emitted posted Memory Write (MWr).'),
        ('Length DW', '_ 32 _ 32 16', 'Packet Length in four-byte doublewords (DW), not the size of the DMA job.'),
        ('Data B', '_ 128 _ 128 64', 'Bytes carried by this MWr, excluding header and framing.'),
        ('Payload', '_ A0:B1 _ C2:D3 E4', 'Packet data in address order. A colon separates consecutive 64-byte runs, not packets.'),
        ('Held B', '64 0 64 0 0', 'Bytes left in the staging buffer after the decision.'),
        ('Unsent B', '320 192 192 64 0', 'Whole-job bytes not yet emitted, including staged bytes and input still to come.')],
       [(1, 'Stage the first 64 bytes', 'A0 fills half the 128-byte allowance. Last is low, so the packer waits for another chunk. Held rises to 64, yet Unsent is still 320: accepting input locally did not send a packet.', 'MPS B,Chunk,Last,Held B,Unsent B'),
        (2, 'Fill one payload, not one whole packet', 'B1 brings the buffer to 128 bytes. A0 occupies 0x8000–0x803F and B1 occupies 0x8040–0x807F. Length is 128 ÷ 4 = 32 DW. Do not subtract the header from MPS. There are 320 − 128 = 192 bytes left to send.', 'Chunk,Flush,MWr addr,Length DW,Payload,Unsent B'),
        (4, 'Advance by bytes actually emitted', 'C2 waits at 2. D3 fills the next packet at 3. Its address is 0x8000 + 0x80 = 0x8080, not the address of the D3 chunk. This second 32-DW write ends at 0x80FF, leaving 64 bytes.', 'Chunk,Held B,MWr addr,Data B,Payload,Unsent B'),
        (5, 'Drain the short tail without padding', 'Last releases E4 at 0x8100–0x813F. Length 16 DW is enough: MPS is a ceiling, not a target. The three posted writes carry 128 + 128 + 64 = 320 bytes. Zero unsent bytes proves local issue, not remote visibility.', 'Last,Flush,MWr addr,Length DW,Data B,Unsent B')],
       ('If only the Maximum Read Request Size (MRRS) changes from 256 to 512 bytes, what payloads does this packer emit?',
        [('256 + 64 B', 'A 256-byte write would require a larger payload allowance. MRRS governs Memory Reads.'),
         ('128 + 128 + 64 B', 'The write path still fills at 128 bytes and drains the remaining 64 on Last.'),
         ('Five 64 B writes', 'A 64-byte input chunk is not a packet boundary. This packer still combines adjacent chunks.')], 1),
       ('Set MPS to 256 bytes instead. At which positions do writes leave, and with what addresses and Lengths?',
        'At 3, four chunks fill 256 bytes: send 64 DW at 0x8000. At 4, Last flushes 16 DW at 0x8100. The last byte is still 0x813F; only the packet boundaries changed.'),
       payload_limit, ('Length DW', 4, '32'),
       timing='Each position accepts one local 64-byte chunk, then shows any whole packet emitted and the remaining state. These are packing decisions, not link cycles.')


def read_limit(t):
    # The RX tag selects which open read the completer services, not its size.
    base, total, mrrs, mps, rcb = 0x6000, 512, 256, 128, 128
    opened = {}
    asked = ready = 0
    buffer = [None] * total  # track provenance of every byte by absolute address
    for i, rx in enumerate(t['RX tag']):
        tx = address = count = dest = None
        if rx == '_':
            assert asked < total
            p = base + asked
            size = min(mrrs, total - asked, 4096 - (p & 4095))
            assert 0 < size <= mrrs and p % 4 == size % 4 == 0
            free = {0, 1} - opened.keys()
            assert free
            tx = min(free)
            opened[tx] = (p, size)
            asked += size
            tlp, address, data = 'MRd', addr(p), 0
        else:
            tag = int(rx)
            assert tag in opened
            p, count = opened.pop(tag)
            size = min(count, mps)
            assert p % rcb == 0 and 0 < size <= mps and size % 4 == 0
            if count > size:
                assert (p + size) % rcb == 0
                opened[tag] = (p + size, count - size)
            tlp, data, dest = 'CplD', size, p - base
            assert 0 <= dest <= asked - size
            for k in range(size):
                assert buffer[dest + k] is None
                buffer[dest + k] = p + k
            while ready < total and buffer[ready] is not None:
                ready += 1
        owed = sum(n for _, n in opened.values())
        assert total - asked + owed == buffer.count(None)
        check(t, i, {'TLP': tlp, 'TX tag': tx, 'Address': address, 'Length DW': size // 4,
                     'Data B': data, 'Byte Count': count, 'Dest B': dest,
                     'Unasked B': total - asked, 'Owed B': owed, 'Ready B': ready})
    assert not opened and ready == asked == total and buffer == list(range(base, base + total))


lesson('pcie/read-limit', 533, 'PCIe MRRS: two reads, four data completions',
       'Plan a 512-byte fetch with a 256-byte read limit, then determine how much of the buffer is ready when 128-byte replies interleave.',
       'MRRS maximum read request size MPS RCB Memory Read split CplD byte count DMA contiguous prefix',
       'Non-FLIT PCIe. One requester starts with an empty 512-byte buffer and Tags 0 and 1 free. It requests the largest legal spans from 0x6000 under Maximum Read Request Size (MRRS) 256 B. Maximum Payload Size (MPS) and Read Completion Boundary (RCB) are 128 B. All bytes enabled; full-size successful replies, Byte Count Modified clear. An x marks a field that does not apply.',
       ('AMD/Xilinx PG213 v1.3 · pp. 51–52, 160, 163, 359 · size limits, Byte Count, split completions and RCB', PG213 + '52'),
       [('TLP', 'MRd MRd CplD CplD CplD CplD', 'One Transaction Layer Packet: send a Memory Read or receive a Completion with Data.'),
        ('TX tag', '=0 1 _ _ _ _', 'Tag allocated by the requester to this outgoing MRd.'),
        ('RX tag', '=_ _ 1 0 1 0', 'Returning tag for this requester. The chosen service order interleaves the two reads.'),
        ('Address', '0x6000 0x6100 _ _ _ _', 'Full starting byte address in the MRd. A completion does not repeat it.'),
        ('Length DW', '64 64 32 32 32 32', 'Four-byte doublewords requested by an MRd or carried by this CplD.'),
        ('Data B', '0 0 128 128 128 128', 'Bytes physically in this packet’s data payload. The two requests carry none.'),
        ('Byte Count', '_ _ 256 256 128 128', 'Bytes due on this one tag, including the current CplD. It is not a job-wide count.'),
        ('Dest B', '_ _ 256 0 384 128', 'Local byte offset of the first returned byte relative to 0x6000.'),
        ('Unasked B', '256 0 . . . .', 'Job bytes not yet covered by an issued MRd.'),
        ('Owed B', '256 512 384 256 128 0', 'Sum of bytes still due across outstanding tags after this packet.'),
        ('Ready B', '0 . . 128 . 512', 'Length of the gap-free prefix starting at offset zero. The consumer has not removed any bytes.')],
       [(2, 'Budget requests in 256-byte spans', 'One 512-byte MRd would exceed MRRS. Send 64 DW at 0x6000 with Tag 0 and another 64 DW at 0x6100 with Tag 1. Each asks for 256 bytes but carries zero, so MPS does not cut either request to 128 bytes. Unasked reaches zero while Owed reaches 512.', 'TLP,TX tag,Address,Length DW,Data B,Unasked B,Owed B'),
        (3, 'Fill the middle before the front', 'Tag 1 returns 32 DW: 0x6100–0x617F map to offsets 256–383. Byte Count 256 includes these 128 bytes. The next piece for this tag starts at 0x6180, an RCB boundary. Offset zero is still missing, so nothing is ready in order.', 'RX tag,Length DW,Byte Count,Dest B,Owed B,Ready B'),
        (5, 'Separate received bytes from usable prefix', 'At 3, Tag 0 fills offsets 0–127. At 4, Tag 1 finishes offsets 384–511. The buffer now holds 384 bytes, but offsets 128–255 are a hole. Only 128 consecutive bytes can be read from the front. Tag 1 is done; Tag 0 still owes 128.', 'RX tag,Data B,Byte Count,Dest B,Owed B,Ready B'),
        (6, 'Close the hole with the fourth payload', 'Tag 0 supplies 0x6080–0x60FF at offset 128. Its Byte Count equals its 128-byte payload, so retire that tag too. Ready jumps from 128 to 512: this packet connects two previously separate regions. Two request headers produced four reply headers.', 'RX tag,Byte Count,Dest B,Owed B,Ready B')],
       ('Just after position 4, how many bytes have arrived, and how many form a continuous prefix?',
        [('128 arrived, 128 ready', '128 is the prefix length. Both Tag 1 payloads are also in the buffer, beyond the gap.'),
         ('384 arrived, 384 ready', 'Three payloads arrived, but the next byte after offset 127 is still missing.'),
         ('384 arrived, 128 ready', 'Subtract 128 owed from 512 requested. Only offsets 0–127 precede the unfilled region.')], 2),
       ('Raise MRRS to 512 B, keep MPS and RCB at 128 B and start at 0x6000. Under the same packing policy, how many tags and what Byte Counts are needed?',
        'One 128-DW MRd covers all 512 bytes with one tag. Four 32-DW CplDs on that tag report 512, 384, 256 and 128 bytes in order. Increasing MRRS removed a request, not a payload.'),
       read_limit, ('Ready B', 4, '384'),
       timing='One decoded packet per position in observation order, not fixed latency. Apply the packet first, then read the three local byte counts.')


def page_boundary(t):
    # Only a new descriptor supplies an operation, base and size. Subsequent
    # requests use the running cursor, never the displayed request address.
    limits = {'W': 256, 'R': 512}
    left = reads = 0
    requested = planned = 0
    for i, job in enumerate(t['New job']):
        base, size = t['Base'][i], t['Job B'][i]
        if job != '_':
            assert left == 0 and job in limits
            kind, cursor, left = job, int(base, 16), int(size)
            assert cursor % 4 == left % 4 == 0 and left > 0
            stop = cursor + left
            planned += left
        else:
            assert left > 0 and base == size == '_'
        cap = limits[kind]
        room = 4096 - (cursor & 0xFFF)
        n = min(left, cap, room)
        last = cursor + n - 1
        assert cursor >> 12 == last >> 12 and n % 4 == 0 and 0 < n <= cap
        packet = 'MWr' if kind == 'W' else f'MRd#{reads}'
        reads += int(kind == 'R')
        requested += n
        left -= n
        check(t, i, {'Limit B': cap, 'Room B': room, 'Packet': packet, 'Req addr': addr(cursor),
                     'Length DW': n // 4, 'Last byte': addr(last),
                     'Data B': n if kind == 'W' else 0, 'Left B': left})
        cursor += n
        assert cursor + left == stop and requested + left == planned
    assert left == 0 and requested == planned and reads == 2


lesson('pcie/page-boundary', 'new', 'PCIe: stop a request at the 4 KiB boundary',
       'Split a write and a read that fit their size limits, then check why a third transfer ending exactly at 0x5FFF fits in one packet.',
       '4K 4KB 4096 page crossing request segmentation MPS MRRS DW DMA address inclusive end',
       'Non-FLIT PCIe. Three independent, DW-aligned 192-byte jobs with all bytes enabled. Maximum Payload Size (MPS) is 256 B; Maximum Read Request Size (MRRS) is 512 B. The requester starts idle, takes the largest legal span and has two free read tags. Only requests are shown. The 4 KiB rule uses address bits, not the operating system’s page size. An x means no new descriptor.',
       ('AMD/Xilinx PG213 v1.3 · pp. 177, 340 · requester 4 Kbyte limit and memory transaction boundary checks', PG213 + '177'),
       [('New job', 'W _ R _ W', 'Local descriptor accepted here: W for write, R for read. Continue the active job when no new one arrives.'),
        ('Base', '0x1FC0 _ 0x3FA0 _ 0x5F40', 'First byte address supplied once per job.'),
        ('Job B', '192 _ 192 _ 192', 'Total byte span supplied with the new descriptor, before segmentation.'),
        ('Limit B', '256 256 512 512 256', 'Size ceiling for this operation: MPS for write data or MRRS for the read span.'),
        ('Room B', '64 4096 96 4096 192', 'Bytes from the request start through the end of this 4 KiB region, inclusive.'),
        ('Packet', 'MWr MWr MRd#0 MRd#1 MWr', 'Memory Write or Memory Read. The number after # is the allocated read tag, not a fragment number.'),
        ('Req addr', '0x1FC0 0x2000 0x3FA0 0x4000 0x5F40', 'Starting byte address in this request header.'),
        ('Length DW', '16 32 24 24 48', 'Requested address span in four-byte doublewords (DW), whether or not the packet carries data.'),
        ('Last byte', '0x1FFF 0x207F 0x3FFF 0x405F 0x5FFF', 'Computed inclusive end of this request, not an additional header field.'),
        ('Data B', '64 128 0 0 192', 'Bytes in the outgoing payload. Memory Reads request a span but carry no data.'),
        ('Left B', '128 0 96 0 0', 'Bytes in this job still to issue after this packet. Zero does not mean read data has returned.')],
       [(1, 'Find space before the next multiple of 4096', 'A 192-byte write fits MPS, but 0x1FC0 has offset 0xFC0 within its region. Room is 0x1000 − 0xFC0 = 0x40, or 64 bytes. Take the least of 192, 256 and 64. The first 16 DW end at 0x1FFF.', 'New job,Base,Job B,Limit B,Room B,Length DW,Last byte'),
        (2, 'Restart with a full region of room', 'Advance by 64 bytes to 0x2000. Its low 12 bits are zero, so room resets to 4096, not zero. Only 128 bytes remain. The second posted write carries 32 DW through 0x207F, with neither a gap nor an overlap.', 'Room B,Req addr,Length DW,Last byte,Data B,Left B'),
        (4, 'Apply the address test even without a payload', 'The read starting at 0x3FA0 fits MRRS, yet only 0x60 = 96 bytes fit below 0x4000. Issue 24 DW with Tag 0 and another 24 DW from 0x4000 with Tag 1. Both payloads are empty. These are two requests, not two completions for one tag.', 'Limit B,Room B,Packet,Req addr,Length DW,Data B,Left B'),
        (5, 'Test the last included byte', 'At 0x5F40 the room is exactly 192 bytes. Add 192 − 1 to get 0x5FFF. Start and last byte share the same upper address bits above bit 11. The next unused address is 0x6000, but no byte there belongs to this job.', 'Base,Job B,Room B,Length DW,Last byte,Left B')],
       ('Move the final 192-byte write forward one DW to 0x5F44. What payload sizes does this policy choose?',
        [('188 B, then 4 B', '0x6000 − 0x5F44 = 0xBC = 188. Send 47 DW, then one DW at 0x6000.'),
         ('One 192 B write', 'The size fits MPS, but its final four bytes would lie at 0x6000–0x6003.'),
         ('128 B, then 64 B', '128 bytes is not the available room. Starting the next 64 bytes at 0x5FC4 would still reach across 0x6000.')], 0),
       ('Starting at 0x6FF0, compare a 384-byte write with a 384-byte read under the same limits. Where does each request start and how many bytes does it cover?',
        'Both first cover 16 bytes at 0x6FF0. For the remaining 368 bytes, MPS splits the write into 256 at 0x7000 and 112 at 0x7100. MRRS permits one more read for 368 at 0x7000. Both jobs end at 0x716F; reply sizing is a separate decision.'),
       page_boundary, ('Room B', 1, '0'),
       timing='Each position issues one request. Load any new job before sizing, measure room at the current address, then advance the cursor and report Left B. No link timing is implied.')
