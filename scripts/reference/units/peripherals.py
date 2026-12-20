from kit import lesson


RM0008 = ('https://www.st.com/resource/en/reference_manual/'
          'cd00171190-stm32f101xx-stm32f102xx-stm32f103xx-stm32f105xx-and-stm32f107xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf')


def edges(t, *inputs):
    for i, clock in enumerate(t['clk']):
        assert clock == 'P'
        assert all(t[k][i] in ('0', '1') for k in inputs)
        yield i


def timer(t):
    phase = ticks = pulses = 0
    psc, arr = int(t['PSC'][0]), int(t['ARR'][0])
    assert (psc, arr) == (1, 2)
    cnt = arr
    for i in edges(t):
        assert (int(t['PSC'][i]), int(t['ARR'][i])) == (psc, arr)
        tick = phase == psc
        phase = 0 if tick else phase + 1
        expire = tick and cnt == 0
        if tick:
            ticks += 1
            cnt = arr if expire else cnt - 1
        pulses += expire
        assert 0 <= phase <= psc and 0 <= cnt <= arr
        assert int(t['Phase'][i]) == phase and int(t['Tick'][i]) == tick
        assert int(t['CNT'][i]) == cnt and int(t['Left'][i]) == cnt + 1
        assert int(t['Expire'][i]) == expire
        assert ticks == (i + 1) // (psc + 1) and pulses == ticks // (arr + 1)
    assert pulses == 3 and phase == 0 and cnt == arr


lesson('peripherals/timer', 486, 'Periodic timer: divide by two, expire every third tick',
       'Translate prescaler and reload values into the spacing of one-clock expiry pulses.',
       'downcounter PSC ARR underflow auto-reload clock enable divisor period strobe',
       'Free-running downcounter with PSC = 1, ARR = 2, initial phase 0 and CNT = 2. Both settings are already active. Expire is an underflow strobe, not a sticky interrupt flag. Left is a derived countdown, not another register.',
       ('ST RM0008 · §§15.3.1–15.3.2, prescaler and downcounting mode', RM0008),
       [('clk', 'P P P P P P P P P P P P P P P P P P', 'Source clock before the prescaler.'),
        ('PSC', '=1 . . . . . . . . . . . . . . . . .', 'Active prescaler setting. The divide ratio is PSC + 1.'),
        ('ARR', '2 . . . . . . . . . . . . . . . . .', 'Auto-reload value, also the largest counter state.'),
        ('Phase', '1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0', 'Divider state after the edge; resets to zero on each tick.'),
        ('Tick', '0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1', 'Enable consumed on this edge when the old phase equals PSC.'),
        ('CNT', '2 1 . 0 . 2 . 1 . 0 . 2 . 1 . 0 . 2', 'Hardware downcounter after any decrement or reload.'),
        ('Left', '3 2 . 1 . 3 . 2 . 1 . 3 . 2 . 1 . 3', 'Enabled ticks still needed for the next expiry: CNT + 1.'),
        ('Expire', '0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 1', 'One source-clock pulse on a tick that consumes CNT = 0.')],
       [(4, 'Count enables, not source edges', 'The first edge advances Phase to 1. The second consumes that terminal phase and decrements CNT to 1. At column 3 the second tick reaches CNT = 0, but one enabled tick remains.', 'PSC,Phase,Tick,CNT,Left'),
        (6, 'Reload on the expiry edge', 'Column 4 holds zero because Tick is low. At column 5, tick 3 consumes the last unit of time. Expire rises and CNT reloads to 2 on that same edge, so Left goes straight from 1 to 3.', 'Tick,ARR,CNT,Left,Expire'),
        (12, 'Measure the entire period', 'The next pulse is at column 11, on tick 6. Count the three states 2, 1 and 0 for two source clocks each: (PSC + 1) × (ARR + 1) = 6 clocks.', 'PSC,ARR,Tick,CNT,Expire'),
        (18, 'Check for a spare reload tick', 'Tick 9 produces the third pulse at column 17. There is no separate reload cycle. Even though CNT holds zero for two clocks, only the qualifying tick generates a pulse.', 'Tick,CNT,Expire')],
       ('With PSC changed to 2 before startup and ARR still 2, how many source clocks separate pulses?',
        [('6 clocks', 'That keeps the old divide-by-two setting. PSC = 2 divides by three.'),
         ('9 clocks', 'Three source clocks per tick times the three states 2, 1 and 0 gives nine clocks.'),
         ('12 clocks', 'That adds a fourth counter tick. The underflow edge already performs the reload.')], 1),
       ('A 48 MHz clock drives PSC = 7. What ARR gives a 10 µs period, and how many source edges precede the first expiry including its edge?',
        'The divided rate is 6 MHz. Ten microseconds needs 60 enabled ticks, so program ARR = 59. Starting at phase 0 and CNT = 59, the first pulse appears on source edge 480.'),
       timer, ('Expire', 3, '1'), unit='cycle',
       timing='Each left rising edge consumes Tick from the old phase. State and Expire show the result of that edge.')


def watchdog(t):
    warn, limit = 6, 8
    age = warnings = services = 0
    pending = reset = False
    for i in edges(t, 'Service', 'Ack'):
        assert not reset  # The trace stops at the request, before system reset.
        service, ack = t['Service'][i] == '1', t['Ack'][i] == '1'
        reset = age + 1 >= limit
        if service and not reset:
            services += 1
            age = 0
        else:
            age += 1
        bark = age == warn
        pending = bark or (pending and not ack)
        warnings += bark
        assert 0 <= age <= limit and int(t['Age'][i]) == age
        assert int(t['Bark'][i]) == bark and int(t['Pending'][i]) == pending
        assert int(t['ResetReq'][i]) == reset
    assert services == 1 and warnings == 2 and reset and pending


lesson('peripherals/watchdog', 487, 'Watchdog: service the counter before the reset deadline',
       'Distinguish a service write that restarts the watchdog from an acknowledgement that only clears its warning.',
       'watchdog timer WDT bark bite interrupt pending pet kick service timeout reset request W1C',
       'Age and Pending start at zero. Bark fires on reaching 6; reset wins on reaching 8. Earlier service replaces the increment with a clear. A new bark wins over acknowledgement. These are local timing rules for accepted writes in the watchdog domain, not bus or reset-distribution timing.',
       ('OpenTitan AON Timer · WDOG_BARK_THOLD, WDOG_BITE_THOLD, WDOG_COUNT and INTR_STATE',
        'https://opentitan.org/book/hw/ip/aon_timer/doc/registers.html#wdog_bark_thold'),
       [('clk', 'P P P P P P P P P P P P P P P', 'Watchdog clock, running independently of software progress.'),
        ('Service', '0 0 0 0 0 0 1 0 0 0 0 0 0 0 0', 'Accepted software write of zero to the watchdog count.'),
        ('Ack', '0 0 0 0 0 0 0 1 0 0 0 0 0 0 0', 'Accepted write-one-to-clear of the pending warning bit.'),
        ('Age', '1 2 3 4 5 6 0 1 2 3 4 5 6 7 8', 'Ticks accumulated since startup or the last successful service.'),
        ('Bark', '0 0 0 0 0 1 0 0 0 0 0 0 1 0 0', 'One-tick warning event when Age first reaches 6.'),
        ('Pending', '0 0 0 0 0 1 1 0 0 0 0 0 1 1 1', 'Sticky warning status. Servicing the counter does not clear it.'),
        ('ResetReq', '0 0 0 0 0 0 0 0 0 0 0 0 0 0 1', 'Request to the reset controller, not the resulting system reset waveform.')],
       [(6, 'Find the last safe service tick', 'The first bark sets Pending at tick 6 (column 5). With a deadline at tick 8, only tick 7 remains for a service write that must arrive strictly before expiry.', 'Age,Bark,Pending,ResetReq'),
        (8, 'Separate the two writes', 'Service at tick 7 clears Age but leaves Pending high. At tick 8 the acknowledgement clears Pending while Age advances to 1. The old deadline passes without a reset request because of the service, not the acknowledgement.', 'Service,Ack,Age,Pending,ResetReq'),
        (13, 'Start the next interval from zero', 'Tick 7 was the clear, not the first increment. Six increments later, tick 13 produces a fresh bark and sets Pending again.', 'Service,Age,Bark,Pending'),
        (15, 'Reach the new deadline', 'With no service on tick 14, Age advances through 7 to 8. Tick 15 raises ResetReq. The pending warning neither pauses the counter nor confirms that software handled it.', 'Service,Age,Pending,ResetReq')],
       ('If tick 7 only acknowledged the first warning and no service arrived, when would ResetReq rise?',
        [('Tick 8', 'Acknowledgement changes only Pending. Age would advance from 6 to 7 to 8.'),
         ('Tick 13', 'This is the second bark in the trace, which depends on a successful service at tick 7.'),
         ('Tick 15', 'That deadline requires a count clear at tick 7, not a status clear.')], 0),
       ('The worst case from bark to an accepted service is three ticks. Keeping the deadline at 8, what is the latest safe warning threshold?',
        'Set it to 4. A bark at age 4 leaves time to service at age 7 on the unserviced timeline. A threshold of 5 would allow the write to arrive on the reset edge, where reset wins.'),
       watchdog, ('Pending', 6, '0'), unit='cycle',
       timing='The left edge of column 0 is tick 1. Writes are sampled on rising edges; status and requests are post-edge.')


def pwm(t):
    top, count = 7, 7
    preload = active = 3
    high_ticks = periods = writes = 0
    for i in edges(t):
        wrap = count == top
        count = 0 if wrap else count + 1
        if wrap:
            active = preload
            high_ticks = 0
        if t['Write'][i] != '_':
            preload = int(t['Write'][i])
            assert 0 <= preload <= 255
            writes += 1
        high = count < active
        high_ticks += high
        assert int(t['CNT'][i]) == count and int(t['Update'][i]) == wrap
        assert int(t['Preload'][i]) == preload and int(t['Active'][i]) == active
        assert int(t['PWM'][i]) == high
        if count == top:
            assert high_ticks == min(active, top + 1)
            periods += 1
    assert periods == 2 and writes == 1 and count == top and active == preload


lesson('peripherals/pwm', 488, 'Edge-aligned PWM: change duty at rollover',
       'Measure the high interval from a strict comparison and predict when a buffered duty write reaches the pin.',
       'pulse width modulation PWM mode 1 compare preload shadow register active high duty cycle CCR ARR',
       'Upcounting PWM mode 1, output enabled and non-inverted. ARR = 7; CNT starts at 7 with both compare registers at 3. Rollover transfers the old preload before any same-edge write. There is no dead time or output pipeline.',
       ('ST RM0008 · §15.3.9, PWM mode, preload and edge-aligned upcounting', RM0008),
       [('clk', 'P P P P P P P P P P P P P P P P', 'Timer tick clock after any division.'),
        ('CNT', '0 1 2 3 4 5 6 7 0 1 2 3 4 5 6 7', 'Post-edge phase within the eight-tick period.'),
        ('Update', '1 0 0 0 0 0 0 0 1 0 0 0 0 0 0 0', 'Transfer event on the 7-to-0 transition.'),
        ('Write', '_ _ _ _ 5 _ _ _ _ _ _ _ _ _ _ _', 'Accepted compare write data; a shaded gap (x) means no write.'),
        ('Preload', '3 . . . 5 . . . . . . . . . . .', 'Software-programmed compare value waiting for the next update.'),
        ('Active', '3 . . . . . . . 5 . . . . . . .', 'Compare threshold in use for this period.'),
        ('PWM', '1 1 1 0 0 0 0 0 1 1 1 1 1 0 0 0', 'Active-high output during the interval: CNT strictly below Active.')],
       [(4, 'Equality ends the pulse', 'The first rollover starts a pulse at CNT = 0. Counts 0, 1 and 2 are high. At 3 the comparison is equal, so the output is already low. The pulse occupies 3 of 8 ticks, or 37.5%.', 'CNT,Active,PWM'),
        (8, 'Write without raising the pin', 'At CNT = 4 software writes 5. A live comparison against 5 would turn the output back on for one tick. Only Preload changes here, so the first pulse stays finished.', 'CNT,Write,Preload,Active,PWM'),
        (13, 'Transfer at the period boundary', 'At column 8 the counter wraps from 7 to 0. Update copies 5 into Active. The pin stays high through CNT = 4, including the count at which software wrote in the previous period.', 'CNT,Update,Preload,Active,PWM'),
        (16, 'Measure the new low interval', 'The output falls at CNT = 5 and stays low for 5, 6 and 7. High time is now 5/8, or 62.5%, with no change to the eight-tick period.', 'CNT,Active,PWM')],
       ('If the write at CNT = 4 programmed 2 instead, how many high ticks would the first and second periods contain?',
        [('2 then 2', 'The first pulse has already lasted three ticks before the write arrives.'),
         ('3 then 3', 'The threshold changes at rollover, and equality at 2 is low in the second period.'),
         ('3 then 2', 'The current period keeps 3. After the transfer only counts 0 and 1 are high.')], 2),
       ('With a 24 MHz timer tick and ARR = 7, what is the period repetition rate and the smallest compare setting that holds the output continuously high?',
        'The counter repeats at 24 MHz / 8 = 3 MHz. Use 8 for a constant high: even count 7 is below 8. A setting of 7 leaves one low tick. With a constant level there are no pin edges to measure the repetition rate.'),
       pwm, ('PWM', 4, '1'), unit='cycle',
       timing='At each left rising edge the timer advances and samples Write. PWM compares the resulting CNT and Active for that interval.')


def capture(t):
    counter, stamp = 0xF8, 0
    previous = unread = False
    captured_at = last_time = last_data = None
    reads = wraps = 0
    for i in edges(t, 'Sense', 'Read'):
        level, read = t['Sense'][i] == '1', t['Read'][i] == '1'
        latch = level and not previous
        assert not (latch and read)
        assert t['Counter'][i] == f'{counter:02X}'
        if latch:
            assert not unread  # One-deep capture, no overwrite in this measurement.
            stamp, captured_at, unread = counter, i, True
        data = elapsed = '_'
        if read:
            assert unread and captured_at is not None
            data = f'{stamp:02X}'
            if last_data is not None:
                ticks = (stamp - last_data) % 256
                assert 0 < captured_at - last_time < 256 and ticks == captured_at - last_time
                elapsed = str(ticks)
            last_time, last_data = captured_at, stamp
            unread = False
            reads += 1
        assert int(t['Latch'][i]) == latch and int(t['Unread'][i]) == unread
        assert t['Stamp'][i] == f'{stamp:02X}' and t['RData'][i] == data
        assert t['Elapsed'][i] == elapsed
        previous = level
        counter = (counter + 1) % 256
        wraps += counter == 0
    assert reads == 2 and wraps == 1 and not unread and last_time == captured_at


lesson('peripherals/capture', 490, 'Input capture: read a timestamp after counter wrap',
       'Recover a rising-edge interval across rollover even when software reads each capture at a different latency.',
       'timer input capture timestamp CCR rollover modulo subtraction period measurement interrupt latency',
       'Reduced 8-bit free-running timer, initially 0xF8. Sense is already synchronized and starts low. One capture slot starts clear; a read clears Unread but preserves Stamp. No simultaneous read and capture, no overwrite, and fewer than 256 ticks between rising edges.',
       ('ST RM0008 · §15.3.5, input capture mode and capture flag clearing', RM0008),
       [('clk', 'P P P P P P P P P P P P P P', 'Capture clock and timer increment clock.'),
        ('Counter', 'F8 F9 FA FB FC FD FE FF 00 01 02 03 04 05', 'Hex timer value presented to the capture register just before this edge.'),
        ('Sense', '0 0 1 1 1 0 0 0 0 0 0 1 1 0', 'Sampled input level after synchronization. Only a low-to-high change qualifies.'),
        ('Latch', '0 0 1 0 0 0 0 0 0 0 0 1 0 0', 'Rising-edge detection event that copies Counter into Stamp.'),
        ('Stamp', '00 . FA . . . . . . . . 03 . .', 'Hex capture register after the edge. A later timer wrap cannot change it.'),
        ('Read', '0 0 0 0 0 0 0 0 0 1 0 0 0 1', 'Completed software read of the capture register.'),
        ('Unread', '0 0 1 1 1 1 1 1 1 0 0 1 1 0', 'Post-edge flag for a capture that software has not yet consumed.'),
        ('RData', '_ _ _ _ _ _ _ _ _ FA _ _ _ 03', 'Read result in hex; x means no completed read.'),
        ('Elapsed', '_ _ _ _ _ _ _ _ _ _ _ _ _ 9', 'Software calculation in decimal ticks; x means no new pair of timestamps.')],
       [(3, 'Sample the timer, not the ISR arrival', 'At column 2 the sampled level rises. The register takes FA, the count just before this edge increments the timer. Unread is set without waiting for software.', 'Counter,Sense,Latch,Stamp,Unread'),
        (9, 'Carry the sample through rollover', 'The high level at FB and FC does not retrigger a rising-edge detector. The falling edge at FD is ignored. Counter passes from FF to 00 while Stamp holds FA.', 'Counter,Sense,Latch,Stamp'),
        (11, 'Read the old timestamp', 'At column 9 the live count is 01. Software receives FA, seven ticks after capture. Reading clears Unread, leaving the register contents intact and the slot ready for the next edge.', 'Counter,Stamp,Read,Unread,RData'),
        (14, 'Subtract timestamps modulo 256', 'The next rise captures 03. Its read at 05 returns 03, so the interval is (3 − 250) mod 256 = 9 ticks. The reads are only four ticks apart because the second read took less time to arrive.', 'Counter,Latch,Read,RData,Elapsed')],
       ('If the first read moved to Counter = 02, what would software receive, and how old would the capture be?',
        [('02, zero ticks', '02 is the live timer, not the value stored on the rising edge.'),
         ('FA, eight ticks', 'FA survives rollover. Counting six increments to 00 and two more to 02 gives eight.'),
         ('FA, seven ticks', 'Seven ticks is the original latency at 01. Moving the read one tick later adds one.')], 1),
       ('At 2 MHz, what duration do FA and 03 imply? If the interval could exceed a full counter turn, what else would you need?',
        'Nine ticks at 0.5 µs each give 4.5 µs. The same bytes could also represent 265 ticks (132.5 µs) or more. Capture an extended count, including the upper bits at each event, to distinguish those intervals.'),
       capture, ('RData', 9, '01'), unit='cycle',
       timing='Each left edge samples Sense, Read and the pre-increment Counter. Stamp, flags and read results show that edge’s outcome.')


def encoder(t):
    a = b = position = faults = 0
    up = down = 0
    for i in edges(t, 'A', 'B'):
        na, nb = int(t['A'][i]), int(t['B'][i])
        assert t['PrevAB'][i] == f'{a}{b}'
        changed = (a ^ na) + (b ^ nb)
        if changed == 2:
            faults += 1
        # For exactly one changed input, old A XOR new B identifies B-leading motion.
        delta = (1 if a ^ nb else -1) if changed == 1 else 0
        position += delta
        up += delta > 0
        down += delta < 0
        assert t['Step'][i] == (f'{delta:+d}' if delta else '0')
        assert int(t['Position'][i]) == position == up - down
        assert int(t['PhaseErr'][i]) == (faults != 0)
        a, b = na, nb
    assert faults == 1 and down == 4 and up == 6 and (a, b) == (0, 0)


lesson('peripherals/encoder', 494, 'Quadrature encoder: count both edges and reverse direction',
       'Decode signed motion from successive A/B samples and identify when two changed bits hide the direction.',
       'quadrature encoder QEI eQEP Gray code x4 phase error direction position channel swap',
       'Sampled x4 decoder with synchronized inputs, previous AB = 00 and signed position 0. B leading A is positive by wiring convention. A two-bit change sets a sticky flag; this model holds position and uses the new pair as its next baseline. No index, filtering or counter overflow.',
       ('TI SPRU790D · §3.1.1, Quadrature Count Mode, Fig. 6 and Phase Error Flag',
        'https://www.ti.com/lit/ug/spru790d/spru790d.pdf#page=16'),
       [('clk', 'P P P P P P P P P P P P P', 'Decoder sampling clock, not a pulse from the encoder.'),
        ('A', '0 0 1 1 0 0 1 1 0 0 1 1 0', 'First sampled channel, the left bit of AB.'),
        ('B', '0 1 1 0 0 0 0 1 1 0 1 0 0', 'Second sampled channel, the right bit of AB.'),
        ('PrevAB', '00 . 01 11 10 00 . 10 11 01 00 11 10', 'Stored pair entering this edge, before accepting the new A and B.'),
        ('Step', '0 +1 +1 +1 +1 0 -1 -1 -1 -1 0 +1 +1', 'Signed increment accepted on this sample, not a persistent direction bit.'),
        ('Position', '0 1 2 3 4 . 3 2 1 0 . 1 2', 'Accumulated signed count after the sample. It excludes motion that could not be resolved.'),
        ('PhaseErr', '0 0 0 0 0 0 0 0 0 0 1 1 1', 'Sticky indication that both sampled channels changed between two observations.')],
       [(5, 'Follow the B-leading cycle', 'Read A before B in each pair: 00 → 01 → 11 → 10 → 00. B rises first. Each transition changes one bit, and both falling edges count too. One electrical cycle adds four counts.', 'A,B,PrevAB,Step,Position'),
        (10, 'Reverse without changing the edge count', 'Column 5 repeats 00 and adds nothing. Now A rises first: 00 → 10 → 11 → 01 → 00. Four negative steps bring Position from 4 to 0. Counting A edges alone would miss the reversal.', 'A,B,PrevAB,Step,Position'),
        (11, 'Recognize a missing intermediate sample', 'At column 10, 00 is followed by 11. Travel through 01 and travel through 10 would give opposite signs. The decoder sets PhaseErr and adds zero rather than guessing which transition it missed.', 'PrevAB,A,B,Step,PhaseErr'),
        (13, 'Resume relative motion from 11', 'The observed pair 11 becomes the baseline. The moves to 10 and then 00 each add one. Position reads 2, but PhaseErr stays high because these good samples cannot recover the earlier displacement.', 'PrevAB,A,B,Step,Position,PhaseErr')],
       ('Starting from AB = 00 and Position = 0, what do samples 01 → 11 → 01 → 00 produce?',
        [('Position 0, flag clear', 'Two forward edges are retraced by two reverse edges. Every move changes exactly one bit.'),
         ('Position 4, flag clear', 'There are four edges, but the last two undo the first two.'),
         ('Position 0, flag set', 'A reversal is allowed. The move from 11 back to 01 changes just A.')], 0),
       ('An encoder produces 500 complete A cycles per shaft revolution. How far is a net +125 counts in x4 mode, and what changes if A and B are exchanged before the same motion?',
        'There are 2,000 counts per revolution. The measured displacement is 125 × 360° / 2,000 = +22.5°. Exchanging the channels reverses the measured sign to −125 counts (−22.5°) without changing the mechanical motion.'),
       encoder, ('Position', 10, '2'), unit='cycle',
       timing='Each left rising edge compares sampled A and B with PrevAB. Step, Position and PhaseErr show the result of that comparison.')
