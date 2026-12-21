"""Ethernet MAC and transmit-interface captures. All offsets start at zero."""
from binascii import crc32
from kit import lesson


PG072 = ('https://www.xilinx.com/support/documents/ip_documentation/'
         'ten_gig_eth_mac/v15_1/pg072-ten-gig-eth-mac.pdf')
HEADER = bytes.fromhex('020000000001 020000000002 88B5')


def fcs(data):
    # Reflected CRC-32; display whole octets in transmission order, not a host integer.
    return crc32(data).to_bytes(4, 'little')


def frame_builder(t):
    pending = []
    completed = 0
    for i, request in enumerate(t['Client B']):
        if not pending:
            assert request != '_'
            n = int(request)
            assert 0 <= n <= 1500
            counted = bytearray()
            burst = 0
            pending = [('PRE', b'\x55' * 7), ('SFD', b'\xd5'), ('DA', HEADER[:6]),
                       ('SA', HEADER[6:12]), ('Type', HEADER[12:])]
            if n:
                pending.append(('Data', bytes(n)))
            if n < 46:
                pending.append(('Pad', bytes(46 - n)))
            pending.append(('FCS', None))
        else:
            assert request == '_'
        field, octets = pending.pop(0)
        feed = field not in ('PRE', 'SFD', 'FCS')
        checksum = '_'
        if field == 'FCS':
            assert len(counted) == 14 + max(n, 46)
            octets = fcs(counted)
            checksum = octets.hex().upper()
            completed += 1
        burst += len(octets)
        if field not in ('PRE', 'SFD'):
            counted.extend(octets)
        assert t['Field'][i] == field and int(t['Span B'][i]) == len(octets)
        assert int(t['MAC B'][i]) == len(counted) and int(t['Burst B'][i]) == burst
        assert int(t['CRC in'][i]) == int(feed) and t['FCS hex'][i] == checksum
        if not pending:
            assert 64 <= len(counted) <= 1518 and burst == len(counted) + 8
    assert not pending and completed == 2


lesson('networking/mac-frame', 581, 'Ethernet II: where padding ends and the FCS begins',
       'Build two untagged frames from 20 and 47 client bytes. Count from the destination address, then compare that length with the whole transmit burst.',
       'Ethernet MAC minimum maximum size 64 1518 octets pad preamble SFD DA SA EtherType CRC32 FCS GMII',
       'Two separate 1 Gb/s full-duplex Ethernet II transmissions, each starting with empty counters. DA 02:00:00:00:00:01, SA 02:00:00:00:00:02, EtherType 0x88B5; client and pad bytes are zero. No tags, jumbo frames, gap or PHY encoding. The MAC supplies pad and FCS.',
       ('Xilinx PG072 v15.1 · Fig. 3-6 and pp. 45–48, standard frame, Pad and Frame Check Sequence', PG072 + '#page=45'),
       [('Client B', '20 _ _ _ _ _ _ _ 47 _ _ _ _ _ _', 'Requested payload length in bytes at the start of each burst. An x means no new request.'),
        ('Field', 'PRE SFD DA SA Type Data Pad FCS PRE SFD DA SA Type Data FCS', 'PRE is the preamble; SFD is the start frame delimiter. Destination and source addresses precede the two-byte EtherType.'),
        ('Span B', '7 1 6 6 2 20 26 4 7 1 6 6 2 47 4', 'Bytes transmitted in this field alone. Each column represents a whole field, regardless of its size.'),
        ('MAC B', '0 . 6 12 14 34 60 64 0 . 6 12 14 61 65', 'Cumulative MAC frame length in bytes, including the FCS but excluding PRE and SFD.'),
        ('Burst B', '7 8 14 20 22 42 68 72 7 8 14 20 22 69 73', 'Cumulative bytes sent since the first preamble byte, including the eight-byte prefix.'),
        ('CRC in', '0 0 1 1 1 1 1 0 0 0 1 1 1 1 0', 'One marks fields fed into the transmit CRC calculation. This is a coverage annotation, not a pin.'),
        ('FCS hex', '_ _ _ _ _ _ _ 19D969E7 _ _ _ _ _ _ 942E8EB6', 'Four frame check sequence octets in transmit order, leftmost first. An x means this field is not the FCS.')],
       [(2, 'Send eight bytes before counting', 'Seven 0x55 bytes and the 0xD5 delimiter take Burst B to 8. Neither contributes to MAC B or feeds the CRC. The 20-byte request is for data alone.', 'Client B,Field,Span B,MAC B,Burst B,CRC in'),
        (6, 'Count the header once', 'Start the CRC at the first destination byte. Two six-byte addresses and a two-byte EtherType give 14 bytes. After the 20 data bytes, only 34 of the required 60 bytes before FCS are present.', 'Field,Span B,MAC B,CRC in'),
        (8, 'Fill the shortfall before closing the CRC', 'Append 60 − 34 = 26 zero bytes. They enter the CRC just like data. Send 19 D9 69 E7 next: these four bytes count toward the 64-byte frame but not toward their own calculation. The burst takes 72 bytes.', 'Field,Span B,MAC B,Burst B,CRC in,FCS hex'),
        (15, 'Skip padding on the longer request', 'Reset both counts for the second burst. Its 47 client bytes already take the header plus data to 61, so the FCS follows immediately. The frame is 65 bytes and the burst is 73. Ethernet does not round this frame up to a word boundary.', 'Client B,Field,MAC B,Burst B,FCS hex')],
       ('For 45 client bytes with the same header, how many pad bytes must the MAC insert?',
        [('None', 'The four FCS bytes would bring 14 + 45 only to 63. One more byte is required.'),
         ('One', 'The payload and pad together need 46 bytes. One zero byte makes the pre-FCS count 60.'),
         ('Five', 'Five would bring the count to 64 before the FCS, counting its four bytes twice.')], 1),
       ('What are the frame and burst lengths for 1,500 client bytes, and can the same untagged model accept 1,501?',
        'The frame is 14 + 1,500 + 4 = 1,518 bytes and the burst is 1,526 bytes. The client limit is 1,500 here. Padding only raises a short frame to the minimum; it cannot fix an oversize request.'),
       frame_builder, ('Span B', 6, '25'), timing='One position per field; read counts after that field. The second PRE starts a separate capture, not a gapless transmission.', scale=4)


def pause_scheduler(t):
    # Advance even through unsampled instants: expiry must not wait for a display column.
    previous = -1
    state, parts_left = 'A', 160
    paused = starts = loads = 0
    waiting = True
    for i, stamp in enumerate(t['Time bt']):
        now = int(stamp)
        assert now > previous and (i != 0 or now == 0)
        load = t['RX Q'][i]
        for tick in range(previous + 1, now + 1):
            if tick:
                paused = max(0, paused - 1)
                if parts_left:
                    parts_left -= 1
                    if not parts_left:
                        if state == 'Gap':
                            state = 'Idle'
                        else:
                            assert state in ('A', 'B')
                            state, parts_left = 'Gap', 96
            if tick == now and load != '_':
                assert 0 <= int(load) <= 0xffff
                paused = int(load) * 512
                loads += 1
            start = state == 'Idle' and waiting and not paused
            if start:
                state, parts_left = 'B', (8 + 64) * 8
                starts += 1
                waiting = False
        assert t['TX'][i] == state and int(t['Left bt'][i]) == paused
        assert int(t['Blocked'][i]) == int(paused > 0)
        assert int(t['Queued B'][i]) == int(waiting) and int(t['Start B'][i]) == int(start)
        previous = now
    assert loads == starts == 1 and not waiting and state == 'Idle' and not paused and not parts_left


lesson('networking/pause', 584, 'Ethernet PAUSE: let the current frame finish',
       'Find when a queued frame can start after a two-quantum PAUSE arrives during another transmission.',
       '802.3x MAC control flow control pause_time quanta 512 bit times XOFF XON full duplex timer interframe gap',
       '10 Gb/s full duplex, global PAUSE reception enabled. At time zero a valid PAUSE takes effect, frame A has 160 bit times left and ordinary frame B is queued. B needs an eight-byte prefix and a 64-byte frame. Assume fixed 96-bit gaps and immediate arbitration. No PFC, competing traffic, pipeline delay or control-frame fields shown.',
       ('Xilinx PG072 v15.1 · pp. 80, 82–84, MAC Control Frame Format and Pause Frame Reception Enabled', PG072 + '#page=80'),
       [('Time bt', '0 160 256 512 768 1024 1600 1696', 'Elapsed bit times since PAUSE took effect. At 10 Gb/s, ten bit times equal one nanosecond.'),
        ('RX Q', '2 _ _ _ _ _ _ _', 'Accepted 16-bit PAUSE operand in quanta. An x means no update, not a zero-duration request.'),
        ('Left bt', '1024 864 768 512 256 0 . .', 'Equivalent time remaining in bit times, not a view of a particular hardware counter.'),
        ('Blocked', '1 1 1 1 1 0 0 0', 'The PAUSE gate inhibits new ordinary transmissions. This alone says nothing about a frame already on the link.'),
        ('TX', 'A Gap Idle . . B Gap Idle', 'Transmit scheduler after arbitration: sending A or B, serving the required gap, or idle and gap-complete.'),
        ('Queued B', '1 1 1 1 1 0 0 0', 'One while ordinary frame B still waits for a grant.'),
        ('Start B', '0 0 0 0 0 1 0 0', 'Grant event at the indicated instant only; B starts with its prefix.')],
       [(1, 'Load time, not a frame count', 'One quantum is 512 bit times. A request for two therefore blocks new starts for 1,024 bit times, or 102.4 ns here. TX still says A: PAUSE does not truncate a transmission.', 'Time bt,RX Q,Left bt,Blocked,TX'),
        (3, 'Separate the gap from the PAUSE gate', 'A finishes at 160, with 864 bit times of PAUSE left. Its 96-bit gap ends at 256. The timer has kept running throughout, so TX can be idle while B still waits another 768 bit times.', 'Time bt,Left bt,TX,Queued B'),
        (5, 'Keep B queued through the last quantum', 'At 512 one quantum remains. At 768 that has fallen to 256 bit times. Neither an idle transmitter nor the absence of another PAUSE clears the active timer early.', 'Time bt,RX Q,Left bt,Blocked,Start B'),
        (8, 'Grant only at expiry', 'At 1,024 both the timer and gap are clear. B starts and leaves the queue. Its 72 transmitted bytes consume 576 bit times, so its gap starts at 1,600 and finishes at 1,696.', 'Time bt,Left bt,TX,Queued B,Start B')],
       ('At time 0 a PAUSE for two quanta takes effect. A zero-quanta PAUSE takes effect at 768 bit times. When can B start?',
        [('At 768', 'Zero replaces the remaining pause time with zero. A and its gap are already finished.'),
         ('At 864', 'Releasing PAUSE does not impose another 96-bit gap. The previous gap ended at 256.'),
         ('At 1,024', 'That is the original expiry with no update. An accepted zero is different from no update.')], 0),
       ('Instead, a fresh request for two quanta takes effect at time 768. What is the new grant time, in bit times and nanoseconds from zero?',
        'Reload rather than add: replace the 256 bit times still left with 1,024. B can start at 768 + 1,024 = 1,792 bit times, or 179.2 ns after the original load.'),
       pause_scheduler, ('Start B', 4, '1'), timing='Uneven snapshots in bit times. Advance the timer and TX first, apply any PAUSE update, then show the grant and resulting state.')


# TI DP83848I, §6.4.1.1 and Fig. 5-4: https://www.ti.com/lit/ds/symlink/dp83848i.pdf
# The linked MiiSource also spells out the low-then-high serialization operation.
def mii_receiver(t):
    saved = None
    pre_left = 1
    synced = False
    address = bytearray()
    for i, data in enumerate(t['TXD']):
        assert t['TX_CLK'][i] == 'P' and t['TX_EN'][i] == '1'
        nibble = int(data, 16)
        assert 0 <= nibble < 16
        phase = 'Lo' if saved is None else 'Hi'
        octet = field = '_'
        if saved is None:
            saved = nibble
        else:
            value, saved = saved | (nibble << 4), None
            octet = f'{value:02X}'
            if pre_left:
                assert value == 0x55
                pre_left -= 1
                field = 'PRE'
            elif not synced:
                assert value == 0xd5
                synced = True
                field = 'SFD'
            else:
                assert len(address) < 6
                field = f'DA{len(address)}'
                address.append(value)
        assert t['Half'][i] == phase and t['Octet'][i] == octet
        assert t['Field'][i] == field and int(t['DA bytes'][i]) == len(address)
    assert saved is None and synced and len(address) == 6


lesson('networking/mii', 587, '100 Mb/s MII: assemble the destination address',
       'Pair low and high nibbles on successive rising edges, recognize the delimiter and collect six destination bytes in wire order.',
       'MII 100BASE-TX PHY TX_CLK 25 MHz TX_EN TXD nibble order 0xA5 Ethernet SFD',
       '100 Mb/s full-duplex MII, MAC to PHY. Capture starts on the low nibble of the seventh preamble byte, with six already sent. TX_EN stays high and there is no transmit error. The source address and rest of the frame follow outside the window; no line coding is shown.',
       ('cocotbext-eth · MiiSource, rising-edge clock and low/high nibble serialization, lines 174–206',
        'https://github.com/alexforencich/cocotbext-eth/blob/2ae8a17903e31206140429c036e68cb4d4a0cf24/cocotbext/eth/mii.py#L174-L206'),
       [('TX_CLK', 'P P P P P P P P P P P P P P P P', '25 MHz transmit clock supplied by the PHY. Each rising edge samples four bits.'),
        ('TX_EN', '1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1', 'The MAC qualifies every nibble in this excerpt, including preamble and delimiter.'),
        ('TXD', '5 5 5 D 5 A C 3 2 0 0 8 1 7 F 4', 'Hex sample of TXD[3:0]. Each nibble is written in its normal bit significance.'),
        ('Half', 'Lo Hi Lo Hi Lo Hi Lo Hi Lo Hi Lo Hi Lo Hi Lo Hi', 'Monitor phase for this sample. Lo saves bits 3:0; Hi supplies bits 7:4.'),
        ('Octet', '_ 55 _ D5 _ A5 _ 3C _ 02 _ 80 _ 71 _ 4F', 'Reassembled hex byte. An x means the monitor has only the low half.'),
        ('Field', '_ PRE _ SFD _ DA0 _ DA1 _ DA2 _ DA3 _ DA4 _ DA5', 'Role of each completed octet. PRE is preamble, SFD is start frame delimiter, DA0 is the first destination byte. An x means incomplete.'),
        ('DA bytes', '0 . . . . 1 . 2 . 3 . 4 . 5 . 6', 'Number of complete destination bytes stored after the edge; excludes PRE and SFD.')],
       [(4, 'Locate the delimiter on a high half', 'Edges 0 and 1 complete 0x55. The next 5 is another low half; D on edge 3 makes 0xD5, the delimiter. TX_EN never drops at this boundary. The next low half belongs to the destination address.', 'TX_CLK,TX_EN,TXD,Half,Octet,Field'),
        (8, 'Keep the first sample in bits 3:0', 'Edge 4 saves 5. Edge 5 supplies A in bits 7:4, so the first byte is (0xA << 4) | 5 = 0xA5. The next pair C then 3 gives 0x3C. Store A5 before 3C, without reversing the address.', 'TXD,Half,Octet,Field,DA bytes'),
        (12, 'Keep both zero samples', 'The zero on edge 9 completes 0x02. The zero on edge 10 starts 0x80. Identical adjacent values still represent two transfers because TX_EN is high on both rising edges.', 'TX_CLK,TX_EN,TXD,Half,Octet'),
        (16, 'Close the six-byte address', 'Pairs 1 then 7 and F then 4 finish A5:3C:02:80:71:4F. The address used twelve rising edges, two per byte. The next pair would start the source address, not a new preamble.', 'TXD,Octet,Field,DA bytes')],
       ('The next enabled samples are 2 then B. Which source-address byte does the monitor emit?',
        [('0x2B', 'That puts the first nibble in bits 7:4. This MII sends the low half first.'),
         ('0xB0', 'B supplies the upper half, but the saved lower half is 2, not zero.'),
         ('0xB2', 'Keep 2 in bits 3:0 and shift B left four places before combining.')], 2),
       ('How many clock periods does the entire six-byte source address occupy, and how long is that at this link speed?',
        'Six bytes need twelve four-bit transfers. At 25 MHz each period lasts 40 ns, so the source address occupies 480 ns. The falling edges contribute no extra transfers.'),
       mii_receiver, ('Octet', 5, '5A'), unit='cycle', timing='One 40 ns TX_CLK cycle per column. Sample TX_EN and TXD at the left rising edge; monitor results include that sample.')


# Additional implementation cross-check: gigabit branch, lines 192–195.
# https://github.com/alexforencich/verilog-ethernet/blob/77320a9471d19c7dd383914bc049e02d9f4f1ffb/rtl/rgmii_phy_if.v

def rgmii_receiver(t):
    clock = 0
    held = None
    tail = bytearray()
    closed = False
    for i, level in enumerate(t['TXC']):
        assert int(level) == 1 - clock
        clock = int(level)
        nibble, ctl = int(t['TXD'][i], 16), int(t['TX_CTL'][i])
        assert 0 <= nibble < 16 and ctl in (0, 1)
        enable = error = byte = role = '_'
        if clock:
            assert held is None
            held = (nibble, ctl)
        else:
            assert held is not None
            low, rise_ctl = held
            held = None
            enable, error = str(rise_ctl), str(rise_ctl ^ ctl)
            assert error == '0'  # clean tail and normal idle in this capture
            if rise_ctl:
                assert not closed and len(tail) < 6
                octet = (nibble << 4) | low
                byte = f'{octet:02X}'
                role = 'Data' if len(tail) < 2 else f'FCS{len(tail) - 2}'
                tail.append(octet)
            else:
                assert len(tail) == 6
                assert tail[2:] == fcs(HEADER + bytes(44) + tail[:2])
                role, closed = 'Idle', True
        assert t['TX_EN'][i] == enable and t['TX_ER'][i] == error
        assert t['GMII D'][i] == byte and t['Role'][i] == role
    assert closed and held is None and not clock


lesson('networking/rgmii', 589, 'Gigabit RGMII: decode both halves of TX_CTL',
       'Recover a GMII byte, enable and error from each rising/falling pair. Follow the final data bytes through the FCS and into idle.',
       'RGMII DDR 125 MHz TXC TXD TX_CTL XOR GMII TX_EN TX_ER nibble PHY Ethernet',
       '1 Gb/s full-duplex RGMII, falling edge paired with the preceding rise. The untagged frame already sent DA 02:00:00:00:00:01, SA 02:00:00:00:00:02, type 0x88B5 and 44 zero data bytes. Two data bytes and four FCS bytes remain. Clean transfer; clock skew, setup/hold and PHY coding are outside this logical capture.',
       ('TI DP83869HM data sheet · p. 34, RGMII data multiplexing and TX_CTRL equation (1)', 'https://www.ti.com/lit/ds/symlink/dp83869hm.pdf#page=34'),
       [('TXC', '1 0 1 0 1 0 1 0 1 0 1 0 1 0', '125 MHz clock level just after each edge. Initially low; 1 marks a rise and 0 a fall.'),
        ('TXD', '5 A C 3 2 3 D E 6 7 B 1 0 0', 'Hex TXD[3:0] sample. The MAC drives zeros in the idle pair here; they are not payload.'),
        ('TX_CTL', '1 1 1 1 1 1 1 1 1 1 1 1 0 0', 'Rising sample carries TX_EN. Falling sample carries TX_EN XOR TX_ER for the same byte.'),
        ('TX_EN', '_ 1 _ 1 _ 1 _ 1 _ 1 _ 1 _ 0', 'Recovered GMII enable reported with each complete pair. An x means the pair is still open.'),
        ('TX_ER', '_ 0 _ 0 _ 0 _ 0 _ 0 _ 0 _ 0', 'Recovered GMII error is the XOR of the two control samples. An x means the fall has not arrived.'),
        ('GMII D', '_ A5 _ 3C _ 32 _ ED _ 76 _ 1B _ _', 'Reconstructed enabled byte in hex. An x means incomplete or disabled; this is a decoder result, not another RGMII pin.'),
        ('Role', '_ Data _ Data _ FCS0 _ FCS1 _ FCS2 _ FCS3 _ Idle', 'Frame position from the known capture offset. FCS0 is the first checksum byte. An x means no complete pair yet.')],
       [(2, 'Combine two edges of one clock', 'The rise captures 5 and enable 1. Four nanoseconds later the fall supplies A, making 0xA5. Both TX_CTL samples are 1, so TX_ER is 1 XOR 1 = 0. The falling control bit alone is not an error flag.', 'TXC,TXD,TX_CTL,TX_EN,TX_ER,GMII D'),
        (4, 'Start a fresh pair on the next rise', 'C then 3 gives 0x3C. The decoder saves a new enable with C rather than reusing the previous falling sample. Two complete bytes have occupied two 8 ns clock periods.', 'TXC,TXD,TX_CTL,GMII D,Role'),
        (12, 'Keep enable asserted through the checksum', 'The next four pairs deliver 32 ED 76 1B in transmit order. All have the same 1/1 control pattern as data. The byte position identifies the FCS; there is no separate FCS code on TX_CTL.', 'TX_CTL,TX_EN,TX_ER,GMII D,Role'),
        (14, 'Decode the first idle pair', 'Both control samples drop to zero. Their XOR is still zero, but now the rising sample disables the byte. The two zero nibbles do not append 0x00 to the frame.', 'TXD,TX_CTL,TX_EN,TX_ER,GMII D,Role')],
       ('On a later clean transfer, TXD is E on the rise and 1 on the fall, with TX_CTL high on both. What is recovered?',
        [('0xE1, ER=0', 'The control decode is right, but E belongs in the low half.'),
         ('0x1E, ER=0', 'The rising E is the low nibble. Equal control samples give zero error, and the first high enables the byte.'),
         ('0x1E, ER=1', 'A high falling control sample means EN XOR ER is one. With EN already one, ER must be zero.')], 1),
       ('How would the MAC convey a GMII transmit-error indication with TX_EN=1 and TX_ER=1 for one byte time? How does that differ from normal idle?',
        'Drive TX_CTL high on the rise for enable, then low on the fall because 1 XOR 1 = 0. The receiver recovers enable 1 and error 1. Ordinary idle uses 0 then 0, which decodes to enable 0 and error 0.'),
       rgmii_receiver, ('TX_ER', 1, '1'), unit='half-cycle', timing='Each column is one 4 ns half-cycle starting at the indicated edge. Sample data and control there; report the decoded pair on its fall.')


# XGMII character values: https://raw.githubusercontent.com/alexforencich/cocotbext-eth/2ae8a17903e31206140429c036e68cb4d4a0cf24/cocotbext/eth/constants.py

def xgmii_monitor(t):
    state = 'idle'
    seen = 0
    body = bytearray()
    for i, repeat in enumerate(t['Words']):
        copies = int(repeat)
        mask = int(t['TXC'][i], 2)
        assert copies > 0 and len(t['TXC'][i]) == 4 and 0 <= mask < 16
        word = [int(t[f'L{lane}'][i], 16) for lane in range(4)]
        assert all(0 <= b <= 255 for b in word)
        for _ in range(copies):
            roles = ''
            for lane, value in enumerate(word):
                ctl = (mask >> lane) & 1
                if state == 'idle':
                    assert ctl
                    if value == 0xfb:
                        assert lane == 0
                        state, pre_left = 'prefix', 6
                        body.clear()
                        roles += 'S'
                    else:
                        assert value == 0x07
                        roles += 'I'
                elif state == 'prefix':
                    assert not ctl
                    if pre_left:
                        assert value == 0x55
                        pre_left -= 1
                        roles += 'P'
                    else:
                        assert value == 0xd5
                        state = 'frame'
                        roles += 'D'
                elif ctl:
                    assert value == 0xfd and 64 <= len(body) <= 1518
                    assert not (body[6] & 1) and int.from_bytes(body[12:14], 'big') >= 1536
                    assert body[-4:] == fcs(body[:-4])
                    seen += 1
                    state = 'idle'
                    roles += 'T'
                else:
                    body.append(value)
                    roles += 'B'
            assert t['Roles'][i] == roles
        assert int(t['MAC B'][i]) == len(body)
    assert seen == 1 and state == 'idle' and len(body) - 14 - 4 == 48


lesson('networking/xgmii', 591, 'XGMII: distinguish Start from a payload byte of 0xFB',
       'Read four lanes in order, use each lane’s control bit and count frame bytes through a Terminate in lane 2.',
       '10 Gigabit Ethernet XGMII 32 bit TXC TXD lanes Start /S/ Terminate /T/ Idle /I/ FB FD 07 preamble',
       '10 Gb/s full-duplex four-lane XGMII, initially idle. One untagged Ethernet II frame carries 48 data bytes. The capture includes its prefix, FCS and adjacent idle characters, not the entire gaps, deficit idle count or PCS encoding. One repeated all-zero word run is compressed.',
       ('Xilinx PG072 v15.1 · Figs. 3-22 and 3-30, 32-bit transmit XGMII lanes and control', PG072 + '#page=61'),
       [('Words', '1 . . . . . . . 10 1 . .', 'Number of consecutive four-lane transfers represented in this column. Ten copies of a zero word carry 40 bytes.'),
        ('TXC', '=1111 0001 0000 . . . . . . . 1100 1111', 'Control mask TXC[3:0] in binary. The rightmost bit selects lane 0. A one marks a control character, a zero marks data.'),
        ('L0', '07 FB 55 02 00 00 88 FB 00 00 BD 07', 'TXD[7:0] in hex, first lane processed. Only this lane may start a frame on the four-lane interface.'),
        ('L1', '07 55 55 00 01 00 B5 FD 00 00 E1 07', 'TXD[15:8] in hex, qualified by TXC bit 1.'),
        ('L2', '07 55 55 00 02 00 11 07 00 91 FD 07', 'TXD[23:16] in hex, qualified by TXC bit 2.'),
        ('L3', '07 55 D5 00 00 02 22 55 00 E7 07 07', 'TXD[31:24] in hex, last lane processed, qualified by TXC bit 3.'),
        ('Roles', 'IIII SPPP PPPD BBBB BBBB BBBB BBBB BBBB BBBB BBBB BBTI IIII', 'Monitor labels in lane order 0 to 3, left to right: Idle, Start, Preamble, Delimiter (SFD), frame Byte, Terminate.'),
        ('MAC B', '0 . . 4 8 12 16 20 60 64 66 .', 'Cumulative bytes from destination through FCS after all copies of this word. Holds the final count during idle.')],
       [(3, 'Read bit 0 on the right', 'First, four controlled 07 characters mean Idle. Then mask 0001 qualifies FB in lane 0 as Start. Start replaces the first preamble byte. Six ordinary 55 bytes follow across two words, then D5 in lane 3. None counts toward MAC B.', 'TXC,L0,L1,L2,L3,Roles,MAC B'),
        (7, 'Count from the first address byte', 'With mask 0000, all four lanes carry bytes. The first three words supply the two addresses. The next puts EtherType 88 B5 in lanes 0 and 1 and the first data bytes 11 22 in lanes 2 and 3. MAC B reaches 16.', 'TXC,L0,L1,L2,L3,MAC B'),
        (9, 'Keep the control lookalikes', 'In column 7 the mask is still 0000. FB, FD and 07 are therefore payload, just like 55. The count goes to 20, then ten all-zero words add 40 bytes. No second Start or early Terminate occurred.', 'Words,TXC,L0,L1,L2,L3,Roles,MAC B'),
        (12, 'Stop counting in the middle of a word', 'Two more zeros finish the payload; 91 E7 BD E1 form the FCS across the word boundary. Mask 1100 leaves BD and E1 as bytes, marks FD in lane 2 as Terminate and marks 07 in lane 3 as Idle. The final count is 14 + 48 + 4 = 66.', 'TXC,L0,L1,L2,L3,Roles,MAC B')],
       ('If only lane 0 holds the last FCS byte, with Terminate next and Idle in every remaining lane, what is TXC[3:0]?',
        [('1110', 'Bit 0 stays clear for the FCS byte. Bits 1, 2 and 3 mark Terminate, Idle and Idle.'),
         ('0001', 'This would mark only lane 0 as control, the opposite of the required data/control split.'),
         ('0010', 'Bit 1 does mark Terminate, but the two Idle characters also need their control bits set.')], 0),
       ('For a 67-byte MAC frame beginning in lane 0, how many full frame-only words precede the last word? Where does Terminate land and what is the mask?',
        'Sixteen full words carry 64 frame bytes. The remaining three occupy lanes 0–2 of the next word. Terminate fills lane 3 with TXC[3:0] = 1000. The two prefix words are outside that count.'),
       xgmii_monitor, ('MAC B', 10, '67'), timing='Read lanes 0 through 3 per transfer (one edge of a 156.25 MHz DDR clock). Expand Words first; the count follows the last copy.')
