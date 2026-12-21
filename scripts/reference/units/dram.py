"""DDR3 command, PHY and controller examples. Replay consumes decoded WaveDrom rows."""
from kit import decode, entries, lesson


_PDF = ('https://www.alliancememory.com/wp-content/uploads/'
        'AllianceMemory_2G_DDR3_AS4C128M16D3C-93BxN_May2024_Rev1.1_Datasheet.pdf')


def _part(page, detail):
    return (f'Alliance Memory AS4C128M16D3C · Rev. 1.1 · {detail}', f'{_PDF}#page={page}')


def _check(t, i, **expected):
    for name, value in expected.items():
        lane = name.replace('_', ' ')
        assert t[lane][i] == str(value), (i, lane, t[lane][i], value)


def _valid_row(addr):
    # ACT uses A0–A13; READ uses A0–A9 for the column and A10 separately for AP.
    digits = addr[1:]
    return (addr.startswith('R') and digits.isascii() and digits.isdecimal()
            and 0 <= int(digits) < 16384)


def _reserve(bus, first, col):
    # Sequential BL8, low byte = column modulo 256. Each full CK carries two beats.
    assert 0 <= col < 1024 and col % 8 == 0
    for k in range(4):
        assert first + k not in bus
        a = col + 2 * k
        bus[first + k] = f'{a % 256:02X}/{(a + 1) % 256:02X}'


def column_spacing(t):
    fifo, bus = [], {}
    allowed = issued = 0
    for c, arrival in enumerate(t['New col']):
        if arrival != '_':
            fifo.append(int(arrival))
        delay = max(0, allowed - c)
        cmd, col = 'NOP', '_'
        if fifo and not delay:
            cmd, col = 'READ', fifo.pop(0)
            _reserve(bus, c + 6, col)
            allowed = c + 4
            issued += 1
        _check(t, c, CK='P', CCD_left=delay, CMD=cmd, Col=col, Queued=len(fifo),
               DQ_pair=bus.pop(c, '_'))
    assert issued >= 2 and not fifo and not bus


lesson('ddr/column-spacing', 343, 'DDR3 tCCD: issue the next READ before data returns',
       'Find the next column-command slot, then map both READs onto one continuous stream of data.',
       'DDR SDRAM CAS tCCD read to read column spacing latency pipeline BL8 CL',
       'One open row, ready before C0. Sequential BL8, 3 ns CK, additive latency zero, read latency 6 CK and tCCD 4 CK. Each column’s low byte equals its column number in hex. Issue queued reads as soon as possible; no other traffic or pin delays.',
       _part(63, 'p. 63, Fig. 31, READ (BL8) to READ (BL8); pp. 26–27, Table 19'),
       [('CK', 'P P P P P P P P P P P P P P P P', 'Rising command clock. Cn begins at rise n.'),
        ('New col', '_ _ 8 24 _ _ _ _ _ _ _ _ _ _ _ _', 'Decimal start column added to the controller queue before arbitration. An x means no arrival.'),
        ('CCD left', '0 . . 3 2 1 0 3 2 1 0 . . . . .', 'Clocks still to wait before issuing a READ on this edge. Zero permits issue even if earlier data has not arrived.'),
        ('CMD', 'NOP . READ NOP . . READ NOP . . . . . . . .', 'Command accepted at the edge. NOP leaves the command slot unused.'),
        ('Col', '_ _ 8 _ _ _ 24 _ _ _ _ _ _ _ _ _', 'Decimal column sent to the DRAM on READ; x otherwise.'),
        ('Queued', '0 0 0 1 1 1 0 0 0 0 0 0 0 0 0 0', 'Requests still waiting to issue after this edge. Reads in flight no longer count.'),
        ('DQ pair', '_ _ _ _ _ _ _ _ 08/09 0A/0B 0C/0D 0E/0F 18/19 1A/1B 1C/1D 1E/1F', 'Two returned low bytes per CK in transfer order, in hex. An x means neither burst owns that slot.')],
       [(3, 'Start two independent timers', 'The first request arrives at C2 and issues immediately. Add four clocks for the next READ slot, C6. Add six instead for this request’s first data, C8.', 'New col,CMD,Col,CCD left'),
        (6, 'Hold column 24 in the queue', 'At C3 the second request sees three clocks left. C5 is only three intervals after C2, so the controller still has one clock to wait. An empty DQ bus does not grant a command slot.', 'New col,CCD left,Queued,CMD'),
        (8, 'Issue with both bursts still ahead', 'C6 clears the spacing check. READ 24 removes the last queued request and reserves C12 for its first data. No byte has returned yet.', 'CCD left,CMD,Col,Queued,DQ pair'),
        (16, 'Join the two four-clock bursts', 'Column 8 supplies eight beats across C8–C11. At C12 the DRAM moves straight from 0x0F to 0x18, the byte at decimal column 24. Both bursts travel in the same direction; no driver change is needed.', 'DQ pair,CMD')],
       ('At a second operating point with 2 ns CK, CL8, CWL6, AL=0 and tCCD=4 CK, when can the second READ issue after the C2 READ?',
        [('C5', 'C3, C4 and C5 account for only three intervals after C2.'),
         ('C6', 'The four-clock command gap gives C2 + 4 = C6. With AL=0, CL8 puts the first data at C2 + 8 = C10.'),
         ('C10', 'That is the new first-data edge, not the next command slot.')], 1),
       ('At the original latency, suppose column 24 first arrives at C9. Which DQ slots go unused between bursts?',
        'READ 24 can issue at C9 because C6 has passed. Its first data moves to C15. The first burst ends in C11, leaving C12, C13 and C14 unused.'),
       column_spacing, ('DQ pair', 12, '10/11'), unit='cycle',
       timing='Sample arrivals and CCD left at the left CK rise. CMD issues there; Queued is post-issue. DQ spans that CK.')


# With AL=0, bank timing reduces to max(ACT+tRAS, READ+tRTP)+tRP here.
# Cross-check: https://github.com/CMU-SAFARI/ramulator/blob/master/src/DDR3.cpp#L350-L359

def auto_precharge(t):
    row, act, read, until = None, None, None, None
    bus = {}
    closed = reactivated = False
    for c, cmd in enumerate(t['CMD']):
        if read is not None and c >= max(act + 11, read + 4):
            assert row is not None and until is None
            row, read, until = None, None, c + 5
        if until is not None and c >= until:
            until, closed = None, True
        can_act = row is None and until is None and (act is None or c >= act + 16)
        addr, ap = t['Addr'][c], t['Read AP'][c]
        if cmd == 'ACT':
            assert can_act and _valid_row(addr) and ap == '_'
            row, act = addr, c
            reactivated |= closed
        elif cmd == 'READ':
            assert row is not None and c >= act + 5 and read is None
            assert addr.startswith('C') and ap in ('0', '1')
            _reserve(bus, c + 6, int(addr[1:]))
            if ap == '1':
                read = c
        else:
            assert cmd == 'NOP' and addr == ap == '_'
        _check(t, c, CK='P', ACT_OK=int(can_act), Bank=row or ('PRE' if until is not None else 'Idle'),
               RAS_left=max(0, act + 11 - c) if row else '_',
               RTP_left=max(0, read + 4 - c) if read is not None else '_',
               AP_armed=int(read is not None), RP_left=until - c if until is not None else '_',
               DQ_pair=bus.pop(c, '_'))
    assert reactivated and row is not None and read is None and until is None and not bus


lesson('ddr/auto-precharge', 340, 'DDR3 READ with auto-precharge: when is the bank free?',
       'Use the row and read deadlines to locate the internal precharge, then decide when another row can open.',
       'DDR RDA A10 AP auto precharge READ tRTP tRAS tRP tRC ACT row active bank',
       'One idle bank, 3 ns CK, zero additive latency, sequential BL8 and read latency 6 CK. Whole-clock limits: tRCD 5, tRAS 11, tRTP 4, tRP 5 and tRC 16. The model starts internal precharge at the first eligible edge. Low bytes equal column numbers; no other traffic.',
       _part(6, 'p. 6, A10/AP; p. 26, Table 19; p. 66, Fig. 40, READ to PRECHARGE'),
       [('CK', 'P P P P P P P P P P P P P P P P P', 'Command clock. One complete CK starts at each rising edge.'),
        ('CMD', 'ACT NOP . . . READ NOP . . . . . . . . . ACT', 'External commands only. ACT opens a row; NOP issues nothing. There is no external PRE in this sequence.'),
        ('Addr', 'R3 _ _ _ _ C8 _ _ _ _ _ _ _ _ _ _ R7', 'Row on ACT or decimal start column on READ. Here C8 means column 8, not clock 8. An x means no address.'),
        ('Read AP', '_ _ _ _ _ 1 _ _ _ _ _ _ _ _ _ _ _', 'A10 as sampled on READ: 1 requests automatic precharge. An x means the READ flag does not apply.'),
        ('RAS left', '11 10 9 8 7 6 5 4 3 2 1 _ _ _ _ _ 11', 'CK remaining in the minimum active time of the open row; x when no row is active.'),
        ('RTP left', '_ _ _ _ _ 4 3 2 1 0 . _ _ _ _ _ _', 'CK until the read permits precharge. Zero can coexist with a pending row delay; x outside the pending request.'),
        ('AP armed', '0 0 0 0 0 1 1 1 1 1 1 0 0 0 0 0 0', 'Internal request latched from READ until the bank begins precharging.'),
        ('Bank', 'R3 . . . . . . . . . . PRE . . . . R7', 'Post-edge bank state. PRE denotes internal precharge in progress, not a command on the pins.'),
        ('RP left', '_ _ _ _ _ _ _ _ _ _ _ 5 4 3 2 1 _', 'Remaining precharge time in CK; x outside the precharge interval.'),
        ('ACT OK', '1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1', 'Whether the bank can accept ACT at this edge, before applying the command.'),
        ('DQ pair', '_ _ _ _ _ _ _ _ _ _ _ 08/09 0A/0B 0C/0D 0E/0F _ _', 'Two low bytes returned per CK in hex, earlier beat first. An x means no read data.')],
       [(5, 'Start the minimum row lifetime', 'ACT opens R3 at C0. The row must stay active for 11 clocks, but tRCD allows its first READ after only five. These limits protect different operations.', 'CMD,Addr,Bank,RAS left'),
        (9, 'Ask for a close, not an idle bank', 'READ at C5 samples A10 high. That arms auto-precharge and starts the four-clock minimum from READ to precharge eligibility (tRTP). R3 is still active and has six clocks left on its own timer.', 'CMD,Read AP,AP armed,RTP left,RAS left'),
        (11, 'Let the later deadline win', 'At C9 the read no longer blocks precharge, but the row needs two more clocks. The internal start is max(0 + 11, 5 + 4) = C11. No second command is needed.', 'RTP left,RAS left,AP armed,Bank'),
        (16, 'Separate the bank from the output pipeline', 'At C11 the bank starts precharging while the first pair 08/09 reaches DQ. The DRAM can finish returning the buffered burst through C14. Even C15 still has one precharge clock left.', 'CMD,Bank,RP left,DQ pair,ACT OK'),
        (17, 'Reuse the bank at C16', 'C11 plus five clocks gives C16, also 16 clocks after the original ACT. Both tRP and tRC are satisfied. The controller opens R7 on that same edge.', 'ACT OK,CMD,Addr,Bank')],
       ('Move the READ with AP to C9, keeping the ACT at C0. When can another ACT first use this bank?',
        [('C13', 'C9 + 4 gives the start of precharge. The bank still needs tRP.'),
         ('C16', 'The original row-cycle limit is met, but the later READ moves the close to C13.'),
         ('C18', 'The read deadline C13 now wins over C11. Five more clocks make the bank available at C18.')], 2),
       ('How late could the READ move from C5 without moving the C16 ACT? Where would its first data fall?',
        'Precharge must still start at C11. Subtract tRTP = 4 to get C7, two clocks later than shown. With six clocks of read latency the first data then appears at C13.'),
       auto_precharge, ('Bank', 11, 'R3'), unit='cycle',
       timing='At each left CK rise, expire timers, test ACT OK, then sample CMD. Bank and counters show the result; DQ spans the CK.')


def _geometry_sanity():
    # Only change freshly decoded copies, never the lesson waveforms.
    def probe(name, edits, *, legal=False):
        item = next(e for e in entries if e['id'] == name)
        rows = decode(item['wave'])
        for lane, cycle, value in edits:
            rows[lane][cycle] = value
        if legal:
            return item['simulate'](rows)
        try:
            item['simulate'](rows)
        except AssertionError:
            return
        raise AssertionError((name, 'accepted invalid address', edits))

    # Both aliases return the same low bytes as column 8. Match the issued column too.
    for addr in ('C1032', 'C-248'):
        probe('ddr/auto-precharge', [('Addr', 5, addr)])
        probe('ddr/column-spacing', [('New col', 2, addr[1:]), ('Col', 2, addr[1:])])
    # The final ACT changes Bank at the same edge. Keep it consistent with Addr.
    for row in ('R0', 'R16383', 'R-1', 'R16384', 'R', 'Rx'):
        probe('ddr/auto-precharge', [('Addr', 16, row), ('Bank', 16, row)],
              legal=row in ('R0', 'R16383'))


_geometry_sanity()


def dqs_write(t):
    # Measure the eye from actual byte transitions, using the trace end as the final boundary.
    dq = t['DQ']
    boundaries = [0] + [i for i in range(1, len(dq)) if dq[i] != dq[i - 1]] + [len(dq)]
    prev, latched, count = '0', '_', 0
    for i, level in enumerate(t['DQS']):
        assert level in ('0', '1') and 0 <= int(dq[i], 16) <= 255
        edge = ds = dh = '_'
        if level != prev:
            assert count + 1 < len(boundaries)
            start, end = boundaries[count:count + 2]
            before, after = (i - start) * 500, (end - i) * 500
            assert before + after == 1000 and before == after
            ds, dh = before - 200, after - 150
            assert min(ds, dh) >= 0
            edge = 'rise' if level == '1' else 'fall'
            latched, count = dq[i], count + 1
        _check(t, i, Edge=edge, Sample=latched, Beats=count, DS_spare=ds, DH_spare=dh)
        prev = level
    assert count == len(boundaries) - 1 == 8 and prev == '0'


lesson('ddr/dqs-write', 350, 'DDR write capture: center DQS in each data eye',
       'Follow both edges of the controller’s strobe at the DRAM pins and measure setup and hold slack separately.',
       'DDR PHY source synchronous write DQS DQ center aligned strobe data eye setup hold tDS tDH UI',
       'One unmasked BL8 write, one byte lane at the receiver. The controller drives DQ and DQS. Each byte changes at the start of a 1 ns unit interval (UI); the last ends at 8 ns. DQS starts low. Illustrative setup and hold requirements are 200 ps and 150 ps, not part limits. Omit preamble, postamble, skew and analog thresholds.',
       _part(67, 'p. 67, Fig. 42, Write Timing Definition; p. 60, Table 43, Data Setup and Hold Base'),
       [('DQS', '0 1 1 0 0 1 1 0 0 1 1 0 0 1 1 0', 'Controller-supplied write strobe, shown as one logical level of the differential pair. Both transitions capture data.'),
        ('DQ', '3C . A5 . 59 . 96 . 2D . D2 . 87 . 78 .', 'Hex byte at the DRAM pins. Each byte holds across two 500 ps steps.'),
        ('Edge', '_ rise _ fall _ rise _ fall _ rise _ fall _ rise _ fall', 'Detected DQS transition at the start of the step; x means no capture.'),
        ('Sample', '_ 3C . A5 . 59 . 96 . 2D . D2 . 87 . 78', 'Most recently latched byte, held until the next strobe edge. An x precedes the first capture.'),
        ('Beats', '0 1 . 2 . 3 . 4 . 5 . 6 . 7 . 8', 'Number of bytes captured in this burst, including the current edge.'),
        ('DS spare', '_ 300 _ 300 _ 300 _ 300 _ 300 _ 300 _ 300 _ 300', 'Setup slack in ps: time since the previous DQ boundary minus 200 ps. An x means no edge to measure.'),
        ('DH spare', '_ 350 _ 350 _ 350 _ 350 _ 350 _ 350 _ 350 _ 350', 'Hold slack in ps: time to the next DQ boundary minus 150 ps. An x means no edge to measure.')],
       [(2, 'Measure the first eye', 'DQ carries 3C from 0 to 1 ns. DQS rises at 0.5 ns, leaving 500 ps on either side. Subtract the two requirements separately: 300 ps of setup slack and 350 ps of hold slack.', 'DQ,DQS,Edge,DS spare,DH spare'),
        (4, 'Capture again on the falling edge', 'At 1 ns DQ changes to A5, but Sample still says 3C. DQS falls at 1.5 ns and the receiver takes A5. Waiting for another rising edge would skip this byte.', 'DQ,DQS,Sample,Beats'),
        (8, 'Read the receiver, not the incoming bus', 'At 3 ns the fourth byte, 96, is already on DQ. Sample still holds 59 from the rise at 2.5 ns. The fall at 3.5 ns advances the count to four.', 'DQS,DQ,Edge,Sample,Beats'),
        (16, 'Finish eight captures in four strobe periods', 'The last falling edge at 7.5 ns takes 78. DQ stays valid to 8 ns, so the last beat has the same hold allowance as the first. The strobe selects the sample instants, not the command clock.', 'DQS,DQ,Sample,Beats,DH spare')],
       ('At 6.0 ns, just after DQ changes to 87 but before the next strobe edge, what does Sample hold?',
        [('D2', 'The fall at 5.5 ns took D2. The next rise is at 6.5 ns.'),
         ('87', 'That is the new input byte. The receiver has not sampled it yet.'),
         ('2D', 'The rise at 4.5 ns took 2D, but the following fall already replaced it.')], 0),
       ('Suppose every DQS transition arrives 200 ps later while DQ stays fixed. Which side now has less slack?',
        'The edge moves to 700 ps into each UI. Setup slack grows to 700 − 200 = 500 ps. Hold slack falls to 300 − 150 = 150 ps, so hold is tighter.'),
       dqs_write, ('Sample', 7, '59'), unit='step',
       timing='One step is 500 ps; step n begins at n × 0.5 ns. A DQS change at the left boundary updates Sample and Beats immediately.')


def self_refresh(t):
    cells = {('R2', 'C8'): 'A65C'}
    prev_ck, prev_cke, entered, exited = -1, '1', None, None
    row, act, due, word = None, None, None, None
    validated = False
    for i, token in enumerate(t['CK index']):
        c = int(token)
        assert c > prev_ck and (prev_ck >= 0 or c == 0)
        cke, code, addr = t['CKE'][i], t['Code'][i], t['Addr'][i]
        assert cke in ('0', '1') and (due is None or c <= due)
        action = code
        if (prev_cke, cke) == ('1', '0'):
            assert code == 'REF' and entered is None and row is due is None
            entered, action = c, 'SRE'
        elif (prev_cke, cke) == ('0', '0'):
            assert code == 'NOP' and entered is not None and exited is None
            action = '_'
        elif (prev_cke, cke) == ('0', '1'):
            assert code == 'NOP' and c - entered >= 4
            exited, action = c, 'SRX'
        elif code == 'ACT':
            assert exited is not None and c >= exited + 68 and row is None and _valid_row(addr)
            row, act = addr, c
        elif code == 'READ':
            assert row is not None and c >= max(act + 6, exited + 512) and due is None
            assert (row, addr) in cells
            due, word = c + 6, cells[row, addr]
        else:
            assert code == 'NOP'
        if code not in ('ACT', 'READ'):
            assert addr == '_'
        returned = '_'
        if c == due:
            assert cke == '1' and not validated
            returned, due, validated = word, None, True
        xs = max(0, exited + 68 - c) if exited is not None else '_'
        dll = max(0, exited + 512 - c) if exited is not None else '_'
        _check(t, i, Action=action, In_SR=int(cke == '0'), XS_left=xs, DLL_left=dll,
               RCD_left=max(0, act + 6 - c) if act is not None else '_', First_DQ=returned)
        prev_cke, prev_ck = cke, c
    assert entered is not None and exited is not None and validated and due is None


lesson('ddr/self-refresh', 355, 'DDR3 self-refresh: wake the rank and read a retained word',
       'Decode entry and exit from CKE, then distinguish the first legal ACT from the first READ that needs a locked DLL.',
       'DDR SDRAM CKE SRE SRX self refresh REF tXS tXSDLL DLL retention tRFC exit',
       'All banks precharged with tRP met and no postponed refreshes outstanding. CKE starts high. R2 column 8 holds 0xA65C. Full-array retention, supplies valid, ODT off, stable 2.5 ns CK throughout, no recalibration due. DLL enabled in normal operation. Minimum stay 4 CK, tXS 68 CK, tXSDLL 512 CK, tRCD and read latency each 6 CK, zero additive latency. Only the first data word is shown.',
       _part(45, 'pp. 44–45, Refresh Command and Self-Refresh Operation; pp. 26–28, Table 19'),
       [('CK index', '0 1 2 4000 4001 4068 4069 4075 4512 4513 4519', 'Absolute rising-edge number. The gaps compress long runs of unchanged CKE and NOP codes.'),
        ('CKE', '1 0 0 0 1 1 1 1 1 1 1', 'Clock enable at the DRAM. Its previous and current samples qualify the command code.'),
        ('Code', 'NOP REF NOP . NOP . ACT NOP . READ NOP', 'Command-pin pattern before decoding CKE. REF here describes the pin combination, not necessarily an ordinary refresh.'),
        ('Addr', '_ _ _ _ _ _ R2 _ _ C8 _', 'Selected row or decimal column for the one bank under test. An x means no address needed.'),
        ('Action', 'NOP SRE _ _ SRX NOP ACT NOP NOP READ NOP', 'Decoded operation. SRE enters self-refresh; SRX leaves it. An x means the command pins are ignored during sleep.'),
        ('In SR', '0 1 1 1 0 0 0 0 0 0 0', 'Rank in self-refresh after this edge. Returning to zero does not make every command legal.'),
        ('XS left', '_ _ _ _ 68 1 0 . . . .', 'CK remaining before commands not needing a locked delay-locked loop (DLL), including ACT. An x precedes exit.'),
        ('DLL left', '_ _ _ _ 512 445 444 438 1 0 .', 'CK remaining on the self-refresh exit limit for DLL-dependent commands such as READ; x before exit.'),
        ('RCD left', '_ _ _ _ _ _ 6 0 . . .', 'CK from ACT still needed before the row can supply a READ. An x means no active row.'),
        ('First DQ', '_ _ _ _ _ _ _ _ _ _ A65C', 'First 16-bit read word in hex. An x means no first word is due.')],
       [(2, 'Decode the falling CKE sample', 'At C1 the REF pin pattern coincides with CKE going low. The idle rank enters self-refresh. With CKE held high, that same pattern would instead request one ordinary REF and its tRFC wait.', 'CK index,CKE,Code,Action,In SR'),
        (4, 'Leave refresh to the device', 'CKE stays low through C4000. The DRAM’s internal timer maintains the array; the controller issues no periodic REF or data commands. The two displayed samples cover many clock edges.', 'CK index,CKE,Action,In SR'),
        (7, 'Restart the command path', 'CKE rises with NOP at C4001, after 4000 CK or 10 µs asleep. For ACT, tXS is max(5 CK, 160 ns + 10 ns) = 68 CK. C4068 is one clock early; C4069 opens R2.', 'CK index,CKE,Action,XS left,DLL left,Addr'),
        (9, 'Check the other exit timer', 'By C4075 the row has met tRCD, but the DLL still needs 438 clocks. Both exit timers started at C4001, not at ACT. At C4512 just one clock remains.', 'CK index,RCD left,DLL left,Action'),
        (11, 'Read the retained word', 'C4001 + 512 = C4513. With both the row and DLL ready, READ selects column 8. Six clocks later the first word is A65C, matching the value stored before sleep.', 'CK index,DLL left,Action,Addr,First DQ')],
       ('If ACT slips to C4510 while SRX remains at C4001, what is the first legal READ edge?',
        [('C4513', 'The DLL is ready, but only three clocks have passed since ACT.'),
         ('C4516', 'Use the later of C4001 + 512 and C4510 + 6. Row readiness now sets the limit.'),
         ('C4522', 'That is the first data edge if READ issues at C4516, not the command edge.')], 1),
       ('Suppose the controller waits for the DLL before issuing ACT at C4513. When does the first word arrive, and what did early activation save?',
        'ACT at C4513 permits READ at C4519 and data at C4525. Opening R2 during DLL recovery in the trace hides six clocks of tRCD, saving 15 ns.'),
       self_refresh, ('Action', 1, 'REF'), unit='position',
       timing='Each position samples one selected CK rise. Use CK index for elapsed time, not column count. Actions and timers are post-edge.')


def ready_queue(t):
    # A closed bank needs ACT first. Open banks keep their row throughout this read-only trace.
    rows, ready_at = {0: None, 1: 'R7'}, {1: 0}
    targets = {0: 'R3', 1: 'R7'}
    queue, pending, tags, finished = [], {}, set(), set()
    next_read = 0
    bypassed = False
    for c, tag in enumerate(t['Arrive']):
        target = t['Target'][c]
        if tag != '_':
            assert tag not in tags and len(tag) == 1
            bank, col = target.split(':')
            bank, col = int(bank[1:]), int(col)
            assert bank in targets and col % 8 == 0 and 0 <= col < 128
            tags.add(tag)
            queue.append((tag, bank, col))
        else:
            assert target == '_'
        local = [r for r in queue if rows[r[1]] == targets[r[1]] and c >= ready_at[r[1]]]
        gap = max(0, next_read - c)
        cmd, issued = 'NOP', '_'
        if local and not gap:
            request = local[0]
            bypassed |= request != queue[0]
            queue.remove(request)
            issued, bank, col = request
            cmd = f'RD{bank}'
            next_read = c + 4
            assert c + 6 not in pending
            pending[c + 6] = (issued, f'{128 * bank + col:02X}')
        else:
            # One command slot: a ready READ has priority over preparing a closed bank.
            for _, bank, _ in queue:
                if rows[bank] is None:
                    rows[bank], ready_at[bank] = targets[bank], c + 5
                    cmd = f'ACT{bank}'
                    break
        out, data = pending.pop(c, ('_', '_'))
        if out != '_':
            assert out in tags and out not in finished
            finished.add(out)
        _check(t, c, CK='P', Local=''.join(r[0] for r in local) or '_', CCD_left=gap,
               CMD=cmd, Issued=issued, Waiting=''.join(r[0] for r in queue) or '_',
               Tag_out=out, First_DQ=data)
    assert bypassed and not queue and not pending and tags == finished


lesson('ddr/queue', 358, 'DDR read queue: let a ready bank pass a waiting one',
       'Choose among independent reads using bank readiness, shared command spacing and age. Follow the tags back to their first words.',
       'DDR DRAM controller FR-FCFS first ready first come first served bank scheduling queue row hit bypass reordering tags tCCD',
       'One rank, independent tagged reads, one command per CK. B0 starts closed and targets R3; B1 already has R7 ready. Admit arrivals before arbitration. Issue the oldest eligible READ, otherwise open a needed closed bank. At 3 ns per CK use tRCD 5, tCCD 4, read latency 6 and BL8. Show only first words; low byte = 128 × bank + decimal column. No conflicts, writes or ordering barriers.',
       ('CMU SAFARI · Ramulator, Scheduler.h · FRFCFS comparator, lines 166–178',
        'https://github.com/CMU-SAFARI/ramulator/blob/master/src/Scheduler.h#L166-L178'),
       [('CK', 'P P P P P P P P P P P P P P P P P', 'One rising edge per command slot.'),
        ('Arrive', 'A _ B C _ _ _ _ _ _ _ _ _ _ _ _ _', 'New controller request tag. An x means no arrival. Tags are not DDR command pins.'),
        ('Target', 'B0:8 _ B1:8 B1:16 _ _ _ _ _ _ _ _ _ _ _ _ _', 'Bank and decimal column of the new request. Each bank has one target row; x means no request.'),
        ('Local', '_ _ B C . AC . C . . . _ _ _ _ _ _', 'Oldest first: tags with their row open and tRCD met, before testing shared tCCD. An x means none.'),
        ('CCD left', '0 . . 3 2 1 0 3 2 1 0 3 2 1 0 . .', 'Clocks still blocking a READ anywhere in this rank at the current edge, before issue.'),
        ('CMD', 'ACT0 NOP RD1 NOP . . RD0 NOP . . RD1 NOP . . . . .', 'Decoded bank command. ACT0 opens R3 in B0. RD0 and RD1 read the indicated bank. NOP leaves the slot free.'),
        ('Issued', '_ _ B _ _ _ A _ _ _ C _ _ _ _ _ _', 'Tag removed for a READ, or x if none. ACT prepares a bank but does not remove a read.'),
        ('Waiting', 'A . . AC . . C . . . _ _ _ _ _ _ _', 'Unissued tags after arbitration, oldest first. An x means the queue is empty, not necessarily that all data has arrived.'),
        ('Tag out', '_ _ _ _ _ _ _ _ B _ _ _ A _ _ _ C', 'Controller tag recovered from the scheduled return slot; x when no burst starts.'),
        ('First DQ', '_ _ _ _ _ _ _ _ 88 _ _ _ 08 _ _ _ 90', 'Low byte of the first word of each burst, in hex. An x hides other beats as well as idle slots.')],
       [(2, 'Prepare the older request', 'A arrives at C0 for a closed B0. ACT0 starts opening R3 but leaves A queued. It will take five clocks before A passes the bank-local test.', 'Arrive,Target,Local,CMD,Waiting'),
        (5, 'Use a different bank', 'At C2, B hits the open row in B1. It can issue immediately while A waits for B0. C arrives at C3 for that same ready bank, but B’s READ has started a rank-wide four-clock gap.', 'Arrive,Local,CCD left,CMD,Issued,Waiting'),
        (7, 'Break the tie by age', 'At C5 both A and C are locally ready, yet one clock of tCCD remains. At C6 the shared slot opens. A arrived first, so RD0 takes it and only C remains queued.', 'Local,CCD left,Issued,CMD,Waiting'),
        (11, 'Match the younger request’s data', 'B issued at C2, so the controller associates C8’s 0x88 with B, not the oldest arrival A. At C10 it issues C. Waiting is now empty even though two first words are still due.', 'Issued,Waiting,Tag out,First DQ'),
        (17, 'Retire the remaining first words', 'A returns 0x08 at C12 and C returns 0x90 at C16. The order B, A, C follows issue plus six clocks. The controller tracks those slots; the DRAM does not echo request tags.', 'Tag out,First DQ,CMD')],
       ('If B0 instead becomes locally ready at C7 and everything else stays the same, who gets the C6 READ slot?',
        [('A', 'A is oldest but still cannot issue to B0 at C6.'),
         ('Nobody', 'The command gap from C2 has expired, and B1 still has a request ready.'),
         ('C', 'C can use B1 at C6. A then waits for the next shared slot at C10.')], 2),
       ('With the original timings, suppose a strict FIFO never bypasses its head. When do the three READs issue and how much later does the final first word arrive?',
        'A waits until C5. The four-clock gaps put B at C9 and C at C13. Adding six clocks gives C19 for the last first word, three clocks later than C16 in the ready-first schedule.'),
       ready_queue, ('Tag out', 12, 'C'), unit='cycle',
       timing='At the left CK rise admit arrivals, test Local and CCD left, then issue one command. Waiting is post-issue. Returns mark burst starts.')
