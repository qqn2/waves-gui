"""Five single-clock bus transactions. Replay sampled pins, not the guide text."""
from kit import lesson


WB = 'https://cdn.opencores.org/downloads/wbspec_b4.pdf'
TL = ('https://raw.githubusercontent.com/chipsalliance/omnixtend/master/'
      'OmniXtend-1.0.3/spec/TileLink-1.8.0.pdf')
RISE = 'Rising sampling edge at the left of each column, numbered from 0.'
READ = 'The master holds WE low for reads. Ignored when STB is low.'
SEL = 'The master selects both byte lanes of a 16-bit word. Ignored outside the strobe.'
ADR = 'Master word address in hex, not a byte address. A shaded x means no address is offered.'
DATA = 'Target read data in hex. Only an ACK qualifies a word here; x means not sampled.'
CAPTURE = 'Master result register in hex after the edge, initially zero. Not a bus pin.'


def edges(t):
    for i, values in enumerate(zip(*t.values())):
        s = dict(zip(t, values))
        assert s['clk'] == 'P'
        yield i, s


def classic(t, memory, service, retry_once):
    # One instruction. Start a new attempt only after an idle bus sample.
    address = active = None
    attempt = age = result = 0
    done = False
    restart = None
    for i, s in edges(t):
        assert s['CYC'] == s['STB'] and s['STB'] in ('0', '1')
        assert s['WE'] == '0' and s['SEL'] == '11'
        ack = retry = False
        if s['STB'] == '1':
            assert i > 0 and not done
            if active is None:
                if attempt:
                    assert retry_once and restart == i and s['ADR'] == address
                else:
                    address = s['ADR']
                    assert address in memory
                active, age = address, 0
                attempt += 1
            assert s['ADR'] == active
            age += 1
            if age == service:
                retry = retry_once and attempt == 1
                ack = not retry
                if retry:
                    restart = i + 2
                else:
                    result, done = memory[active], True
                active = None
        else:
            assert active is None and s['ADR'] == '_'
            if restart is not None and not done:
                assert i < restart
        assert s['ACK'] == str(int(ack)) and s.get('RTY', '0') == str(int(retry))
        assert s['DAT_R'] == (f'{result:04X}' if ack else '_')
        assert s['Result'] == f'{result:04X}'
        if retry_once:
            assert s['Attempts'] == str(attempt)
    assert done and s['CYC'] == '0' and attempt == 1 + int(retry_once)


def classic_read(t):
    classic(t, {'0x24': 0x6B31}, service=3, retry_once=False)


lesson('boardbus/wishbone-read', 216, 'Wishbone Classic: when to latch a read',
       'Distinguish two wait edges from two extra reads, then find the one word the master captures.',
       'Wishbone B4 standard Classic single read wait states CYC STB ACK DAT_R',
       'B4 Classic standard mode, initially idle. One 16-bit read, both bytes selected. Word 0x24 holds 0x6B31. The target acknowledges on the third active edge. No STALL, ERR or RTY.',
       ('Wishbone B4 · §3.2.1, Classic standard SINGLE READ Cycle, p. 40', WB + '#page=40'),
       [('clk', 'P P P P P', RISE),
        ('CYC', '0 1 . . 0', 'The master brackets this single bus cycle, including all waits.'),
        ('STB', '0 1 . . 0', 'The master keeps this one Classic request active until termination.'),
        ('WE', '0 . . . .', READ),
        ('ADR', '_ 0x24 . . _', ADR),
        ('SEL', '11 . . . .', SEL),
        ('ACK', '0 . . 1 0', 'The target signals successful termination. Low means wait while this request is active.'),
        ('DAT_R', '_ . . 6B31 _', DATA),
        ('Result', '0000 . . 6B31 .', CAPTURE)],
       [(2, 'Ask for word 0x24', 'After the idle edge, the master raises CYC and STB. WE=0 asks for a read; SEL=11 requests both bytes. At edge 1 the target has not acknowledged, so Result stays zero.', 'CYC,STB,WE,ADR,SEL,ACK'),
        (3, 'Count a second wait, not a second read', 'ACK is still low at edge 2. The master keeps 0x24 and both selects in place. In Classic standard mode, another high STB sample continues the same request.', 'STB,ADR,SEL,ACK,Result'),
        (4, 'Capture on edge 3', 'ACK is high while CYC and STB still qualify the read. The master samples 0x6B31 on DAT_R at this edge, so Result changes now, not when STB falls.', 'CYC,STB,ACK,DAT_R,Result'),
        (5, 'Release the bus', 'CYC and STB are low at edge 4. DAT_R no longer matters, but the master still holds the captured word in Result.', 'CYC,STB,DAT_R,Result')],
       ('If the target adds one more wait before ACK, when does Result first contain 0x6B31?',
        [('Edge 3', 'With the extra wait, edge 3 still samples ACK low. The address alone cannot qualify data.'),
         ('Edge 4', 'Right. The master keeps the request active through edge 4 and captures the word on that ACK.'),
         ('Edge 5', 'Edge 5 would show the released bus. The register updates on the preceding ACK edge.')], 1),
       ('A second target acknowledges on its first active edge. Starting at edge 1, how many active samples and how many waits does that save?',
        'It uses one active sample instead of three and zero waits instead of two. Both cases return exactly one word; only the time spent holding the request changes.'),
       classic_read, ('Result', 2, '6B31'), unit='cycle',
       timing='Sample bus pins on each left rising edge. Result shows the register just after that edge.')


def pipelined_reads(t):
    memory = {'0x10': 0x0C43, '0x11': 0xB518}
    queue, issued = [], set()
    blocked_until = 0
    held = None
    peak = retired = 0
    for i, s in edges(t):
        assert s['WE'] == '0' and s['SEL'] == '11' and s['STB'] in ('0', '1')
        offer = s['STB'] == '1'
        assert s['CYC'] == str(int(offer or bool(queue)))
        if held is not None:
            assert offer and s['ADR'] == held
        stall = offer and i < blocked_until
        take = offer and not stall
        assert s['STALL'] == str(int(stall)) and s['Take'] == str(int(take))
        held = s['ADR'] if stall else None
        if offer:
            assert s['ADR'] in memory
        else:
            assert s['ADR'] == '_'
        if take:
            assert s['ADR'] not in issued
            issued.add(s['ADR'])
            queue.append((i + 3, s['ADR']))
            blocked_until = i + 2
        # Retirement is independent of today's STB and STALL.
        ack = bool(queue) and queue[0][0] == i
        assert s['ACK'] == str(int(ack))
        if ack:
            _, addr = queue.pop(0)
            assert s['DAT_R'] == f'{memory[addr]:04X}'
            retired += 1
        else:
            assert s['DAT_R'] == '_'
        peak = max(peak, len(queue))
        assert s['Open'] == str(len(queue))
    assert issued == set(memory) and retired == peak == 2
    assert not queue and held is None and s['CYC'] == '0'


lesson('boardbus/wishbone-pipeline', 221, 'Wishbone B4: two reads in flight',
       'Use STALL to count new requests and ACK to retire earlier ones, even after the last strobe.',
       'Wishbone B4 pipelined read STB STALL ACK outstanding FIFO in order',
       'B4 pipelined mode, initially empty. The 16-bit target stalls any offer one edge after a take and replies three edges after each take, in order. Words 0x10 and 0x11 hold 0x0C43 and 0xB518. No ERR, RTY or burst tags.',
       ('Wishbone B4 · §3.1.3.2, Pipelined wishbone protocol, Rules 3.57 and 3.59', WB + '#page=37'),
       [('clk', 'P P P P P P P P', RISE),
        ('CYC', '0 1 . . . . . 0', 'The master keeps the cycle open until the final reply, even with no new offer.'),
        ('STB', '0 1 . . 0 . . .', 'The master offers a request. It can advance to the next address after acceptance.'),
        ('WE', '0 . . . . . . .', READ),
        ('ADR', '_ 0x10 0x11 . _ . . .', ADR),
        ('SEL', '11 . . . . . . .', SEL),
        ('STALL', '0 . 1 0 . . . .', 'The target cannot accept the current offer when high. This does not block a return.'),
        ('Take', '0 1 0 1 0 . . .', 'Derived request event: CYC and STB high with STALL low. Not a pin.'),
        ('ACK', '0 . . . 1 0 1 0', 'The target completes the oldest accepted read, independently of the present strobe.'),
        ('DAT_R', '_ . . . 0C43 _ B518 _', DATA),
        ('Open', '=0 1 . 2 1 . 0 .', 'Outstanding reads after this edge: prior count plus Take minus ACK. Initially zero; not a pin.')],
       [(2, 'Accept the first address', 'At edge 1, CYC and STB are high and STALL is low. The target accepts 0x10. The master can change ADR next cycle without waiting for ACK; one reply is due.', 'CYC,STB,ADR,STALL,Take,Open'),
        (4, 'Hold 0x11 through the stall', 'Edge 2 presents 0x11 but STALL blocks the take, leaving Open at one. The master holds the address. Edge 3 accepts it, so two reads are now outstanding before the first ACK.', 'STB,ADR,STALL,Take,Open'),
        (6, 'Retire 0x10 without a new offer', 'STB falls because the master has no third request. CYC stays high. At edge 4, three edges after the first take, ACK returns 0x0C43 for 0x10. No ACK at edge 5 leaves one read open.', 'CYC,STB,ACK,DAT_R,Open'),
        (8, 'Drain the second reply', 'Count from acceptance at edge 3, not presentation at edge 2. The second ACK arrives at edge 6 with 0xB518. Open reaches zero, and the master releases CYC for edge 7.', 'CYC,ACK,DAT_R,Open')],
       ('Suppose the master also offers 0x12 at edge 4. With the same stall policy and first ACK, what is Open just after that edge?',
        [('Two', 'Two would require accepting the new read as the first retires. Edge 4 is the blocked edge after the take at 3.'),
         ('Three', 'The new offer is stalled, and the old ACK still counts. An asserted STB alone adds nothing.'),
         ('One', 'Yes. STALL blocks 0x12, not the reply for 0x10. The count is 2 + 0 − 1 = 1.')], 2),
       ('If the target could take both addresses on consecutive edges 1 and 2, keeping the three-edge latency, when would the two words return?',
        'The takes at 1 and 2 schedule replies at 4 and 5. ACK can be high on both edges: sample 0x0C43 first, then 0xB518. Open falls from two to one to zero.'),
       pipelined_reads, ('DAT_R', 4, 'B518'), unit='cycle',
       timing='Sample pins at the left rising edge. Take marks that edge; Open includes both acceptance and retirement.')


def classic_retry(t):
    classic(t, {'0x38': 0x7E52}, service=2, retry_once=True)


lesson('boardbus/wishbone-retry', 220, 'Wishbone Classic: reissue after RTY',
       'Follow one logical read across two bus cycles and decide which termination supplies data.',
       'Wishbone B4 Classic standard retry RTY ACK terminate backoff reissue',
       'Classic standard mode with optional RTY, no ERR or STALL. Initially idle; 16-bit word 0x38 holds 0x7E52. On each attempt’s second active edge the target terminates: busy once, then successful. This master inserts one idle edge before its only retry.',
       ('Wishbone B4 · §3.1.3, pp. 34–35, optional RTY, Permission 3.25 and Rule 3.45', WB + '#page=34'),
       [('clk', 'P P P P P P P', RISE),
        ('CYC', '0 1 . 0 1 . 0', 'The master opens a separate bus cycle for each attempt.'),
        ('STB', '0 1 . 0 1 . 0', 'A Classic strobe lasts through either termination, not across the retry gap.'),
        ('WE', '0 . . . . . .', READ),
        ('ADR', '_ 0x38 . _ 0x38 . _', ADR),
        ('SEL', '11 . . . . . .', SEL),
        ('RTY', '0 . 1 0 . . .', 'Optional target termination: busy, try again later. It is not a successful read.'),
        ('ACK', '0 . . . . 1 0', 'Successful target termination, mutually exclusive with RTY.'),
        ('DAT_R', '_ . . . . 7E52 _', DATA),
        ('Attempts', '=0 1 . . 2 . .', 'Number of distinct attempts started so far, including this edge. A teaching counter, not a bus pin.'),
        ('Result', '0000 . . . . 7E52 .', CAPTURE)],
       [(2, 'Start one logical read', 'The master requests both bytes of word 0x38 at edge 1. Neither ACK nor RTY is high. Attempts becomes one and the master waits with the request active.', 'CYC,STB,ADR,SEL,Attempts'),
        (3, 'Recognize a termination without data', 'At edge 2 the target asserts RTY alone. Unlike another wait, this ends the attempt. There is no ACK, so the master leaves Result untouched and saves the request for later.', 'RTY,ACK,DAT_R,Result'),
        (4, 'Leave a gap', 'At edge 3 the master has dropped both CYC and STB. The one-edge gap is this master’s retry policy; Wishbone does not prescribe that delay.', 'CYC,STB,RTY,Attempts'),
        (5, 'Reissue the same address', 'The new CYC and STB at edge 4 start attempt two. The master again drives 0x38, WE=0 and SEL=11. It still owes its caller only one result.', 'CYC,STB,ADR,WE,SEL,Attempts'),
        (7, 'Complete on ACK alone', 'At edge 5 ACK, not RTY, qualifies 0x7E52. The master captures the word and releases the bus. The two attempts produced just one successful read.', 'RTY,ACK,DAT_R,Attempts,Result')],
       ('If the master instead waits for three idle edges after RTY at edge 2, when does attempt two start?',
        [('Edge 6', 'Correct. Edges 3, 4 and 5 are idle. Edge 6 can present 0x38 again.'),
         ('Edge 5', 'That would leave only edges 3 and 4 idle. The RTY edge itself was active.'),
         ('Edge 7', 'With three idle edges, edge 7 is the second active edge of the new attempt, when ACK would arrive.')], 0),
       ('Suppose the target stays busy for two attempts and the master permits two retries with the original gap. When is the word captured?',
        'RTY ends attempts one and two at edges 2 and 5. Edges 3 and 6 are idle. Attempt three starts at 7 and captures on ACK at 8: three attempts, one word.'),
       classic_retry, ('ACK', 2, '1'), unit='cycle',
       timing='Sample pins on each left rising edge. Attempts and Result show master state just after that edge.')


A_VR = 'Channel A valid/ready pair: host valid first, device ready second. Only 1/1 transfers a request.'
D_VR = 'Channel D valid/ready pair: device valid first, host ready second. Only 1/1 transfers a reply.'
A_ID = 'Decoded a_source/a_size in decimal: host transaction ID and log2 of the byte count.'
D_ID = 'Decoded d_source/d_size in decimal. Both must match the accepted A request, even for a dataless reply.'
TL_SCOPE = ('32-bit TL-UL, one aligned word and one request at a time, initially idle. '
            'Params, denied and corrupt are zero. The device offers D two edges after A transfers. '
            'This pair holds stalled offers steady; x means no valid field. ')


def tl_word(t, operation, addr, initial):
    # A valid/ready and host D ready drive the replay. Derive the D offer,
    # payload and completion from the accepted request, not observed D fields.
    pending = held = None
    memory = {addr: initial}
    accepts = completes = writes = 0
    for i, s in edges(t):
        av, ar = s['A v/r'].split('/')
        dv, dr = s['D v/r'].split('/')
        assert {av, ar, dv, dr} <= {'0', '1'}
        assert pending is None or ar == '0'
        fields = (s['A.op'], s['A.addr'], s['A.src/sz'], s['A.mask'], s.get('A.data', '_'))
        if held is not None:
            assert av == '1' and fields == held
        if av == '1':
            op, address, tag, mask, data = fields
            assert op == operation and address in memory
            src, size = map(int, tag.split('/'))
            nbytes = 1 << size
            assert 0 <= src < 8 and nbytes == 4 and int(address, 16) % nbytes == 0
            assert len(mask) == 4 and int(mask, 2) == (1 << nbytes) - 1
            if op == 'PutFull':
                assert len(data) == 8 and 0 <= int(data, 16) < 2**32
            else:
                assert data == '_'
            held = fields if ar == '0' else None
            if ar == '1':
                assert pending is None
                accepts += 1
                if op == 'PutFull':
                    for lane in range(nbytes):
                        bits = 0xFF << (8 * lane)
                        if int(mask, 2) & (1 << lane):
                            memory[address] = (memory[address] & ~bits) | (int(data, 16) & bits)
                    writes += 1
                    reply, payload = 'Ack', '_'
                else:
                    reply, payload = 'AckData', f'{memory[address]:08X}'
                pending = (i + 2, reply, f'{src}/{size}', payload)
        else:
            assert all(x == '_' for x in fields)
        due = pending is not None and i >= pending[0]
        assert dv == str(int(due))
        if due:
            _, reply, tag, payload = pending
            assert s['D.op'] == reply and s['D.src/sz'] == tag
            assert s.get('D.data', '_') == payload
            if dr == '1':
                pending = None
                completes += 1
        else:
            assert s['D.op'] == s['D.src/sz'] == s.get('D.data', '_') == '_'
        if operation == 'Get':
            assert s['Open'] == str(int(pending is not None))
        else:
            assert s['Word'] == f'{memory[addr]:08X}'
    assert held is None and pending is None and accepts == completes == 1
    assert writes == int(operation == 'PutFull')


def get_word(t):
    tl_word(t, 'Get', '0x120', 0x4BC31A60)


lesson('boardbus/tilelink-get', 225, 'TileLink UL: a Get and its data reply',
       'Track source 3 from the A handshake to the D handshake and decide when the host can consume the word.',
       'TileLink TL-UL Get AccessAckData source size mask ready valid backpressure',
       TL_SCOPE + 'The device stores 0x4BC31A60 at byte address 0x120. Source IDs are three bits. Low ready on A or D is an isolated, bounded receiver busy period.',
       ('SiFive TileLink 1.8.0 · TL-UL Tables 6.2 and 6.6, Get and AccessAckData', TL + '#page=55'),
       [('clk', 'P P P P P P P', RISE),
        ('A v/r', '0/1 1/1 0/0 . . . 0/1', A_VR),
        ('A.op', '_ Get _ . . . .', 'Channel A opcode Get (4) requests data. The request carries no useful data itself.'),
        ('A.addr', '_ 0x120 _ . . . .', 'First byte address in hex, aligned to the requested four-byte region.'),
        ('A.src/sz', '_ 3/2 _ . . . .', A_ID),
        ('A.mask', '_ 1111 _ . . . .', 'One binary bit per requested byte lane, lane 0 at the right. All four are requested.'),
        ('D v/r', '0/1 . 0/0 1/0 . 1/1 0/1', D_VR),
        ('D.op', '_ . . AckData . . _', 'AckData abbreviates AccessAckData (1), the D response carrying read data.'),
        ('D.src/sz', '_ . . 3/2 . . _', D_ID),
        ('D.data', '_ . . 4BC31A60 . . _', 'The device offers this 32-bit hex word while D is valid. The host consumes it only on 1/1.'),
        ('Open', '0 1 . . . 0 .', 'Host tracking bit after the edge: set by the A transfer and cleared by the matching D transfer. Not a pin.')],
       [(2, 'Reserve source 3', 'At edge 1 the A pair reads 1/1. Get size 2 means 2² = 4 bytes, so mask 1111 covers 0x120 through 0x123. The host records source 3 and size 2, not a returned word.', 'A v/r,A.op,A.addr,A.src/sz,A.mask,Open'),
        (3, 'Keep the read open', 'At edge 2 the A fields are gone. The device already accepted the request, but D is not valid yet. Open stays high even with neither channel transferring.', 'A v/r,D v/r,Open'),
        (5, 'Match the offer, but wait to consume it', 'At edges 3 and 4, AccessAckData repeats 3/2 with 0x4BC31A60. The host can identify the reply, but D reads 1/0. These two samples are one held offer and zero transfers.', 'D v/r,D.op,D.src/sz,D.data,Open'),
        (7, 'Take the word once', 'At edge 5 the host raises D ready. The matching 1/1 transfer delivers 0x4BC31A60 and clears Open. Source 3 is free again by edge 6.', 'D v/r,D.src/sz,D.data,Open')],
       ('If the host had D ready high continuously, which edge would deliver the word?',
        [('Edge 1', 'That handshake sends the Get. It carries the address and byte selection, not the read result.'),
         ('Edge 3', 'Yes. The device first offers the reply two edges after acceptance; a ready host takes it immediately.'),
         ('Edge 5', 'That is the capture with the two blocked D edges shown. An always-ready host removes both waits.')], 1),
       ('On a device that also supports two-byte Gets, what changes for a read at 0x122 on source 3?',
        'Use size 1 for two bytes. The address is two-byte aligned and selects lanes 2 and 3, so the mask is 1100. The AccessAckData must report 3/1; only the upper two byte lanes are requested.'),
       get_word, ('D.src/sz', 5, '2/2'), unit='cycle', scale=4,
       timing='Sample valid/ready pairs and fields on the left rising edge. Open shows state after that edge.')


def put_word(t):
    tl_word(t, 'PutFull', '0x204', 0x11223344)


lesson('boardbus/tilelink-put', 226, 'TileLink UL: PutFullData and a dataless ACK',
       'Locate the single full-word update, then match the write response without looking for return data.',
       'TileLink TL-UL PutFullData AccessAck full mask source size write data backpressure',
       TL_SCOPE + 'Three-bit source IDs. This little-endian target updates 0x204 on the A handshake, starting from 0x11223344. That commit timing is local to this target. Low ready on A or D is an isolated, bounded receiver busy period.',
       ('SiFive TileLink 1.8.0 · TL-UL Tables 6.3 and 6.5, PutFullData and AccessAck', TL + '#page=56'),
       [('clk', 'P P P P P P P', RISE),
        ('A v/r', '0/0 1/0 . 1/1 0/0 . 0/1', A_VR),
        ('A.op', '_ PutFull . . _ . .', 'PutFull abbreviates PutFullData (0). Every byte of the addressed region is written.'),
        ('A.addr', '_ 0x204 . . _ . .', 'First byte address in hex. The four-byte write spans 0x204 through 0x207.'),
        ('A.src/sz', '_ 6/2 . . _ . .', A_ID),
        ('A.mask', '_ 1111 . . _ . .', 'Binary byte mask, lane 0 at the right. Size 2 spans this entire 32-bit bus, so all four lanes are enabled.'),
        ('A.data', '_ D06A3219 . . _ . .', 'Host write data in hex. The low byte, 0x19, goes to the lowest address here.'),
        ('D v/r', '0/1 . . . . 1/1 0/1', D_VR),
        ('D.op', '_ . . . . Ack _', 'Ack abbreviates AccessAck (0). This reply does not carry data; any D data bits are ignored.'),
        ('D.src/sz', '_ . . . . 6/2 _', D_ID),
        ('Word', '11223344 . . D06A3219 . . .', 'Target storage at 0x204 in hex after the edge. Internal state, not D data.')],
       [(3, 'Offer all four bytes', 'At edges 1 and 2 the host presents PutFullData with source 6 and size 2. The aligned address and mask 1111 cover four bytes. A reads 1/0 twice, so neither offer updates Word.', 'A v/r,A.op,A.addr,A.src/sz,A.mask,A.data,Word'),
        (4, 'Write on the A handshake', 'At edge 3 the device raises A ready. This target writes 0xD06A3219 once, replacing all of 0x11223344. The host must still track source 6 because no reply has transferred.', 'A v/r,A.data,A.mask,Word,D v/r'),
        (5, 'Separate storage from completion', 'At edge 4 the device already holds the new word. D reads 0/1: the host is ready, but there is no valid acknowledgment to accept.', 'Word,D v/r,D.op'),
        (7, 'Match a dataless AccessAck', 'At edge 5 D transfers AccessAck with 6/2. Size 2 describes the four bytes written, not four bytes coming back. The host can close this write without sampling D data or writing Word again.', 'D v/r,D.op,D.src/sz,Word')],
       ('If the host lowers D ready for edge 5 only, what happens when it raises ready at edge 6?',
        [('The device writes again', 'The write was tied to A at edge 3. A held D reply cannot trigger another write.'),
         ('The host takes AccessAckData', 'Backpressure changes the transfer edge, not the response opcode. PutFullData has no readback payload.'),
         ('The host takes AccessAck 6/2', 'Correct. The device holds the same dataless reply until edge 6. The word has not changed since edge 3.')], 2),
       ('What bytes would a local memory probe see at 0x204 through 0x207 just after edge 3? Which byte does the host receive on D?',
        'In ascending address order the bytes are 0x19, 0x32, 0x6A and 0xD0. Little-endian lane 0 goes to 0x204. The host receives none of those bytes on D; a readback needs a separate Get.'),
       put_word, ('Word', 2, 'D06A3219'), unit='cycle', scale=4,
       timing='Sample valid/ready pairs and fields on the left rising edge. Word shows target storage after that edge.')
