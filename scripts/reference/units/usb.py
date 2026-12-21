"""Full-speed USB 2.0: timing windows, then four decoded transfer types."""
from struct import pack, unpack

from kit import lesson


SPEC = 'https://www.usb.org/document-library/usb-20-specification'


def check(t, i, **observations):
    for lane, value in observations.items():
        assert t[lane][i] == str(value), (lane, i, t[lane][i], value)


def port_reset(t):
    # Inputs are bus windows and durations, not the receiver's classification.
    run = ends = resets = 0
    address, wait = 5, None
    for i, (line, duration) in enumerate(zip(t['Line'], t['Span'])):
        dt = int(duration)
        assert dt > 0
        if line == 'SE0':
            if run < 36 <= run + dt:
                address = 0
                resets += 1
            run += dt
            mode = 'Reset' if run >= 36 else 'Count'
        else:
            if run:
                if run == 2:
                    assert line == 'J' and dt == 1
                    ends += 1
                else:
                    assert run >= 12_000 * 10 and address == 0
                    wait = 12_000 * 10
                run = 0
            if line == 'SOFs':
                assert wait is not None and dt % 12_000 == 0
                wait = max(0, wait - dt)
                mode = 'Recover' if wait else 'Ready'
            elif line == 'J':
                assert ends and wait is None
                mode = 'EOP'
            else:
                assert line == 'Idle' and ends and wait is None
                assert dt < 36_000, 'Stay below three ms: no USB suspend in this model'
                mode = 'Idle'
        check(t, i, Run=run, Mode=mode, Address=address, Wait='_' if wait is None else wait)
    assert ends == resets == 1 and run == wait == address == 0


lesson('usb/reset', 607, 'USB reset: time the SE0 before clearing the address',
       'Distinguish a packet ending from a bus reset, then find when the host can rely on address zero.',
       'USB 2.0 full speed SE0 J EOP port reset default address recovery TDRST TRSTRCY',
       'A full-speed-only device at address 5 sits below a non-root hub. The host requests a port reset after a packet. Our receiver clears its address after 36 continuous SE0 bit times (3 µs); this is a design choice, not the hub drive minimum. No disconnect or high-speed negotiation.',
       ('USB 2.0 · §§7.1.7.3–7.1.7.5 (recovery, EOP, reset), §9.1.2 (enumeration)', SPEC),
       [('Line', 'SE0 J Idle SE0 . . SOFs .', 'Downstream bus observation. SE0 means both lines low; driven J and passive idle both have D+ high, D− low. SOFs summarizes frames with start-of-frame traffic.'),
        ('Span', '2 1 12 24 12 119964 48000 72000', 'Duration of this window in nominal full-speed bit times: 12 per µs, 12,000 per ms.'),
        ('Run', '2 0 . 24 36 120000 0 .', 'Receiver counter for uninterrupted SE0, in bit times. Any return to differential signaling clears it.'),
        ('Mode', 'Count EOP Idle Count Reset . Recover Ready', 'Decoder annotation. Count is an unresolved low interval; EOP marks its resolution as an end of packet. Ready means the recovery guarantee now applies.'),
        ('Address', '=5 . . . 0 . . .', 'Device address register, decimal. A cleared register alone does not authorize a request during reset or recovery.'),
        ('Wait', '_ _ _ _ _ _ 72000 0', 'Host recovery budget remaining in bit times after reset release. A shaded gap means that timer has not started.')],
       [(3, 'Recognize the packet tail', 'At 12 Mb/s, two SE0 bit times last about 167 ns. The hub drives J for one more bit time, then releases the lines. That J ends the count at two, so the device keeps address 5 through idle.', 'Line,Span,Run,Mode,Address'),
        (5, 'Qualify one continuous run', 'The next 24 low bit times are only 2 µs. Another 12 without an intervening J reach our 3 µs threshold. A full-speed receiver may recognize reset after more than 2.5 µs of SE0. This one clears its register now.', 'Line,Span,Run,Mode,Address'),
        (6, 'Keep the port in reset', 'The hub adds 119,964 bit times to the 36 already counted. That makes 120,000, or 10 ms, the non-root port minimum. The device enters Default on release. A root-port reset has a separate 50 ms minimum duration.', 'Line,Span,Run,Mode'),
        (8, 'Start a separate recovery timer', 'The host allows 10 ms after release before depending on a response at address 0. Four frames leave 72,000 bit times, or 6 ms. Six more clear the wait. SOFs keep the bus active; they are not requests to endpoint zero.', 'Line,Span,Mode,Address,Wait')],
       ('After the first four recovery frames, what can the host rely on?',
        [('A reply at address 5', 'Reset discarded the old address; recovery does not restore it.'),
         ('Another 6 ms of recovery is due', 'Four 1 ms frames used 4 ms of the 10 ms recovery interval.'),
         ('An immediate reply at address 0', 'The register is zero, but responses during recovery are not guaranteed.')], 1),
       ('If the same hub drives reset for 12 ms, when can software first depend on endpoint zero, measured from reset assertion?',
        'At 22 ms: release at 12 ms starts the separate 10 ms recovery interval. Detecting reset at 3 µs does not start that interval.'),
       port_reset, ('Address', 4, '5'),
       timing='Each position spans the indicated number of bit times, not equal time. Read counters and state at the end of the window.')


def control_read(t):
    # The host supplies the eight SETUP bytes. Decode them before constructing
    # the endpoint response; neither its returned bytes nor its PID are inputs.
    request = bytes.fromhex(t['First4'][1] + t['Last4'][1])
    bm, code, value, index, length = unpack('<BBHHH', request)
    assert bm == 0x80 and code == 6 and (value >> 8, value & 255, index) == (1, 0, 0)
    mps = 8
    prefix = pack('<BBHBBBB', 18, 1, 0x0200, 0, 0, 0, mps)
    assert 0 < length <= len(prefix)
    read = bool(bm & 0x80)
    done, remaining, i = False, None, 0
    received = bytearray()

    def packet(sender, pid, data=None, token=False):
        nonlocal i
        first = data[:4].hex().upper() if data else '_'
        last = data[4:].hex().upper() if data and len(data) > 4 else '_'
        check(t, i, Stage=stage, Sender=sender, PID=pid, Target='5:0' if token else '_',
              Bytes='_' if data is None else len(data), First4=first, Last4=last,
              Left='_' if remaining is None else remaining, Done=int(done))
        i += 1

    stage, toggle = 'Setup', 0
    while not done:
        setup, status = stage == 'Setup', stage == 'Status'
        inbound = False if setup else (not read if status else read)
        token = 'SETUP' if setup else ('IN' if inbound else 'OUT')
        packet('Host', token, token=True)
        sender, receiver = ('Device', 'Host') if inbound else ('Host', 'Device')
        if setup:
            body = request
            remaining = length
        elif status:
            assert remaining == 0
            body = b''
        else:
            body = prefix[len(received):len(received) + min(mps, remaining)]
            assert body and inbound
            received.extend(body)
            remaining -= len(body)
        packet(sender, f'DATA{toggle}', body)
        done = status
        packet(receiver, 'ACK')
        if setup:
            stage, toggle = 'Data', 1
        elif not status:
            if remaining:
                toggle ^= 1
            else:
                stage, toggle = 'Status', 1
    assert i == len(t['PID']) and received == prefix[:length] and remaining == 0


lesson('usb/control', 610, 'USB control read: reverse direction for status',
       'Decode GET_DESCRIPTOR on endpoint zero and distinguish eight returned bytes from a completed control transfer.',
       'USB 2.0 full speed EP0 SETUP GET_DESCRIPTOR wLength control read IN OUT DATA1 ACK ZLP',
       'Full-speed device 5, endpoint 0, maximum packet size 8 bytes. The host requests the first 8 bytes of an 18-byte USB 2.00 device descriptor. Class, subclass and protocol in that prefix are zero. All packets succeed. Gaps mean no such field or count yet; CRC and framing are omitted.',
       ('USB 2.0 · §§8.5.3, 8.6.1 (control and SETUP), §9.4.3 and Table 9-8 (device descriptor)', SPEC),
       [('Stage', 'Setup . . Data . . Status . .', 'Transfer stage inferred by the decoder. Each stage here consists of one complete transaction.'),
        ('Sender', 'Host Host Device Host Device Host Host Host Device', 'Transmitter of this packet. The host always sends the token, even when the device will supply the data.'),
        ('PID', 'SETUP DATA0 ACK IN DATA1 ACK OUT DATA1 ACK', 'Packet identifier: token, sequenced data packet or ACK handshake. DATA1 does not specify a length.'),
        ('Target', '5:0 _ _ 5:0 _ _ 5:0 _ _', 'Decimal address:endpoint in the token only. Data packets and handshakes do not repeat it.'),
        ('Bytes', '_ 8 _ _ 8 _ _ 0 _', 'Data-packet payload length in bytes. Zero denotes an actual empty data packet, not a missing packet.'),
        ('First4', '_ 80060001 _ _ 12010002 _ _ _ _', 'Payload bytes 0–3 as hex pairs in transmission order. Multi-byte request fields are little-endian.'),
        ('Last4', '_ 00000800 _ _ 00000008 _ _ _ _', 'Payload bytes 4–7 in the same order. In SETUP these encode wIndex and wLength; in the reply the final byte is bMaxPacketSize0.'),
        ('Left', '_ 8 . . 0 . . . .', 'Requested descriptor bytes still to receive, initialized from the request and debited on good IN data.'),
        ('Done', '0 . . . . . . . 1', 'Host completion flag, set only when the status handshake succeeds.')],
       [(3, 'Decode the eight request bytes', 'The host sends SETUP then DATA0. Bytes 80 06 request a device-to-host GET_DESCRIPTOR. The pairs 00 01, 00 00 and 08 00 give wValue 0x0100 (device, index 0), wIndex 0 and wLength 8. The device ACKs; the first data-stage PID is now DATA1.', 'Stage,Sender,PID,Target,First4,Last4,Left'),
        (6, 'Stop at the requested length', 'The host issues IN. The device returns DATA1 starting with 12 01: length 0x12, type 1. Its eighth byte is 08, the EP0 packet limit. The host has all eight requested bytes and ACKs. Even though the packet is full, no more IN data is due.', 'Sender,PID,Bytes,First4,Last4,Left,Done'),
        (9, 'Send an empty packet in the other direction', 'The host now sends OUT and a zero-byte DATA1. Status starts at DATA1 independently of the previous data PID. Only the device’s ACK closes this read. Left already reached zero when the host received the descriptor bytes.', 'Stage,Sender,PID,Target,Bytes,Done')],
       ('After the host ACKs the descriptor prefix, which packet comes next?',
        [('IN to 5:0', 'The host already has wLength bytes. A full packet need not be followed by an extra IN here.'),
         ('Device DATA0', 'The device cannot start another transaction and has no remaining requested bytes.'),
         ('OUT to 5:0', 'The host starts the opposite-direction status transaction with an OUT token.')], 2),
       ('With the same EP0 size, what packet lengths and PIDs would a request for all 18 descriptor bytes use after SETUP?',
        'Three IN transactions return DATA1 (8), DATA0 (8), DATA1 (2), each ACKed by the host. The host then sends OUT and DATA1 (0); the device ACKs. Status does not continue the data-stage alternation.'),
       control_read, ('Last4', 4, '00000040'),
       scale=4, timing='One decoded packet per position, in bus order. Left and Done include the packet just received. Width does not measure time.')


def bulk_out(t):
    queue = [0x31, 0x52]
    accepted = []
    host = endpoint = 0
    assert len(t['PID']) % 3 == 0
    for i in range(0, len(t['PID']), 3):
        assert queue
        sent, byte = host, queue[0]
        check(t, i, Sender='Host', PID='OUT', Target='5:2', Byte='_', Path='_',
              HostBit=host, DevBit=endpoint, Push=0, Pending=len(queue))
        push = sent == endpoint
        if push:
            accepted.append(byte)
            endpoint ^= 1
        else:
            assert accepted and accepted[-1] == byte
        check(t, i+1, Sender='Host', PID=f'DATA{sent}', Target='_', Byte=f'{byte:02X}', Path='_',
              HostBit=host, DevBit=endpoint, Push=int(push), Pending=len(queue))
        path = t['Path'][i+2]
        assert path in ('lost', 'clean')
        if path == 'clean':
            host ^= 1
            queue.pop(0)
        check(t, i+2, Sender='Device', PID='ACK', Target='_', Byte='_',
              HostBit=host, DevBit=endpoint, Push=0, Pending=len(queue))
    assert not queue and host == endpoint and len(accepted) == 2


lesson('usb/bulk-out', 611, 'USB bulk OUT: retry a lost ACK without a second write',
       'Track the host and endpoint toggles separately to decide whether a retried DATA0 should enter the receive FIFO.',
       'USB 2.0 full speed bulk OUT duplicate suppression retry ACK timeout DATA0 DATA1 sequence bit FIFO',
       'Two separate one-byte writes, 0x31 then 0x52, to full-speed device 5, OUT endpoint 2 (8-byte maximum). Both sequence bits start at 0 after configuration. The FIFO has space. Only the first ACK is damaged in transit; the host retries after timeout. Gaps mark fields that do not apply.',
       ('USB 2.0 · §§8.5.2, 8.6.2 and 8.6.4, Fig. 8-47 (corrupted ACK with retry)', SPEC),
       [('Sender', 'Host Host Device Host Host Device Host Host Device', 'Transmitting side before any channel error. The device sends every ACK shown.'),
        ('PID', 'OUT DATA0 ACK OUT DATA0 ACK OUT DATA1 ACK', 'Packet identifier. The host supplies both the OUT token and its following data packet.'),
        ('Target', '5:2 _ _ 5:2 _ _ 5:2 _ _', 'Address:endpoint carried only in the token, in decimal.'),
        ('Byte', '_ 31 _ _ 31 _ _ 52 _', 'Single payload byte in hex. Each short packet is a separate write here.'),
        ('Path', '_ _ lost _ _ clean _ _ clean', 'Channel outcome at the host for an emitted ACK. Lost means no valid handshake arrived; clean means it did.'),
        ('HostBit', '0 . . . . 1 . . 0', 'Sequence bit the host will use next. It advances only on receipt of a valid ACK.'),
        ('DevBit', '0 1 . . . . . 0 .', 'Sequence bit the endpoint expects for new data. It advances when a matching good packet enters the FIFO.'),
        ('Push', '0 1 0 . . . . 1 0', 'Device-local FIFO write strobe for this packet, not a transmitted flag.'),
        ('Pending', '2 . . . . 1 . . 0', 'Unconfirmed host writes, including the write awaiting an ACK.')],
       [(3, 'Accept before the sender knows', 'OUT selects 5:2. DATA0 matches DevBit 0, so the endpoint writes 0x31 and changes its expectation to 1. The device sends ACK, but the host never decodes it. HostBit stays 0 and both writes remain queued.', 'Sender,PID,Byte,Push,DevBit,Path,HostBit,Pending'),
        (6, 'ACK the duplicate without a push', 'After timeout the host retries OUT with the same DATA0 and byte 0x31. DevBit is already 1. The endpoint recognizes the old PID, suppresses the write and ACKs again. This ACK arrives, bringing HostBit up to 1 and retiring one write.', 'PID,Byte,DevBit,Push,Path,HostBit,Pending'),
        (9, 'Use DATA1 for the next write', 'The host can now send 0x52 as DATA1. Acceptance flips DevBit to 0; the clean ACK flips HostBit to 0. Three data packets crossed the bus but only two writes reached the FIFO.', 'Sender,PID,Byte,Push,DevBit,HostBit,Pending')],
       ('What does the endpoint do when the second DATA0 arrives intact?',
        [('ACK without writing', 'The PID is the previous sequence number. A second ACK lets the host catch up without duplicating the byte.'),
         ('Write 0x31 and ACK', 'An intact payload is not sufficient: new data must also match the endpoint’s expected PID.'),
         ('NAK until DATA1 arrives', 'A NAK would leave the host retrying DATA0. A duplicate is acknowledged, not treated as backpressure.')], 0),
       ('Suppose the first attempt instead gets a clean NAK because the FIFO is full. What differs on the retry once space opens?',
        'Neither side toggles on NAK. The host retries DATA0 with 0x31, and this time DevBit is still 0, so the endpoint pushes it. A clean ACK leaves both bits at 1 with just 0x52 pending.'),
       bulk_out, ('Push', 4, '1'),
       timing='One transmitted packet per position. State includes reception or timeout for that packet; interpacket gaps and the retry delay are compressed.')


def interrupt_in(t):
    i = tx = expected = 0
    held = None
    delivered = []
    period = 4

    def visit(sender='_', pid='_', data='_', arrival='_'):
        nonlocal i
        check(t, i, Frame=frame, New=arrival, Sender=sender, PID=pid,
              Target='5:1' if pid == 'IN' else '_', Report=data,
              Held='_' if held is None else held, TxBit=tx)
        i += 1

    for frame in range(4, 13):
        poll = frame % period == 0
        if poll:
            visit('Host', 'IN')
            if held is None:
                visit('Device', 'NAK')
            else:
                assert tx == expected
                visit('Device', f'DATA{tx}', held)
                delivered.append(held)
                expected ^= 1
                held = None
                tx ^= 1
                visit('Host', 'ACK')
        # Non-poll frames have one local sample. Frame 4 also has a sample
        # 100 us after its poll; it cannot affect the preceding response.
        if not poll or frame == 4:
            event = t['New'][i]
            if event != '_':
                assert held is None and len(event) == 2 and 0 <= int(event, 16) <= 255
                held = event
            visit(arrival=event)
    assert i == len(t['Frame']) and held is None and expected == tx and len(delivered) == 2


lesson('usb/interrupt', 613, 'USB interrupt IN: a report waits for the next poll',
       'Find the first IN token that can collect a late report and see why an empty poll does not consume DATA0.',
       'USB 2.0 full speed interrupt IN polling bInterval latency NAK ACK queued report DATA0 DATA1',
       'Full-speed device 5, interrupt IN endpoint 1. The host has reads queued and chooses exactly four 1 ms frames between polls (bInterval 4), at the same offset each time. One report slot starts empty, both toggles at 0. All packets arrive intact. Gaps mean no event, packet or applicable field on this pipe.',
       ('USB 2.0 · §§5.7.4, 8.5.4, 8.6.2 and Table 9-13 (interrupt polling, sequencing and bInterval)', SPEC),
       [('Frame', '4 . . 5 6 7 8 . . 9 10 11 12 . .', 'Full-speed frame number. Multiple columns can be ordered events within one frame. SOF and unrelated traffic are omitted.'),
        ('New', '_ _ 2A _ _ _ _ _ _ _ 53 _ _ _ _', 'One-byte hex report arriving locally at the endpoint. This is not a packet or a device-initiated bus interrupt.'),
        ('Sender', 'Host Device _ _ _ _ Host Device Host _ _ _ Host Device Host', 'Transmitter on this pipe, if any. Only the host starts a transaction.'),
        ('PID', 'IN NAK _ _ _ _ IN DATA0 ACK _ _ _ IN DATA1 ACK', 'IN requests data. A NAK ends an empty poll immediately; returned data instead needs a host handshake.'),
        ('Target', '5:1 _ _ _ _ _ 5:1 _ _ _ _ _ 5:1 _ _', 'Decimal address:endpoint, present only in the IN token.'),
        ('Report', '_ _ _ _ _ _ _ 2A _ _ _ _ _ 53 _', 'Hex byte carried by the device data packet, distinct from a local arrival.'),
        ('Held', '_ _ 2A . . . . . _ _ 53 . . . _', 'Report retained by the endpoint until a valid ACK. A gap here means the slot is empty.'),
        ('TxBit', '0 . . . . . . . 1 . . . . . 0', 'Device sequence bit for its next data packet. An empty poll leaves it unchanged.')],
       [(2, 'Poll an empty endpoint', 'In frame 4 the host sends IN to 5:1. The device has no report and returns NAK, not a zero-length DATA0. No host ACK follows a NAK, so the next report still uses DATA0.', 'Frame,Sender,PID,Target,Held,TxBit'),
        (6, 'Queue 0x2A locally', 'The report arrives 0.10 ms after the frame-4 poll began, too late for that transaction. It stays in Held through frames 5, 6 and 7. An interrupt endpoint cannot seize the bus or independently schedule a new IN.', 'Frame,New,Held,Sender,PID'),
        (9, 'Collect the first report', 'Four frames after the previous IN, the host polls again. The device returns 0x2A as DATA0 and retains the byte until the host ACKs. That ACK empties the slot and advances TxBit to 1.', 'Frame,PID,Sender,Report,Held,TxBit'),
        (15, 'Repeat on the reserved cadence', 'A second report, 0x53, arrives in frame 10. The host counts four frames from the last poll in frame 8, so it issues IN in frame 12. The device returns DATA1 and the host ACKs, returning TxBit to 0.', 'Frame,New,Held,PID,Report,TxBit')],
       ('How long from the 0x2A arrival to the start of the IN that collects it?',
        [('0.10 ms', 'That is how late the report was for the previous poll, not the delay until the next one.'),
         ('3.90 ms', 'Subtract 0.10 ms from the 4.00 ms poll spacing. The result excludes response and software latency.'),
         ('4.00 ms', 'That is the spacing of two IN tokens. The event occurred after the first token.')], 1),
       ('Suppose 0x2A is already queued before frame 4 and the next arrival is still in frame 10. What are the three device responses?',
        'Frame 4: DATA0 with 0x2A, then host ACK. Frame 8: NAK because the slot is empty. Frame 12: DATA1 with 0x53, then host ACK. The empty poll did not advance the sequence.'),
       interrupt_in, ('PID', 7, 'DATA1'),
       timing='Positions show packets or local samples, not equal time. Frame 4 includes a sample 0.10 ms after IN. State is shown after each event.')


def crc16_usb(payload):
    # Reflected representation of x^16 + x^15 + x^2 + 1, LSB first.
    crc = 0xffff
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
    return crc ^ 0xffff


def iso_out(t):
    assert crc16_usb(b'123456789') == 0xb4c8
    output, dropped = 0x1000, 0
    period = 1 << (1 - 1)  # bInterval = 1
    assert len(t['PID']) == 2 * 4
    for sample in range(4):
        i = 2 * sample
        frame = 20 + sample * period
        check(t, i, Frame=frame, PID='OUT', Target='5:3', TX='_', Flip='_', RX='_', CRC16='_',
              Output=f'{output:04X}', Drops=dropped)
        word = 0x1020 + 0x10 * sample
        tx = word.to_bytes(2, 'little')
        flip = t['Flip'][i+1]
        assert flip in ('0', '1')
        rx = bytes([tx[0] ^ int(flip), tx[1]])
        valid = crc16_usb(rx) == crc16_usb(tx)
        if valid:
            output = int.from_bytes(rx, 'little')
        else:
            dropped += 1
        check(t, i+1, Frame=frame, PID='DATA0', Target='_', TX=tx.hex().upper(), RX=rx.hex().upper(),
              CRC16='pass' if valid else 'fail', Output=f'{output:04X}', Drops=dropped)
    assert dropped == 1 and output == word


lesson('usb/isochronous', 614, 'USB isochronous OUT: skip a damaged sample',
       'Follow one setpoint per frame through a CRC failure and determine which value reaches the output without a retry.',
       'USB 2.0 full speed isochronous OUT DATA0 streaming CRC16 no handshake no retry bInterval',
       'A full-speed host sends one little-endian 16-bit setpoint per frame to device 5, active isochronous OUT endpoint 3 (bInterval 1). Values start at 0x1020 and rise by 0x10 each frame. Only payload bit 0 may flip; the transmitted CRC is intact. Holding the previous output on error is this receiver’s policy, not a USB requirement.',
       ('USB 2.0 · §§5.6.4–5.6.5, 8.3.5 and 8.5.5, Fig. 8-39 (isochronous service and data CRC)', SPEC),
       [('Frame', '20 . 21 . 22 . 23 .', 'Number of the 1 ms full-speed frame containing this token and data packet.'),
        ('PID', 'OUT DATA0 OUT DATA0 OUT DATA0 OUT DATA0', 'Host packet identifier. Each full-speed isochronous OUT transaction here ends at DATA0; no handshake slot follows.'),
        ('Target', '5:3 _ 5:3 _ 5:3 _ 5:3 _', 'Decimal address:endpoint in each OUT token. Gaps on any lane mark fields that do not apply to that packet.'),
        ('TX', '_ 2010 _ 3010 _ 4010 _ 5010', 'Two payload bytes in hex, low byte first, as sent by the host before channel corruption.'),
        ('Flip', '_ 0 _ 1 _ 0 _ 0', 'Channel stimulus: 1 inverts bit 0 of the first payload byte after the host generates CRC-16. Not a wire field.'),
        ('RX', '_ 2010 _ 3110 _ 4010 _ 5010', 'Payload bytes observed at the device, still in wire order and not yet accepted.'),
        ('CRC16', '_ pass _ fail _ pass _ pass', 'Local result of checking the received payload against its transmitted USB data CRC. The host does not receive this result.'),
        ('Output', '1000 1020 . . . 1040 . 1050', 'Device setpoint register in numeric hex, initially 0x1000. Only a passing payload updates it.'),
        ('Drops', '=0 . . 1 . . . .', 'Local count of rejected data packets since the trace began.')],
       [(2, 'Load one fresh setpoint', 'In frame 20 the host sends OUT to 5:3 and then DATA0. The bytes 20 10 reconstruct 0x1020. CRC passes and the device updates its register. The transaction ends here, with no ACK even on success.', 'Frame,PID,Target,TX,RX,CRC16,Output'),
        (4, 'Contain the bad sample locally', 'In frame 21 the low byte changes from 30 to 31 in transit. The CRC sent for 30 10 does not match 31 10. The receiver counts one drop and holds 0x1020. There is no NAK or other handshake to request a repeat.', 'Frame,TX,Flip,RX,CRC16,Output,Drops'),
        (6, 'Keep time instead of retrying', 'Frame 22 carries the current setpoint, 0x1040, not the missing 0x1030. The host sends DATA0 again because full-speed isochronous senders use DATA0, not because this is a duplicate.', 'Frame,PID,TX,CRC16,Output'),
        (8, 'Separate delivery from scheduling', 'The frame-23 packet passes and loads 0x1050. Four service opportunities produced three updates and one local drop. Observing four host transmissions would not prove four successful deliveries.', 'Frame,PID,TX,RX,Output,Drops')],
       ('What should the host send for this endpoint in frame 22?',
        [('DATA1 with 0x1040 after OUT', 'The value is current, but full-speed isochronous OUT does not alternate data PIDs.'),
         ('DATA0 with 0x1030 after OUT', 'That would replay the missed interval. This source advances every frame without feedback.'),
         ('DATA0 with 0x1040 after OUT', 'The schedule advances by one setpoint, with no retry or data-toggle change.')], 2),
       ('If the payload in frame 22 also failed CRC, what would the output and drop counter show just before and just after the good frame-23 payload?',
        'Before: 0x1020 and two drops, since the last good value came from frame 20. After: 0x1050 and two drops. A good sample updates the register but does not erase the history of missed intervals.'),
       iso_out, ('Output', 3, '1031'),
       timing='Each position is one host packet. A pair shares one frame; intervening bus activity is omitted. Device state reflects the end of each packet.')
