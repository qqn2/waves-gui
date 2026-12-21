"""Decoded PCIe transactions, link events and endpoint decisions (not IP pin traces)."""

from kit import lesson


PG213 = ('https://www.xilinx.com/support/documents/ip_documentation/'
         'pcie4_uscale_plus/v1_3/pg213-pcie4-ultrascale-plus.pdf')
PG054 = ('https://www.xilinx.com/support/documents/ip_documentation/'
         'pcie_7x/v3_3/pg054-7series-pcie.pdf')


def check(t, i, fields):
    for name, expected in fields.items():
        assert t[name][i] == str(expected), (name, i, t[name][i], expected)


# ID layout: TI SPRUGS6D §3.2.2, Table 3-104; the offsets here are PCI config
# offsets, not the local peripheral map. https://www.ti.com/lit/ug/sprugs6d/sprugs6d.pdf#page=140
def config_space(t):
    regs = {f'03:00.{f}': {0: ((0xC010 + f) << 16) | 0x1A2B, 0x108: 0xFFFFFFFF}
            for f in (0, 1)}
    pending = None
    ids = {}
    writes = readbacks = 0
    for i, packet in enumerate(t['TLP']):
        vendor = device = '_'
        if pending is None:
            # Only outgoing accesses supply register selectors and write data.
            assert packet in ('CfgRd0', 'CfgWr0')
            fn, tag = t['Function'][i], t['Tag'][i]
            offset = int(t['Offset'][i], 16)
            assert fn in regs and offset in regs[fn] and 0 <= int(tag, 16) < 32
            write = packet == 'CfgWr0'
            if write:
                assert offset == 0x108
                word = int(t['Data'][i], 16)
                assert 0 <= word < 2**32
                regs[fn][offset] = word
                writes += 1
            else:
                assert t['Data'][i] == '_'
            pending = ('00:01.0', tag, fn, offset, write)
            check(t, i, {'Requester': pending[0], 'Status': '_', 'Pay DW': int(write)})
        else:
            rid, tag, fn, offset, write = pending
            word = regs[fn][offset]
            check(t, i, {'TLP': 'Cpl' if write else 'CplD', 'Requester': rid,
                         'Tag': tag, 'Function': fn, 'Offset': '_', 'Status': 'SC',
                         'Pay DW': int(not write), 'Data': '_' if write else f'{word:08X}'})
            if not write and offset == 0:
                vendor, device = f'{word & 0xffff:04X}', f'{word >> 16:04X}'
                ids[fn] = (vendor, device)
            elif not write:
                assert writes and fn == '03:00.1' and word == 0
                readbacks += 1
            pending = None
        check(t, i, {'Open': int(pending is not None), 'Vendor': vendor, 'Device': device})
    assert not pending and set(ids) == set(regs) and writes == readbacks == 1
    assert regs['03:00.0'][0x108] == 0xFFFFFFFF


lesson(
    'pcie/config-read', 519, 'PCIe configuration: two functions at offset zero',
    'Decode Vendor and Device IDs by function, then distinguish a status-only write reply from a read returning zero.',
    'PCIe configuration space Type 0 BDF CfgRd0 CfgWr0 register offset enumeration Cpl CplD tag',
    'Final link to a multifunction endpoint. The root issues one full-DWORD Type 0 access at a time; both functions are present and ready. The example IDs are illustrative. Each function also implements a writable scratch DWORD at byte offset 0x108, initially all ones. No BAR lookup or retry is involved.',
    ('AMD PG213 v1.3 · pp. 175, 181, 185, 193, 338 · configuration target, tags and ID read', PG213 + '#page=175'),
    [
        ('TLP', 'CfgRd0 CplD CfgRd0 CplD CfgWr0 Cpl CfgRd0 CplD', 'Type 0 Configuration Read or Write goes downstream. A Completion returns upstream, with data (CplD) or without it (Cpl).'),
        ('Requester', '00:01.0 00:01.0 00:01.0 00:01.0 00:01.0 00:01.0 00:01.0 00:01.0', 'Requester ID as bus:device.function (BDF), repeated by the completer.'),
        ('Tag', '0D 0D 0E 0E 0F 0F 10 10', 'Hex transaction tag. Match it together with Requester ID, not the register offset.'),
        ('Function', '03:00.0 03:00.0 03:00.1 03:00.1 03:00.1 03:00.1 03:00.1 03:00.1', 'Destination BDF on a request; Completer ID on the successful reply.'),
        ('Offset', '000 _ 000 _ 108 _ 108 _', 'Hex byte offset in the selected function’s configuration space. Recover it from saved state on return.'),
        ('Status', '_ SC _ SC _ SC _ SC', 'Successful Completion (000). Requests have no Completion Status.'),
        ('Pay DW', '=0 1 0 1 1 0 0 1', 'Number of payload DWORDs actually traveling in this packet, not the request Length field.'),
        ('Data', '_ C0101A2B _ C0111A2B 00000000 _ _ 00000000', 'Payload as a hex DWORD, interpreted after byte assembly. Eight zeros are still four bytes.'),
        ('Open', '1 0 1 0 1 0 1 0', 'Requester tracking entry occupied after this packet. Both configuration operations are non-posted.'),
        ('Vendor', '_ 1A2B _ 1A2B _ _ _ _', 'Decoded bits 15:0 of a successful offset-zero read, not another packet field.'),
        ('Device', '_ C010 _ C011 _ _ _ _', 'Decoded bits 31:16 of that ID register. Device ID is not the device-number part of a BDF.'),
    ],
    [
        (2, 'Read function 0', 'Save (00:01.0, 0D) → (03:00.0, 0x000). The request carries no word. Its matching SC reply returns C0101A2B: vendor 1A2B in the low half and device C010 in the high half.', 'TLP,Requester,Tag,Function,Offset,Data,Vendor,Device'),
        (4, 'Change only the function selector', 'Tag 0E records the same offset in 03:00.1. This time the high half is C011. The two registers do not alias: the BDF selects a configuration space before the offset selects a DWORD.', 'Tag,Function,Offset,Data,Vendor,Device'),
        (6, 'Move the payload downstream', 'CfgWr0 carries 00000000 to function 1’s scratch register. Tag 0F stays busy until the SC Cpl. That reply has zero payload DWORDs; it does not return the register contents.', 'TLP,Tag,Offset,Status,Pay DW,Data,Open'),
        (8, 'Read back a real zero', 'Tag 10 starts a new operation. The matching CplD carries one DWORD even though every bit is clear. Only this reply supplies a read value; the preceding Cpl supplied status.', 'TLP,Tag,Function,Status,Pay DW,Data,Open'),
    ],
    ('After position 4, what frees tag 0F?', [
        ('A CplD echoing zero', 'The zero was write data traveling downstream. A successful configuration write does not echo it.'),
        ('The matching SC Cpl', 'Yes. The write is non-posted, so status must return, but no data is due.'),
        ('Sending the write', 'That would discard the state needed to recognize the configuration write’s reply.'),
    ], 1),
    ('Instead read offset 0x108 of 03:00.0 with tag 10 after the same write. Which packet and value return?',
     'An SC CplD from 03:00.0 echoes requester 00:01.0 and tag 10, carrying FFFFFFFF. Only function 1’s scratch register was cleared. The saved destination, not tag 10 itself, tells you which register was read.'),
    config_space, ('Data', 3, 'C0101A2B'), scale=4,
    timing='One decoded TLP per position, not cycles. Open and ID decoding reflect that packet. x means no applicable field or result.',
)


# Endpoint BAR miss and non-posted response: PG054 Table 3-11, Fig. 3-63.
# No-data codes and matching fields: PG213 Tables 52 and 55, pp. 160–161, 193.
def unsupported(t):
    base, size = 0x80000000, 4096
    words = {0x40: 0x13572468, 0x44: 0}
    pending = {}
    failed, reads = set(), []
    reused = False
    for i, event in enumerate(t['Port']):
        decode = outcome = status = data = '_'
        if event == 'Issue':
            key = ('00:01.0', t['Tag'][i])
            addr = int(t['Address'][i], 16)
            assert key not in pending and 0 <= int(key[1], 16) < 32
            assert addr % 4 == 0 and base <= addr < base + (1 << 20)
            reused |= key in failed
            offset = addr - base
            hit = offset < size
            pending[key] = (hit, offset)
            decode, packet = ('hit' if hit else 'miss'), 'MRd'
        else:
            assert event == 'Reply' and pending
            # This endpoint services its fast miss path before FIFO register reads.
            key = min(pending, key=lambda k: pending[k][0])
            hit, offset = pending.pop(key)
            if hit:
                packet, status, outcome = 'CplD', '000', 'word'
                data = f'{words[offset]:08X}'
                reads.append((key, offset))
            else:
                packet, status, outcome = 'Cpl', '001', 'error'
                failed.add(key)
            assert t['Address'][i] == '_'
        check(t, i, {'Requester': key[0], 'Tag': key[1], 'TLP': packet, 'BAR': decode,
                     'Status': status, 'Pay DW': int(data != '_'), 'Data': data,
                     'Retire': outcome, 'Open tags': '+'.join(k[1] for k in pending) or 'none'})
    assert not pending and len(failed) == 1 and len(reads) == 2 and reused
    assert any(k in failed for k, _ in reads)


lesson(
    'pcie/unsupported-request', 522, 'PCIe Unsupported Request: retire a read without data',
    'Follow a BAR miss to a UR Completion, keep a different read open and reuse the failed tag for a successful read.',
    'PCIe non-posted memory read Unsupported Request UR 001 Completer Abort CA 100 BAR miss status tag Cpl CplD',
    'A bridge forwards 0x80000000–0x800FFFFF to a D0 endpoint with memory decoding enabled. Only BAR0, 0x80000000–0x80000FFF, matches. Full-word reads at offsets 0x40 and 0x44 return 13572468 and 00000000. On a reply opportunity, the fast miss path wins over queued register reads, which return in issue order. Reporting and host software policy are outside the trace.',
    ('AMD PG213 v1.3 · Tables 52 and 55, pp. 160–161, 193 · UR, CA, payload count and matching fields', PG213 + '#page=160'),
    [
        ('Port', 'Issue Issue Reply Issue Reply Reply', 'Selected event at the requester: send a request or take a returning completion. Not a link pin.'),
        ('TLP', 'MRd MRd Cpl MRd CplD CplD', 'Aligned one-DWORD Memory Read, Completion without Data, or Completion with Data.'),
        ('Requester', '00:01.0 00:01.0 00:01.0 00:01.0 00:01.0 00:01.0', 'Requester ID stays the same when the direction reverses.'),
        ('Tag', '03 14 14 14 03 14', 'Hex tag within this requester. Reuse starts a new lifetime after retirement.'),
        ('Address', '80000040 80001000 _ 80000044 _ _', 'Hex byte address on the MRd. No full request address is returned.'),
        ('BAR', 'hit miss _ hit _ _', 'Endpoint address-decode annotation for each issued request, not a routing result at the bridge.'),
        ('Status', '_ _ 001 _ 000 000', 'Three Completion Status bits: 001 Unsupported Request (UR), 000 Successful Completion (SC).'),
        ('Pay DW', '=0 0 0 0 1 1', 'Actual payload size in DWORDs. Each MRd requests four bytes but transports none.'),
        ('Data', '_ _ _ _ 13572468 00000000', 'Returned DWORD in hex. An absent payload is not a substitute numerical value.'),
        ('Retire', '_ _ error _ word word', 'Requester result for the matching entry: report failure or commit a complete word.'),
        ('Open tags', '03 03+14 03 03+14 14 none', 'Live tags for this requester after the packet, listed in allocation order.'),
    ],
    [
        (2, 'Route first, decode second', 'Both MRds reach the endpoint. Tag 03 hits BAR0. Tag 14 addresses the very first byte beyond its 4 KiB window. This is a well-formed non-posted request, so the miss still needs a response.', 'TLP,Tag,Address,BAR,Open tags'),
        (3, 'Complete the miss, not the oldest read', 'The Cpl echoes (00:01.0, 14) with status 001 and no payload. Retire that key as an error now, without waiting for data or manufacturing a word. Tag 03 remains live.', 'Requester,Tag,TLP,Status,Pay DW,Data,Retire,Open tags'),
        (4, 'Give 14 a new destination', 'The UR was terminal. A fresh MRd can bind tag 14 to 80000044 while 03 is still busy. Keep the earlier error separate from the result of this new operation.', 'TLP,Tag,Address,BAR,Open tags'),
        (6, 'Commit only the successful words', 'The older hit returns 13572468 to 03. The new 14 then receives SC and a genuine zero DWORD. The data path accepts two words total; the earlier UR closed a request without supplying a third.', 'Tag,TLP,Status,Pay DW,Data,Retire,Open tags'),
    ],
    ('What does the requester record immediately after the 001 reply?', [
        ('03 failed; 14 open', 'The fast path answered the younger request. Look up the echoed ID and tag, not the queue head.'),
        ('14 read zero; 03 open', 'There was no payload to commit. The all-zero word belongs to a later, successful request.'),
        ('14 failed; 03 open', 'The matching UR is a final error for 14. It says nothing about the register read under 03.'),
    ], 2),
    ('Suppose the first request hits a supported register but the completer must abort it because of a permanent internal failure. If it returns CA instead of SC at position 4, what changes?',
     'The response to 03 becomes a Cpl with status 100 (Completer Abort), zero payload DWORDs and an error retirement. Only 14 remains live then. Its final SC still returns zero, now the sole word committed. UR instead described an unsupported target access.'),
    unsupported, ('Pay DW', 2, '1'), scale=4,
    timing='One decoded TLP per position. BAR summarizes endpoint decode; Retire and Open tags reflect requester state after the packet. x means not applicable.',
)


def credit_gate(t):
    # Snapshot taken after FC initialization and earlier traffic, not InitFC values.
    limits, spent = [12, 64, 8], [11, 56, 7]
    waiting = {}
    sent = {'MWr': 0, 'MRd': 0}
    for i, update in enumerate(t['UpdateFC']):
        candidate = t['Try'][i]
        need = decision = '_'
        if update != '_':
            assert candidate == t['Bytes'][i] == '_'
            np = update.startswith('NP')
            assert np or update.startswith('P')
            h, d = map(int, update[2 if np else 1:].split(':'))
            if np:
                assert h >= limits[2] and d == 8  # NPD unchanged, never charged here
                limits[2] = h
            else:
                assert h >= limits[0] and d >= limits[1]
                limits[:2] = h, d
        else:
            length = int(t['Bytes'][i])
            assert candidate in sent and 0 < length <= 128 and length % 4 == 0
            assert waiting.get(candidate, length) == length
            cost = (1, (length + 15) // 16, 0) if candidate == 'MWr' else (0, 0, 1)
            need = '/'.join(map(str, cost))
            shortage = [name for name, l, s, c in zip(('PH', 'PD', 'NPH'), limits, spent, cost)
                        if l - s < c]
            if shortage:
                waiting[candidate] = length
                decision = 'wait' + shortage[0]
            else:
                waiting.pop(candidate, None)
                spent = [s + c for s, c in zip(spent, cost)]
                sent[candidate] += 1
                decision = 'send'
        free = [l - s for l, s in zip(limits, spent)]
        assert all(0 <= a <= m for a, m in zip(free, (127, 2047, 127)))
        check(t, i, {'Need': need, 'Decision': decision,
                     'Limits': '/'.join(map(str, limits)), 'Spent': '/'.join(map(str, spent)),
                     'PH': free[0], 'PD': free[1], 'NPH': free[2]})
    assert not waiting and sent == {'MWr': 3, 'MRd': 2}


lesson(
    'pcie/credits', 534, 'PCIe flow control: which credit blocks the TLP?',
    'Admit writes and reads against separate PH, PD and NPH balances, including an UpdateFC that grants nothing new.',
    'PCIe flow control posted header data non-posted PH PD NPH credit exhaustion UpdateFC DLLP cumulative VC0',
    'One direction of VC0, finite unscaled credits, no counter wrap. Start midstream with PH/PD/NPH limits 12/64/8 and spent 11/56/7. NPD remains at limit 8, unused. Other pools, tags and ordering permit the candidates shown. Separate queues allow an eligible posted write past a credit-blocked read. Transfers are aligned, fully enabled and at most 128 bytes.',
    ('AMD PG054 v3.3 · pp. 96–99 · six pools, 16-byte units, cumulative transmit limits and consumption', PG054 + '#page=96'),
    [
        ('Try', 'MWr MWr _ MWr MRd MRd _ MWr _ _ MWr _ MRd', 'Candidate from the posted or non-posted queue. Only send puts a new TLP on the link; a blocked head remains queued.'),
        ('Bytes', '20 64 _ 64 4 8 _ 96 _ _ 96 _ 8', 'Decimal payload bytes for MWr, requested bytes for MRd. The read carries no data.'),
        ('UpdateFC', '_ _ P13:66 _ _ _ P14:67 _ P14:67 P15:69 _ NP9:8 _', 'Received UpdateFC DLLP, decoded as class plus cumulative header:data limits. P updates PH:PD; NP updates NPH:NPD.'),
        ('Need', '1/2/0 1/4/0 _ 1/4/0 0/0/1 0/0/1 _ 1/6/0 _ _ 1/6/0 _ 0/0/1', 'Admission cost in PH/PD/NPH order. A partial 16-byte payload unit still costs a whole data credit.'),
        ('Decision', 'send waitPH _ send send waitNPH _ waitPD _ _ send _ send', 'Result of testing every required pool before charging any. wait names the short pool.'),
        ('Limits', '12/64/8 . 13/66/8 . . . 14/67/8 . . 15/69/8 . 15/69/9 .', 'Cumulative credits advertised by the peer in PH/PD/NPH order, not available space.'),
        ('Spent', '12/58/7 . . 13/62/7 13/62/8 . . . . . 14/68/8 . 14/68/9', 'Cumulative PH/PD/NPH consumed by original sends. A blocked attempt spends nothing.'),
        ('PH', '0 . 1 0 . . 1 . . 2 1 . .', 'Available posted header slots after the event: PH limit minus PH spent.'),
        ('PD', '6 . 8 4 . . 5 . . 7 1 . .', 'Available posted data credits, in 16-byte units, after the event.'),
        ('NPH', '1 . . . 0 . . . . . . 1 0', 'Available non-posted headers. Neither a posted write nor a posted update changes this pool.'),
    ],
    [
        (2, 'Round 20 bytes up to two PD', 'Start with 1/8/1 available. The first write needs one header and two data units, leaving 0/6/1. The next 64 bytes fit in six PD, but PH is zero. Do not debit even the four PD until the whole write fits.', 'Try,Bytes,Need,Decision,Spent,PH,PD,NPH'),
        (4, 'Install the new posted limits', 'P13:66 replaces 12:64. Subtract 12:58 already spent to get 1 PH and 8 PD, not 13 and 66 free. The waiting 64-byte write now sends and leaves 0 PH and 4 PD.', 'UpdateFC,Limits,Spent,PH,PD,Decision'),
        (6, 'Read without posted space', 'The four-byte MRd needs only one NPH, so it sends with PH at zero. The eight-byte MRd also needs one NPH, not data credits. NPH is now zero, so that request waits.', 'Try,Bytes,Need,PH,PD,NPH,Decision'),
        (9, 'Check a different queue', 'P14:67 makes 1 PH and 5 PD available but cannot help the read. The 96-byte MWr needs six PD. Even a second P14:67 leaves only five: the same cumulative limit is not another deposit.', 'UpdateFC,Limits,Spent,Need,PD,NPH,Decision'),
        (11, 'Send despite zero NPH', 'P15:69 minus 13:62 spent gives 2 PH and 7 PD. The posted write can pass the blocked read here. Charge 1/6/0 once, leaving 1/1/0.', 'UpdateFC,Try,Need,Decision,PH,PD,NPH'),
        (13, 'Restore just the read path', 'NP9:8 advances NPH to a limit of 9 against 8 spent. The second field is NPD, not PD. Sending the waiting read consumes the new header and leaves both posted balances at one.', 'UpdateFC,Limits,Spent,Try,Decision,PH,PD,NPH'),
    ],
    ('At position 8, how much posted capacity is available after the repeated P14:67?', [
        ('1 PH and 5 PD', 'Correct: 14 − 13 = 1 and 67 − 62 = 5. Nothing was spent on the stalled write.'),
        ('2 PH and 6 PD', 'That would apply the previous increment twice. The cumulative limits did not advance.'),
        ('14 PH and 67 PD', 'Those are the limits. Subtract the cumulative consumption before admission.'),
    ], 0),
    ('Keep the original trace through position 12. Could a 20-byte MWr send next? What if an UpdateFC-P of 15:70 arrives first?',
     'Initially no: 15:69 minus 14:68 gives 1 PH and only 1 PD. The update raises PD alone to 2 available. A 20-byte write then consumes 1 PH and 2 PD, leaving 0/0/0. No NPH was required.'),
    credit_gate, ('PD', 8, '6'),
    timing='One candidate test or received update per position. Tests use pre-event balances; limits, spent and availability are post-event. x marks the inactive operation.',
)


# PG054 pp. 134–135 and 354 cover the timer/retry buffer and sequence checks.
# For receiver-side duplicate discard, immediate re-ACK and cumulative release see
# https://github.com/alexforencich/cocotbext-pcie/blob/master/cocotbext/pcie/core/port.py#L547-L598
# (receiver and ACK processing only, not a model of the transmit replay timer).
def retry_window(t):
    tx_next = rx_next = 4095
    retry, resend, accepted, offered = [], [], [], []
    ack_due = None
    lost = duplicates = 0
    for i, event in enumerate(t['Event']):
        kind = seq = word = ack = rx = '_'
        fresh = t['New DW'][i]
        if event == 'Offer':
            assert not resend and 0 <= int(fresh, 16) < 2**32
            kind, seq, word = 'new', tx_next, fresh
            tx_next = (tx_next + 1) & 0xFFF
            retry.append((seq, word))
            offered.append(word)
        else:
            assert fresh == '_'
            if event == 'Expire':
                assert retry and not resend and lost
                resend = retry.copy()
            elif event == 'TxSlot':
                assert resend
                kind = 'replay'
                seq, word = resend.pop(0)
            else:
                assert event in ('LoseAck', 'PassAck') and ack_due is not None
                ack, ack_due = ack_due, None
                if event == 'LoseAck':
                    lost += 1
                else:
                    # Cumulative ACK: distance from oldest outstanding, including wrap.
                    covered = ((ack - retry[0][0]) & 0xFFF) + 1
                    assert 0 < covered <= len(retry)
                    retry = retry[covered:]
                    resend = [p for p in resend if p in retry]
        if kind != '_':
            behind = (rx_next - seq) & 0xFFF
            if behind == 0:
                accepted.append(word)
                rx_next = (rx_next + 1) & 0xFFF
                rx = 'deliver'
            else:
                assert behind < 2048  # older within the live half-window, not a gap
                rx = 'dup'
                duplicates += 1
            ack_due = (rx_next - 1) & 0xFFF
        check(t, i, {'TX copy': kind, 'Seq': seq, 'Link DW': word, 'RX action': rx,
                     'ACK seq': ack, 'Next RX': rx_next, 'Next TX': tx_next,
                     'Retry Q': '+'.join(str(k) for k, _ in retry) or 'empty',
                     'Up count': len(accepted)})
    assert not retry and not resend and ack_due is None and rx_next == tx_next
    assert lost == 1 and duplicates == len(offered) == 2 and accepted == offered


lesson(
    'pcie/replay', 538, 'PCIe replay: lose one ACK across sequence wrap',
    'Trace two posted writes through a lost cumulative ACK, replay timeout and duplicate suppression without a second delivery.',
    'PCIe non-FLIT Data Link Layer ACK DLLP replay timer retry buffer duplicate suppression sequence number wrap LCRC',
    'One non-FLIT link, A to B. Start with an empty retry buffer and both next sequence numbers at 4095. Two good one-DWORD posted writes target the same FIFO port. B accepts both before its first cumulative ACK. That ACK is lost; no covering ACK or NAK reaches A before expiry. Both retries launch before a replacement ACK reaches A. Link timing and any additional ACK traffic are omitted.',
    ('AMD PG054 v3.3 · pp. 134–135, 354 · retry buffer, sequence checks and replay after ACK timeout', PG054 + '#page=354'),
    [
        ('Event', 'Offer Offer LoseAck Expire TxSlot TxSlot PassAck', 'New write offered to A, failed ACK return, replay timer expiry, transmit opportunity or successful ACK return.'),
        ('New DW', 'A1 B2 _ _ _ _ _', 'New payload from A’s Transaction Layer, hex with high zeros omitted. A retry is not a new offer.'),
        ('TX copy', 'new new _ _ replay replay _', 'Source of the transmitted MWr: original issue or retained Data Link Layer copy.'),
        ('Seq', '4095 0 _ _ 4095 0 _', 'Decimal 12-bit link sequence on the TLP, not a requester transaction tag.'),
        ('Link DW', 'A1 B2 _ _ A1 B2 _', 'Actual write payload on each forward transmission, including replays.'),
        ('RX action', 'deliver deliver _ _ dup dup _', 'B passes an expected TLP upward or discards a valid duplicate and requests a fresh ACK.'),
        ('Next TX', '0 1 . . . . .', 'A’s next number for a new TLP. Retrying a stored packet does not allocate another number.'),
        ('Next RX', '0 1 . . . . .', 'Sequence B expects next, advanced only on first acceptance.'),
        ('ACK seq', '_ _ 0 _ _ _ 0', 'Cumulative ACK DLLP number from B. LoseAck shows what was sent but did not reach A; PassAck reaches A.'),
        ('Retry Q', '4095 4095+0 . . . . empty', 'Sequence numbers still retained by A, oldest first. A retransmission does not append another copy.'),
        ('Up count', '1 2 . . . . .', 'Total TLPs delivered by B’s link layer to its Transaction Layer, not a count of device operations completed.'),
    ],
    [
        (2, 'Wrap from 4095 to zero', 'A retains both originals in transmission order. B accepts A1 as sequence 4095, wraps to 0, then accepts B2 as sequence 0. Both next counters now read 1 and two TLPs have gone upstairs.', 'New DW,Seq,Next TX,Next RX,Retry Q,Up count'),
        (3, 'Lose the cumulative return', 'B’s ACK names the last contiguous sequence, 0, covering both 4095 and 0. A never receives it. The two copies remain in Retry Q even though B has already delivered both payloads.', 'Event,ACK seq,Retry Q,Up count'),
        (4, 'Expire at the sender', 'With no covering acknowledgment, A’s replay timer expires. A selects the oldest unacknowledged copy first. The timer event itself sends no data and changes neither next sequence number.', 'Event,TX copy,Next TX,Next RX,Retry Q'),
        (6, 'Suppress both old sequences', 'A resends 4095/A1 then 0/B2. Relative to expected 1, these are two and one positions behind modulo 4096. B recognizes duplicates, schedules acknowledgment again and delivers neither. No new write was offered.', 'New DW,TX copy,Seq,Link DW,RX action,Next RX,Up count'),
        (7, 'Free the whole acknowledged prefix', 'ACK 0 now reaches A. It covers both retained entries in sequence order, so Retry Q empties. This is a link acknowledgment, not a Completion TLP for either posted write.', 'ACK seq,Retry Q,Next TX,Up count'),
    ],
    ('When the replayed 4095 arrives with Next RX already 1, what should B do?', [
        ('Deliver A1 again', 'A good integrity check is not sufficient. The sequence is already behind the acceptance point.'),
        ('Discard it and ACK through 0', 'Yes. B still expects 1, so 0 is the last contiguous sequence, including the earlier B2.'),
        ('Ask for sequence 0', 'Sequence 0 was already accepted. A lost return ACK does not make a gap at B.'),
    ], 1),
    ('Instead, ACK 4095 reaches A after both originals, but every ACK covering 0 is lost until timeout. Which payload is replayed and what is the next new sequence?',
     'ACK 4095 frees only the oldest entry. Replay sends B2 with its original sequence 0. B expects 1 and suppresses that duplicate; ACK 0 can then free the last entry. A’s next new TLP still takes 1.'),
    retry_window, ('Up count', 4, '3'),
    timing='Positions summarize selected forward transfers, ACK outcomes or timer events, not equal intervals. State is shown afterward; x means no such transfer or field.',
)


# Table offsets: Linux include/uapi/linux/pci_regs.h, PCI_MSIX_ENTRY_*.
# RTL example of PBA scan, mask qualification and clear on enqueue:
# https://github.com/alexforencich/verilog-pcie/blob/master/rtl/pcie_msix.v#L300-L391
def msix_table(t):
    # Entry words in order: address low, address high, message data, vector control.
    table = {2: [0xFEE01000, 0, 0x41, 0]}
    pba = 0
    events = sent = 0
    for i, offset in enumerate(t['Host off']):
        host = t['Host DW'][i]
        vector = t['Event'][i]
        slot = t['TX slot'][i]
        assert slot in ('0', '1')
        if offset != '_':
            index, byte = divmod(int(offset, 16), 16)
            assert index in table and byte % 4 == 0 and vector == '_'
            assert byte == 12 or table[index][3] & 1
            value = int(host, 16)
            assert 0 <= value < 2**32
            if byte == 12:
                assert value in (0, 1)
            table[index][byte // 4] = value
        else:
            assert host == '_'
        if vector != '_':
            index = int(vector)
            assert table[index][3] & 1  # all sources in this example arrive masked
            pba |= 1 << index
            events += 1
        pkt = target = data = '_'
        if slot == '1':
            for index, (lo, hi, payload, ctrl) in table.items():
                if pba & (1 << index) and not ctrl & 1:
                    assert lo % 4 == 0
                    pkt, target, data = 'MWr', f'{(hi << 32) | lo:08X}', f'{payload:08X}'
                    pba &= ~(1 << index)
                    sent += 1
                    break
        lo, hi, payload, ctrl = table[2]
        check(t, i, {'Mask 2': ctrl & 1, 'PBA[2]': (pba >> 2) & 1,
                     'Addr 2': f'{(hi << 32) | lo:08X}', 'Data 2': f'{payload:08X}',
                     'TX TLP': pkt, 'TX addr': target, 'TX data': data})
    assert pba == 0 and not table[2][3] & 1 and events == 2 and sent == 1


lesson(
    'pcie/msix', 547, 'PCIe MSI-X: unmask a pending vector',
    'Program table entry 2 under its mask, combine two notifications in one pending bit and predict the deferred Memory Write.',
    'PCIe MSI-X MSIX interrupt vector table mask pending bit array PBA message data posted MWr',
    'MSI-X and bus mastering enabled; Function Mask clear. Entry 2 starts unmasked at FEE01000 with data 41 and no pending bit. Host table writes are shown as applied, with required ordering already enforced. No other source, software clear or service intervenes. This endpoint clears pending when it commits the message to TX, not on a CPU acknowledgment.',
    ('AMD PG213 v1.3 · Table 34 p. 75 and pp. 275–276 · MSI-X vector mask, pending bit and deferred write', PG213 + '#page=75'),
    [
        ('Host off', '2C 20 24 28 _ _ _ 2C _ _', 'Hex byte offset from the MSI-X table base, not a configuration-space offset. Each entry spans 16 bytes.'),
        ('Host DW', '00000001 FEE02000 00000000 00000052 _ _ _ 00000000 _ _', 'Full DWORD written by the host to the table. The upper address DWORD is programmed explicitly.'),
        ('Event', '_ _ _ _ 2 2 _ _ _ _', 'Device source notification for zero-based table index 2. Each 2 denotes a separate occurrence.'),
        ('TX slot', '0 0 0 0 0 0 1 0 1 1', 'An internal opportunity to commit one eligible interrupt message. Not a PCIe wire signal.'),
        ('Addr 2', 'FEE01000 FEE02000 . . . . . . . .', 'Programmed message address in entry 2, hex. The high 32 bits remain zero throughout.'),
        ('Data 2', '00000041 . . 00000052 . . . . . .', 'Entry 2’s programmed Message Data DWORD. It is not the table index.'),
        ('Mask 2', '1 . . . . . . 0 . .', 'Bit 0 of Vector Control for entry 2. One inhibits sending that vector.'),
        ('PBA[2]', '0 . . . 1 . . . 0 .', 'Pending Bit Array bit 2. It records an outstanding notification, not the number of source events.'),
        ('TX TLP', '_ _ _ _ _ _ _ _ MWr _', 'Device-originated posted Memory Write committed for transmission. Host programming traffic is excluded.'),
        ('TX addr', '_ _ _ _ _ _ _ _ FEE02000 _', 'Destination of the interrupt write, taken from the entry, not the table’s own address.'),
        ('TX data', '_ _ _ _ _ _ _ _ 00000052 _', 'One DWORD of message payload copied from the selected table entry.'),
    ],
    [
        (1, 'Mask the right entry', 'Index 2 starts at 2 × 16 = 0x20. Vector Control is another 0xC bytes into the entry. Writing 1 at 0x2C masks this vector before changing the destination.', 'Host off,Host DW,Mask 2,PBA[2]'),
        (4, 'Build the message while masked', 'Writes at 0x20 and 0x24 set the low and high address halves to FEE02000 and zero. Offset 0x28 supplies 00000052. These host writes configure a future device write; they do not send an interrupt.', 'Host off,Host DW,Addr 2,Data 2,Mask 2,TX TLP'),
        (7, 'Remember a notification, not a count', 'The first event sets PBA bit 2. The second sets the same bit again. Position 6 offers TX capacity, but the mask is still set, so the device emits nothing and retains the bit.', 'Event,TX slot,Mask 2,PBA[2],TX TLP'),
        (8, 'Unmask without another event', 'Writing zero to Vector Control makes the pending entry eligible. No TX slot is available at this position, so this design retains PBA[2] until it commits the write.', 'Host off,Host DW,Mask 2,PBA[2],TX slot'),
        (10, 'Issue one posted write', 'The next slot commits 00000052 to FEE02000 and clears PBA[2]. The following slot is idle. No Completion TLP is due for this MWr, and nothing here establishes that a CPU handler ran or serviced the underlying work.', 'TX slot,PBA[2],Addr 2,Data 2,TX TLP,TX addr,TX data'),
    ],
    ('What does the first TX slot after unmasking commit?', [
        ('One write carrying 0x52', 'The single pending bit selects entry 2 once. The payload comes from its Message Data DWORD.'),
        ('Two writes carrying 0x52', 'The PBA is not an event counter. Both masked notifications left the same one bit set.'),
        ('One write carrying 0x02', 'Two is the table index, not the programmed interrupt message.'),
    ], 0),
    ('If Function Mask were also set before position 7 and held through position 9, what would the two TX slots do? What happens after clearing it?',
     'Both slots stay idle: clearing the per-vector mask alone cannot override Function Mask. PBA bit 2 stays set. With both masks clear, the next available slot commits one write of 00000052 to FEE02000 and clears the bit, without a fresh source event.'),
    msix_table, ('TX data', 8, '00000002'), scale=4,
    timing='Each position applies host or source events, then tests the displayed TX opportunity. Table and PBA show resulting state. x means no such event or field.',
)
