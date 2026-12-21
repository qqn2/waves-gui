"""Serial framing, identification, receive timing and bus contention."""
from kit import lesson


def dac_write(t):
    prev_cs = '1'
    count = word = code = loads = 0
    paused = False
    for i, (cs, edges, bits) in enumerate(zip(t['CS_n'], t['SCK rises'], t['SDI bits'])):
        assert cs in ('0', '1') and edges in ('0', '4')
        n = int(edges)
        assert cs == prev_cs or not n  # Separate select and hold intervals in this trace.
        assert (bits == '_') if not n else (len(bits) == n and set(bits) <= set('01'))
        load = prev_cs == '0' and cs == '1'
        if load:
            assert count == 16 and word >> 15 == 0
            code = word & 0xfff
            loads += 1
            count = word = 0
        if cs == '0':
            if not n and count == 8:
                paused = True
            for bit in bits[:n]:
                assert count < 16
                word = (word << 1) | int(bit)
                count += 1
        assert t['taken'][i] == str(count)
        assert t['prefix'][i] == (f'{word:X}' if count else '_')
        assert t['load'][i] == str(int(load))
        assert t['DAC in'][i] == f'{code:03X}'
        prev_cs = cs
    assert paused and loads == 1 and count == 0 and prev_cs == '1' and code == 0x234


lesson('serial/spi-frame', 370, 'SPI: pause the clock inside a DAC write',
       'Follow two bytes into an MCP4921 and decide which edge loads its input register.',
       'chip select framing CS SCK SDI MCP4921 DAC LDAC interbyte pause latch',
       'One MCP4921 on a shared SPI bus, mode 0, MSB first. The previous input code is 0x000. LDAC stays high, so loading the input register does not update the output register. SCK rests low between bursts. Pin timing margins are assumed met.',
       ('Microchip MCP4901/4911/4921 · §5.2 Write Command, Register 5-1 and Figure 5-1',
        'https://ww1.microchip.com/downloads/en/DeviceDoc/22248a.pdf'),
       [('CS_n', '1 0 . . . . . . 1 .', 'Active-low select for this DAC. The controller raises it to finish a write.'),
        ('SCK rises', '0 . 4 4 0 4 4 0 . 4', 'Count of rising clock edges on the shared bus in this position, even when the DAC is deselected.'),
        ('SDI bits', '_ _ 0001 0010 _ 0011 0100 _ _ 1110', 'Serial input levels at successive rises, earliest on the left. An x means no rises.'),
        ('taken', '0 . 4 8 . 12 16 . 0 .', 'Number of bits collected in the open command. Returns to zero on deselection.'),
        ('prefix', '_ _ 1 12 . 123 1234 . _ _', 'Selected bits accumulated so far, in hex. An x means no pending bits. This is a decoder annotation.'),
        ('load', '0 . . . . . . . 1 0', 'Event marker for a completed write to the input register, not another pin.'),
        ('DAC in', '000 . . . . . . . 234 .', 'Hex data field in the input register after this position. The four configuration bits are excluded.')],
       [(2, 'Select before clocking', 'CS_n falls at position 1 with SCK low. That opens the frame but supplies no data. The old input code is still 0x000.', 'CS_n,SCK rises,taken,DAC in'),
        (4, 'Collect the first eight bits', 'Read 0001 then 0010 on eight rises. The leading 0001 configures a write with unbuffered reference, 2× gain and active mode. The next nibble is already part of the 12-bit code.', 'SDI bits,taken,prefix'),
        (5, 'Keep the frame open', 'At position 4 SCK stops low. No rise adds a bit and CS_n stays low, so the pending 0x12 survives the pause. A byte boundary has no latch action here.', 'CS_n,SCK rises,taken,prefix,load'),
        (8, 'Finish shifting, then hold', 'The next eight samples append 0x34. At position 6 all 16 bits are present. Even through the quiet interval at 7 the input register still holds 0x000.', 'SDI bits,taken,prefix,DAC in'),
        (10, 'Latch on CS_n rising', 'At position 8 the DAC accepts 0x1234 once: the low 12 bits give code 0x234. The four later rises carry 1110 for another target. With CS_n high they add nothing to this DAC’s count.', 'CS_n,SCK rises,SDI bits,taken,load,DAC in')],
       ('If the pause after 0x12 lasts three quiet positions instead of one, what happens before 0x34 starts?',
        [('The count resets', 'A longer low clock interval does not deselect the DAC. CS_n never rose.'),
         ('Eight bits stay pending', 'No sampling edges arrive and the frame stays open. The next rise will take bit nine.'),
         ('The DAC loads 0x012', 'The DAC needs a complete 16-bit write followed by a rising CS_n. Neither has occurred.')], 1),
       ('Keep the first byte 0x12 but send 0xA5 next. With LDAC still high, what changes at deselection and what waits?',
        'The 16 selected rises form 0x12A5. CS_n rising loads configuration 0x1 and input code 0x2A5. The output register keeps its old value until LDAC goes low; the trace cannot establish an analog settling time.'),
       dac_write, ('load', 6, '1'), unit='position',
       timing='One position is a four-clock burst or a control interval, not a fixed duration. Sample SDI on SCK rises; read state afterward.')


def flash_read(t):
    # The part's ID ROM (DS20005119G, Table 5-4), not an observed response.
    rom = 0xbf2643
    clocks = opcode = received = nbytes = 0
    prev_ce = '1'
    frames = 0
    for i, (ce, si) in enumerate(zip(t['CE_n'], t['SI bits'])):
        assert ce in ('0', '1')
        span = field = octet = '_'
        outgoing = ''
        if ce == '0':
            assert len(si) == 4 and set(si) <= set('01')
            if prev_ce == '1':
                clocks = opcode = received = nbytes = 0
                frames += 1
            span = f'{clocks + 1}-{clocks + len(si)}'
            field = 'opcode' if clocks < 8 else ('maker', 'type', 'device')[nbytes]
            for bit in si:
                if clocks < 8:
                    opcode = (opcode << 1) | int(bit)
                    if clocks == 7:
                        assert opcode == 0x9f
                else:
                    assert opcode == 0x9f and clocks < 32
                    # A falling edge presents the next ROM bit before this rise.
                    so = (rom >> (31 - clocks)) & 1
                    outgoing += str(so)
                    received = (received << 1) | so
                    if (clocks + 1) % 8 == 0:
                        octet = f'{received & 0xff:02X}'
                        nbytes += 1
                clocks += 1
        else:
            assert si == '_'
            if prev_ce == '0':
                assert clocks == 32 and nbytes == 3
        complete = received >> (max(0, clocks - 8) % 8)
        assert t['rises'][i] == span and t['field'][i] == field
        assert t['SO bits'][i] == (outgoing or '_')
        assert t['RX byte'][i] == octet
        assert t['ID so far'][i] == (f'{complete:0{2 * nbytes}X}' if nbytes else '_')
        prev_ce = ce
    assert frames == 1 and prev_ce == '1' and received == rom and nbytes == 3


lesson('serial/flash-id', 375, 'SPI flash: read a JEDEC ID with 0x9F',
       'Find the first valid reply bit and assemble the three identification bytes of an SST26VF064B.',
       'Microchip SST26VF064B NOR flash SPI JEDEC ID RDID 9F MOSI MISO manufacturer type device filler',
       'A ready Microchip SST26VF064B uses single-bit SPI mode 0, MSB first. The controller keeps CE_n low for 32 clocks, then ends the read. The return values and field names are specific to this part. An x marks no applicable sample, field or completed result.',
       ('Microchip SST26VF064B/064BA · §5.14 JEDEC-ID Read (SPI Protocol), Table 5-4 and Figure 5-16',
        'https://ww1.microchip.com/downloads/en/DeviceDoc/20005119G.pdf'),
       [('CE_n', '1 0 . . . . . . . 1', 'Active-low flash enable (CE#). It falls before rise 1 and rises after the final clock.'),
        ('rises', '_ 1-4 5-8 9-12 13-16 17-20 21-24 25-28 29-32 _', 'Inclusive range of SCK rising edges, counted from one within this selection.'),
        ('SI bits', '_ 1001 1111 0000 0000 0000 0000 0000 0000 _', 'Controller-to-flash samples (MOSI), earliest at left. Zeros after the opcode are filler.'),
        ('SO bits', '_ _ _ 1011 1111 0010 0110 0100 0011 _', 'Flash-to-controller samples (MISO), earliest at left. The flash output is high impedance during the opcode; x is not a received zero.'),
        ('field', '_ opcode . maker . type . device . _', 'Decoder label: command on SI, then manufacturer ID, device type and device ID on SO.'),
        ('RX byte', '_ _ _ _ BF _ 26 _ 43 _', 'Hex reply byte only at the position that completes it. Command-phase samples are discarded.'),
        ('ID so far', '_ _ _ _ BF . BF26 . BF2643 .', 'Controller record of complete reply bytes in wire order, oldest on the left. Held after deselection.')],
       [(3, 'Send just the instruction', 'After idle, CE_n goes low. Rises 1–8 sample 1001 1111 on SI, or 0x9F. SO carries no reply yet, so the controller must not count its command-phase receive byte as part of the ID.', 'CE_n,rises,SI bits,SO bits,RX byte'),
        (5, 'Take the first bit on rise 9', 'The fall after rise 8 launches the first SO bit. There is no address or dummy interval. Rises 9–16 read 1011 1111, the manufacturer ID 0xBF. The controller sends zeros while providing those clocks.', 'rises,SI bits,SO bits,field,RX byte'),
        (7, 'Append the device type', 'CE_n remains low. Rises 17–20 supply only 0010, so the byte record still reads BF. The next four samples, 0110, complete 0x26 and extend the record to BF26.', 'CE_n,rises,SO bits,RX byte,ID so far'),
        (10, 'Close after the third byte', 'Rises 25–32 return 0100 0011, or device ID 0x43. Raising CE_n ends the read. The controller has three bytes, BF 26 43, from four byte times on the bus.', 'CE_n,rises,SO bits,RX byte,ID so far')],
       ('Just after rising edge 24, which complete ID bytes can the controller report?',
        [('BF 26', 'Eight command clocks leave 16 reply clocks. Those deliver the manufacturer and type.'),
         ('9F BF 26', '0x9F went to the flash on SI. It was not returned on SO.'),
         ('BF 26 43', 'The device ID needs eight more clocks, rises 25–32.')], 0),
       ('A controller clocks a four-byte full-duplex transfer at 8 MHz with no gaps. Which zero-based receive slots hold the ID, and how much clocking time does it take?',
        'Discard slot 0, received while sending 0x9F. Slots 1, 2 and 3 hold BF, 26 and 43. Each eight-clock slot lasts 1 µs, so the clocks occupy 4 µs, excluding enable setup and hold.'),
       flash_read, ('SO bits', 3, '1010'), unit='position',
       timing='Each selected position groups four SCK rises. SO changes on falls; read bytes after the last rise in a group. End positions are idle.')


def uart_receive(t):
    # Advance the local 16x receiver between annotations, using only the RX wire.
    previous = '1'
    due = None
    frames = value = samples = 0
    for i, rx in enumerate(t['RX']):
        assert rx in ('0', '1')
        field, center, tick, partial, accept = 'idle', '_', '_', '_', '0'
        for now in range(16 * i, 16 * (i + 1)):
            if due is None and previous == '1' and rx == '0':
                origin = now
                due = origin + 8
                bit = -1
                value = 0
            previous = rx
            if now != due:
                continue
            assert field == 'idle'
            samples += 1
            tick = str(now - origin)
            center = f'{(now - origin) / 16:.1f}'
            due += 16
            if bit == -1:
                assert rx == '0'
                field = 'start'
            elif bit < 8:
                field = f'D{bit}'
                value |= int(rx) << bit
                partial = f'{value:02X}'
            else:
                assert bit == 8 and rx == '1'
                field, partial, accept = 'stop', f'{value:02X}', '1'
                frames += 1
                due = None
            bit += 1
        assert t['field'][i] == field and t['tick'][i] == tick
        assert t['center/T'][i] == center and t['byte'][i] == partial
        assert t['accept'][i] == accept
    assert due is None and frames == 1 and samples == 10 and value == 0x53


lesson('serial/uart', 409, 'UART 8N1: sample 0x53 from the start edge',
       'Use a local 16× timer to recover eight LSB-first bits and decide when to accept the byte.',
       'UART asynchronous serial 8N1 RX baud start stop center sampling LSB first oversampling 16x',
       'One idle-high logic-level UART frame: eight data bits, no parity, one stop bit. Transmitter and receiver agree on bit period T. The receiver detects the initial fall exactly at tick 0 and takes one sample per bit. No voting or synchronization delay is modeled.',
       ('OpenTitan UART · Theory of Operation, Serial interface and Reception',
        'https://opentitan.org/book/hw/ip/uart/doc/theory_of_operation.html'),
       [('RX', '1 0 1 . 0 . 1 0 1 0 1 .', 'Physical receive level throughout each bit interval. There is no shared serial clock.'),
        ('field', 'idle start D0 D1 D2 D3 D4 D5 D6 D7 stop idle', 'Receiver interpretation of the sample. D0 is the least significant bit. Idle positions have no scheduled frame sample.'),
        ('center/T', '_ 0.5 1.5 2.5 3.5 4.5 5.5 6.5 7.5 8.5 9.5 _', 'Sample time in bit periods from the start transition, not from the left edge of the chart. An x means no sample.'),
        ('tick', '_ 8 24 40 56 72 88 104 120 136 152 _', 'Local 16× timer reading at the sample, relative to the same fall. An x means no sample.'),
        ('byte', '_ _ 01 03 . . 13 . 53 . . _', 'Hex assembly after sampling, with unread upper bits shown as zero. An x means no data under assembly or review.'),
        ('accept', '0 . . . . . . . . . 1 0', 'Receiver decision at the stop sample. This marks the event, not a pulse lasting one bit time.')],
       [(2, 'Start the local timer', 'The fall at the left of step 1 defines t = 0. Eight local ticks later, at 0.5T, RX is still low. This qualifies the start; the receiver has not yet taken D0.', 'RX,field,center/T,tick'),
        (6, 'Place the first bit at weight one', 'Sample D0 at tick 24, then advance 16 ticks per bit. D0 through D3 read 1, 1, 0, 0. Their weights are 1, 2, 4 and 8, so the low nibble is 0x3. The fall into D2 does not restart the timer.', 'RX,field,tick,byte'),
        (10, 'Fill the high nibble', 'D4 and D6 add 0x10 and 0x40. D5 and D7 are zero. The assembly already looks like 0x53 after D6, but D7 is not sampled until 8.5T, tick 136.', 'RX,field,center/T,byte,accept'),
        (12, 'Qualify the stop', 'With no parity bit, the next sample is the stop at 9.5T. RX is high at tick 152, so the receiver accepts 0x53. The continuing high level in the next step is idle, not another byte.', 'RX,field,tick,byte,accept')],
       ('The assembly first reads 0x53 at tick 120. Which sample authorizes delivery in this receiver?',
        [('D6 at tick 120', 'D7 is still unread. Its placeholder zero is not evidence of its wire value.'),
         ('D7 at tick 136', 'The payload is complete, but the required high stop level has not been checked.'),
         ('Stop at tick 152', 'This high sample validates the stop one bit period after D7.')], 2),
       ('At 100 kbaud, when does the receiver sample D5 and accept the byte? When could the next back-to-back start edge arrive?',
        'T is 10 µs. D5 is sampled at 6.5T = 65 µs, and the high stop qualifies the byte at 9.5T = 95 µs. The entire stop lasts through the rest of that bit interval, so the next frame can start at 10T = 100 µs.'),
       uart_receive, ('accept', 9, '1'), unit='step',
       timing='One step spans one bit period T. RX changes at boundaries; field, byte and accept describe the center sample, not the left edge.')


def can_contest(t):
    # Start with two pending base data frames. Only surviving transmitters drive.
    ids = (0x120, 0x128)
    live = {0, 1}
    last = None
    run = received = stuffed = 0
    pos = 10
    lost_at = None
    for i in range(len(t['Bus'])):
        insert = run == 5
        if insert:
            field = 'stuff'
            requests = (1 - last, 1 - last)
        elif i == 0:
            field, requests = 'SOF', (0, 0)
        elif pos >= 0:
            field = f'ID{pos}'
            requests = tuple((ident >> pos) & 1 for ident in ids)
        else:
            assert pos == -1
            field, requests = 'RTR', (0, 0)
        drive = tuple(requests[k] if k in live else 1 for k in range(2))
        bus = drive[0] & drive[1]
        assert t['slot'][i] == field
        assert t['A TX'][i] == str(drive[0]) and t['B TX'][i] == str(drive[1])
        assert t['Bus'][i] == str(bus)
        for k in live.copy():
            if drive[k] != bus:
                assert drive[k] == 1 and bus == 0 and field.startswith('ID')
                lost_at = pos
                live.remove(k)
        assert live and t['B role'][i] == ('TX' if 1 in live else 'RX')
        run = run + 1 if last == bus else 1
        last = bus
        assert run <= 5 and t['run'][i] == str(run)
        if insert:
            assert run == 1
            stuffed += 1
        elif field.startswith('ID'):
            received = (received << 1) | bus
            pos -= 1
        elif field == 'RTR':
            assert bus == 0
            pos -= 1
        assert t['ID rx'][i] == ('_' if pos == 10 else f'{received:03X}')
    assert pos == -2 and live == {0} and received == ids[0] and stuffed == 1
    assert lost_at == (ids[0] ^ ids[1]).bit_length() - 1


lesson('serial/can-arbitration', 430, 'CAN arbitration: 0x120 versus 0x128',
       'Find the first losing bus sample and separate a physical stuff bit from the winning 11-bit identifier.',
       'Classical CAN arbitration base identifier dominant recessive bit stuffing loss RTR SOF CAN TX RX',
       'Two Classical CAN base-format data frames start together on an idle bus: A requests 0x120 and B requests 0x128. Both nodes sample the same resolved level. Stuffing is active from SOF: after five equal transmitted bits, insert the opposite bit. This fragment ends at RTR, before ACK or frame completion.',
       ('Texas Instruments SLOA101B · Standard CAN frame, §4.1 Arbitration and Figure 5',
        'https://www.ti.com/lit/an/sloa101b/sloa101b.pdf'),
       [('slot', 'SOF ID10 ID9 ID8 ID7 ID6 ID5 ID4 ID3 ID2 ID1 ID0 stuff RTR', 'Decoded bit purpose: start of frame, identifier MSB to LSB, inserted bit, then remote transmission request. RTR is dominant for a data frame.'),
        ('A TX', '0 . . 1 0 . 1 0 . . . . 1 0', 'A’s actual transmission: 0 requests dominant, 1 requests recessive. Not a CANH or CANL voltage.'),
        ('B TX', '0 . . 1 0 . 1 0 1 . . . . .', 'B’s actual transmission. After loss B stays recessive throughout the remaining fragment, regardless of its queued bits.'),
        ('Bus', '0 . . 1 0 . 1 0 . . . . 1 0', 'Resolved logic level at the sample point: any dominant 0 overrides a recessive 1.'),
        ('B role', 'TX . . . . . . . RX . . . . .', 'B’s role just after this sample. The transmission shown in the same step was chosen before the comparison.'),
        ('run', '1 2 3 1 1 2 1 1 2 3 4 5 1 1', 'Consecutive equal physical bus bits through this sample, including SOF and inserted bits.'),
        ('ID rx', '_ 000 000 001 002 004 009 012 024 048 090 120 . .', 'Hex accumulator: shift left and append only identifier bits. Leading zeros pad the partial value. An x means no ID bit yet.')],
       [(4, 'Start and compare the first three bits', 'Both nodes send dominant SOF at step 0. The next bits are ID10 through ID8 = 001 for both. SOF counts toward the zero run but not toward the received identifier.', 'slot,A TX,B TX,Bus,run,ID rx'),
        (8, 'Stay tied through ID4', 'Both send 0010 for ID7 through ID4. Their seven-bit prefix is now 0010010, or 0x12. Neither has sampled anything different from its own transmission.', 'slot,A TX,B TX,B role,ID rx'),
        (9, 'Decide at ID3', 'At step 8 A sends dominant 0. B sends recessive 1 but samples 0, so B becomes a receiver at this sample. The mismatch is arbitration loss, not a bit error. A continues without restarting.', 'slot,A TX,B TX,Bus,B role'),
        (12, 'Finish the winning ID', 'B would have sent three zeros for ID2 through ID0. Instead B stays recessive while A finishes 0x120. The five zeros from ID4 through ID0 make the next physical bit a stuff bit.', 'slot,B TX,Bus,run,ID rx'),
        (14, 'Skip one transmitted bit', 'At step 12 A sends a recessive 1 to break the run. The decoder skips it and retains 0x120. Step 13 carries the dominant RTR of A’s data frame. Winning arbitration alone does not establish delivery.', 'slot,A TX,Bus,run,ID rx')],
       ('At ID2, B’s queued identifier contains a zero. What are B TX and the bus sample?',
        [('B TX 0, bus 0', 'That would keep B transmitting its queued identifier after losing at ID3.'),
         ('B TX 1, bus 0', 'B has withdrawn. Its recessive level leaves A’s dominant ID2 unchanged.'),
         ('B TX 1, bus 1', 'B cannot override A’s dominant zero by requesting recessive.')], 1),
       ('Change the IDs to 0x020 and 0x028. With SOF still at step 0, where is the first inserted bit, and at which step does B lose?',
        'SOF and ID10 through ID7 give five zeros at steps 0–4. Both send a stuff 1 at step 5. ID6 resumes at 6, then ID5 at 7 and ID4 at 8. B loses at ID3 as before, but its physical sample has moved to step 9.'),
       can_contest, ('B TX', 9, '0'), unit='step',
       timing='One step is one physical CAN bit time, including stuffing. Compare TX with Bus at the sample point; role and counters are post-sample.')
