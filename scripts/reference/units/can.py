from kit import lesson


RM0090 = ('https://www.st.com/resource/en/reference_manual/'
          'rm0090-stm32f405415-stm32f407417-stm32f427437-and-stm32f429439-advanced-armbased-32bit-mcus-stmicroelectronics.pdf')


def receive_even(t):
    data = ones = delivered = 0
    parity_ok = None
    state = 'start'
    for i, level in enumerate(t['RX']):
        assert level in ('0', '1') and t['field'][i] == state
        assert t['mid/T'][i] == f'{i}.5'
        bit = int(level)
        accept = False
        if state == 'start':
            assert not bit
            index, state = 0, 'D0'
        elif state.startswith('D'):
            data |= bit << index
            ones += bit
            index += 1
            state = f'D{index}' if index < 8 else 'even'
        elif state == 'even':
            parity_ok = bit == (ones & 1)
            ones += bit
            assert parity_ok and ones % 2 == 0
            state = 'stop'
        else:
            assert state == 'stop' and bit and parity_ok
            accept = True
            delivered += 1
            state = 'idle'
        assert t['byte'][i] == f'{data:02X}' and t['ones'][i] == str(ones)
        assert t['P ok'][i] == ('_' if parity_ok is None else str(int(parity_ok)))
        assert t['accept'][i] == str(int(accept))
    assert state == 'idle' and delivered == 1 and data == 0x07 and index == 8


lesson('serial/uart-parity', 411, 'UART 8E1: two high samples after 0x07',
       'Count the payload ones, check even parity and locate the stop sample that releases the byte.',
       'UART USART 8E1 parity even odd parity bit population count LSB first framing RX stop',
       'Idle-high UART, eight data bits LSB first, even parity, one stop bit. The start edge at t = 0 aligns an ideal receiver to the sender’s bit period T. The counters and accept event describe this receiver, not peripheral register timing.',
       ('STMicroelectronics RM0090 Rev 23 · §30.3.7 Parity control, Table 147 and Even parity', RM0090 + '#page=986'),
       [('field', 'start D0 D1 D2 D3 D4 D5 D6 D7 even stop', 'Sample purpose. D0 has weight one; the even slot contains the transmitted parity bit.'),
        ('mid/T', '0.5 1.5 2.5 3.5 4.5 5.5 6.5 7.5 8.5 9.5 10.5', 'Time of the sample in bit periods after the initial falling edge.'),
        ('RX', '0 1 . . 0 . . . . 1 .', 'Logic level on the receive pin. Adjacent high fields need no transition between them.'),
        ('byte', '00 01 03 07 . . . . . . .', 'Hex data assembled so far. Unread positions start at zero; parity does not shift into this register.'),
        ('ones', '0 1 2 3 . . . . . 4 .', 'Number of sampled ones in the data and parity so far. Start and stop do not contribute.'),
        ('P ok', '_ _ _ _ _ _ _ _ _ 1 .', 'Result of the even-parity comparison, held through stop. An x means the parity sample is still pending.'),
        ('accept', '0 . . . . . . . . . 1', 'Delivery event at the stop sample, conditional on both parity and stop passing.')],
       [(4, 'Give the low bits their weights', 'The low start sample at 0.5T establishes the frame. D0, D1 and D2 each read high. Their weights add to 1 + 2 + 4 = 7, but five positions in the byte are still unread.', 'field,mid/T,RX,byte'),
        (9, 'Finish the eight-bit count', 'D3 through D7 all read low. At 8.5T the payload is now known to be 0x07. Three ones make an odd count, so the sender must add a one for even parity.', 'field,RX,byte,ones'),
        (10, 'Spend the first high on parity', 'At 9.5T the receiver samples a fourth one. P ok becomes high, but the byte remains 0x07 and accept stays low. This slot would have been stop in 8N1.', 'mid/T,RX,ones,P ok,accept'),
        (11, 'Sample again without an edge', 'RX stays high through 10.5T. The bit timer, not a transition, identifies stop. The receiver can release 0x07 now without counting this high toward parity.', 'field,mid/T,RX,ones,accept')],
       ('With 0x87 in the same 8E1 format, what does RX carry at 9.5T and 10.5T, in order?',
        [('0 then 1', 'D7 adds a fourth data one, so parity is zero. Stop is still high.'),
         ('1 then 1', 'That was the pair for 0x07. A high parity bit would bring the new count to five.'),
         ('1 then 0', 'The parity slot comes first. A stop is always high in this logic convention.')], 0),
       ('At 100 kbaud, when is 0x07 released and when may the next back-to-back 8E1 start fall? How much earlier could an 8N1 sender start again?',
        'T = 10 µs. Release is at 10.5T = 105 µs, but stop continues to 11T = 110 µs. Without parity the frame occupies ten periods, freeing the line at 100 µs, one full period earlier.'),
       receive_even, ('accept', 9, '1'), unit='step',
       timing='One step per bit period. Sample RX at mid/T; the data, count and decisions include that center sample.')


def vote_three(t):
    def decide(samples):
        assert len(samples) == 3
        return int(sum(samples) >= 2)

    # The timer runs through all 16 ticks even though only five per bit are drawn.
    i = partial = committed = 0
    for bit in range(3):
        samples = []
        for phase in range(16):
            if not 6 <= phase <= 10:
                continue
            tick = 16 * (bit + 1) + phase
            assert t['tick'][i] == str(tick) and t['phase'][i] == str(phase)
            assert t['field'][i] == f'D{bit}' and t['RX'][i] in ('0', '1')
            level = int(t['RX'][i])
            assert level == (0xA5 >> bit) & 1
            take = abs(phase - 8) <= 1
            result = '_'
            if take:
                samples.append(level)
                if len(samples) == 3:
                    decision = decide(samples)
                    result = str(decision)
                    partial |= decision << bit
                    committed += 1
            assert t['take'][i] == str(int(take))
            assert t['samples'][i] == str(len(samples)) and t['ones'][i] == str(sum(samples))
            assert t['vote'][i] == result and t['partial'][i] == f'{partial:02X}'
            i += 1
        assert len(samples) == 3 and committed == bit + 1
        # Exercise the voter separately from the clean pin waveform, for either polarity.
        for isolated in range(3):
            assert decide([s ^ (j == isolated) for j, s in enumerate(samples)]) == decision
            assert decide([s ^ (j != isolated) for j, s in enumerate(samples)]) != decision
    assert i == len(t['tick']) and partial == (0xA5 & 7)


lesson('serial/oversample', 416, 'UART 16×: three samples, one data bit',
       'Use a local tick counter to open each voting window and tell a sampled zero from no decision.',
       'UART USART oversampling 16x majority vote center sample 7 8 9 ONEBIT RX baud tick',
       'A qualified start begins at tick 0 of an ideal 16× receiver. This excerpt shows D0–D2 of a clean 0xA5 frame, LSB first. Within each bit use phases 0–15 and vote at 7, 8 and 9. This is a receiver choice, not a UART wire requirement. No noise flags or whole-byte delivery are modeled.',
       ('STMicroelectronics RM0090 Rev 23 · Figure 301, 16× sampling, and Table 134, three-sample decisions', RM0090 + '#page=971'),
       [('tick', '22 23 24 25 26 38 39 40 41 42 54 55 56 57 58', 'Absolute 16× clock count from the falling start edge. The start bit occupies ticks 0–15.'),
        ('field', 'D0 . . . . D1 . . . . D2 . . . .', 'Data position under review, one position per 16 local ticks.'),
        ('phase', '6 7 8 9 10 6 7 8 9 10 6 7 8 9 10', 'Tick modulo 16. Phase 8 is the ideal center of the bit.'),
        ('RX', '1 . . . . 0 . . . . 1 . . . .', 'Receive pin at the indicated ticks. The gaps hide the transitions between bits.'),
        ('take', '0 1 . . 0 . 1 . . 0 . 1 . . 0', 'Voting enable. The receiver observes RX but does not add phases 6 or 10 to the tally.'),
        ('samples', '0 1 2 3 . 0 1 2 3 . 0 1 2 3 .', 'Samples taken in this bit, cleared on entry to a new bit.'),
        ('ones', '0 1 2 3 . 0 . . . . . 1 2 3 .', 'High samples in the current tally. Two or more out of three select one.'),
        ('vote', '_ _ _ 1 _ _ _ _ 0 _ _ _ _ 1 _', 'Decision event only on the third sample. An x means no event, not a zero vote.'),
        ('partial', '00 . . 01 . . . . . . . . . 05 .', 'Hex assembly after each vote. Not-yet-voted positions are zero-filled.')],
       [(5, 'Center the D0 window', 'D0 starts at tick 16. Add phases 7, 8 and 9 to get ticks 23, 24 and 25. The three highs commit one at tick 25; the high at tick 26 adds no fourth sample.', 'tick,phase,RX,take,ones,vote'),
        (10, 'Commit a zero explicitly', 'A full bit period later, ticks 39–41 supply three lows. The sample count reaches three while the one count stays at zero. D1 commits zero at 41 even though the partial byte still reads 01.', 'tick,field,samples,ones,vote,partial'),
        (15, 'Move one bit, not three', 'The next decision is at tick 57, sixteen ticks after 41. D2 is high, so add its weight of four to get 0x05. Nine observations have produced just three payload bits.', 'tick,field,take,vote,partial')],
       ('If the timer continues unchanged, when does D3 commit?',
        [('Tick 65', 'Eight ticks after D2 commits is only half a bit. The voting window advances by sixteen.'),
         ('Tick 72', 'This is the center of D3, but the third sample is still due.'),
         ('Tick 73', 'D3 begins at tick 64. Its last voting phase is 9, so 64 + 9 = 73.')], 2),
       ('For the voter alone, compare the three-sample inputs 111, 101 and 001. How many changes from 111 are needed to reverse the decision, and does the decision tick move?',
        'The one counts are 3, 2 and 1. The first two groups vote one, while the third votes zero. One changed sample preserves the majority; two reverse it. All three decisions still occur at phase 9.'),
       vote_three, ('vote', 8, '1'), unit='step',
       timing='Each step is a selected receiver tick. Show phases 6–10 only; skip 11 ticks between groups. Counts and votes include the current sample.')


def cts_transmitter(t):
    queue = [0xA6, 0x39]
    active = None
    completed = []
    stalled = 0
    withdrawals = []
    prior_cts = '0'
    for i, cts in enumerate(t['CTS_n']):
        assert cts in ('0', '1')
        if prior_cts == '0' and cts == '1':
            assert active is not None and 1 <= slot <= 8
            withdrawals.append((active, slot - 1))
        prior_cts = cts
        launch = active is None and bool(queue) and cts == '0'
        if launch:
            active = queue.pop(0)
            slot = 0
        assert t['launch'][i] == str(int(launch))
        assert t['pending'][i] == (f'{queue[0]:02X}' if queue else '_')
        assert t['active'][i] == (f'{active:02X}' if active is not None else '_')
        done = False
        if active is None:
            assert queue and cts == '1'
            field, tx = 'idle', 1
            stalled += 1
        else:
            if slot == 0:
                field, tx = 'start', 0
            elif slot <= 8:
                field, tx = f'D{slot - 1}', (active >> (slot - 1)) & 1
            else:
                assert slot == 9
                field, tx, done = 'stop', 1, True
                completed.append(active)
                active = None
            slot += 1
        assert t['field'][i] == field and t['TX'][i] == str(tx)
        assert t['done'][i] == str(int(done))
    assert withdrawals == [(0xA6, 3)] and completed == [0xA6] and stalled == 2 and not queue
    assert active == 0x39 and slot == 4


lesson('serial/flow-control', 419, 'UART RTS/CTS: finish 0xA6, hold 0x39',
       'Find the first start slot that peer backpressure can block without shortening the current frame.',
       'UART USART hardware flow control RTS_n CTS_n active low backpressure TX FIFO 8N1 handshake',
       'An idle 8N1 transmitter has 0xA6 then 0x39 queued, LSB first. Peer RTS_n directly drives local CTS_n; low grants permission. The peer can absorb the in-flight frame. Assume a settled input at each boundary, no synchronizer delay and immediate launch when eligible. The view ends during the second frame.',
       ('STMicroelectronics RM0090 Rev 23 · p. 999, RTS flow control and CTS flow control, Figures 318–319', RM0090 + '#page=999'),
       [('CTS_n', '0 . . . 1 . . . . . . . 0 . . .', 'Local clear-to-send input, the same wire as the peer’s active-low ready output RTS_n.'),
        ('launch', '1 0 . . . . . . . . . . 1 0 . .', 'Start event at the left boundary. Removes the next byte from the queue into the serializer.'),
        ('pending', '39 . . . . . . . . . . . _ _ _ _', 'Hex queue head after any launch. An x means no further byte is queued.'),
        ('active', 'A6 . . . . . . . . . _ _ 39 . . .', 'Original byte owning the current slot, in hex. An x means the serializer is idle.'),
        ('field', 'start D0 D1 D2 D3 D4 D5 D6 D7 stop idle . start D0 D1 D2', '8N1 slot in the active frame, or idle when there is no frame.'),
        ('TX', '0 . 1 . 0 . 1 0 1 . . . 0 1 0 .', 'Transmitted logic level. Both stop and idle are high.'),
        ('done', '0 . . . . . . . . 1 0 . . . . .', 'End marker for a full frame. Retirement occurs at the right edge of this stop slot.')],
       [(4, 'Take one byte, not the whole queue', 'CTS_n is low at slot 0. Launch moves 0xA6 into the serializer and leaves 0x39 pending. After start, D0–D2 send 0, 1, 1.', 'CTS_n,launch,pending,active,field,TX'),
        (10, 'Finish despite the high input', 'The peer withdraws permission as D3 begins in slot 4. The serializer still sends D3–D7 = 0, 0, 1, 0, 1 and a full high stop in slot 9. It retires 0xA6 only at the end of stop.', 'CTS_n,active,field,TX,done'),
        (12, 'Keep the head queued', 'Slot 10 is the first opportunity to start 0x39. CTS_n is high at both 10 and 11, so launch stays low. TX looks just like stop, but neither idle slot belongs to a frame.', 'CTS_n,launch,pending,field,TX'),
        (16, 'Resume at a start bit', 'The low input at slot 12 admits 0x39. Its start drives TX low, then D0–D2 send 1, 0, 0. An empty queue does not mean the serializer is finished.', 'CTS_n,launch,pending,active,field,TX')],
       ('If CTS_n returned low before slot 9 and stayed low, when could 0x39 start?',
        [('Slot 9', 'Slot 9 still belongs to the required stop of 0xA6.'),
         ('Slot 10', 'The stop is complete at the left edge of slot 10. Permission is already present, so no idle slot is required.'),
         ('Slot 12', 'The two idle slots are caused by the observed high input, not a mandatory recovery time.')], 1),
       ('At 500 kbaud with the permission pattern shown, when does the second stop finish relative to the first start? How much time did flow control add?',
        'One slot lasts 2 µs. Two ten-slot frames plus two idle slots take 22 × 2 µs = 44 µs. The first frame never slowed down; the entire 4 µs penalty is between frames.'),
       cts_transmitter, ('launch', 10, '1'), unit='step',
       timing='One step per bit slot. Test CTS_n for launch at the left edge; pending and active show the resulting state. A marked stop retires at the right edge.')


def stuff_and_recover(t):
    # TX counter and RX five-bit history are independent and see the same DLC suffix.
    last, run = 1, 2
    history = '0011'
    sent = kept = acc = 0
    decoded = []
    for i, head in enumerate(t['head']):
        if sent % 8 == 0:
            source = int(head, 16)
        assert head == f'{source:02X}'
        if run == 5:
            bit, kind = 1 - last, 'stuff'
        else:
            offset = 7 - sent % 8
            bit = source >> offset & 1
            kind = f'{chr(65 + sent // 8)}{offset}'
            sent += 1
        run = run + 1 if bit == last else 1
        last = bit
        assert run <= 5 and t['slot'][i] == kind and t['bus'][i] == str(bit)
        assert t['run'][i] == str(run)

        keep = history[-5:] not in ('00000', '11111')
        event = '_'
        if keep:
            kept += 1
            acc = (acc << 1) | bit
            if kept % 8 == 0:
                decoded.append(acc)
                event, acc = f'{acc:02X}', 0
        else:
            assert str(bit) != history[-1]
        history += str(bit)
        assert sent == kept and t['keep'][i] == str(int(keep))
        assert t['bits'][i] == str(kept) and t['byte'][i] == event
    assert kept == 16 and decoded == [0x07, 0xA5] and run < 5


lesson('serial/can-stuff', 435, 'Classical CAN: a stuff bit starts the next run',
       'Recover 0x07 and 0xA5 from eighteen wire bits by tracking the run separately from the payload cursor.',
       'Classical CAN CAN CC dynamic bit stuffing destuff stuff bit run length MSB first data field DLC',
       'First two data bytes of a three-byte Classical CAN frame. DLC = 0011 leaves a run of two ones. Bytes go MSB first. Within this dynamically stuffed region, insert the complement after five equal wire bits. The last data byte, CRC and frame ending are outside the window.',
       ('Kvaser · CAN Error Handling, Bit Stuffing: insertion after five equal bits and removal by receivers',
        'https://kvaser.com/lesson/can-error-handling/'),
       [('head', '07 . . . . . . . . A5 . . . . . . . .', 'Hex source byte before serialization, held until all eight of its data bits have gone out.'),
        ('slot', 'A7 A6 A5 A4 A3 stuff A2 A1 A0 B7 stuff B6 B5 B4 B3 B2 B1 B0', 'A and B label the first and second bytes; the suffix is the bit index. A stuff slot consumes no source bit.'),
        ('bus', '0 . . . . 1 . . . . 0 . 1 0 . 1 0 1', 'Physical bus sample in logic notation: dominant 0, recessive 1.'),
        ('run', '1 2 3 4 5 1 2 3 4 5 1 2 1 1 2 1 1 1', 'Number of consecutive equal wire levels through this slot, including inserted levels.'),
        ('keep', '1 . . . . 0 1 . . . 0 1 . . . . . .', 'Receiver shift enable, derived from the preceding wire history. Low discards only the inserted bit.'),
        ('bits', '1 2 3 4 5 . 6 7 8 9 . 10 11 12 13 14 15 16', 'Total retained data bits since the start of byte A.'),
        ('byte', '_ _ _ _ _ _ _ _ 07 _ _ _ _ _ _ _ _ A5', 'Completed receiver byte in hex at every eighth retained bit. An x means no byte completed.')],
       [(5, 'Reach five zeros', 'A7 through A3 of 0x07 are zero. A7 breaks the incoming run of ones; by wire slot 4 the new run and retained count both reach five. A2 must wait.', 'head,slot,bus,run,bits'),
        (9, 'Count the inserted one on the wire', 'Slot 5 inserts a one. The receiver keeps its five bits, but the wire run restarts at one, not zero. A2, A1 and A0 add three more ones. Slot 8 closes 0x07 with a wire run of four.', 'slot,bus,run,keep,bits,byte'),
        (11, 'Carry the run across the byte boundary', 'B7 is also one. That makes five in a row at slot 9, including the earlier stuff bit. The zero at slot 10 is therefore inserted; it leaves the receiver at nine data bits.', 'slot,bus,run,keep,bits'),
        (18, 'Keep the second zero', 'B6 at slot 11 has the same level as the inserted zero, but it is real data. Together B7 through B0 read 10100101. Slot 17 completes 0xA5: eighteen wire slots carried sixteen payload bits.', 'slot,bus,keep,bits,byte')],
       ('Immediately after the stuff bit in slot 10, what are the wire run and the number of retained data bits?',
        [('Run 1, retained 9', 'The complementary zero begins a run but leaves the payload cursor still pointing at B6.'),
         ('Run 0, retained 9', 'The inserted zero is already the first wire bit of the next run.'),
         ('Run 1, retained 10', 'That would shift the inserted zero into the payload. The tenth retained bit is B6 in slot 11.')], 0),
       ('Keep the same DLC but send 0x00 then 0x00. Where do the insertions fall, and how many wire slots do these bytes occupy?',
        'The run starts afresh at A7. After every five payload zeros insert a one, at zero-based wire slots 5, 11 and 17. The sixteenth zero occupies slot 18, so the two bytes use 19 slots.'),
       stuff_and_recover, ('keep', 10, '1'), unit='step',
       timing='One step per physical bit starting at A7. Sample bus once per slot; run, bits and byte include that sample. Only keep advances the payload.')


# ISO FD CRC block accounting (not a calculation of the CRC value):
# https://www.csselectronics.com/pages/can-fd-flexible-data-rate-intro · SBC and CRC entries
# https://www.can-cia.org/can-knowledge/cyclic-redundancy-check-crc-in-can-frames · CAN FD frames
def fd_timing(t):
    nominal, fast = 2_000, 500  # ns
    period = nominal
    elapsed = pos = 0
    prefix = ''
    n = 0

    def field(name, width, fixed=None):
        nonlocal period, elapsed, pos, prefix, n
        assert t['field'][n] == name
        tx, peer = t['TX'][n], t['peer'][n]
        assert peer == ('0' if name == 'ACK' else '1')
        if name == 'SBC+CRC':
            assert tx == '_'
            bus = '_'
        else:
            value = int(tx, 16)
            assert 0 <= value < (1 << width)
            if fixed is not None:
                assert value == fixed
            bus = tx if peer == '1' else '0'
            if name not in ('CRCdel', 'ACK', 'ACKdel'):
                prefix += f'{value:0{width}b}'
                assert '00000' not in prefix and '11111' not in prefix
        assert t['bus'][n] == bus
        start = pos
        before = period
        pre = period * 4 // 5
        if name == 'BRS' and bus == '1':
            period = fast
        elif name == 'CRCdel':
            period = nominal
        post = period // 5
        assert before == period or width == 1
        pair = '/'.join('N' if p == nominal else 'D' for p in (before, period))
        pos += width
        elapsed += (pre + post) * width
        assert t['wire'][n] == (str(start) if width == 1 else f'{start}-{pos - 1}')
        assert t['rate'][n] == pair
        assert t['to SP'][n] == str(pre) and t['tail'][n] == str(post)
        assert t['bit ns'][n] == str(pre + post) and t['end us'][n] == f'{elapsed / 1000:g}'
        n += 1

    field('SOF', 1, 0)
    field('ID', 11, 0x555)
    field('RRS', 1, 0)
    field('IDE', 1, 0)
    field('FDF', 1, 1)
    field('res', 1, 0)
    field('BRS', 1)
    assert period == fast
    field('ESI', 1, 0)
    length = int(t['TX'][n], 16)
    assert length == 1
    field('DLC', 4, length)
    field('Data', 8 * length, 0xA5)
    crc_bits = 17 if length <= 16 else 21
    count_and_parity = 4
    fixed_stuff = 1 + (count_and_parity + crc_bits - 1) // 4
    field('SBC+CRC', count_and_parity + crc_bits + fixed_stuff)
    field('CRCdel', 1, 1)
    field('ACK', 1, 1)
    field('ACKdel', 1, 1)
    assert n == len(t['field']) and period == nominal
    assert pos == len(prefix) + count_and_parity + crc_bits + fixed_stuff + 3
    # The two mixed bits together cost exactly one nominal and one data bit.
    assert elapsed == (16 + 1 + 2) * nominal + (pos - 19) * fast


lesson('serial/can-fd', 444, 'CAN FD: switch rates inside BRS and the CRC delimiter',
       'Split two boundary bits at their sample points and calculate when a receiver drives a full-width ACK.',
       'ISO CAN FD BRS bit rate switching nominal arbitration data phase ESI CRC delimiter ACK sample point timing',
       'ISO CAN FD base frame, ID 0x555, one byte 0xA5, error-active sender and one acknowledging peer. Nominal N = 500 kbit/s; data D = 2 Mbit/s. Both sample at 80%, with no resynchronization or delay. This prefix needs no dynamic stuff bits. Assume a valid CRC; only its block length is modeled. Stop after the ACK delimiter, before EOF.',
       ('Kvaser · CAN FD Protocol Tutorial, Bit Rate Switch (BRS), CRC Delimiter and Acknowledge Bit',
        'https://kvaser.com/can-fd-protocol-tutorial/'),
       [('field', 'SOF ID RRS IDE FDF res BRS ESI DLC Data SBC+CRC CRCdel ACK ACKdel', 'Start, identifier, remote request substitution, identifier extension, FD format, reserved, bit-rate switch, error state, length, payload, count and CRC, then delimiters and ACK.'),
        ('wire', '0 1-11 12 13 14 15 16 17 18-21 22-29 30-56 57 58 59', 'Zero-based physical bit indexes from SOF, inclusive. Ranges combine bits with identical timing.'),
        ('TX', '0 555 0 0 1 0 1 0 1 A5 _ 1 1 1', 'Transmitter intent: single bits or packed hex for ID, DLC and Data, MSB first. An x omits the count and CRC pattern.'),
        ('peer', '1 . . . . . . . . . . . 0 1', 'Receiver drive for every bit in the column. Recessive 1 except for a dominant 0 in ACK.'),
        ('bus', '0 555 0 0 1 0 1 0 1 A5 _ 1 0 1', 'Resolved value in the TX notation. Dominant wins; an x omits the valid count and CRC pattern.'),
        ('rate', 'N/N . . . . . N/D D/D . . . D/N N/N .', 'Timing profile before and after the sample point of each bit, not a field on the bus.'),
        ('to SP', '1600 . . . . . . 400 . . . . 1600 .', 'Nanoseconds from each bit start to its sample point (SP), using the incoming timing profile.'),
        ('tail', '400 . . . . . 100 . . . . 400 . .', 'Nanoseconds from sample to bit end, using the outgoing timing profile.'),
        ('bit ns', '2000 . . . . . 1700 500 . . . 800 2000 .', 'Duration of one physical bit in ns. Multiply by the inclusive range length for a grouped column.'),
        ('end us', '2 24 26 28 30 32 33.7 34.2 36.2 40.2 53.7 54.5 56.5 58.5', 'Elapsed microseconds from SOF to the end of the entire column, including every grouped bit.')],
       [(6, 'Stay nominal through the reserved bit', 'ID 0x555 uses eleven nominal bits. RRS and IDE are dominant; recessive FDF marks FD format but does not change rate. Through res, bits 0–15 cost 16 × 2 µs = 32 µs.', 'field,wire,TX,rate,bit ns,end us'),
        (7, 'Change the tail of bit 16', 'BRS starts on nominal timing. Sample recessive 1 after 1600 ns, then spend only 100 ns on the data-rate tail. BRS lasts 1700 ns, so ESI starts at 33.7 µs.', 'field,bus,rate,to SP,tail,bit ns,end us'),
        (11, 'Count full data-rate bits', 'Dominant ESI identifies an error-active sender. ESI, four DLC bits and eight data bits take 13 × 500 ns. The next block adds four stuff-count and parity bits, 17 CRC bits and six fixed stuff bits: 27 × 500 ns. Bit 56 ends at 53.7 µs.', 'field,wire,TX,rate,bit ns,end us'),
        (12, 'Return at the delimiter sample', 'Bit 57 begins fast. At 400 ns into the recessive CRC delimiter, return to nominal timing. Its remaining 400 ns now comes from the nominal profile. The mixed bit ends at 54.5 µs.', 'field,wire,rate,to SP,tail,bit ns,end us'),
        (14, 'Let the peer own ACK', 'The sender releases bit 58 and the peer drives it dominant. The bus is low for the full nominal 2000 ns, not one fast bit. Both release bit 59, the ACK delimiter. An ACK does not identify an application that consumed the byte.', 'field,TX,peer,bus,rate,bit ns')],
       ('How long from the start of the CRC delimiter to the end of the ACK slot, excluding the ACK delimiter?',
        [('1000 ns', 'That prices both bits at the data rate, ignoring the return at the delimiter sample.'),
         ('2500 ns', 'ACK is 2000 ns, but the delimiter does not keep its 100 ns fast tail.'),
         ('2800 ns', 'The delimiter costs 400 + 400 ns. Add a full 2000 ns nominal ACK.')], 2),
       ('Keep the same frame but transmit dominant BRS for no switch. After five equal bits in the dynamic region insert the opposite bit. What changes in the prefix, and when does the ACK delimiter end?',
        'Res, BRS, ESI, DLC3 and DLC2 now form five zeros. Insert a one before DLC1. No further dynamic insertion is needed, and the CRC block still has 27 bits. The original 60 slots become 61, all nominal: 61 × 2 µs = 122 µs.'),
       fd_timing, ('tail', 11, '100'), unit='position',
       scale=4, timing='One position per labeled field or group, not to scale. Sample each wire bit at to SP, then apply its tail. Read end us after the entire range.')
