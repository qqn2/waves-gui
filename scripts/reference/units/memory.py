"""Decoded DDR schedules and a synchronous single-port SRAM, with offline replay."""
from kit import lesson


_DDR3 = ('https://www.alliancememory.com/wp-content/uploads/'
         'AllianceMemory_2G_DDR3_AS4C128M16D3C-93BxN_May2024_Rev1.1_Datasheet.pdf')


def _ddr_ref(page, subject):
    return (f'Alliance Memory AS4C128M16D3C · Rev. 1.1, p. {page} · {subject}',
            f'{_DDR3}#page={page}')


def _check(t, i, lane, value):
    assert t[lane][i] == str(value), (i, lane, t[lane][i], value)


def _pair(base, offset):
    """Two consecutive low bytes from a burst buffer, earlier beat first."""
    first = base + 2 * offset
    return f'{first:02X}/{first + 1:02X}'


def burst(t):
    latency, length = 4, 8
    row = [0xA0 + col for col in range(16)]
    start = base = None
    pending = delivered = 0
    for h, cmd in enumerate(t['CMD']):
        _check(t, h, 'CK', 1 - h % 2)
        if cmd == 'READ':
            assert h % 2 == 0 and start is None
            assert t['Col'][h] in ('0', '8')
            base = int(t['Col'][h])
            start = h + 2 * latency
            pending = length
        else:
            assert cmd == ('_' if h % 2 else 'NOP')
            _check(t, h, 'Col', '_')
        edge = beat = data = '_'
        if start is not None and h >= start and pending:
            beat = length - pending
            assert h - start == beat
            edge = 'rise' if beat % 2 == 0 else 'fall'
            data = f'{row[base + beat]:02X}'
            pending -= 1
            delivered += 1
        _check(t, h, 'DQS edge', edge)
        _check(t, h, 'Beat', beat)
        _check(t, h, 'DQ byte', data)
        _check(t, h, 'Due', pending)
    assert delivered == length and not pending and h >= start + length


lesson('ddr/burst', 348, 'DDR BL8: eight transfers from one READ',
       'Count DQS edges to find the last byte of a burst and the first free half-cycle on DQ.',
       'DDR SDRAM BL8 burst length double data rate DQ DQS read latency strobe beat',
       'One ready, open row; fixed sequential BL8 from aligned column 8. Its low byte at column n is 0xA0 + n. Read latency is an illustrative 4 CK, not a part setting. Only the low byte lane is shown; no other traffic, strobe preamble, postamble or pin delays.',
       _ddr_ref(40, 'Fig. 16, READ Burst Operation (BL8)'),
       [('CK', '1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0',
         'Command clock, low before H0. Each high/low pair spans one CK period.'),
        ('CMD', 'READ _ NOP _ NOP _ NOP _ NOP _ NOP _ NOP _ NOP _ NOP _',
         'Decoded command on a CK rise. NOP issues nothing; x on a falling edge means no command sample.'),
        ('Col', '8 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _',
         'Decimal starting column on READ. An x means no column address applies.'),
        ('DQS edge', '_ _ _ _ _ _ _ _ rise fall rise fall rise fall rise fall _ _',
         'Data-bearing edges of the DRAM read strobe, not its electrical level. An x marks no transfer.'),
        ('Beat', '_ _ _ _ _ _ _ _ 0 1 2 3 4 5 6 7 _ _',
         'Zero-based transfer index within this response. An x means no beat.'),
        ('DQ byte', '_ _ _ _ _ _ _ _ A8 A9 AA AB AC AD AE AF _ _',
         'Hex value on DQ[7:0] for the indicated beat. An x means no payload, not a byte of zeros.'),
        ('Due', '8 . . . . . . . 7 6 5 4 3 2 1 0 . .',
         'Scoreboard count of beats still owed after the command or transfer in this slot.')],
       [(2, 'Reserve eight transfers',
         'READ at H0 supplies column 8 once. The request adds eight beats to Due. H1 is the low half of the same CK, not a second command opportunity.', 'CK,CMD,Col,Due'),
        (8, 'Convert latency to half-cycles',
         'Four CK from H0 is eight half-cycles. The NOPs at H2, H4 and H6 leave all eight beats outstanding. No strobe edge has carried data yet.', 'CK,CMD,DQS edge,Due'),
        (12, 'Count both strobe edges',
         'H8 and H9 carry A8 and A9 on opposite DQS edges. H10 and H11 add AA and AB. Two CK have delivered four bytes on this lane, even though both command slots say NOP.', 'CMD,DQS edge,Beat,DQ byte,Due'),
        (16, 'Finish on beat 7',
         'H12 through H15 carry AC through AF. The last index is 7 because the count started at 0. Due falls to zero on the falling strobe edge at H15.', 'DQS edge,Beat,DQ byte,Due'),
        (18, 'Locate the first unused slot',
         'H16 is the first slot outside the response. The data interval [H8, H16) used eight half-cycles, or four CK. A free data slot alone does not authorize another driver to take over.', 'CK,DQS edge,DQ byte,Due')],
       ('Which transfer occupies H13?',
        [('Beat 4 · AC', 'AC occupies H12. The falling edge one half-cycle later also transfers data.'),
         ('Beat 5 · AD', '13 − 8 = 5. Add that offset to column 8 to get column 13, whose low byte is AD.'),
         ('Beat 6 · AE', 'AE arrives at H14. The sixth transfer at H13 has index 5, not 6.')], 1),
       ('Move READ to H4 and use a five-CK read latency. Where do the first and last beats fall, and how much data crosses a full 16-bit bus?',
        'Beat 0 starts at H4 + 10 = H14. Beat 7 occupies H21; H22 is free of this burst. Eight 16-bit transfers deliver 128 bits, or 16 bytes, still in four CK.'),
       burst, ('DQ byte', 13, 'AE'), unit='half-cycle',
       timing='Hn starts at n/2 CK. Sample CMD at the left of even slots. DQS marks nominal data slots; Due is post-slot.')


def write_recovery(t):
    rcd, ras, wl, length, wr, rp = 2, 6, 2, 8, 3, 2
    act = first = past = pre = None
    sent = 0
    for c, cmd in enumerate(t['CMD']):
        _check(t, c, 'CK', 'P')
        addr = '_'
        if cmd == 'ACT':
            assert act is None
            act, addr = c, 'R5'
        elif cmd == 'WRITE':
            assert act is not None and c >= act + rcd and first is None and pre is None
            first, addr = c + wl, 'C8'
            past = first + length // 2
        else:
            assert cmd in ('PRE', 'NOP')
        _check(t, c, 'Addr', addr)
        pair = '_'
        if first is not None and first <= c < past:
            assert pre is None and sent == 2 * (c - first)
            pair = _pair(0x10, sent // 2)
            sent += 2
        active = act is not None and pre is None
        ras_left = max(0, act + ras - c) if active else '_'
        wr_left = max(0, past + wr - c) if active and past is not None and c >= past else '_'
        can_close = active and ras_left == 0 and wr_left == 0
        assert (cmd == 'PRE') == can_close  # Close at the first eligible edge.
        if can_close:
            assert sent == length
            pre = c
        if pre is not None:
            bank = 'Closing' if c < pre + rp else 'Idle'
        elif act is not None:
            bank = 'Opening' if c < act + rcd else 'Open'
        else:
            bank = 'Idle'
        _check(t, c, 'DQ pair', pair)
        _check(t, c, 'RAS left', ras_left)
        _check(t, c, 'WR left', wr_left)
        _check(t, c, 'PRE ok', int(can_close))
        _check(t, c, 'Bank', bank)
    assert sent == length and pre == max(act + ras, past + wr) and c >= pre + rp


lesson('ddr/write-recovery', 336, 'DDR write recovery: when can PRE close the bank?',
       'Find the first precharge edge by comparing the row’s minimum active time with recovery after the last write data.',
       'DDR SDRAM write burst BL8 tWR tRAS tRP tRCD WL precharge recovery',
       'One initially idle bank, one unmasked BL8 store to R5:C8, no auto-precharge. The controller sends low bytes 0x10 through 0x17 and closes at the first opportunity. Illustrative CK counts: tRCD 2, tRAS 6, write latency (WL) 2, tWR 3 and tRP 2. No other timing limits modeled.',
       _ddr_ref(70, 'Fig. 48, note 5 · tWR reference edge after BL8 data'),
       [('CK', 'P P P P P P P P P P P P P P', 'Command clock. Cn starts at rising edge n.'),
        ('CMD', 'ACT NOP WRITE NOP NOP NOP NOP NOP NOP NOP NOP PRE NOP NOP',
         'ACT selects the row, WRITE requests the burst and PRE starts closing the bank. NOP gives no new command.'),
        ('Addr', 'R5 _ C8 _ _ _ _ _ _ _ _ _ _ _',
         'R5 is row 5; C8 here means column 8, not a cycle number. An x means no row or column operand.'),
        ('DQ pair', '_ _ _ _ 10/11 12/13 14/15 16/17 _ _ _ _ _ _',
         'Controller write data on DQ[7:0], two hex bytes per CK in transfer order. An x means no data transfer.'),
        ('RAS left', '6 5 4 3 2 1 0 . . . . . _ _',
         'CK remaining to ACT + tRAS, including the initial load on ACT. An x means the row is already closing or idle.'),
        ('WR left', '_ _ _ _ _ _ _ _ 3 2 1 0 _ _',
         'CK remaining to the write-recovery deadline. An x before the burst ends means not started, not zero; after PRE the check is retired.'),
        ('PRE ok', '0 0 0 0 0 0 0 0 0 0 0 1 0 0',
         'Scheduler eligibility for this store’s PRE at the current edge. Both limits must have expired.'),
        ('Bank', 'Opening . Open . . . . . . . . Closing . Idle',
         'Bank state after the command. Open permits the modeled column access; Idle means precharge has completed.')],
       [(3, 'Set two different clocks running',
         'ACT at C0 sets the minimum active deadline at C6. WRITE at C2 meets tRCD and starts the two-CK wait for data. It does not start write recovery.', 'CMD,Addr,Bank,RAS left'),
        (8, 'Deliver the entire store',
         'C4 carries 10 then 11. By C6 the active-time limit has expired, but the controller still has four bytes to send. C7 carries 16 then 17, with the last beat in the second half of that CK.', 'CMD,DQ pair,RAS left,PRE ok'),
        (11, 'Start recovery at the burst boundary',
         'C8 is the first rising edge after the final data beat. Load three CK here. At C10 only 10 − 8 = 2 CK have elapsed, so WR left is still 1 even though DQ is quiet.', 'DQ pair,WR left,RAS left,PRE ok'),
        (14, 'Take the later deadline',
         'The later of C0 + 6 and C8 + 3 is C11. PRE starts closing the bank on that edge. Recovery allowed PRE; it did not pay the separate two-CK precharge time. The bank reaches Idle at C13.', 'CMD,WR left,PRE ok,Bank')],
       ('Keep WRITE at C2 but increase WL to 3 CK. What is the earliest PRE?',
        [('C8', 'C8 now carries the last pair. The recovery counter cannot start until C9.'),
         ('C11', 'C11 used the original data timing. Increasing WL shifts the whole burst one CK later.'),
         ('C12', 'Data occupies [C5, C9). The C9 boundary plus three CK gives C12, later than the C6 active-time limit.')], 2),
       ('Restore the original burst, but set tRAS to 12 CK and tRP to 3 CK. Which constraint sets PRE, and when can the bank next accept ACT?',
        'Write recovery still clears at C11. The active-time limit now wins at C0 + 12 = C12, so issue PRE at C12. Three more CK put the next ACT at C15 under these limits.'),
       write_recovery, ('WR left', 10, '0'), unit='cycle',
       timing='Sample CMD at the left CK rise. Counts apply at that edge, Bank is post-command, and DQ pairs span the following CK.')


def turnaround(t):
    rl, wl, guard, length = 6, 3, 1, 8
    span = length // 2
    rd = wr = None
    queued = False
    reads = writes = 0
    for c, req in enumerate(t['Request']):
        _check(t, c, 'CK', 'P')
        cmd, wait = 'NOP', '_'
        if req == 'RD':
            assert rd is None and not queued
            cmd, rd = 'READ', c + rl
        elif req == 'WR':
            assert rd is not None and not queued and wr is None
            queued = True
        else:
            assert req == '_'
        if queued:
            wait = max(0, rd + span + guard - (c + wl))
            if wait == 0:
                assert cmd == 'NOP'
                cmd, wr, queued = 'WRITE', c + wl, False
        reading = rd is not None and rd <= c < rd + span
        turning = rd is not None and rd + span <= c < rd + span + guard
        writing = wr is not None and wr <= c < wr + span
        assert sum((reading, turning, writing)) <= 1
        owner, pair = 'None', '_'
        if reading:
            owner, pair = 'DRAM', _pair(0x20, reads // 2)
            reads += 2
        if writing:
            assert reads == length and c >= rd + span + guard
            owner, pair = 'Ctrl', _pair(0x40, writes // 2)
            writes += 2
        _check(t, c, 'CMD', cmd)
        _check(t, c, 'WR wait', wait)
        _check(t, c, 'Guard', int(turning))
        _check(t, c, 'DQ owner', owner)
        _check(t, c, 'DQ pair', pair)
    assert reads == writes == length and not queued and c >= wr + span


lesson('ddr/turnaround', 345, 'DDR read-to-write turnaround: schedule the driver change',
       'Work backward from the first safe write-data slot to issue WRITE while the DRAM is still returning read data.',
       'DDR read to write turnaround bus ownership DQ direction guard RL WL latency BL8',
       'One ready row, separate aligned read and write locations, fixed BL8. Low bytes are 0x20–27 for the read and 0x40–47 for the queued store. Illustrative read latency 6 CK, write latency 3 CK and one idle CK between data drivers. Only this guard constrains WRITE; it is not a device minimum or a model of DQS, termination or pin switching.',
       _ddr_ref(65, 'Fig. 39 · READ to WRITE turnaround (BC4 write; burst and timing differ here)'),
       [('CK', 'P P P P P P P P P P P P P P P P', 'Rising command edges, one full CK per column.'),
        ('Request', 'RD _ WR _ _ _ _ _ _ _ _ _ _ _ _ _',
         'New work arriving at the controller: RD for a read, WR for a store. An x means no new arrival; queued work persists.'),
        ('CMD', 'READ NOP NOP NOP NOP NOP NOP NOP WRITE NOP NOP NOP NOP NOP NOP NOP',
         'Command issued to DRAM. NOP means no command, not necessarily an idle data bus.'),
        ('WR wait', '_ _ 6 5 4 3 2 1 0 _ _ _ _ _ _ _',
         'CK until the queued WRITE can issue, measured before issue. An x means no store is awaiting a command.'),
        ('DQ owner', 'None . . . . . DRAM . . . None Ctrl . . . None',
         'Payload driver for this interval: DRAM returns a read, Ctrl sends a write, None means no payload driver.'),
        ('DQ pair', '_ _ _ _ _ _ 20/21 22/23 24/25 26/27 _ 40/41 42/43 44/45 46/47 _',
         'Earlier/later hex byte on DQ[7:0] during this CK. An x means no payload.'),
        ('Guard', '0 0 0 0 0 0 0 0 0 0 1 0 0 0 0 0',
         'Scheduler reservation for the idle CK between drivers. Not every empty DQ interval is a turnaround guard.')],
       [(2, 'Reserve the read window',
         'READ issues at C0. Six CK of latency put the first read pair at C6. Eight transfers at two per CK reserve [C6, C10) for the DRAM.', 'Request,CMD,DQ owner'),
        (6, 'Queue the store against a future slot',
         'The store arrives at C2. Leave [C10, C11) empty after the read. To put the first write pair at C11, subtract the three-CK write latency: C11 − 3 = C8. That leaves six CK to wait at C2.', 'Request,CMD,WR wait'),
        (10, 'Issue WRITE under returning data',
         'At C7 a new WRITE would put its data at C10, consuming the guard. At C8 the wait reaches zero. The command bus carries WRITE while DQ still carries 24/25 from the DRAM. The controller does not drive those bytes.', 'CMD,WR wait,DQ owner,DQ pair'),
        (11, 'Spend one CK without payload',
         'The read ended at the C10 boundary. Neither side supplies data in C10. Unlike the empty slots before C6, this one is reserved specifically for changing direction.', 'DQ owner,DQ pair,Guard'),
        (16, 'Hand DQ to the controller',
         'C8 + 3 = C11: the controller sends 40/41, then three more pairs through C14. At C15 the write window has ended. No additional WRITE was needed for those later pairs.', 'CMD,DQ owner,DQ pair,Guard')],
       ('With the same read and guard but a two-CK write latency, when should WRITE issue for the earliest data slot?',
        [('C9', 'C11 is still the target. Subtracting two CK puts the command at C9, one CK later.'),
         ('C8', 'At the shorter latency, C8 would schedule data at C10, which is reserved for the guard.'),
         ('C11', 'C11 is the desired data start. A command there would not deliver data until C13.')], 0),
       ('Use the original latencies, but require two idle CK and let the store arrive at C10. When do the command and data move, and how many idle CK actually separate the bursts?',
        'The guard permits data at C12, so the earliest command slot is C9. The request is not available then. Issue at C10 and drive [C13, C17). The gap [C10, C13) lasts three CK: two required, one due to arrival time.'),
       turnaround, ('CMD', 8, 'NOP'), unit='cycle',
       timing='Requests are available at the left CK rise. Issue CMD there; DQ owner and both transfers cover [Cn, Cn+1).')


def refresh(t):
    rp, rfc = 3, 6
    rows = ['R2', 'R7']
    closed_at = [None, None]
    restart = None
    pending = None
    refreshed = False
    for c, request in enumerate(t['Request']):
        _check(t, c, 'CK', 'P')
        if request != '_':
            assert pending is None and request in ('REF', 'B0:R5')
            pending = request
        closing = [deadline is not None and c < deadline for deadline in closed_at]
        busy = restart is not None and c < restart
        cmd = 'NOP'
        if not busy and pending == 'REF':
            assert not refreshed
            if any(rows):
                bank = next(b for b, row in enumerate(rows) if row is not None)
                cmd = f'PRE{bank}'
                rows[bank] = None
                closed_at[bank] = c + rp
                closing[bank] = True
            elif not any(closing):
                assert all(d is not None and c >= d for d in closed_at)
                cmd, pending = 'REF', None
                restart, refreshed, busy = c + rfc, True, True
        elif not busy and pending is not None:
            assert refreshed and rows[0] is None and not closing[0]
            rows[0] = pending.split(':')[1]
            cmd, pending = 'ACT0', None
        _check(t, c, 'CMD', cmd)
        _check(t, c, 'Queued', pending or '_')
        _check(t, c, 'RFC left', '_' if restart is None else max(0, restart - c))
        for bank, row in enumerate(rows):
            state = 'Refresh' if busy else ('Closing' if closing[bank] else row or 'Idle')
            _check(t, c, f'B{bank}', state)
    assert refreshed and c >= restart and pending is None and rows == ['R5', None]


lesson('ddr/refresh', 341, 'DDR all-bank refresh: drain the rank and restart',
       'Wait for the last bank to finish precharge, then find the first ACT edge after an all-bank REF.',
       'DDR DRAM refresh all bank rank REF tRFC tREFI tRP precharge scheduler ACT',
       'One rank. B0 has R2 open and B1 has R7 open; both may precharge immediately. All other banks are idle. The controller precharges individual banks in order, then issues one all-bank REF. Illustrative tRP = 3 CK and tRFC = 6 CK. Refresh cadence, power modes and other ranks are outside this trace.',
       _ddr_ref(44, 'Refresh Command · idle banks, tRP and tRFC'),
       [('CK', 'P P P P P P P P P P P', 'One rising command edge at the start of each CK.'),
        ('Request', 'REF _ _ _ _ _ B0:R5 _ _ _ _',
         'Work arriving at the controller: refresh the rank or open row 5 in B0. An x means no new request.'),
        ('CMD', 'PRE0 PRE1 NOP NOP REF NOP NOP NOP NOP NOP ACT0',
         'Decoded rank command: PRE and ACT suffixes select a bank. REF covers every bank. NOP issues no operation.'),
        ('B0', 'Closing . . Idle Refresh . . . . . R5',
         'Post-edge state of bank 0. Closing is a precharge in progress. R5 means selected by ACT, not ready for a column command.'),
        ('B1', 'R7 Closing . . Refresh . . . . . Idle',
         'Post-edge state of bank 1. R7 is the initial row; Idle means precharged. Refresh occupies this bank too.'),
        ('RFC left', '_ _ _ _ 6 5 4 3 2 1 0',
         'CK to the first ordinary command edge after REF. An x means REF has not issued; zero permits a command now.'),
        ('Queued', 'REF . . . _ _ B0:R5 . . . _',
         'Controller job still awaiting its final command after this edge. An x means no queued job, not necessarily an idle rank.')],
       [(2, 'Close the two open banks',
         'The C0 request is not yet a REF command. PRE0 at C0 sets B0’s idle edge to C3. PRE1 at C1 sets B1’s to C4. The three-CK waits overlap because they belong to different banks.', 'Request,CMD,B0,B1,Queued'),
        (4, 'Check the last bank',
         'At C3, B0 is idle but only two CK have elapsed since PRE1. B1 is still closing. A rank-wide REF must wait for both banks, so the controller keeps the request queued.', 'CMD,B0,B1,Queued'),
        (6, 'Start the rank-wide interval',
         'At the C4 edge, B1 has completed tRP. REF can issue immediately. Both banks now show Refresh, and the controller loads six CK. An empty request queue at C5 does not make the rank available.', 'CMD,B0,B1,RFC left,Queued'),
        (10, 'Hold a new row request',
         'B0:R5 arrives at C6. The controller saves it but sends NOP to this rank. At C9, 9 − 4 = 5 CK have elapsed since REF, leaving one CK before an ordinary command can issue.', 'Request,CMD,RFC left,Queued'),
        (11, 'Resume from precharged banks',
         'C4 + 6 = C10. REF leaves all banks idle, so ACT0 can select R5 on this edge. B1 stays idle rather than reopening R7. The delay to a later READ starts at ACT0, not at REF.', 'CMD,B0,B1,RFC left,Queued')],
       ('Suppose PRE1 moves to C3, with PRE0 unchanged. When can the controller first issue REF?',
        [('C4', 'Only one CK would have elapsed since PRE1. B0 being ready does not cover B1.'),
         ('C6', 'B0 is idle at C3; B1 reaches idle at C3 + 3 = C6. Use the later edge.'),
         ('C9', 'Six CK is tRFC, which starts on REF. The wait after PRE1 is only tRP.')], 1),
       ('Keep REF at C4. If tRFC becomes eight CK and the next access needs the old B1 row R7, when can ACT1 and then READ issue with tRCD = 3 CK?',
        'The refresh interval ends at C12. R7 did not stay open, so issue ACT1 for R7 at C12. The earliest READ is C12 + 3 = C15. The refresh interval tREFI would govern scheduling more refreshes, not this restart.'),
       refresh, ('CMD', 9, 'ACT0'), unit='cycle',
       timing='At each left CK rise, expire timers and accept requests before issuing CMD. Bank states, queue and counts include that command.')


def read_first(t):
    cells = {'A': 3, 'B': 7}
    q = 0
    awaiting_readback = set()
    writes = 0
    for c, addr in enumerate(t['Addr']):
        _check(t, c, 'CLK', 'P')
        assert addr in cells and t['WE'][c] in ('0', '1')
        old = cells[addr]
        if t['WE'][c] == '1':
            word = t['D'][c]
            assert word.isdecimal() and 0 <= int(word) < 16
            if not writes:
                assert len({old, q, int(word)}) == 3  # The first write distinguishes all three modes.
            cells[addr] = int(word)
            awaiting_readback.add(addr)
            writes += 1
        else:
            _check(t, c, 'D', '_')
            awaiting_readback.discard(addr)
        q = old
        _check(t, c, 'Q', q)
        for key, value in cells.items():
            _check(t, c, f'Cell {key}', value)
    assert writes and not awaiting_readback and q == cells[addr]


lesson('sram/read-first', 315, 'SRAM read-first: old word out, new word stored',
       'Separate the previous output, the old cell and the incoming word to predict Q on a same-port write.',
       'SRAM synchronous single port BRAM block RAM read first read before write old data collision write first no change',
       'Always-enabled synchronous single port in READ_FIRST mode, full 4-bit words shown in decimal. Initially A = 3, B = 7 and Q = 0. No extra output pipeline stage, masks or second port. A different macro or output mode may specify another result.',
       ('AMD/Xilinx UG473 · p. 18, READ_FIRST or Read-Before-Write Mode, Fig. 1-3',
        'https://docs.amd.com/api/khub/documents/9gZGbqBxtlKXxBfkBt~lAg/content#page=18'),
       [('CLK', 'P P P P P P P', 'Rising edges sample one operation each. There is no second read port.'),
        ('WE', '0 1 0 1 1 0 0', 'High writes the selected cell and returns its old contents. Low reads without modifying storage.'),
        ('Addr', 'B A . B . . A', 'Single address used for both the output lookup and any write on this edge.'),
        ('D', '_ 9 _ 4 6 _ _', 'Full input word on a write. An x on a read means the port ignores D.'),
        ('Q', '7 3 9 7 4 6 9', 'Output after the edge’s propagation delay. It comes from the selected cell as it was just before the edge.'),
        ('Cell A', '3 9 . . . . .', 'Stored word at A after each edge, an internal annotation rather than a port output.'),
        ('Cell B', '7 . . 4 6 . .', 'Stored word at B after each edge. Tracking it separately makes consecutive writes visible.')],
       [(1, 'Set up three distinct values',
         'Read B at C0 to put 7 on Q. A still holds 3. The next operation supplies 9 to A, so holding Q, reading the old cell and forwarding the input would all be distinguishable.', 'WE,Addr,Q,Cell A,Cell B'),
        (2, 'Use the pre-write word for Q',
         'At C1 the port selects A. It takes 3 for Q before replacing A with 9. After the edge Q is 3 and Cell A is 9. WRITE_FIRST would show 9; NO_CHANGE would keep 7. All three modes would store 9.', 'WE,Addr,D,Q,Cell A'),
        (3, 'Read the updated cell',
         'At C2 Addr is still A but WE is low. The pre-edge word is now 9, so Q becomes 9. The write itself completed at C1; this read only makes the result visible on Q.', 'WE,Addr,Q,Cell A'),
        (5, 'Write the same address twice',
         'C3 replaces B’s 7 with 4 and returns 7. C4 replaces that 4 with 6 and returns 4. The second write sees the first write’s stored value even without a read between them.', 'WE,Addr,D,Q,Cell B'),
        (7, 'Read back both addresses',
         'C5 reads B and returns 6. C6 switches to A and returns 9. The output follows the selected address, while each cell retains its own latest write.', 'Addr,Q,Cell A,Cell B')],
       ('What pair (Q, Cell B) appears just after C4?',
        [('4, 6', 'The old B word is 4 from C3; the current input 6 replaces it in storage.'),
         ('7, 6', '7 was the previous Q. Keeping that output would be NO_CHANGE, not READ_FIRST.'),
         ('6, 6', '6 is the incoming word. Showing it immediately on Q would be WRITE_FIRST.')], 0),
       ('Starting after C6, write 2 to B, write 5 to A, then read B. What Q sequence and final cell contents should a scoreboard predict?',
        'Q goes 6, 9, 2. The first write returns B’s old 6 and stores 2. The second returns A’s old 9 and stores 5. Reading B then returns 2. The final words are A = 5 and B = 2.'),
       read_first, ('Q', 1, '9'), unit='cycle',
       timing='Sample WE, Addr and D at the left CLK rise. Q and both cells show the settled result of that same edge.')
