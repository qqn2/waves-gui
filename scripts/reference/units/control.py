from kit import decode, entries, lesson


def dvfs(t):
    points = {'eco': (750, 400), 'fast': (900, 800)}
    target = 'eco'
    mv, mhz = points[target]
    v_cmd, f_cmd = mv, mhz
    completed = set()
    for i, (request, applied) in enumerate(zip(t['target'], t['applied'])):
        assert t['ctrl_clk'][i] == 'P'
        in_flight = (v_cmd, f_cmd) != (mv, mhz)
        assert request in points and (not in_flight or request == target)
        target = request
        if applied == 'V':
            assert v_cmd != mv and f_cmd == mhz
            mv = v_cmd
        elif applied == 'F':
            assert f_cmd != mhz and v_cmd == mv
            mhz = f_cmd
        else:
            assert applied == 'none'
        want_v, want_f = points[target]
        # Find the next legal move from confirmed settings, not command readback.
        if mv < want_v:
            v_cmd = want_v
        elif mhz != want_f:
            f_cmd = want_f
        elif mv > want_v:
            v_cmd = want_v
        assert not (v_cmd != mv and f_cmd != mhz)
        assert mhz <= {750: 400, 900: 800}[mv]
        assert f_cmd <= {750: 400, 900: 800}[mv]
        assert mhz <= {750: 400, 900: 800}[v_cmd]
        phase = 'waitV' if v_cmd != mv else 'waitF' if f_cmd != mhz else 'idle'
        done = in_flight and (mv, mhz) == points[target]
        if done:
            assert applied != 'none'
            completed.add(target)
        assert (t['v_cmd'][i], t['f_cmd'][i]) == (str(v_cmd), str(f_cmd))
        assert (t['mV'][i], t['MHz'][i]) == (str(mv), str(mhz))
        assert (t['phase'][i], t['done'][i]) == (phase, str(int(done)))
    assert completed == set(points) and (mv, mhz) == points['eco'] and phase == 'idle'


lesson(
    'power/frequency', 656, 'DVFS: when can the next setting change?',
    'Use regulator and clock acknowledgments to move between two operating points without asking a low rail to support a fast clock.',
    'DVFS dynamic voltage frequency scaling OPP regulator clock rate upshift downshift acknowledgment',
    'Start at eco (750 mV, 400 MHz). Fast is 900 mV, 800 MHz. The lower rail allows at most 400 MHz; the higher allows 800. Hold each target until done. Only one setting may be outstanding. The operating points and handshake are illustrative; the Linux example supplies the ordering, not electrical limits or settling times.',
    ('Linux v6.12 · drivers/opp/core.c, _set_opp: regulator and clock ordering',
     'https://github.com/torvalds/linux/blob/v6.12/drivers/opp/core.c#L1215-L1261'),
    [
        ('ctrl_clk', 'P P P P P P P P P P P P P', 'Controller clock, independent of the clock being adjusted.'),
        ('target',   'eco fast . . . . . eco . . . . .', 'Operating point requested by the policy controller.'),
        ('applied',  'none . . V none F none . . F none V none', 'Decoded input event: the regulator (V) or clock controller (F) confirms its outstanding command. None means no completion.'),
        ('v_cmd',    '750 900 . . . . . . . 750 . . .', 'Voltage setting requested from the regulator, in mV.'),
        ('mV',       '750 . . 900 . . . . . . . 750 .', 'Last confirmed voltage setting, not a measurement of the ramp.'),
        ('f_cmd',    '400 . . 800 . . . 400 . . . . .', 'Clock rate requested from the clock controller, in MHz.'),
        ('MHz',      '400 . . . . 800 . . . 400 . . .', 'Last confirmed rate of the managed clock, in MHz.'),
        ('phase',    'idle waitV . waitF . idle . waitF . waitV . idle .', 'Controller state: waiting for voltage, waiting for frequency, or neither.'),
        ('done',     '0 . . . . 1 0 . . . . 1 0', 'One-cycle reply to the requester when the final setting takes effect.'),
    ],
    [
        (3, 'Raise the voltage request first',
         'C1 changes the target to fast. The regulator now sees 900, but the confirmed setting at C2 is still 750. Keep the clock command at 400 until the regulator replies.',
         'target,v_cmd,mV,f_cmd,phase'),
        (6, 'Use the first reply to issue the second command',
         'V at C3 makes 900 mV available. The controller can request 800 MHz on this edge, but the rate remains 400 until F at C5. Only C5 completes the upshift.',
         'applied,mV,f_cmd,MHz,done'),
        (9, 'Reverse the order for eco',
         'C7 requests 400 MHz. At C8 the clock controller has not replied, so the last confirmed rate is still 800. Lowering the voltage command now would let the regulator move first.',
         'target,f_cmd,MHz,v_cmd,phase'),
        (13, 'Distinguish safe from complete',
         'F at C9 puts the system at 900 mV and 400 MHz. That pair is safe, but it is not eco. Issue the 750 mV command now, pulse done on V at C11 and clear the pulse at C12.',
         'applied,MHz,v_cmd,mV,phase,done'),
    ],
    ('If the downshift clock reply slips from C9 to C11, what are v_cmd and f_cmd just after C10?', [
        ('750 mV, 400 MHz', 'The clock command is lower, but the clock has not confirmed the change. Keep the higher rail requested.'),
        ('900 mV, 400 MHz', 'The slower rate is requested throughout the wait. Only F permits the lower voltage request.'),
        ('900 mV, 800 MHz', '800 is still the confirmed rate. The outstanding command already asks for 400.'),
    ], 1),
    ('On a fresh upshift, V arrives at C4 and F three edges later. For how many columns is the confirmed pair 900 mV and 400 MHz? When does done pulse?',
     'Three columns: C4, C5 and C6. The controller issues the faster command at C4. The rate changes on F at C7, completing the pair and pulsing done.'),
    dvfs, ('v_cmd', 8, '750'), unit='cycle',
    timing='At each rising edge, sample target and applied. Show confirmed settings, commands, phase and done after that edge.')


def domains(t):
    # Prior command histories, oldest first. All entries start at zero.
    a_hist, b_hist = [False] * 2, [False] * 3
    seen_live = held_for_child = held_for_owner = False
    for i, (child, owner) in enumerate(zip(t['need_B'], t['need_A'])):
        assert t['aon_clk'][i] == 'P'
        assert {child, owner} <= {'0', '1'}
        a_good = all(a_hist)
        b_good = all(b_hist[-2:])
        b_off = not any(b_hist)
        a_en = owner == '1' or child == '1' or not b_off
        b_en = child == '1' and a_good
        assert not b_en or (a_good and a_en)
        assert b_off or (a_good and a_en)
        assert not (b_good and b_off)
        if b_good and b_en:
            seen_live = True
        if seen_live and not b_good and not b_off and child == owner == '0':
            held_for_child = a_en
        if seen_live and b_off and owner == '1' and child == '0':
            held_for_owner = a_en
        for k, value in [('A_good', a_good), ('B_good', b_good), ('B_off', b_off),
                         ('A_en', a_en), ('B_en', b_en)]:
            assert t[k][i] == str(int(value)), (i, k)
        a_hist = [a_hist[-1], a_en]
        b_hist = b_hist[1:] + [b_en]
    assert seen_live and held_for_child and held_for_owner
    assert not a_en and not a_good and b_off and not b_en


lesson(
    'power/dependency', 662, 'Power domains: who still needs the parent rail?',
    'Start child B through parent A, then work out when both the child and an independent client have released A.',
    'power domain dependency parent child genpd power sequencing votes shutdown supply off acknowledgment',
    'Both domains start off. B is supplied through A. A second client can hold A independently. In this digital response model, two preceding high commands establish good; one preceding low removes good. B reports off only after three preceding low commands. The Linux example illustrates dependency order, not these delays. Reset and functional readiness are separate.',
    ('Linux v6.12 · drivers/pmdomain/core.c, genpd_power_off and genpd_power_on: parent recursion',
     'https://github.com/torvalds/linux/blob/v6.12/drivers/pmdomain/core.c#L889-L950'),
    [
        ('aon_clk', 'P P P P P P P P P P P P P', 'Always-on clock used to sample demand and supply status.'),
        ('need_B',  '0 1 . . . . . 0 . . . . .', 'Child client requests B and therefore also its upstream supply A.'),
        ('need_A',  '0 . . . . . . . . 1 . 0 .', 'Independent client vote for A alone.'),
        ('A_en',    '0 1 . . . . . . . . . 0 .', 'Parent switch command. Hold high for either vote or until B reports off.'),
        ('A_good',  '0 . . 1 . . . . . . . . 0', 'Parent status permitting B to be enabled.'),
        ('B_en',    '0 . . 1 . . . 0 . . . . .', 'Child switch command, qualified by A_good.'),
        ('B_good',  '0 . . . . 1 . . 0 . . . .', 'Child supply has qualified. Low can mean either a transition or fully off.'),
        ('B_off',   '1 . . . 0 . . . . . 1 . .', 'Positive confirmation of shutdown. Drops one sample after B_en rises.'),
    ],
    [
        (3, 'Turn a child request into a parent vote',
         'Only need_B rises at C1. That is enough to raise A_en. At C2 just one preceding command was high, so A_good is still low and B_en must wait.',
         'need_B,need_A,A_en,A_good,B_en'),
        (7, 'Let the parent qualify first',
         'A_en was high at C1 and C2, so C3 samples A_good and raises B_en. B_off drops at C4. B_good rises at C5 after the two high child commands at C3 and C4.',
         'A_good,B_en,B_off,B_good'),
        (9, 'Keep A during the shutdown gap',
         'C7 withdraws the B request and lowers B_en. At C8 both clients are quiet and B_good is low, but B_off is also low. B is still shutting down, so the controller holds A_en.',
         'need_B,need_A,B_en,B_good,B_off,A_en'),
        (13, 'Release the last vote',
         'The other client requests A at C9. C7 through C9 now give three low B commands, so C10 confirms B_off. Only the independent vote remains. It falls at C11, allowing A_en to fall; A_good follows at C12.',
         'need_A,B_en,B_off,A_en,A_good'),
    ],
    ('With need_A low throughout and the same B request, when can A_en first fall after startup?', [
        ('C7', 'This removes the child command, but the child has not acknowledged shutdown.'),
        ('C8', 'B_good has dropped after one low command. The off indication still needs two more.'),
        ('C10', 'C7, C8 and C9 supply the three lows. C10 samples B_off high with no remaining client.'),
    ], 2),
    ('Move the falling edge of need_B to C9. Keep the independent vote high only at C9 and C10. When do B_off, A_en and A_good change on shutdown?',
     'B_en falls at C9. Three lows at C9–C11 produce B_off at C12. The independent vote ended at C11, so A_en can fall at C12 and A_good falls at C13.'),
    domains, ('A_en', 8, '0'), unit='cycle',
    timing='Each rising edge samples votes and status derived from earlier commands. A_en and B_en show the resulting new commands.')


def thermal(t):
    hot, hot_run, issued = False, 0, 0
    intervals = []
    grants = 0
    for i, temp in enumerate(t['temp_C']):
        sample = int(temp)
        was_hot = hot
        hot = sample >= (80 if was_hot else 85)
        if was_hot and not hot:
            intervals.append((hot_run, grants))
            assert grants == (hot_run + 1) // 2
            hot_run = grants = 0
        enable = not hot or hot_run % 2 == 0
        if hot:
            hot_run += 1
            grants += int(enable)
        issued += int(enable)
        assert t['hot'][i] == str(int(hot))
        assert t['work_ce'][i] == str(int(enable))
        assert t['issued'][i] == str(issued)
        assert t['clk'][i] == 'P'
    assert not hot and intervals and any(length >= 8 for length, _ in intervals)
    assert issued == len(t['clk']) - sum(length // 2 for length, _ in intervals)


lesson(
    'power/thermal', 668, 'Thermal throttling: count work, not clock edges',
    'Follow a temperature trip through its hysteresis band and count how many operations an alternating enable admits.',
    'thermal throttling hysteresis trip temperature clock enable work rate divide by two recovery',
    'Start cool with zero issues and work always waiting. Enter hot at 85 °C or above; leave only below 80 °C. Each hot run enables its first edge, then alternates skip and issue. Cool edges always issue. The trip rule follows the cited hysteresis pattern; the thresholds and enable policy are local, not a thermal or sensor model.',
    ('Linux v6.12 · thermal_core.c, handle_thermal_trip: upward and downward thresholds',
     'https://github.com/torvalds/linux/blob/v6.12/drivers/thermal/thermal_core.c#L426-L473'),
    [
        ('clk',     'P P P P P P P P P P P P', 'Free-running work clock. Even a skipped operation has a rising clock edge.'),
        ('temp_C',  '79 82 85 87 84 81 80 83 86 80 79 82', 'Integer temperature sample in degrees Celsius, available before the edge.'),
        ('hot',     '0 . 1 . . . . . . . 0 .', 'Trip decision for this sample. In the 80–84 °C band, retain the previous decision.'),
        ('work_ce', '1 . . 0 1 0 1 0 1 0 1 .', 'Clock enable for issue on this edge, computed from the trip decision and hot-run phase.'),
        ('issued',  '1 2 3 . 4 . 5 . 6 . 7 8', 'Cumulative operations issued through this edge, not elapsed cycles or completed results.'),
    ],
    [
        (2, 'Approach the trip from below',
         'C1 reads 82 °C. This is inside the band, but the controller arrived cool, so it stays cool. Both C0 and C1 issue work, bringing the count to 2.',
         'temp_C,hot,work_ce,issued'),
        (5, 'Start the alternating enable',
         'C2 reaches 85 °C and starts the hot run with an issue. C3 still has a clock edge, but work_ce is low and issued holds at 3. C4 reads 84 °C, stays hot and issues operation 4.',
         'clk,temp_C,hot,work_ce,issued'),
        (10, 'Count eight hot edges',
         'Neither 80 °C reading clears the trip. The rise to 86 at C8 does not restart the phase either. Across C2–C9 only C2, C4, C6 and C8 issue: four operations on eight clock edges, taking the total from 2 to 6.',
         'temp_C,hot,work_ce,issued'),
        (12, 'Resume on the recovery sample',
         'C10 reads 79 °C, below the recovery boundary. C11 is back at 82 °C but now approaches from cool, so both edges issue. The total reaches 8 without changing the clock.',
         'clk,temp_C,hot,work_ce,issued'),
    ],
    ('If C10 reads 80 °C instead of 79 and C11 still reads 82, what is issued after C11?', [
        ('7', 'The trip persists. C10 is the next enabled hot edge and C11 is skipped, adding one to 6.'),
        ('8', 'That would require recovery. Exactly 80 °C does not satisfy the below-80 rule.'),
        ('6', 'Hot mode still admits alternate operations. C10 adds one even without recovery.'),
    ], 0),
    ('Starting cool, take nine hot samples beginning at 85 °C, one at 79 °C, then three at 86 °C. How many operations issue?',
     'Eight. The first hot run issues on positions 1, 3, 5, 7 and 9. The cool sample adds one and resets the phase. The next run issues on its first and third edges, adding two.'),
    thermal, ('work_ce', 9, '1'), unit='cycle',
    timing='Before each rising edge, the sample and prior state determine hot and work_ce for that edge. Issued is the post-edge count.')


def brownout(t):
    tripped, released, streak = False, True, 3
    saw_trip = interrupted = recovered = False
    for i, sample in enumerate(t['sense_mV']):
        assert t['mon_clk'][i] == 'P'
        mv = int(sample)
        previous = tripped
        if mv < 850:
            tripped = True
        elif mv > 900:
            tripped = False
        else:
            assert tripped == previous
        if not released and streak and mv <= 900:
            interrupted = True
        streak = min(streak + 1, 3) if mv > 900 else 0
        if tripped:
            released = False
            saw_trip = True
        elif streak == 3:
            recovered |= not released
            released = True
        assert not (released and tripped)
        assert t['uv_trip'][i] == str(int(tripped))
        assert t['hi_run'][i] == str(streak)
        assert t['reset_n'][i] == str(int(released))
    assert saw_trip and interrupted and recovered and released and not tripped


lesson(
    'power/brownout', 667, 'Brownout reset: a cleared trip is not a restart',
    'Separate the undervoltage flag from reset release when a recovering supply falls back into the hysteresis band.',
    'brownout BOD BOR undervoltage supervisor hysteresis falling trip threshold reset release qualification',
    'Start healthy with reset released and three good samples. A sample below 850 mV trips immediately at that edge; one above 900 mV clears the flag. Either boundary retains the flag. After a trip, release requires three consecutive samples above 900 mV. These are example digital rules, not TPS3808 limits, analog response times or reset synchronizer behavior.',
    ('Texas Instruments · TPS3808 datasheet, §§7.3.1 and 7.3.4: SENSE hysteresis and RESET delay',
     'https://www.ti.com/lit/ds/symlink/tps3808.pdf#page=12'),
    [
        ('mon_clk',  'P P P P P P P P P P P P', 'Independent monitor clock assumed available throughout the event.'),
        ('sense_mV', '930 880 850 840 880 900 910 890 920 930 910 880', 'Illustrative supply samples in millivolts, not a continuous waveform.'),
        ('uv_trip',  '0 . . 1 . . 0 . . . . .', 'Undervoltage flag with separate falling and rising thresholds.'),
        ('hi_run',   '=3 0 . . . . 1 0 1 2 3 0', 'Number of consecutive samples strictly above 900 mV, saturating at 3. Counts even when reset is released.'),
        ('reset_n',  '1 . . 0 . . . . . . 1 .', 'Active-low reset command. A trip asserts it; a complete recovery run releases it.'),
    ],
    [
        (3, 'Enter the band while healthy',
         'The 880 mV sample at C1 breaks the high run. C2 reaches exactly 850, not below it. Neither sample sets uv_trip. A zero count alone does not reset a running system.',
         'sense_mV,uv_trip,hi_run,reset_n'),
        (6, 'Assert reset on the falling trip',
         'C3 reads 840 mV, so uv_trip rises and reset_n falls on this sample. At C4 the same 880 seen at C1 now preserves a set flag. Exactly 900 at C5 still does not clear it.',
         'sense_mV,uv_trip,reset_n'),
        (8, 'Lose a recovery sample without retripping',
         'At C6, 910 mV clears uv_trip and earns one high sample. C7 reads 890, which resets the count but stays above the falling trip. The flag remains clear while reset stays asserted.',
         'sense_mV,uv_trip,hi_run,reset_n'),
        (12, 'Qualify a fresh run of three',
         'The samples 920, 930 and 910 at C8–C10 form one uninterrupted run. Release reset at C10. The return to 880 at C11 clears the count but does not assert reset again.',
         'sense_mV,hi_run,reset_n'),
    ],
    ('If C7 reads 905 mV instead of 890, when does reset_n first return high after the trip?', [
        ('C6', 'The first 910 clears the flag, but it is only the first high sample.'),
        ('C8', 'C6, C7 and C8 now read 910, 905 and 920. The third consecutive high releases reset.'),
        ('C10', 'That is the original release edge. The new C7 sample no longer breaks the run.'),
    ], 1),
    ('Instead, let C9 dip to 840 mV, followed by 905, 900, 910, 920 and 930. When does the new trip clear, and when is reset released?',
     'C10 clears the trip at 905. C11 at exactly 900 holds the flag clear but breaks the high run. C12, C13 and C14 qualify together, so reset_n rises at C14.'),
    brownout, ('reset_n', 6, '1'), unit='cycle',
    timing='Sample sense_mV at each monitor rising edge. Show the updated trip, high count and reset command after the same edge.')


def handoff(t):
    state, pending = 'RUN', 2
    clamp_pipe = [False, False]
    accepted = False
    off_seen = False
    for i, (sleep, retire, wake) in enumerate(zip(t['sleep'], t['retire'], t['wake'])):
        assert {sleep, retire, wake} <= {'0', '1'}
        assert wake == '0' or state == 'OFF'
        tick = state in ('RUN', 'DRAIN', 'CLAMP')
        isolated = clamp_pipe[0]
        drain = not isolated and state in ('DRAIN', 'CLAMP') and pending == 0
        assert t['aon_clk'][i] == 'P' and t['local_clk'][i] == ('P' if tick else '0')
        assert t['drain_done'][i] == str(int(drain))
        assert t['clamp_active'][i] == str(int(isolated))
        if retire == '1':
            assert tick and pending > 0 and not isolated
            pending -= 1
        assert t['open'][i] == ('_' if isolated else str(pending))
        if sleep == '1':
            assert state == 'RUN'
            state = 'DRAIN'
        elif state == 'DRAIN' and drain:
            accepted = True
            state = 'CLAMP'
        elif state == 'CLAMP' and isolated:
            assert accepted and not drain
            state = 'GATE'
        elif state == 'GATE':
            assert not tick and isolated
            state = 'OFF'
        elif wake == '1':
            assert not tick and isolated
            state = 'START'
        clamp_req = state in ('CLAMP', 'GATE', 'OFF', 'START')
        switch_off = state == 'OFF'
        if switch_off:
            assert accepted and isolated and not tick and pending == 0
            off_seen = True
        assert t['aon_state'][i] == state
        assert t['clamp_req'][i] == str(int(clamp_req))
        assert t['switch_off'][i] == str(int(switch_off))
        clamp_pipe = [clamp_pipe[1], clamp_req]
    assert off_seen and state == 'START' and isolated and not switch_off and not tick


lesson(
    'power/always-on', 661, 'Always-on handoff: drain, clamp, then switch off',
    'Find the last reply the local block must provide before isolation hides it, and follow the shutdown using only always-on state.',
    'AON always on power controller low power entry drain quiesce isolation clamp clock gate switch off wake handoff',
    'Start in RUN with two operations outstanding and no new arrivals. The local clock is a gated copy of the always-on (AON) clock. Isolation takes two AON edges after request and masks drain_done to zero. This example uses a local shutdown policy, not OpenTitan cycle timing. A synchronized wake is allowed only if AON is already in OFF before the edge. The trace ends before power qualification, reset release or restart.',
    ('OpenTitan · Power Manager, Overall Sequencing: fast and always-on state machine handoff',
     'https://opentitan.org/book/hw/ip/pwrmgr/doc/theory_of_operation.html#overall-sequencing'),
    [
        ('aon_clk',      'P P P P P P P P P P P P', 'Independent sequencer clock; a rising edge is present in every column.'),
        ('sleep',        '0 1 0 . . . . . . . . .', 'One-edge request to begin shutdown, sampled by the AON controller.'),
        ('aon_state',    'RUN DRAIN . . . CLAMP . GATE OFF . START .', 'AON state after the edge. DRAIN asks the local block to quiesce; CLAMP records that its reply was accepted. GATE blocks the next local pulse.'),
        ('local_clk',    'P P P P P P P P 0 . . .', 'P is a local rising edge. Low means no pulse was passed by the gate.'),
        ('retire',       '0 . 1 0 1 0 . . . . . .', 'Local completion event on a passed edge. Zero means no retirement event.'),
        ('open',         '=2 . 1 . 0 . . _ _ _ _ _', 'Post-edge outstanding count. An x marks an isolated local value that the AON side can no longer observe.'),
        ('drain_done',   '0 . . . . 1 . 0 . . . .', 'Local reply sampled by AON: the drain request has emptied the block. Held until isolation masks it.'),
        ('clamp_req',    '0 . . . . 1 . . . . . .', 'AON command to isolate the block. Remains asserted through the initial power-on request.'),
        ('clamp_active', '0 . . . . . . 1 . . . .', 'Isolation acknowledgment from logic outside the switched domain.'),
        ('switch_off',   '0 . . . . . . . 1 . 0 .', 'AON switch command, high to remove power. Low requests power but does not prove it is available.'),
        ('wake',         '0 . . . . . . . . . 1 0', 'Wake event presented directly to AON, independent of the stopped local clock.'),
    ],
    [
        (2, 'Give the running block a drain request',
         'C1 samples sleep and enters DRAIN. Two operations are still open. Leave the clock running and isolation inactive so the block can finish both operations and report back.',
         'sleep,aon_state,local_clk,open,clamp_req'),
        (5, 'Finish both operations before sampling the reply',
         'The local edges at C2 and C4 retire one operation each. The count reaches zero after C4. AON sampled the old count at that edge, so drain_done is not yet visible to it.',
         'local_clk,retire,open,drain_done'),
        (7, 'Remember the handoff outside the block',
         'C5 samples drain_done, enters CLAMP and raises clamp_req. C6 still has no isolation acknowledgment. The AON state now records the accepted drain even if the reply disappears.',
         'aon_state,drain_done,clamp_req,clamp_active'),
        (10, 'Stop the clock before opening the switch',
         'At C7 the clamp masks drain_done to zero. AON can advance on clamp_active because the drain was already accepted. C7 passes the last local pulse. C8 has no local edge, so the sequencer can assert switch_off and hold it through C9.',
         'aon_state,drain_done,clamp_active,local_clk,switch_off'),
        (12, 'Begin power-up without a local edge',
         'The AON edge at C10 samples wake and enters START. It withdraws switch_off but keeps isolation and the clock gate in place. At C11 nothing yet proves that the block can run.',
         'aon_clk,wake,aon_state,local_clk,switch_off,clamp_req'),
    ],
    ('At C7, which observation lets AON move from CLAMP to GATE?', [
        ('The low drain_done level', 'The clamp now forces that low. It is not a new response from the local block.'),
        ('A stopped local clock', 'C7 still passes a local pulse. Stopping the next pulse is a result of this decision.'),
        ('The high clamp_active level', 'CLAMP already records a completed drain. The independent isolation acknowledgment is the remaining condition.'),
    ], 2),
    ('If the last retirement slips to C6 and wake is withheld, when are drain_done and clamp_active first sampled high, and when can switch_off rise?',
     'Zero becomes visible to AON at C7, so it accepts drain_done and raises clamp_req then. The clamp acknowledges two edges later at C9. That is the last local pulse; C10 is the first gated edge and can assert switch_off.'),
    handoff, ('switch_off', 7, '1'), unit='cycle',
    timing='At each AON rising edge sample replies and events. Local pulses follow the prior gate setting. Show open, AON state and commands after the edge.')


def _check_control_inputs():
    # Exercise missing edges and early wakes without changing the compiled waves.
    for name, lane, value, columns in (
        ('power/frequency', 'ctrl_clk', '0', None),
        ('power/dependency', 'aon_clk', '0', None),
        ('power/brownout', 'mon_clk', '0', None),
        ('power/always-on', 'wake', '1', (5, 7, 8)),
    ):
        item = next(e for e in entries if e['id'] == name)
        rows = decode(item['wave'])
        for i in range(len(rows[lane])) if columns is None else columns:
            altered = rows[lane].copy()
            assert altered[i] != value
            altered[i] = value
            try:
                item['simulate']({**rows, lane: altered})
            except AssertionError:
                continue
            raise AssertionError((name, 'accepted invalid input', lane, i))


_check_control_inputs()
