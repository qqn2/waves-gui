from kit import lesson


WINBOND = 'https://www.pjrc.com/teensy/W25Q128JV.pdf'
NXP = 'https://www.nxp.com/docs/en/user-guide/UM10204.pdf'


def page_program(t):
    # Host inputs: selection, clock count, transmitted field. Program completion
    # is an independent event: the serial clock does not time the array write.
    base = 0x0012FE
    array = {base: 0xFF, base + 1: 0xFF}
    wel = False
    pending = None
    opcode = None
    polled_busy = polled_ready = False
    expected = {}
    checked = 0
    for i, (cs, clocks, tx, done) in enumerate(zip(t['CSn'], t['Clocks'], t['TX'], t['tPP end'])):
        n = int(clocks)
        rx = '_'
        if done == '1':
            assert pending and polled_busy and cs == '1'
            for a, value in pending.items():
                array[a] &= value
            pending = None
            wel = False
        if cs == '1':
            assert n == 0 and tx == '_' and opcode is not None
            if opcode == 0x06:
                wel = True
            elif opcode == 0x02:
                assert wel and payload and not pending
                pending = payload.copy()
                expected = payload.copy()
            elif opcode == 0x05:
                assert received == 1
            else:
                assert opcode == 0x03 and received == len(expected)
            opcode = None
        elif opcode is None:
            assert n == 8 and tx != '_'
            opcode = int(tx, 16)
            assert opcode in (0x06, 0x02, 0x05, 0x03)
            assert not pending or opcode == 0x05
            if opcode == 0x02:
                assert wel and not expected
            if opcode == 0x03:
                assert polled_ready
            address, payload, received = None, {}, 0
        elif opcode in (0x02, 0x03) and address is None:
            assert n == 24 and len(tx) == 6
            address = int(tx, 16)
            assert address == base
        elif opcode == 0x02:
            assert n == 8 and len(tx) == 2 and address in array
            assert address >> 8 == base >> 8 and array[address] == 0xFF
            payload[address] = int(tx, 16)
            address += 1
        else:
            assert n == 8 and tx == '_'
            if opcode == 0x05:
                busy = pending is not None
                rx = f'{(int(wel) << 1) | int(busy):02X}'
                polled_busy |= busy
                polled_ready |= polled_busy and not busy
            else:
                assert opcode == 0x03 and address in expected and not pending
                value = array[address]
                rx = f'{value:02X}'
                assert value == expected[address]
                checked += 1
                address += 1
            received += 1
        assert t['RX'][i] == rx
        assert int(t['WEL'][i]) == wel and int(t['BUSY'][i]) == (pending is not None)
        assert t['Pair'][i] == ''.join(f'{array[a]:02X}' for a in (base, base + 1))
        assert int(t['Checked'][i]) == checked
    assert opcode is pending is None and not wel and polled_ready
    assert checked == len(expected) == 2 and expected == array


lesson('serial/flash-program', 376, 'SPI NOR: program the last two bytes of a page',
       'Separate write enable, program launch, busy polling and readback on a W25Q128JV-DTR.',
       'SPI NOR flash WREN WEL WIP BUSY SR1 page program 02h 05h verify readback wrap',
       'Winbond W25Q128JV-DTR in standard SPI mode. The unprotected pair at 0012FE–0012FF starts erased; SR1 starts at 00. This example holds WEL until completion between polls. No suspend or competing commands. Hex fields are MSB first; x means no field.',
       ('Winbond W25Q128JV-DTR Rev. C · §§7.1.1–2, 8.2.1, 8.2.4, 8.2.6, 8.2.16 (Fig. 29a)', WINBOND + '#page=54'),
       [('CSn',     '0 1 0 . . . 1 0 . 1 0 . 1 0 . . . 1', 'Active-low chip select. Each high interval closes the preceding command.'),
        ('Clocks',  '8 0 8 24 8 8 0 8 8 0 8 8 0 8 24 8 8 0', 'SCK periods in this field, not a cumulative count. Zero denotes deselection.'),
        ('TX',      '06 _ 02 0012FE A5 3C _ 05 _ _ 05 _ _ 03 0012FE _ _ _', 'Controller opcode, address or program byte. Input during receive clocks is ignored.'),
        ('RX',      '_ _ _ _ _ _ _ _ 03 _ _ 00 _ _ _ A5 3C _', 'Flash response: one status byte per 05 command or sequential bytes after 03 and its address.'),
        ('tPP end', '0 . . . . . . . . 1 0 . . . . . . .', 'Assumed internal program-complete event in a gap, not a package pin or a fixed SCK delay.'),
        ('WEL',     '0 1 . . . . . . . 0 . . . . . . . .', 'Modeled write-enable latch, SR1 bit 1. A new program needs a fresh enable.'),
        ('BUSY',    '0 . . . . . 1 . . 0 . . . . . . . .', 'SR1 bit 0, also called WIP. High while the array operation is pending.'),
        ('Pair',    'FFFF . . . . . . . . A53C . . . . . . . .', 'Last completed array image in ascending byte order. Not readable from the array while busy.'),
        ('Checked', '0 . . . . . . . . . . . . . . 1 2 .', 'Controller count of returned data bytes compared successfully against the original payload.')],
       [(2, 'Latch write permission', 'Clock 06 under its own selection. WEL becomes 1 on deselection, while BUSY stays 0. The array still holds FF FF.', 'CSn,TX,WEL,BUSY'),
        (6, 'Fill exactly to the boundary', 'Keep CSn low across 02, all 24 address bits and A5 3C. Offset FE leaves 256 − 254 = 2 bytes in this page. The 48 input clocks have filled a buffer, not finished the program.', 'CSn,Clocks,TX,Pair'),
        (9, 'Launch and poll', 'The rising CSn after 3C starts the internal operation. A separate 05 is legal while busy. Its reply 03 has bits 1 and 0 set; test bit 0 for progress rather than treating WEL as a completion flag.', 'CSn,TX,RX,WEL,BUSY'),
        (13, 'Observe ready', 'The write finishes between the polls. The second 05 returns 00: BUSY and WEL have cleared. The controller may read the array now, but it has not yet compared either byte.', 'tPP end,RX,WEL,BUSY,Checked'),
        (18, 'Compare two sequential bytes', 'Send 03 and the same 24-bit address under one selection. Eight more clocks return A5, then eight return 3C from 0012FF. Only now does Checked reach 2.', 'CSn,TX,RX,Pair,Checked')],
       ('What should advance the controller from polling to array readback?',
        [('The last bit of 3C', 'The following deselection only starts the self-timed work.'),
         ('SR1 bit 0 reads zero', 'The second status reply reports ready. The data comparison is still ahead.'),
         ('WEL becomes one', 'That permits a program before any data has been sent.')], 1),
       ('Assume 001300 is also erased (FF) and writable. How would you extend the write by one byte at 001300?', 'Finish and poll this page, then issue a fresh 06 and a new 02 at 001300 for that byte. A third byte in the original command would wrap to 001200, not cross into the next page. Poll again before verifying.'),
       page_program, ('RX', 16, '3D'), timing='One SPI field or CSn-high gap per position. Sample on SCK rises; state shown after the field or gap.')


def quad_output(t):
    memory = {0x0012FE: 0xA5, 0x0012FF: 0x3C}
    clocks = address = address_bytes = count = 0
    wait = None
    half = None
    closed = False
    for i, (cs, tx) in enumerate(zip(t['CSn'], t['Host IO0'])):
        assert not closed
        nibble = byte = '_'
        if cs == '1':
            assert tx == '_' and wait == 0 and half is None and count == len(memory)
            phase, driver, closed = 'End', 'None', True
        elif clocks == 0:
            assert int(tx, 16) == 0x6B
            phase, driver = 'Opcode', 'Host'
            clocks += 8
        elif address_bytes < 3:
            assert len(tx) == 2
            address = (address << 8) | int(tx, 16)
            phase, driver = 'Address', 'Host'
            address_bytes += 1
            clocks += 8
            if address_bytes == 3:
                assert address in memory
                wait = 8
        else:
            assert tx == '_'
            clocks += 1
            if wait:
                phase, driver = 'Dummy', 'None'
                wait -= 1
            else:
                phase, driver = 'Data', 'Flash'
                assert address in memory
                shift = 4 if half is None else 0
                pins = (memory[address] >> shift) & 15
                nibble = f'{pins:04b}'
                if half is None:
                    half = pins
                else:
                    byte = f'{(half << 4) | pins:02X}'
                    half = None
                    address += 1
                    count += 1
        assert t['Rise'][i] == ('_' if closed else str(clocks))
        assert t['Phase'][i] == phase and t['Driver'][i] == driver
        assert t['Wait'][i] == ('_' if wait is None or phase in ('Data', 'End') else str(wait))
        assert t['IO3:0'][i] == nibble and t['Byte'][i] == byte
    assert closed and clocks == 8 + 24 + 8 + 2 * count


lesson('serial/qspi-read', 381, 'QSPI 1-1-4: locate the first valid nibble',
       'Count eight dummy clocks after the serial address and reassemble two quad-output bytes.',
       'QSPI quad SPI 6Bh fast read quad output dummy turnaround SDR QE IO3 IO0 W25Q128JV',
       'Winbond W25Q128JV-DTR, SPI mode 0, SDR, QE already set. Address 0012FE holds A5 and 0012FF holds 3C. The controller releases all four pins during dummy clocks. No mode byte, QPI or double-edge transfers. x marks an inapplicable field.',
       ('Winbond W25Q128JV-DTR Rev. C · §8.2.10, Fast Read Quad Output (6Bh), Fig. 20', WINBOND + '#page=42'),
       [('CSn',      '0 . . . . . . . . . . . . . . . 1', 'One active-low selection spans the complete command, wait and response.'),
        ('Rise',     '8 16 24 32 33 34 35 36 37 38 39 40 41 42 43 44 _', 'One-based index of the last SCK rising sample in each group. Figure 20 instead starts numbering at zero.'),
        ('Phase',    'Opcode Address . . Dummy . . . . . . . Data . . . End', 'Decoded protocol interval. The three address groups each carry eight bits.'),
        ('Host IO0', '6B 00 12 FE _ _ _ _ _ _ _ _ _ _ _ _ _', 'Hex byte sent serially on IO0, high bit first. The controller does not drive IO1–IO3.'),
        ('Driver',   'Host . . . None . . . . . . . Flash . . . None', 'Data-pin driver at the indicated sample: host on one pin, flash on four or both released.'),
        ('Wait',     '_ _ _ 8 7 6 5 4 3 2 1 0 _ _ _ _ _', 'Dummy periods still due after this sample. Loading eight is not the first decrement.'),
        ('IO3:0',    '_ _ _ _ _ _ _ _ _ _ _ _ 1010 0101 0011 1100 _', 'Valid return bits in binary, IO3 at left. The first group carries D7 through D4; the next carries D3 through D0.'),
        ('Byte',     '_ _ _ _ _ _ _ _ _ _ _ _ _ A5 _ 3C _', 'Hex byte produced by the receive shifter on each second data sample.')],
       [(4, 'Send the prefix on one lane', '6B consumes eight rises, then 00 12 FE consumes 24 more. The two leading ones in 1-1-4 mean single-lane instruction and address. Load eight dummy periods at rise 32.', 'CSn,Host IO0,Rise,Wait'),
        (12, 'Let go of IO0', 'Rises 33 through 40 consume exactly eight dummy periods. Neither side drives at these samples. The flash launches the first nibble on the fall after rise 40; zero remaining does not turn rise 40 into data.', 'Driver,Phase,Rise,Wait'),
        (14, 'Join the upper and lower nibbles', 'At rise 41, IO3 through IO0 carry 1010, the upper half of A5. Shift that group left four places and append 0101 at rise 42. There is only one sample per SCK period.', 'Rise,Driver,IO3:0,Byte'),
        (17, 'Read the next address continuously', 'With CSn still low, rises 43 and 44 deliver 0011 and 1100 from 0012FF. The result is 3C. No second opcode or wait is needed before this byte.', 'CSn,Rise,IO3:0,Byte')],
       ('By the end of rise 43, which complete bytes has the receive shifter assembled in this read?',
        [('Two bytes', 'The low half of 3C is not sampled until rise 44.'),
         ('No complete byte', 'Rises 41 and 42 already supplied eight bits.'),
         ('A5 only', 'The shifter also holds 0011, but that is just the upper half of the next byte.')], 2),
       ('How long would five bytes take at 25 MHz, excluding select margins?', 'The prefix and wait cost 8 + 24 + 8 = 40 periods. Five bytes take ten more quad periods. At 40 ns per period, 50 periods take 2 µs.'),
       quad_output, ('Wait', 10, '0'), timing='First four positions group eight SCK rises each; then one rise per position until deselection. Values are post-sample.')


I2C_TIMING = 'A byte groups eight SCL highs, a response one. S/Sr/P are conditions, not data clocks. State follows each event.'


def bus_event(t, i, total, field, owner, value):
    # Only byte and ACK/NACK slots count. Conditions occur while SCL is high.
    condition = field in ('S', 'Sr', 'P')
    if not condition:
        total += 1 if field.startswith('ACK') or field == 'NACK' else 8
    assert t['SCL #'][i] == ('_' if condition else str(total))
    assert t['Field'][i] == field and t['SDA by'][i] == owner
    assert t['SDA'][i] == value
    return total


def register_write(t):
    regs = {0x03: 0}
    pointer = None
    selected = False
    state = 'idle'
    clocks = acks = 0
    for i, action in enumerate(t['Ctrl']):
        owner = 'C'
        if state == 'idle':
            assert action == 'START'
            field, value, state = 'S', '1>0', 'Addr/W'
        elif state in ('Addr/W', 'Pointer', 'Data'):
            assert len(action) == 2
            data = int(action, 16)
            if state == 'Addr/W':
                accept = (data >> 1) == 0x52 and (data & 1) == 0
            elif state == 'Pointer':
                accept = selected and data in regs
            else:
                accept = selected and pointer in regs
            field, value, buffered, state = state, f'{data:02X}', state, 'reply'
        elif state == 'reply':
            assert action == 'Release' and accept
            field, value, owner = 'ACK', '0', 'T'
            acks += 1
            if buffered == 'Addr/W':
                selected, state = True, 'Pointer'
            elif buffered == 'Pointer':
                pointer, state = data, 'Data'
            else:
                regs[pointer] = data
                state = 'stop'
        else:
            assert state == 'stop' and action == 'STOP'
            field, value, selected, state = 'P', '0>1', False, 'done'
        clocks = bus_event(t, i, clocks, field, owner, value)
        assert int(t['Selected'][i]) == selected
        assert t['Ptr'][i] == ('_' if pointer is None else f'{pointer:02X}')
        assert t['Reg 03'][i] == f'{regs[3]:02X}'
    assert state == 'done' and acks == 3 and clocks == acks * 9 and pointer == 3


lesson('serial/i2c-write', 392, 'I²C register write: three bytes, three ACKs',
       'Write 7C to register 03 at seven-bit address 52 and track when the target accepts each field.',
       'I2C I²C write address 0x52 pointer register ACK ninth clock STOP SDA SCL open drain',
       'One controller C and a ready target T at 0x52, with pull-ups and no stretching. This target latches a pointer on the second ACK and writes on the third, retaining the pointer after STOP. Register 03 starts at 00. These register semantics are device choices. Bytes are hex; x means not applicable.',
       ('NXP UM10204 Rev. 7.0 · §§3.1.4–6, 3.1.10, Figs. 9–11 (controller writes)', NXP + '#page=13'),
       [('Ctrl',     'START A4 Release 03 Release 7C Release STOP', 'Controller operation. Release lets the target answer; transmitting a one also means releasing SDA.'),
        ('Field',    'S Addr/W ACK Pointer ACK Data ACK P', 'Decoded role. S and P mark START and STOP; only the first byte includes a direction bit.'),
        ('SCL #',    '_ 8 9 17 18 26 27 _', 'Cumulative data and response clocks supplied by C, ending at the indicated high phase.'),
        ('SDA by',   'C . T C T C T C', 'Participant responsible for SDA. The transmitter gives the ninth slot to the receiver.'),
        ('SDA',      '1>0 A4 0 03 0 7C 0 0>1', 'Resolved SDA: transition with SCL high, MSB-first byte, or one sampled response bit.'),
        ('Selected', '0 . 1 . . . . 0', 'Address accepted for this transfer; STOP ends selection, not register retention.'),
        ('Ptr',      '_ _ _ _ 03 . . .', 'Latched register index. Before its ACK no index has been accepted.'),
        ('Reg 03',   '00 . . . . . 7C .', 'Modeled contents of register 03, distinct from the pointer and the live bus.')],
       [(3, 'Pack the seven-bit address', 'C pulls SDA low while SCL is high, then sends (0x52 << 1) | 0 = 0xA4. For clock 9 C releases SDA. T recognizes its write address and holds SDA low for ACK.', 'Ctrl,SCL #,SDA by,SDA,Selected'),
        (5, 'Choose a register', 'Clocks 10–17 carry 03. At clock 18 T acknowledges and stores that index. Reg 03 still reads 00: the pointer byte selects a destination, not a value.', 'SCL #,SDA,Ptr,Reg 03'),
        (7, 'Accept the payload', 'C continues in the same direction without a repeated START. T takes 7C on clocks 19–26 and acknowledges on 27. In this target that ACK commits the register write.', 'Ctrl,Field,SCL #,SDA by,Reg 03'),
        (8, 'End without another byte', 'C takes SDA low during the low phase after ACK, lets SCL rise, then releases SDA to form STOP. The target is deselected; 7C remains stored.', 'Ctrl,SDA by,SDA,Selected,Reg 03')],
       ('At the end of clock 18, what state has the target accepted?',
        [('Ptr = 03, register = 00', 'Only the destination index has arrived. The payload will follow.'),
         ('Ptr = 03, register = 03', 'The second byte is an index, not the register contents.'),
         ('Ptr = 03, register = 7C', 'The payload is accepted nine clocks later.')], 0),
       ('A different target auto-increments after each write. How many clocks to store 7C at 03 and 81 at 04 in one burst?', 'Send A4, 03, 7C and 81 with a target ACK after each byte. Four groups of nine take 36 clocks. The target advances to 04 internally, so no second pointer is sent.'),
       register_write, ('Reg 03', 5, '7C'), timing=I2C_TIMING)


def clear_bus(t):
    # The old read has just reached the address ACK. Each negative-going
    # pulse lets the target prepare another bit before its rising sample.
    tx = 0x00
    target_low = True
    pulses = 0
    state = 'old_ack'
    last_scl, last_sda = 1, 0
    for i, (clock, pull) in enumerate(zip(t['SCL'], t['C low'])):
        c_low = int(pull)
        scl = 1 if clock == 'N' else int(clock)
        if state == 'old_ack':
            assert clock == '1' and not c_low
            field, state = 'ACK', 'bits'
        elif state == 'bits':
            assert clock == 'N' and not c_low and last_scl == 1
            bit = 7 - pulses
            target_low = not ((tx >> bit) & 1)
            field = f'D{bit}'
            pulses += 1
            if pulses == 8:
                state = 'hold'
        elif state == 'hold':
            assert clock == '0' and not c_low
            field, state = 'Hold', 'release'
        elif state == 'release':
            assert clock == '0' and not c_low
            target_low = False
            field, state = 'Rel', 'response'
        elif state == 'response':
            assert clock == '1' and not c_low and last_scl == 0
            pulses += 1
            assert pulses <= 9 and not target_low
            field, state = 'NACK', 'lower'
        elif state == 'lower':
            assert clock == '0' and not c_low
            field, state = 'Low', 'prime'
        elif state == 'prime':
            assert clock == '0' and c_low
            field, state = 'Set0', 'lift'
        elif state == 'lift':
            assert clock == '1' and c_low and not last_scl
            field, state = 'High', 'stop'
        elif state == 'stop':
            assert clock == '1' and last_scl and not last_sda and not c_low
            field, state = 'STOP', 'gap'
        else:
            assert state == 'gap' and clock == '1' and not c_low
            field, state = 'Free', 'done'
        sda = int(not (c_low or target_low))
        if last_scl and clock == '1' and last_sda != sda:
            assert field == 'STOP' and sda == 1
        assert int(t['T low'][i]) == target_low and int(t['SDA'][i]) == sda
        assert t['Phase'][i] == field and int(t['Pulses'][i]) == pulses
        assert int(t['Bus free'][i]) == (state == 'done' and scl and sda)
        last_scl, last_sda = scl, sda
    assert state == 'done' and pulses == 9 and last_sda and last_scl


lesson('serial/i2c-recovery', 398, 'I²C bus clear: release SDA and form STOP',
       'Follow a stranded read through eight zero bits, a released ninth clock and a deliberate STOP.',
       'I2C I²C recovery stuck SDA bus clear nine clocks open drain SCL NACK STOP tBUF',
       'One controller lost its place with SCL high during a read-address ACK. The target is about to send 00. SCL is free to move, pull-ups work, and no other controller or stretching is present. This successful case observes release on the ninth rise; bus clear cannot guarantee release.',
       ('NXP UM10204 Rev. 7.0 · §3.1.16 Bus clear; §§3.1.1, 3.1.4–6 on lines, STOP and NACK', NXP + '#page=19'),
       [('SCL',      '1 N N N N N N N N 0 . 1 0 . 1 . .', 'Resolved clock. Each full pulse starts with a falling edge and rises halfway through its column. Later levels show separate setup steps.'),
        ('C low',    '0 . . . . . . . . . . . . 1 . 0 .', 'Controller SDA pull-down enable. Zero disconnects the driver; it never sources a high.'),
        ('T low',    '1 . . . . . . . . . 0 . . . . . .', 'Target SDA pull-down enable. It sinks the old address ACK and all eight zero bits, then releases for the response.'),
        ('SDA',      '0 . . . . . . . . . 1 . . 0 . 1 .', 'Resolved data. The pull-up can raise SDA only when both enables are zero.'),
        ('Pulses',   '0 1 2 3 4 5 6 7 8 . . 9 . . . . .', 'Completed recovery rises only. Setting up STOP is outside the pulse budget.'),
        ('Phase',    'ACK D7 D6 D5 D4 D3 D2 D1 D0 Hold Rel NACK Low Set0 High STOP Free', 'Old ACK, target bits, low-phase hold and release, sampled NACK, STOP setup and bus-free interval.'),
        ('Bus free', '0 . . . . . . . . . . . . . . . 1', 'Local permission to start again, only after STOP and the required bus-free time tBUF.')],
       [(1, 'Identify the low driver', 'The old address ACK has SCL high and SDA low. C is already releasing SDA. T is sinking it, so releasing the controller pin again cannot clear the bus.', 'SCL,C low,T low,SDA'),
        (9, 'Let the transmitter finish', 'Each falling edge lets T set up its next data bit. All eight bits of 00 are low, so SDA stays low through rise 8 even though the target is advancing. C never drives a one.', 'SCL,T low,SDA,Pulses,Phase'),
        (12, 'Sample the released ninth bit', 'After the fall following D0, T releases SDA while SCL is low. C also releases, so rise 9 samples a NACK and T stops transmitting. The earlier SDA rise was not STOP because SCL was low. End recovery pulsing here.', 'SCL,C low,T low,SDA,Pulses'),
        (15, 'Prepare a real STOP', 'Lower SCL before C pulls SDA down, then let SCL return high with SDA still low. This rise sets up STOP; it is not a tenth recovery pulse. Pulling SDA down while SCL was already high would signal START.', 'SCL,C low,SDA,Pulses'),
        (17, 'Release and wait', 'C releases SDA while SCL remains high. That low-to-high SDA transition is STOP. Both lines then stay high for tBUF before the controller marks the bus free.', 'SCL,C low,SDA,Phase,Bus free')],
       ('If SDA is still low at the ninth recovery rise with C released, what can the controller conclude?',
        [('The bus is free', 'Nine clocks are a recovery budget, not proof that the shared line rose.'),
         ('Bus clear failed', 'Report the stuck line. A STOP cannot be observed while a device holds SDA low; reset or power recovery is a separate system policy.'),
         ('A NACK was sampled', 'A NACK requires SDA high during that ninth high phase.')], 1),
       ('Why are there ten rising SCL edges after the old ACK but only nine recovery pulses?', 'Eight sample data and one samples the released response. The last rise occurs with C deliberately holding SDA low to prepare STOP. The following SDA rise, not another clock, terminates the transfer.'),
       clear_bus, ('SDA', 10, '0'), unit='step', timing='Eight full pulses sample on their rises; surrounding steps show ordered levels, not equal delays. Final step includes tBUF.')


def ten_bit_read(t):
    devices = {'A': (0x2AB, 0xD2), 'B': (0x2AC, 0x47)}
    matched = set()
    state = 'idle'
    clocks = acks = 0
    rx = None
    reading = False
    for i, action in enumerate(t['Ctrl']):
        owner = 'C'
        if state == 'idle':
            assert action == 'START'
            field, value, state = 'S', '1>0', 'High/W'
        elif state in ('High/W', 'Low', 'High/R'):
            assert len(action) == 2
            data = int(action, 16)
            if state == 'Low':
                responders = {k for k in matched if devices[k][0] & 255 == data}
            else:
                read = state == 'High/R'
                assert data >> 3 == 0b11110 and (data & 1) == read
                pool = matched if read else set(devices)
                responders = {k for k in pool if devices[k][0] >> 8 == (data >> 1) & 3}
            field, value, buffered, state = state, f'{data:02X}', state, 'reply'
        elif state == 'reply':
            assert action == 'Release' and responders
            matched = responders
            acks += 1
            owner = '+'.join(sorted(matched))
            field, value = f'ACK{acks}', '0'
            if buffered == 'High/W':
                state = 'Low'
            elif buffered == 'Low':
                assert len(matched) == 1
                state = 'restart'
            else:
                assert len(matched) == 1
                state, reading = 'data', True
        elif state == 'restart':
            assert action == 'Sr' and matched
            field, value, state = 'Sr', '1>0', 'High/R'
        elif state == 'data':
            assert action == 'Receive' and reading
            owner, = matched
            rx = devices[owner][1]
            field, value, state = 'Data', f'{rx:02X}', 'last'
        elif state == 'last':
            assert action == 'NACK' and reading
            owner, field, value, state, reading = 'None', 'NACK', '1', 'stop', False
        else:
            assert state == 'stop' and action == 'STOP'
            matched = set()
            field, value, state = 'P', '0>1', 'done'
        clocks = bus_event(t, i, clocks, field, owner, value)
        assert t['Match'][i] == ('+'.join(sorted(matched)) or '_')
        assert int(t['Read'][i]) == reading
        assert t['RX'][i] == ('_' if rx is None else f'{rx:02X}')
    assert state == 'done' and not matched and acks == 3 and clocks == 9 * (acks + 1)
    assert rx == devices['A'][1]


lesson('serial/i2c-ten-bit', 400, 'I²C ten-bit read: narrow two address matches to one',
       'Decode F4 AB, preserve the selected target across Sr and hand SDA to that target after F5.',
       'I2C I²C 10-bit ten bit address 0x2AB 11110 repeated START Sr ACK NACK target selection',
       'Two ready ten-bit targets share a prefix: A at 0x2AB returns D2 and B at 0x2AC would return 47. One controller C, open-drain SDA, no stretching or arbitration. This is an address sequence, not a register pointer write. Bytes are hex; x means no applicable value.',
       ('NXP UM10204 Rev. 7.0 · §3.1.11, Fig. 15 (ten-bit read); §3.1.6 ACK/NACK', NXP + '#page=15'),
       [('Ctrl',   'START F4 Release AB Release Sr F5 Release Receive NACK STOP', 'Controller actions. Release opens a response slot; Receive releases SDA for eight clocks. NACK leaves SDA released for one more.'),
        ('Field',  'S High/W ACK1 Low ACK2 Sr High/R ACK3 Data NACK P', 'Header with write bit, low address byte, repeated START and header with read bit. ACK numbers count address responses.'),
        ('SCL #',  '_ 8 9 17 18 _ 26 27 35 36 _', 'Cumulative byte and response clocks generated by C. Sr does not reset this count.'),
        ('SDA by', 'C . A+B C A C . A . None C', 'Sender of a byte or condition, or target pulling low for ACK. A+B means both sink; None means both sides release for NACK.'),
        ('SDA',    '1>0 F4 0 AB 0 1>0 F5 0 D2 1 0>1', 'Resolved SDA as an MSB-first byte, a single response bit, or a transition with SCL high.'),
        ('Match',  '_ _ A+B . A . . . . . _', 'Address candidates saved after each ACK. A complete match is remembered across Sr until this transfer ends.'),
        ('Read',   '0 . . . . . . 1 . 0 .', 'Target data-transmit phase, from the read-header ACK through the byte, ending at the controller NACK.'),
        ('RX',     '_ _ _ _ _ _ _ _ D2 . .', 'Last complete data byte captured by C. Neither address byte enters this latch.')],
       [(3, 'Match the upper two bits', 'For 0x2AB the high pair is binary 10. Append it to 11110 and add a zero direction bit: 11110 10 0 = F4. Both A and B match and can pull down together on clock 9. One low level cannot count responders.', 'Ctrl,SCL #,SDA by,SDA,Match'),
        (5, 'Resolve the lower eight bits', 'AB is the remainder of the address, not payload. B expects AC, so only A acknowledges on clock 18. No register index has been sent.', 'Field,SCL #,SDA by,Match'),
        (8, 'Keep the match and turn around', 'Sr starts another header without STOP. A remembers the complete match. C repeats the high prefix with R/W = 1, giving F5. Only A acknowledges on clock 27; AB is not repeated.', 'Ctrl,Field,SDA by,Match,Read'),
        (11, 'Take a single byte', 'A supplies D2 on clocks 28–35. For clock 36 A releases and C deliberately leaves SDA high for NACK. C then sets up a low and releases SDA with SCL high for STOP, clearing selection but retaining RX.', 'Ctrl,SCL #,SDA by,SDA,Read,RX')],
       ('Who can pull SDA low for ACK3 after F5?',
        [('Both A and B', 'Both matched F4, but B did not match the second byte AB.'),
         ('Controller C', 'C sent the header and must release SDA for the addressed receiver.'),
         ('Only A', 'The saved full match qualifies A to answer the read header.')], 2),
       ('For a two-byte read from 0x155, what address bytes and response clocks would you expect?', 'The high pair is 01: send F2, 55, then Sr and F3. The target ACKs on clocks 9, 18 and 27. C ACKs the first data byte on 36, NACKs the second on 45, then sends STOP.'),
       ten_bit_read, ('SDA by', 7, 'A+B'), timing=I2C_TIMING)
