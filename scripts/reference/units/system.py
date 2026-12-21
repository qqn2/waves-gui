"""Always-on status and wake control, low-phase clock gating, and a bypass skid slot."""

from kit import lesson


def qualify_supply(t):
    history = '00'
    good = delayed_good = False
    rises = notices = falls = 0
    for i, sample in enumerate(t['in_range']):
        assert t['aon_clk'][i] == 'P' and sample in ('0', '1')
        # The edge detector and the two-sample filter clock in parallel.
        notice = good and not delayed_good
        delayed_good = good
        history = history[1] + sample
        if history[0] == history[1]:
            good = sample == '1'
        rises += good and not delayed_good
        falls += delayed_good and not good
        notices += notice
        assert t['last_two'][i] == history
        assert t['power_good'][i] == str(int(good))
        assert t['start_evt'][i] == str(int(notice))
        assert rises - falls == int(good)
        assert rises - notices == int(good and not delayed_good)
    assert not good and not delayed_good and history == '00'
    assert rises == notices == falls == 1


lesson(
    'power/power-good', 654, 'Power-good: qualify the rail before startup',
    'Find the first pair of consecutive good samples and the edge when the startup sequencer can act on it.',
    'PGOOD supply supervisor in_range qualification consecutive samples digital filter power up startup',
    'An always-on monitor starts with history 00 and all outputs low. Two matching samples set or clear status; a separate register reports each rise one edge later. This local status filter is not an emergency undervoltage trip. Neither an analog ramp nor domain readiness is modeled.',
    ('OpenTitan · prim_filter RTL, enabled two-sample case (Cycles=2, AsyncOn=0)',
     'https://github.com/lowRISC/opentitan/blob/30d7e787c753caaa03fe68a4a70da1bbcbc1d96f/hw/ip/prim/rtl/prim_filter.sv#L13-L70'),
    [
        ('aon_clk',    'P P P P P P P P P P', 'Always-on sampling clock. C0 is the first sample after initialization.'),
        ('in_range',   '1 0 1 1 . 0 1 0 . .', 'Synchronized monitor indication sampled at the edge: 1 means the rail is in range.'),
        ('last_two',   '=01 10 01 11 . 10 01 10 00 .', 'Filter history after the shift: older sample on the left, newest on the right.'),
        ('power_good', '0 . . 1 . . . . 0 .', 'Qualified register: 11 sets it, 00 clears it, and mixed pairs preserve its prior value.'),
        ('start_evt',  '0 . . . 1 0 . . . .', 'One-cycle notification from the startup sequencer when it samples a new high on power_good.'),
    ],
    [
        (2, 'Discard the first crossing',
         'C0 shifts a 1 into an empty history, giving 01. The 0 at C1 changes the pair to 10. Neither pair qualifies the supply; that first 1 cannot count toward a later run.',
         'in_range,last_two,power_good'),
        (4, 'Qualify on the fourth sample',
         'C2 starts over with 01. C3 shifts in the second consecutive 1, making 11. Power-good rises just after C3, so another register clocked at C3 still samples the old 0.',
         'aon_clk,in_range,last_two,power_good,start_evt'),
        (5, 'Notify the sequencer once',
         'C4 is the first edge that samples power_good high. The sequencer raises start_evt for one cycle. More 11 pairs keep the level high without generating more starts.',
         'aon_clk,power_good,start_evt'),
        (10, 'Distinguish one low from two',
         'The low at C5 produces 10; C6 gives 01. Both hold the previous high. Only the consecutive lows at C7 and C8 produce 00 and clear power_good after C8. That delay on loss is a choice of this filter.',
         'in_range,last_two,power_good,start_evt'),
    ],
    ('Starting from 00, the samples are 1, 0, 1, 1. When does power_good first rise?',
     [('After sample 2', 'The last pair is 10. The zero broke the run.'),
      ('After sample 3', 'There have been two highs in total, but the pair is only 01.'),
      ('After sample 4', 'The final 1 completes 11. The sequencer can sample the new level on the next edge.')], 2),
    ('Keep the trace through C8. If C9 through C13 sample 1, 0, 1, 1, 1, when do status and the next startup event rise?',
     'C8 left 00 and a low status. The pairs at C9–C12 are 01, 10, 01, 11. Power-good rises after C12. The sequencer first sees that high at C13 and raises start_evt then.'),
    qualify_supply, ('power_good', 5, '0'), unit='cycle',
    timing='At each left rising edge sample in_range. Show history and outputs just after that edge. The sequencer samples the pre-edge power_good.',
)


def wake_controller(t):
    pending = running = ready = False
    reset_edges_left = 2
    requests = acknowledgments = target_edges = 0
    for i, request in enumerate(t['wake_req']):
        assert t['aon_clk'][i] == 'P' and request in ('0', '1')
        event = request == '1'
        reset_n = reset_edges_left == 0
        ack = pending and ready
        assert t['target_clk'][i] == ('P' if running else '0')
        assert t['reset_n'][i] == str(int(reset_n))
        assert t['ready'][i] == str(int(ready))
        assert t['wake_pending'][i] == str(int(pending))
        assert t['wake_ack'][i] == str(int(ack))
        assert not ack or (running and reset_n and ready)
        if event:
            assert not running and not pending
            requests += 1
        if running:
            target_edges += 1
            if reset_n:
                ready = True
            else:
                reset_edges_left -= 1
        # The clock controller sees the old pending bit, not the new pulse.
        running = running or pending
        pending = event or (pending and not ack)
        acknowledgments += ack
        assert requests - acknowledgments == int(pending)
    assert running and ready and not pending and not ack
    assert requests == acknowledgments == 1 and target_edges >= 4


lesson(
    'power/wake-request', 659, 'Wake request: catch a pulse with the target clock stopped',
    'Follow a one-cycle request from an always-on pending bit through clock restart, reset and a ready-based acknowledgment.',
    'wakeup wake request always on AON clock restart gated clock sticky pending reset acknowledgment ack',
    'The target sleeps in reset with its clock stopped. Its clock is a gated copy of the always-on (AON) clock. One already synchronized request arrives. This controller starts the clock one cycle after sampling pending, holds reset for two target edges and allows one edge for initialization. These are local latencies, not a wakeup standard or an asynchronous pulse catcher.',
    ('OpenTitan · Power Manager, Slow Clock Domain FSM (always-on wake and clock control)',
     'https://opentitan.org/book/hw/ip/pwrmgr/doc/theory_of_operation.html#slow-clock-domain-fsm'),
    [
        ('aon_clk',      'P P P P P P P P', 'Always-on root clock, including while the target sleeps.'),
        ('wake_req',     '0 1 0 . . . . .', 'One-cycle event presented to the AON controller, not directly to the sleeping target.'),
        ('wake_pending', '0 . 1 . . . . 0', 'AON register set by the request and held until the controller samples wake_ack.'),
        ('target_clk',   '0 . . P P P P P', 'No edge while low. Once enabled, the clock keeps running until a separate sleep command, not shown.'),
        ('reset_n',      '0 . . . . 1 . .', 'Active-low target reset. The restart sequencer counts actual target edges, not elapsed AON cycles.'),
        ('ready',        '0 . . . . . 1 .', 'Target register set by its first rising edge out of reset. High means initialization is complete here.'),
        ('wake_ack',     '0 . . . . . 1 0', 'Combinational acknowledgment to the AON controller: wake_pending AND ready.'),
    ],
    [
        (2, 'Capture the event where a clock still runs',
         'At C1 the AON clock samples wake_req high. The target has no edge at all. The pending register takes the event so the requester can drop its pulse before the target runs.',
         'aon_clk,wake_req,wake_pending,target_clk'),
        (3, 'Request the first target edge',
         'At C2 wake_req is already low, but wake_pending is high. The clock controller samples that stored request and enables the first target pulse for C3.',
         'wake_req,wake_pending,target_clk'),
        (5, 'Count edges in reset',
         'C3 and C4 are target edges one and two. Both sample reset_n low, so neither can initialize the target. Pending stays high and the controller gets no acknowledgment.',
         'target_clk,reset_n,ready,wake_pending,wake_ack'),
        (8, 'Acknowledge usable hardware',
         'C5 is the first target edge with reset released. It sets ready, visible at C6. Now pending and ready are both high, so C6 samples the acknowledgment. At C7 pending and ack are low; the target keeps running.',
         'target_clk,reset_n,ready,wake_ack,wake_pending'),
    ],
    ('What does the AON controller see on the first restarted target edge at C3?',
     [('Pending, no ack', 'The request survived the stopped clock. Reset still prevents readiness.'),
      ('Pending and ack', 'A running clock is only the first prerequisite. The target has not left reset.'),
      ('Neither', 'The pulse ended at C2, but only a ready-based acknowledgment clears the stored request.')], 0),
    ('Keep the first target edge at C3. If reset now spans three target edges and initialization needs two more, when is ack sampled and when is pending first low again?',
     'C3, C4 and C5 count toward reset. C6 and C7 perform initialization. Ready is visible at C8, so the controller samples ack at C8 and pending is low at C9.'),
    wake_controller, ('wake_ack', 3, '1'), unit='cycle',
    timing='Each clock pulse rises at the left edge. Read all other lanes just before that edge; register updates appear in the next column. A flat target clock has no edge.',
)


def low_phase_gate(t):
    gate = previous_clk = previous_out = False
    high_steps = pulses = 0
    for i, clk in enumerate(t['src_clk']):
        assert clk in ('0', '1') and t['func_en'][i] in ('0', '1') and t['test_en'][i] in ('0', '1')
        source = clk == '1'
        assert source == (i % 4 < 2)
        assert t['phase'][i] == ('H' if source else 'L') + str(1 + i % 2)
        request = t['func_en'][i] == '1' or t['test_en'][i] == '1'
        if not source:
            gate = request
        out = source and gate
        assert t['gate_q'][i] == str(int(gate))
        assert t['gclk'][i] == str(int(out))
        if out and not previous_out:
            assert source and not previous_clk
            pulses += 1
        if previous_out and not out:
            assert previous_clk and not source and high_steps == 2
            high_steps = 0
        high_steps += out
        previous_clk, previous_out = source, out
    assert pulses == 3 and not gate and not previous_out and not high_steps


lesson(
    'logic/clock-gate', 46, 'Glitch-free clock gating: change the enable during low',
    'Use a transparent-low latch to predict which complete clock pulses pass when functional and test enables change.',
    'ICG integrated clock gating enable latch low phase scan test enable clock pulse width glitch free',
    'Ideal positive-edge integrated clock gate (ICG), initially closed. A latch follows func_en OR test_en throughout low and holds throughout high. AND its output with src_clk. This cell model assumes the gating setup and hold checks are met; a sampled trace cannot certify physical pulse widths.',
    ('PULP Platform · tech_cells_generic, tc_clk_gating low-level latch and output AND',
     'https://github.com/pulp-platform/tech_cells_generic/blob/484abef4819f2fc316e76b63f0e68986c308c288/src/rtl/tc_clk.sv#L31-L52'),
    [
        ('phase',   'H1 H2 L1 L2 H1 H2 L1 L2 H1 H2 L1 L2 H1 H2 L1 L2 H1 H2', 'Timing annotation, not a pin: H1 and H2 split the high phase in half; L1 and L2 do the same for the low phase.'),
        ('src_clk', '1 . 0 . 1 . 0 . 1 . 0 . 1 . 0 . 1 .', 'Ungated source with period T. Each high and each low occupies two steps.'),
        ('func_en', '0 . . 1 . . . . . 0 . . . . . . . .', 'Functional request. A change in H2 cannot pass through the latch until the source goes low.'),
        ('test_en', '0 . . . . . . . . . . 1 . . . 0 . .', 'Test request combined with the functional request before the latch in this ICG.'),
        ('gate_q',  '0 . . 1 . . . . . . 0 1 . . . 0 . .', 'Internal latched enable. It may change more than once within a single low phase.'),
        ('gclk',    '0 . . . 1 . 0 . 1 . 0 . 1 . 0 . . .', 'Gated clock. A passed high must span both H1 and H2 and begin on a source rise.'),
    ],
    [
        (4, 'Arm the gate inside the low phase',
         'The initial high is blocked. At step 3 (L2), func_en rises and the transparent latch follows it. The source is still low, so changing gate_q produces no clock edge.',
         'phase,src_clk,func_en,gate_q,gclk'),
        (10, 'Complete both functional pulses',
         'Source rises at steps 4 and 8 (3T and 4T) pass through. At step 9, func_en drops halfway through the second high. The latch is closed, so gate_q stays at 1 and gclk completes H2.',
         'phase,src_clk,func_en,gate_q,gclk'),
        (14, 'Pass the test-only pulse',
         'At step 10 the source falls and the latch follows the low functional request. At 11 test_en raises gate_q again. Both changes happen with gclk low. Step 12 (5T) starts a full two-step high for test alone.',
         'src_clk,func_en,test_en,gate_q,gclk'),
        (18, 'Block the next rise',
         'The test pulse ends with the source fall at step 14. With both requests low at step 15, gate_q clears before the rise at 16. Neither half of that high reaches gclk.',
         'phase,src_clk,test_en,gate_q,gclk'),
    ],
    ('Suppose test_en falls at step 13 instead of 15. What happens to the pulse that started at 12?',
     [('It ends at 13', 'Step 13 is still high. The latch cannot pass the withdrawal to the AND gate yet.'),
      ('It ends at 14', 'The latch holds 1 through H2, then the source fall ends the pulse and opens the latch.'),
      ('It extends to 16', 'A held enable passes the source level. It cannot drive gclk high during the low phase.')], 1),
    ('Move only the assertion of func_en from step 3 to step 5. Which rising steps and how much total high time remain on gclk?',
     'Step 5 is H2. The latch stays closed through that high, then follows the request at step 6. The rises at 8 and 12 pass, each for two steps. Four quarter-periods of high time remain, or T in total.'),
    low_phase_gate, ('gate_q', 9, '0'), unit='step',
    timing='Step 0 starts at 2T. Each step spans T/4. Inputs change at step boundaries; read latch and output after settling. H1, H2, L1, L2 form one period.',
)


def skid_slot(t):
    slot = held_input = held_output = None
    accepted, delivered = [], []
    captures = drains = bypasses = 0
    for i, valid in enumerate(t['in_valid']):
        assert t['clk'][i] == 'P' and valid in ('0', '1') and t['out_ready'][i] in ('0', '1')
        payload = (t['in_data'][i], t['in_last'][i])
        if valid == '1':
            assert payload[0] != '_' and payload[1] in ('0', '1')
            incoming = payload
        else:
            assert payload == ('_', '_')
            incoming = None
        downstream = t['out_ready'][i] == '1'
        upstream = slot is None
        offered = incoming if upstream else slot
        assert held_input is None or incoming == held_input
        assert held_output is None or offered == held_output
        assert t['full'][i] == str(int(not upstream))
        assert t['in_ready'][i] == str(int(upstream))
        assert t['out_valid'][i] == str(int(offered is not None))
        assert (t['out_data'][i], t['out_last'][i]) == (offered or ('_', '_'))
        take_in = upstream and incoming is not None
        take_out = downstream and offered is not None
        held_input = incoming if not upstream else None
        held_output = offered if not downstream else None
        if take_in:
            accepted.append(incoming)
        if take_out:
            delivered.append(offered)
        if take_in and not take_out:
            slot = incoming
            captures += 1
        elif take_out and not take_in:
            assert slot is not None
            slot = None
            drains += 1
        elif take_in and take_out:
            assert slot is None and incoming == offered
            bypasses += 1
        assert accepted == delivered + ([] if slot is None else [slot])
    assert slot is None and held_input is None and held_output is None
    assert captures == drains == 1 and bypasses > 0 and accepted == delivered


lesson(
    'logic/skid-buffer', 89, 'Skid buffer: catch the beat accepted as ready falls',
    'Track A5 and its packet boundary through a late stop, then find the first edge that can accept B0.',
    'ready valid skid buffer fall through bypass registered backpressure stream packet TLAST capture stall drain',
    'One initially empty skid slot with a combinational forward bypass. Each side transfers on valid AND ready. This design drives in_ready from the inverse of registered full, not directly from out_ready. Unlike a no-bypass elastic register, it can pass an input immediately but cannot refill a full slot on its drain edge. Data and last travel together; x means no valid beat.',
    ('ZipCPU · wb2axip skidbuffer RTL, r_valid and NET_OUTPUT (OPT_OUTREG=0, OPT_PASSTHROUGH=0)',
     'https://github.com/ZipCPU/wb2axip/blob/8292c9e739fb57f3938aa7ae12693e20d1cbd9e4/rtl/skidbuffer.v#L125-L184'),
    [
        ('clk',       'P P P P P P P P P', 'Common rising-edge clock for the producer, skid slot and consumer.'),
        ('in_valid',  '0 1 . . . . . . 0', 'The producer offers a beat and must hold it until an input transfer.'),
        ('in_ready',  '1 . . 0 . . 1 . .', 'The slot can accept a beat if empty before the edge. There is no same-cycle path from out_ready.'),
        ('in_data',   '_ A4 A5 B0 . . . B1 _', 'Producer byte in hex. A repeated held B0 is one offer, not multiple transfers.'),
        ('in_last',   '_ 0 1 0 . . . 1 _', 'Producer packet-end flag; 1 on the final beat of a packet.'),
        ('full',      '0 . . 1 . . 0 . .', 'Registered occupancy before the edge: 1 selects the saved beat instead of the live input.'),
        ('out_ready', '1 . 0 . . 1 . . .', 'The consumer can take a valid beat on this edge. Its stop at C2 is too late to retract in_ready.'),
        ('out_valid', '0 1 . . . . . . 0', 'A saved beat is valid whenever full. Otherwise valid passes directly from the producer.'),
        ('out_data',  '_ A4 A5 . . . B0 B1 _', 'Consumer byte from the selected path, held stable throughout a stall.'),
        ('out_last',  '_ 0 1 . . . 0 1 _', 'Packet-end flag from the same path as out_data. It counts only on a transfer.'),
    ],
    [
        (2, 'Bypass the empty slot',
         'After an idle C0, the producer offers A4 at C1. Both interfaces transfer it on that same edge. The consumer took the beat, so the slot stays empty.',
         'in_data,in_valid,in_ready,full,out_ready,out_valid,out_data'),
        (3, 'Accept A5 on only one side',
         'At C2 out_ready falls, but in_ready is still high because full was 0. The producer transfers A5 with last=1. The consumer takes nothing. Save both fields at C2 so the producer can move on.',
         'in_ready,in_data,in_last,full,out_ready,out_data,out_last'),
        (5, 'Hold two different beats',
         'At C3 and C4 full is 1, so in_ready is low. The producer holds B0 with last=0 while the saved A5 with last=1 remains on the output. Neither side transfers during these two edges.',
         'full,in_ready,in_data,in_last,out_ready,out_data,out_last'),
        (6, 'Drain without refilling',
         'At C5 the consumer raises out_ready and takes A5 exactly once, closing its packet. The slot was full going into C5. B0 still belongs to the producer, even though the slot empties on this edge.',
         'full,in_ready,in_data,out_valid,out_ready,out_data,out_last'),
        (9, 'Resume direct transfers',
         'C6 is the first edge with in_ready high again. B0 passes through both interfaces, followed by B1 with last=1 at C7. At C8 the slot is empty and neither side has a valid beat.',
         'full,in_ready,in_data,out_ready,out_valid,out_data,out_last'),
    ],
    ('At C5 the consumer resumes while B0 is offered. Which transfers occur on that edge?',
     [('A5 out and B0 in', 'That would require same-edge refill. Registered full still blocks the input at C5.'),
      ('Only B0 in', 'The saved A5 owns the output and the full slot cannot accept B0.'),
      ('Only A5 out', 'The consumer takes the stored last beat. B0 waits until C6 for in_ready to return.')], 2),
    ('Suppose out_ready drops again just at C6, then stays high from C7. The producer offers B1 as soon as B0 is accepted. When are B0 and B1 delivered?',
     'C6 accepts B0 into the empty slot but cannot deliver it. C7 delivers B0 with last=0 while B1 waits upstream. C8 bypasses B1 with last=1 through both interfaces. The second packet closes one edge later than in the trace.'),
    skid_slot, ('out_last', 5, '0'), unit='cycle',
    timing='Read both handshakes and full just before each left rising edge. Transfers happen at that edge; the resulting full and in_ready appear in the next column.',
)
