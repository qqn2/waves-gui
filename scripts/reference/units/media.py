from kit import lesson


# A raster generator, not a stream receiver. Load selects the first displayed slot.
def raster(t):
    active, front, pulse, back = 4, 1, 2, 1
    sync_start = active + front
    sync_end = sync_start + pulse
    period = sync_end + back
    x = row = None
    pixels = pulses = 0
    for i, edge in enumerate(t['PCLK']):
        assert edge == 'P' and t['Load'][i] in ('0', '1')
        if t['Load'][i] == '1':
            assert x is None
            x = row = 0
        else:
            assert x is not None
            x += 1
            if x == period:
                x = 0
                row += 1
        de = x < active
        hs = sync_start <= x < sync_end
        phase = 'Active' if de else 'Front' if x < sync_start else 'Sync' if hs else 'Back'
        assert t['X'][i] == str(x) and t['Row'][i] == str(row)
        assert t['Phase'][i] == phase
        assert t['DE'][i] == str(int(de)) and t['HSYNC'][i] == str(int(hs))
        assert t['Pixel #'][i] == (str(row * active + x) if de else '_')
        pixels += int(de)
        pulses += int(x == sync_start)
    assert row == 1 and x == period - 1 and pixels == 2 * active and pulses == 2


lesson('media/line', 641, 'Display timing: fit HSYNC between the porches',
       'Count eight pixel clocks per line even though only four carry visible pixels. Find the next row without using HSYNC as a pixel enable.',
       'raster horizontal blanking display enable DE HSYNC pixel clock front back porch line counter',
       'Two visible rows of a miniature raster, not a standard display mode. Load initializes the counters. Each row has four active clocks, one front porch, two active-high sync clocks and one back porch. No vertical blanking or stalls.',
       ('Project F · FPGA Graphics · Display Timings (blanking order and totals)',
        'https://projectf.io/posts/fpga-graphics/#display-timings'),
       [('PCLK', 'P P P P P P P P P P P P P P P P', 'Pixel clock. It continues throughout blanking.'),
        ('Load', '1 0 . . . . . . . . . . . . . .', 'Synchronous input that selects row 0, X = 0 on the first edge.'),
        ('X', '0 1 2 3 4 5 6 7 0 1 2 3 4 5 6 7', 'Horizontal counter in pixel clocks, including blanking.'),
        ('Row', '=0 . . . . . . . 1 . . . . . . .', 'Visible row counter. It advances when X wraps.'),
        ('Phase', 'Active . . . Front Sync . Back Active . . . Front Sync . Back', 'Timing region decoded from X; an annotation, not a display pin.'),
        ('DE', '1 . . . 0 . . . 1 . . . 0 . . .', 'Data enable: high only for a visible sample.'),
        ('HSYNC', '0 . . . . 1 . 0 . . . . . 1 . 0', 'Horizontal sync pulse, positive polarity in this example.'),
        ('Pixel #', '0 1 2 3 _ _ _ _ 4 5 6 7 _ _ _ _', 'Zero-based index in a tightly packed image. An x means no visible sample, not a specified color.')],
       [(4, 'Emit four pixels', 'Load selects the first slot, not an extra setup clock. With X from 0 through 3, DE is high and the visible pixel index is 4 × Row + X.', 'PCLK,Load,X,DE,Pixel #'),
        (5, 'Start blanking before sync', 'At X = 4, DE falls but HSYNC stays low. This front porch consumes one pixel clock without consuming another image sample.', 'X,Phase,DE,HSYNC,Pixel #'),
        (7, 'Use an exclusive end count', 'Sync starts at 4 + 1 = 5 and ends before 5 + 2 = 7. Only X = 5 and 6 assert HSYNC. Both slots are blank.', 'X,Phase,HSYNC,DE'),
        (9, 'Finish the back porch before wrapping', 'At X = 7, HSYNC falls but DE is still low. The following edge wraps X to 0, advances Row to 1 and presents pixel 4.', 'X,Row,HSYNC,DE,Pixel #'),
        (16, 'Measure the period between matching edges', 'The next sync pulse starts at column 13, eight clocks after column 5. Four active slots plus four blank slots set the line period; the pulse alone occupies only two.', 'PCLK,X,Phase,HSYNC')],
       ('If only the front porch grows to two clocks, where does HSYNC rise and how long is a line?',
        [('X = 5; 9 clocks', 'The total grows, but the extra clock comes before sync, so the rising edge must move too.'),
         ('X = 6; 8 clocks', 'Keeping eight clocks would require shortening a different region by one clock.'),
         ('X = 6; 9 clocks', 'Four active plus two front-porch clocks place sync at 6. Add two sync clocks and one back porch for nine.')], 2),
       ('At 8 MHz, how long is the original line? If the active width grows to six with the same blanking, what pixel clock preserves that duration?',
        'Eight clocks at 8 MHz take 1 microsecond. The wider line needs 6 + 1 + 2 + 1 = 10 clocks in that same microsecond, so use 10 MHz.'),
       raster, ('HSYNC', 7, '1'), unit='cycle',
       timing='Sample Load at each left rising edge of PCLK. Counters and outputs show the pixel interval immediately after that edge.')


# Tap B is a register fed from the simulated A, never from its observed waveform.
def shutter(t):
    start = None
    held = None
    counts = [0, 0, 0]
    for tick, edge in enumerate(t['Tick']):
        assert edge == 'P' and t['Trigger'][tick] in ('0', '1')
        if t['Trigger'][tick] == '1':
            assert start is None
            start = tick
        left = 0 if start is None else max(0, start + 5 - tick)
        assert t['Integrate'][tick] == str(int(left > 0))
        assert t['Exp left'][tick] == str(left)
        counts[0] += int(left > 0)
        offset = -1 if start is None else tick - (start + 5 + 2)
        current = offset if 0 <= offset < 3 else None
        for j, (name, word) in enumerate((('A', current), ('B', held)), 1):
            assert t['FV ' + name][tick] == str(int(word is not None))
            assert t['Word ' + name][tick] == ('_' if word is None else f'D{word}')
            if word is not None:
                assert left == 0 and word == counts[j]
                counts[j] += 1
        held = current
    assert counts == [5, 3, 3] and held is None and tick >= start + 5 + 2 + 3 + 1


lesson('media/exposure', 645, 'Global shutter: separate exposure from frame valid',
       'Locate the five integration ticks, then follow the same three readout words through two receiver taps with different delays.',
       'camera image sensor global shutter trigger exposure integration readout latency frame valid FV pipeline',
       'One initially idle global-shutter capture; the trigger starts all pixels together. After five ticks the exposure is fixed. Tap A presents three consecutive words starting two ticks later. Tap B adds one register to both data and valid. These digital delays are example values, not a sensor specification.',
       ('Basler · Electronic Shutter Types · Global Shutter (common exposure and subsequent readout)',
        'https://docs.baslerweb.com/electronic-shutter-types#global-shutter'),
       [('Tick', 'P P P P P P P P P P P P P', 'Common timing grid for the trigger and both illustrative receiver taps.'),
        ('Trigger', '0 1 0 . . . . . . . . . .', 'One-tick request to start the timed exposure.'),
        ('Integrate', '0 1 . . . . 0 . . . . . .', 'Sensor model state: all pixels collect light while high.'),
        ('Exp left', '0 5 4 3 2 1 0 . . . . . .', 'Exposure intervals still to run, including the interval just started.'),
        ('FV A', '0 . . . . . . . 1 . . 0 .', 'Frame valid at receiver tap A. This tiny readout has no gaps.'),
        ('Word A', '_ _ _ _ _ _ _ _ D0 D1 D2 _ _', 'Word identity at A, not intensity. An x means no valid word.'),
        ('FV B', '0 . . . . . . . . 1 . . 0', 'Frame valid at B, delayed by one edge from A.'),
        ('Word B', '_ _ _ _ _ _ _ _ _ D0 D1 D2 _', 'Same word sequence after the extra register; x outside the valid window.')],
       [(2, 'Start the exposure at tick 1', 'The trigger loads five intervals. The first starts immediately at tick 1. Dropping the trigger on the next edge does not cancel the timer.', 'Tick,Trigger,Integrate,Exp left'),
        (6, 'Count the last lit interval once', 'At tick 5 the counter reads 1. The sensor still integrates from tick 5 up to tick 6, completing the fifth interval. Neither receiver has a word yet.', 'Integrate,Exp left,FV A,FV B'),
        (8, 'Freeze the image before it appears at A', 'At 1 + 5 = 6, integration ends for every pixel. Ticks 6 and 7 are output latency: the receiver sees no valid frame yet, but more light cannot change this exposure.', 'Integrate,Exp left,FV A,Word A'),
        (11, 'Delay data and valid together', 'A first qualifies D0 at 6 + 2 = 8. At tick 9, A has advanced to D1 while B presents D0 with its own valid high. These are two views of one capture.', 'FV A,Word A,FV B,Word B'),
        (13, 'Drain the extra register', 'At tick 11, A is idle but B still qualifies D2. B drops valid at 12. Both taps delivered three words from the same five-tick exposure.', 'Integrate,FV A,Word A,FV B,Word B')],
       ('If A’s output delay grows from two to four ticks, when does integration end and when does A first qualify D0?',
        [('End 6; D0 at 10', 'The trigger and exposure still give 1 + 5 = 6. Only the output moves, to 6 + 4 = 10.'),
         ('End 8; D0 at 10', 'This extends integration by two ticks. The changed delay is downstream of the exposure timer.'),
         ('End 6; D0 at 9', 'Tick 9 is the fourth waiting interval, not its end. Count four whole intervals from tick 6.')], 0),
       ('With the original delays, suppose B first qualifies D0 at tick 24 and each tick lasts 2 microseconds. When did the trigger arrive, and how long was the scene exposed?',
        'Subtract one register tick, two output-delay ticks and five integration ticks: 24 − 1 − 2 − 5 = 16. Exposure lasted 5 × 2 = 10 microseconds, ending at tick 21.'),
       shutter, ('FV B', 11, '0'), unit='cycle',
       timing='Each left rising edge samples Trigger. The levels and word labels apply immediately after that edge until the next tick.')


NXP = 'https://www.nxp.com/docs/en/application-note/AN5305.pdf'
BYTE_TIMING = ('One position consumes one decoded byte, not one clock. Read receiver state after that byte. PHY timing, lane striping and gaps are omitted.')


def octet(token):
    assert len(token) == 2 and all(c in '0123456789ABCDEF' for c in token)
    return int(token, 16)


def short_headers(t):
    slot = 0
    owner = frame = line = None
    accepted = 0
    for i, symbol in enumerate(t['Byte in']):
        event = '_'
        if slot == 0:
            di = octet(symbol)
            vc, dt = di >> 6, di & 0x3f
            assert vc == 2 and dt in (0x00, 0x02)
            data = None
            field = 'ID'
        elif slot == 1:
            low = octet(symbol)
            field = 'DataLo'
        elif slot == 2:
            data = low | (octet(symbol) << 8)
            field = 'DataHi'
        else:
            assert symbol == 'ECC' and data is not None
            field = 'ECC'
            if dt == 0:
                assert frame is None and line is None and data != 0
                owner, frame, event = vc, data, 'FS'
            else:
                assert owner == vc and frame is not None and line is None and data == 1
                line, event = data, 'LS'
            accepted += 1
        assert t['Field'][i] == field and t['VC'][i] == str(vc)
        assert t['DT'][i] == f'{dt:02X}' and t['Accept'][i] == event
        for lane, value in (('Data16', data), ('Frame #', frame), ('Line #', line)):
            assert t[lane][i] == ('_' if value is None else f'{value:04X}')
        slot = (slot + 1) % 4
    assert slot == 0 and accepted == 2 and frame is not None and line == 1


lesson('media/short-packet', 631, 'CSI-2 short packets: frame and line numbers, not lengths',
       'Decode a Frame Start followed by Line Start. Decide when each number takes effect and which byte starts the next packet.',
       'MIPI CSI-2 camera short packet FS LS Data ID DI DT short data ECC synchronization frame number line number',
       'Classic two-bit virtual channel (VC) profile, VC2, numbered frames and optional line markers enabled. No frame is open initially; the capture stops before the first image packet. Hex byte values are shown except ECC, a symbolic checked header byte. No error-correction calculation is modeled. An x marks an unavailable value or no event.',
       ('NXP AN5305 · §§2.2.2.2–3, pp. 6–7 · Short packets and Data ID', NXP + '#page=6'),
       [('Byte in', '80 23 01 ECC 82 01 00 ECC', 'Decoded bytes in arrival order. Each ECC token occupies one byte; its value is omitted.'),
        ('Field', 'ID DataLo DataHi ECC ID DataLo DataHi ECC', 'Receiver interpretation of this byte: Data ID, low and high short data, then header ECC.'),
        ('VC', '=2 . . . 2 . . .', 'Virtual channel from Data ID bits 7:6, latched for this header.'),
        ('DT', '00 . . . 02 . . .', 'Data type in hex from bits 5:0. 00 means Frame Start (FS); 02 means Line Start (LS).'),
        ('Data16', '_ _ 0123 . _ _ 0001 .', 'Assembled 16-bit short data in hex, shown only once both bytes have arrived.'),
        ('Accept', '_ _ _ FS _ _ _ LS', 'One receiver event when the checked header completes.'),
        ('Frame #', '_ _ _ 0123 . . . .', 'Accepted open frame number on VC2, in hex.'),
        ('Line #', '_ _ _ _ _ _ _ 0001', 'Accepted open line number within that frame, in hex.')],
       [(3, 'Use the type before interpreting the next two bytes', 'ID 0x80 has VC = 2 and DT = 0x00. This is Frame Start. Low byte 0x23 followed by high byte 0x01 gives frame 0x0123, not a request to collect 291 payload bytes.', 'Byte in,Field,VC,DT,Data16'),
        (4, 'Commit the frame on the fourth byte', 'Data16 was complete at position 2, but the receiver waits for header ECC at position 3 to accept FS. A short packet ends here: there is no payload and no CRC footer.', 'Byte in,Field,Accept,Frame #'),
        (7, 'Restart at a new Data ID', 'Position 4 is already the next header. ID 0x82 keeps VC2 but changes DT to 0x02. Its bytes 01 and 00 name line 1; the accepted frame number stays 0x0123.', 'Byte in,Field,VC,DT,Data16,Frame #'),
        (8, 'Open the first line', 'The second ECC completes LS. Eight packet bytes have opened one frame and its first line without delivering a single pixel. The next packet starts with its own ID.', 'Accept,Frame #,Line #,Byte in')],
       ('A Frame Start carries short-data bytes 05 then 02. What follows its checked ECC?',
        [('517 payload bytes', '0x0205 is 517, but FS uses that number as a frame label, not a word count.'),
         ('The next packet’s Data ID', 'The frame number is 0x0205. After byte four this packet has neither a payload nor a footer.'),
         ('Two CRC bytes', 'A payload CRC belongs to a long packet. ECC is the final byte of this short packet.')], 1),
       ('Move both markers to VC3 with the same frame and line numbers. What are the two Data IDs, and how many bytes do both headers occupy?',
        'VC3 contributes 3 << 6 = 0xC0. OR with DT 0x00 and 0x02 to get 0xC0 and 0xC2. Each header still takes four bytes, eight total. The changed IDs are covered by header ECC.'),
       short_headers, ('Accept', 2, 'FS'), timing=BYTE_TIMING)


# The receiver consumes a complete RAW10 group before exposing provisional pixels.
def raw10(t):
    state = 'ID'
    wc = remaining = pair = None
    group = []
    payload = packets = 0
    for i, symbol in enumerate(t['Byte in']):
        commit = False
        field = state
        if state == 'ID':
            di = octet(symbol)
            vc, dt = di >> 6, di & 0x3f
            assert vc == 0 and dt == 0x2b and packets == 0
            state = 'WClo'
        elif state == 'WClo':
            lo = octet(symbol)
            state = 'WChi'
        elif state == 'WChi':
            wc = lo | (octet(symbol) << 8)
            assert wc > 0 and wc % 5 == 0
            state = 'ECC'
        elif state == 'ECC':
            assert symbol == 'ECC'
            remaining, state = wc, 'Payload'
        elif state == 'Payload':
            assert remaining > 0
            field = 'High' + str(len(group)) if len(group) < 4 else 'Lows'
            group.append(octet(symbol))
            remaining -= 1
            payload += 1
            if len(group) == 5:
                samples = [(high << 2) | ((group[4] >> (2 * j)) & 3)
                           for j, high in enumerate(group[:4])]
                pair = [f'{a:03X}:{b:03X}' for a, b in zip(samples[::2], samples[1::2])]
                group.clear()
            if remaining == 0:
                assert not group
                state = 'Footer'
        elif state == 'Footer':
            assert symbol == 'CRC-A'
            state = 'Finish'
        else:
            assert state == 'Finish' and symbol == 'CRC-B'
            field = 'Footer'
            packets += 1
            commit, state = True, 'ID'
        assert t['Field'][i] == field and t['Format'][i] == {0x2b: 'RAW10'}[dt]
        assert t['WC'][i] == ('_' if wc is None else str(wc))
        assert t['Left'][i] == ('_' if remaining is None else str(remaining))
        for j, lane in enumerate(('P0:P1', 'P2:P3')):
            assert t[lane][i] == ('_' if pair is None else pair[j])
        assert t['Commit'][i] == str(int(commit))
    assert state == 'ID' and packets == 1 and payload == wc and payload * 8 == 4 * 10
    assert len(t['Byte in']) == 4 + payload + 2


lesson('media/long-packet', 632, 'CSI-2 long packet: four RAW10 pixels in five payload bytes',
       'Use the word count to find the footer, reconstruct four 10-bit pixels and distinguish payload completion from packet acceptance.',
       'MIPI CSI-2 RAW10 Bayer packing long packet WC byte count Data ID ECC CRC footer unpack',
       'One classic VC0 long packet within an open frame. Its unpadded line is one four-pixel RAW10 group. ECC and the two CRC tokens stand for checked bytes, not numerical check values. This receiver buffers the group until the footer passes; integrity algorithms and PHY framing are outside the model. An x means not yet available.',
       ('NXP AN5305 · §2.2.2.1, pp. 5–6 · Long packets, header and footer', NXP + '#page=5'),
       [('Byte in', '2B 05 00 ECC 10 20 30 40 E4 CRC-A CRC-B', 'Hex octets in order. ECC occupies one header byte; CRC-A and CRC-B occupy one footer byte each.'),
        ('Field', 'ID WClo WChi ECC High0 High1 High2 High3 Lows Footer .', 'Byte role decoded from the header and payload counter. HighN carries pixel N bits 9:2.'),
        ('Format', 'RAW10 . . . . . . . . . .', 'Format selected by the six low Data ID bits, DT 0x2B.'),
        ('WC', '_ _ 5 . . . . . . . .', 'Assembled 16-bit word count in decimal bytes, held for the packet.'),
        ('Left', '_ _ _ 5 4 3 2 1 0 . .', 'Payload bytes still to consume after this position. Loaded on header acceptance.'),
        ('P0:P1', '_ _ _ _ _ _ _ _ 040:081 . .', 'First two reconstructed samples in hex, held in the receiver buffer.'),
        ('P2:P3', '_ _ _ _ _ _ _ _ 0C2:103 . .', 'Last two reconstructed samples in hex, available with the first pair.'),
        ('Commit', '0 . . . . . . . . . 1', 'Receiver release event after both footer bytes, not a CSI-2 wire signal.')],
       [(4, 'Load a byte budget from the header', 'ID 0x2B selects VC0 and RAW10. WC bytes 05 then 00 give five bytes, exactly 4 × 10 bits divided by 8. The four header bytes, including ECC, do not spend that budget.', 'Byte in,Field,Format,WC,Left'),
        (8, 'Save four high bytes', 'Positions 4–7 carry bits 9:2 of pixels 0–3. After 0x40 the count is still 1. Four bytes have arrived, but each pixel still lacks two bits.', 'Byte in,Field,Left,P0:P1,P2:P3'),
        (9, 'Unpack the shared low bits', 'Read 0xE4 in two-bit fields from least to most significant: 0, 1, 2, 3. Pixel 1 is (0x20 << 2) + 1 = 0x081. Pixel 3 is (0x40 << 2) + 3 = 0x103. Left reaches zero here.', 'Byte in,Left,P0:P1,P2:P3'),
        (11, 'Keep the footer out of WC', 'The two CRC bytes do not decrement Left. Only the second completes the checked packet and releases the buffered group. Total packet length is 4 + 5 + 2 = 11 bytes.', 'Field,Left,Commit,P0:P1,P2:P3')],
       ('For eight RAW10 pixels in one unpadded long packet, what are WC and total packet size?',
        [('WC 8; total 14 bytes', 'Eight is the pixel count. Each group of four needs a fifth byte for its low bits.'),
         ('WC 16; total 16 bytes', 'Sixteen includes the header and footer. Neither belongs in WC.'),
         ('WC 10; total 16 bytes', 'Two groups use ten payload bytes. Add one four-byte header and one two-byte footer.')], 2),
       ('Keep the high bytes but replace the shared low byte with 0x1B. What do pixels 0 and 3 become, and does the footer move?',
        '0x1B gives low pairs 3, 2, 1, 0 in pixel order. P0 becomes 0x043 and P3 becomes 0x100. WC remains five, so the footer still starts at position 9. A transmitter would compute the CRC over the new payload.'),
       raw10, ('P2:P3', 8, '0C2:100'), timing=BYTE_TIMING,
       additional_refs=[('Linux V4L2 · 10-bit packed Bayer formats · RAW10 byte order',
                         'https://docs.kernel.org/userspace-api/media/v4l/pixfmt-srggb10p.html')])


def demux(t):
    frames = [None, None]
    lines = [0, 0]
    closed = set()
    writes = set()
    packet_bytes = 0
    for i, token in enumerate(t['Data ID']):
        di = octet(token)
        vc, dt = di >> 6, di & 0x3f
        assert vc in (0, 1) and dt in (0, 1, 0x2a)
        n = int(t['Field16'][i])
        assert 0 <= n <= 0xffff
        addr = None
        packet_bytes += 4
        if dt == 0:
            assert frames[vc] is None and vc not in closed and n != 0
            frames[vc], lines[vc] = n, 0
            kind = 'FS'
        elif dt == 1:
            assert frames[vc] == n and lines[vc] == 2
            frames[vc] = None
            closed.add(vc)
            kind = 'FE'
        else:
            assert frames[vc] is not None and n == 4 and lines[vc] < 2
            addr = (vc + 1) * 0x1000 + n * lines[vc]
            assert addr not in writes
            writes.add(addr)
            lines[vc] += 1
            packet_bytes += n + 2
            kind = 'RAW8'
        assert t['VC'][i] == str(vc) and t['DT'][i] == f'{dt:02X}/{kind}'
        assert t['Write'][i] == ('_' if addr is None else f'{addr:04X}')
        for k in range(2):
            assert t[f'Frame {k}'][i] == ('_' if frames[k] is None else str(frames[k]))
            assert t[f'Lines {k}'][i] == str(lines[k])
    assert closed == {0, 1} and all(v is None for v in frames)
    assert len(writes) == 4 and packet_bytes == 4 * 4 + len(writes) * (4 + 4 + 2)


lesson('media/virtual-channel', 635, 'CSI-2 virtual channels: close one frame while another runs',
       'Route interleaved RAW8 lines by virtual channel. Keep the second frame’s write offset when the first frame ends.',
       'MIPI CSI-2 virtual channel VC demultiplexer frame start end FS FE Data ID interleaving RAW8 DMA line address',
       'Classic Data ID: two VC bits and six data-type bits. Two initially idle streams each send two four-byte RAW8 lines, one checked long packet per line, without optional line markers. VC0 and VC1 buffers start at 0x1000 and 0x2000 with four-byte stride. The trace omits payload values, integrity bytes and PHY timing. An x means no open frame or no write.',
       ('NXP AN5305 · §§2.2.2.3–5, pp. 6–7 · Data ID, virtual channels and interleaving', NXP + '#page=6'),
       [('Data ID', '00 40 2A 6A 2A 01 6A 41', 'Input header byte in hex. Bits 7:6 select a channel; bits 5:0 select the packet type.'),
        ('Field16', '17 29 4 4 4 17 4 29', 'Second header field in decimal: frame number for FS or FE, payload byte count for RAW8.'),
        ('VC', '=0 1 0 1 0 0 1 1', 'Decoded virtual channel of the current packet, not a physical lane.'),
        ('DT', '00/FS 00/FS 2A/RAW8 2A/RAW8 2A/RAW8 01/FE 2A/RAW8 01/FE', 'Hex data type and meaning: Frame Start, eight-bit raw image data or Frame End.'),
        ('Frame 0', '17 . . . . _ _ _', 'Open frame number in the VC0 receiver context, decimal.'),
        ('Frame 1', '_ 29 . . . . . _', 'Open frame number in the separate VC1 context, decimal.'),
        ('Lines 0', '=0 . 1 . 2 . . .', 'Completed VC0 lines. Retained after FE until the next FS on this channel.'),
        ('Lines 1', '=0 . . 1 . . 2 .', 'Completed VC1 lines, independent of packets for VC0.'),
        ('Write', '_ _ 1000 2000 1004 _ 2004 _', 'Hex destination of this packet’s first payload byte. A local receiver action, not a transmitted address.')],
       [(2, 'Open two frame contexts', 'IDs 0x00 and 0x40 both have DT 0x00. Their top two bits differ, so the second FS opens frame 29 on VC1 without replacing frame 17 on VC0.', 'Data ID,Field16,VC,DT,Frame 0,Frame 1'),
        (4, 'Send each first line to its own base', 'Masking 0x2A and 0x6A with 0x3F gives the same RAW8 type. Field16 now means WC = 4, not frame 4. Each channel writes its own first four bytes and advances just its own count.', 'Data ID,Field16,DT,Lines 0,Lines 1,Write'),
        (6, 'Close only VC0', 'The next VC0 line starts at 0x1000 + 4 = 0x1004. ID 0x01 then ends frame 17. The receiver clears Frame 0, but VC1 still has frame 29 open with one completed line.', 'VC,DT,Frame 0,Frame 1,Lines 0,Lines 1,Write'),
        (8, 'Resume VC1 at its saved offset', 'ID 0x6A writes the second VC1 line at 0x2004. Only ID 0x41 with frame number 29 closes VC1. Both counts now show two completed lines, with neither frame open.', 'Data ID,Field16,Frame 1,Lines 1,Write')],
       ('If the VC1 packet at position 6 arrives just before VC0’s Frame End instead, where does it write?',
        [('0x2004', 'VC1 already has one four-byte line. Moving a VC0 marker does not change that offset.'),
         ('0x2000', 'This is the base for a new VC1 frame. No new VC1 Frame Start has arrived.'),
         ('0x1008', 'That is the address after two VC0 lines. The top bits of 0x6A select VC1 instead.')], 0),
       ('How many packet bytes cross the link for both frames, and how many image bytes reach the two buffers? Exclude PHY overhead.',
        'Four short markers take 4 × 4 = 16 bytes. Four long packets take 4 × (4 header + 4 payload + 2 footer) = 40 bytes. Of 56 packet bytes, only 16 are image data: eight per buffer.'),
       demux, ('Frame 1', 5, '_'),
       scale=4, timing='Each position is one complete accepted packet. State and write destination reflect that packet at completion; equal widths do not imply equal transfer times.')
