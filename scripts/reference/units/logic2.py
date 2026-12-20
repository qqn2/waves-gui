from kit import decode, entries, lesson


def pipeline(t):
    # Source register, first arithmetic register, then output register.
    src = s1 = s2 = None
    launched = []
    delivered = []
    for n, clk in enumerate(t['clk']):
        assert clk == 'P'
        s2 = None if s1 is None else (s1[0], (2 * s1[1]) & 255, s1[2])
        s1 = None if src is None else (src[0], (src[1] + 3) & 255, src[2])
        valid, tag, x = (t[k][n] for k in ('launch', 'in tag', 'x'))
        assert valid in ('0', '1')
        if valid == '1':
            assert tag != '_' and x.isdecimal() and 0 <= int(x) < 256
            src = (tag, int(x), n)
            launched.append((tag, n))
        else:
            assert tag == x == '_'
            src = None
        for word, age, v, name, data in ((s1, 1, 'S1 valid', 'S1 tag', 'sum'),
                                          (s2, 2, 'out valid', 'out tag', 'y')):
            assert t[v][n] == str(int(word is not None))
            if word is None:
                assert t[name][n] == t[data][n] == '_'
            else:
                assert n - word[2] == age
                assert (t[name][n], t[data][n]) == (word[0], str(word[1]))
        if s2 is not None:
            delivered.append((s2[0], n - 2))
    assert src is s1 is s2 is None and launched and delivered == launched


lesson('logic/pipeline', 12, 'Two-stage pipeline: a new word every cycle',
       'Follow a gap and three consecutive words through two arithmetic stages. Use the valid bit to distinguish a zero result from an empty slot.',
       'latency throughput initiation interval bubble tag alignment unsigned wraparound',
       'Both stages start empty and advance every cycle. Stage 1 adds 3; stage 2 doubles the sum. Each keeps the low eight bits. Numbers are decimal. An x in a data or tag lane means no valid word.',
       ('Computation Structures · §§11.5–11.5.1, Pipelined Circuits and Well-formed Pipelines',
        'https://computationstructures.org/notes/performance/notes.html#TARGET_11.5'),
       [('clk', 'P P P P P P P P', 'Each left edge clocks the source register and both arithmetic registers.'),
        ('launch', '1 0 1 1 1 0 0 0', 'The source launches a new word on this edge when high.'),
        ('in tag', 'A _ B C D _ _ _', 'Identity of the newly launched word, carried beside its data.'),
        ('x', '=5 _ 9 126 253 _ _ _', 'Unsigned byte launched by the source.'),
        ('S1 valid', '0 1 0 1 1 1 0 0', 'A valid word occupies the first arithmetic register after the edge.'),
        ('S1 tag', '_ A _ B C D _ _', 'Tag delayed by the same register as the sum.'),
        ('sum', '=_ 8 _ 12 129 0 _ _', 'First register: the preceding cycle’s x plus 3, modulo 256.'),
        ('out valid', '0 0 1 0 1 1 1 0', 'High for every valid output, including a result of zero.'),
        ('out tag', '_ _ A _ B C D _', 'Identity accompanying the second register’s result.'),
        ('y', '=_ _ 16 _ 24 2 0 _', 'Second register: twice the preceding sum, modulo 256.')],
       [(2, 'Launch A, then leave a gap', 'Edge 0 launches A with x = 5. Edge 1 puts 8 in the first register while the source launches nothing. The empty input slot does not stop A.', 'launch,in tag,x,S1 valid,S1 tag,sum'),
        (4, 'Delay the gap as well as the word', 'At edge 2, A emerges as 16 just as B launches. The gap from edge 1 reaches the output at edge 3. B is already in the first register with sum 12.', 'in tag,S1 tag,sum,out valid,out tag,y'),
        (6, 'Overlap the arithmetic', 'At edge 4 the source launches D, stage 1 holds C’s 129 and stage 2 holds B’s 24. At edge 5 C produces 258 modulo 256, or 2. Two cycles of latency still permit consecutive results.', 'in tag,S1 tag,sum,out tag,y'),
        (8, 'Count D as a real result', 'D’s 253 plus 3 wrapped to zero at edge 5. Edge 6 reports tag D, value 0 and valid high. Only at edge 7 is the output empty again.', 'out valid,out tag,y')],
       ('Which value and tag accompany out valid at edge 5?',
        [('24, B', 'B launched at edge 2, so its result was available one edge earlier.'),
         ('2, C', 'C launched at edge 3. Its sum of 129 doubles to 258, leaving 2 in the low byte.'),
         ('0, D', 'D has reached the sum register at edge 5. Its output follows at edge 6.')], 1),
       ('At 250 MHz, launch eight words without gaps starting at edge 10. When do the first and last results appear, and how long is it from first launch to last result?',
        'The launches occupy edges 10 through 17. Add two edges to get results at 12 through 19. The elapsed time is nine periods of 4 ns, or 36 ns. Each individual word spends only 8 ns in flight.'),
       pipeline, ('out tag', 5, 'D'), unit='cycle',
       timing='Edge n launches x. The first register updates at n+1 and the output at n+2. All lanes show post-edge values.')


def one_hot(t):
    idle, busy, done = 1, 2, 4
    q = idle
    started = released = 0
    pending_start = False
    for n, clk in enumerate(t['clk']):
        assert clk == 'P'
        start, finish, ack = (int(t[k][n]) for k in ('start', 'finish', 'ack'))
        assert all(x in (0, 1) for x in (start, finish, ack))
        assert not pending_start or start == 1
        assert not finish or q == busy
        assert not ack or q == done
        old = q
        accept = old == idle and start == 1
        pending_start = start == 1 and not accept
        if accept:
            q = busy
            started += 1
        elif old == busy and finish:
            q = done
        elif old == done and ack:
            q = idle
            released += 1
        assert started - released == int(q != idle)
        assert t['accepted'][n] == str(int(accept))
        assert t['q[2:0]'][n] == format(q, '03b')
        bits = tuple(t[k][n] for k in ('done', 'busy', 'idle'))
        assert bits == tuple(str(int(q == state)) for state in (done, busy, idle))
        assert bits.count('1') == 1 and (old ^ q).bit_count() == (0 if old == q else 2)
    assert not pending_start and q == idle and started == released > 0


lesson('logic/fsm', 30, 'One-hot FSM: which edge accepts the next job?',
       'Decode a three-bit controller and decide whether a start request coincident with an acknowledgement begins a new job.',
       'one hot finite state machine RTL state encoding transition idle busy done request acknowledgement',
       'Reset leaves IDLE = 001. The only advances are IDLE → BUSY on start, BUSY → DONE on finish, and DONE → IDLE on ack. Otherwise the state holds. Recovery from zero or multiple set bits is a separate design choice, not exercised here.',
       ('SystemVerilog for RTL Modeling, Simulation, and Verification · §4.2.2, FSM State Encoding',
        'https://systemverilog.dev/4.html#fsm-state-encoding'),
       [('clk', 'P P P P P P P P P', 'One rising edge at the left of each cycle.'),
        ('start', '0 1 0 0 0 1 1 0 0', 'Requester holds this level until the controller accepts the job.'),
        ('finish', '0 0 0 1 0 0 0 1 0', 'Worker reports completion to a controller in BUSY.'),
        ('ack', '0 0 0 0 0 1 0 0 1', 'Consumer acknowledges the outstanding DONE indication.'),
        ('accepted', '0 1 0 0 0 0 1 0 0', 'Event annotation: start was high and the pre-edge state was IDLE.'),
        ('q[2:0]', '001 010 . 100 . 001 010 100 001', 'Stored one-hot word after the edge, ordered done, busy, idle.'),
        ('idle', '1 0 0 0 0 1 0 0 1', 'Bit 0: a request can be accepted at the next edge.'),
        ('busy', '0 1 1 0 0 0 1 0 0', 'Bit 1: a job is running.'),
        ('done', '0 0 0 1 1 0 0 1 0', 'Bit 2: a completed job awaits acknowledgement.')],
       [(3, 'Move the set bit into BUSY', 'Edge 1 samples start while the old word is 001. The job is accepted and q becomes 010. With no finish at edge 2, the same bit stays set.', 'start,accepted,q[2:0],idle,busy'),
        (5, 'Remember a one-cycle finish', 'Edge 3 moves the set bit from busy to done. The worker drops finish, but q stays 100 through edge 4 because the consumer has not acknowledged the result.', 'finish,ack,q[2:0],done'),
        (7, 'Use the state before the edge', 'At edge 5 both ack and start are high. The old state is DONE, so ack returns q to 001 without accepting a job. The requester keeps start high, and edge 6 accepts it from IDLE.', 'ack,start,accepted,q[2:0],idle'),
        (9, 'Return to the reset encoding', 'The second finish and ack arrive on successive edges. Each move, 010 → 100 and 100 → 001, clears one bit and sets another. Exactly one bit is high in every sampled state.', 'finish,ack,q[2:0],busy,done,idle')],
       ('Keep the first ack at edge 5. If the second request first raises start at edge 7, with finish at 8 and ack at 9, what does edge 6 show?',
        [('001, not accepted', 'Edge 5 returns the controller to IDLE. Start is still low at edge 6, so the state holds and no job is accepted.'),
         ('010, accepted', 'IDLE means the controller is ready, but acceptance also requires start. The second request arrives at edge 7.'),
         ('100, not accepted', 'The acknowledgement already cleared DONE at edge 5, independently of start.')], 0),
       ('Count state-register bit changes for one complete job from IDLE back to IDLE, including three extra cycles in BUSY and two in DONE. How does 00 → 01 → 10 → 00 compare?',
        'The one-hot path makes three moves with two bit changes each: six total. Holds add none. The two-bit path changes 1 + 2 + 1 = 4 bits. That count alone does not measure switching in the decode logic.'),
       one_hot, ('accepted', 5, '1'), unit='cycle',
       timing='Each left rising edge samples start, finish and ack against the old state. Accepted marks that edge; q and its bits show the result.')


def edge_detector(t):
    def transition(state, level):
        if not level:
            return 'ARM'
        return 'PULSE' if state == 'ARM' else 'HIGH'

    state = 'ARM'
    old_clk = old_level = 0
    pending = False
    captures = 0
    for n, c in enumerate(t['clk']):
        clk, level = int(c), int(t['level'][n])
        assert clk == 1 - old_clk and level in (0, 1)
        if clk:
            assert old_level == level
            state = transition(state, level)
            captures += int(pending)
        mealy = state == 'ARM' and level == 1
        moore = state == 'PULSE'
        if clk:
            assert moore == pending
        assert t['state'][n] == state and t['next'][n] == transition(state, level)
        assert t['Mealy'][n] == str(int(mealy))
        assert t['Moore'][n] == str(int(moore))
        old_clk, old_level, pending = clk, level, mealy
    assert state == 'ARM' and not pending and captures > 0


lesson('logic/moore-mealy', 32, 'Mealy and Moore outputs on the same detector',
       'Change the input between rising edges and see which output can respond without a change of state.',
       'finite state machine Mealy Moore combinational decode input sensitivity rising level pulse',
       'The detector starts in ARM with level low. A sampled low always arms it. A sampled high takes ARM to PULSE and any other state to HIGH. Both outputs are combinational decodes of this one FSM. Propagation delays are omitted.',
       ('Computation Structures · §9.2.2, Moore vs Mealy Machines',
        'https://computationstructures.org/notes/fsms/notes.html#TARGET_9.2.2'),
       [('clk', '1 0 1 0 1 0 1 0 1 0 1 0', 'Starts with a rise at step 0. Only rising edges load the state register.'),
        ('level', '0 1 1 0 0 1 1 1 1 0 0 0', 'Synchronous test input, changed only on falling edges in this trace.'),
        ('state', 'ARM . PULSE . ARM . PULSE . HIGH . ARM .', 'Current register: waiting for a high, reporting it, or waiting for a low.'),
        ('next', 'ARM PULSE HIGH ARM . PULSE HIGH . . ARM . .', 'Combinational state candidate. Only the value present just before a rising edge is loaded.'),
        ('Mealy', '0 1 0 0 0 1 0 0 0 0 0 0', 'High when the current state is ARM and level is high.'),
        ('Moore', '0 0 1 1 0 0 1 1 0 0 0 0', 'High whenever the current state is PULSE, regardless of level.')],
       [(2, 'Hold ARM fixed and raise level', 'Between steps 0 and 1, only a falling clock edge intervenes. The register still says ARM. The high input raises Mealy and changes next to PULSE, but Moore stays low.', 'clk,level,state,next,Mealy,Moore'),
        (4, 'Observe the opposite response', 'The rise at step 2 loads PULSE. Mealy drops because the detector is no longer armed. At step 3 level falls and next changes to ARM, yet Moore stays high for the rest of PULSE.', 'level,state,next,Mealy,Moore'),
        (8, 'Detect a second assertion', 'The low sampled at step 4 rearms the detector. Level rises at step 5, so Mealy leads the change into PULSE at step 6. This time the input stays high.', 'clk,level,state,Mealy,Moore'),
        (12, 'Avoid counting the held high twice', 'At step 8 the register enters HIGH, not PULSE again. Both outputs are low. Dropping level at step 9 prepares ARM; only the rise at step 10 actually loads it.', 'clk,level,state,next,Mealy,Moore')],
       ('If level stays high at step 3 and through the rise at step 4, what settles just after that rise?',
        [('PULSE, Moore high', 'PULSE reports only the first sampled high. A further high moves the register on.'),
         ('ARM, Mealy high', 'A sampled low is required to return to ARM. No such sample occurs here.'),
         ('HIGH, both low', 'PULSE with level high selects HIGH. The new state satisfies neither output condition.')], 2),
       ('Add a rising-edge flip-flop, initially zero, to sample Mealy. What does its output show at steps 1 through 4, and why does it match Moore here?',
        'It reads 0, 1, 1, 0. The rise at step 2 samples the preceding Mealy high, and the rise at step 4 samples a low. Entry into PULSE has exactly that same condition. Input dependence defines Mealy logic; a register can still follow it.'),
       edge_detector, ('Moore', 3, '0'), unit='half-cycle',
       timing='Each step spans half a cycle. State loads on even steps; level may change on odd steps. Read settled values after each transition.')


def reorder(t):
    size = 3
    head = tail = count = 0
    tags = [None] * size
    results = [None] * size
    issued, retired = [], []
    for n, clk in enumerate(t['clk']):
        assert clk == 'P'
        op, wb, data = (t[k][n] for k in ('dispatch', 'wb slot', 'wb data'))
        # Check both requests against pre-edge occupancy. No same-edge reuse.
        if op != '_':
            assert count < size and tags[tail] is None and op not in issued
        if wb != '_':
            assert wb.isdecimal() and 0 <= int(wb) < size and data.isdecimal()
            slot = int(wb)
            assert tags[slot] is not None and results[slot] is None
        else:
            assert data == '_'
        commit = count > 0 and results[head] is not None
        tag = value = '_'
        if commit:
            tag, value = tags[head], results[head]
            retired.append(tag)
            tags[head] = results[head] = None
            count -= 1
            head = (head + 1) % size
        if wb != '_':
            results[slot] = data
        assigned = '_'
        if op != '_':
            assigned = str(tail)
            tags[tail] = op
            issued.append(op)
            tail = (tail + 1) % size
            count += 1
        assert 0 <= count <= size and count == sum(x is not None for x in tags)
        assert tail == (head + count) % size and issued[:len(retired)] == retired
        assert all(results[i] is None or tags[i] is not None for i in range(size))
        mask = sum(1 << i for i, result in enumerate(results) if result is not None)
        assert t['alloc'][n] == assigned and t['done'][n] == format(mask, '03b')
        assert t['head'][n] == (tags[head] if count else '_') and t['live'][n] == str(count)
        assert t['ret valid'][n] == str(int(commit))
        assert (t['retire'][n], t['result'][n]) == (tag, value)
    assert issued and issued == retired and count == 0 and head == tail


lesson('logic/reorder', 100, 'Reorder buffer: finish out of order, retire in order',
       'Track completed results by slot and decide when the oldest instruction can retire, even after the allocation pointer wraps.',
       'ROB dispatch commit writeback retirement head tail circular buffer instruction order',
       'This teaching ROB starts empty at slot 0. It has three circular slots and stores results locally. At most one dispatch, writeback and retirement occur per edge. Only a previously completed head can retire; a freed slot is reusable next cycle. No exceptions or squashes. An x means no event or no head.',
       ('RISC-V BOOM documentation · The Reorder Buffer (ROB) and the Dispatch Stage, “The Commit Stage”',
        'https://docs.boom-core.org/en/latest/sections/reorder-buffer.html#the-commit-stage'),
       [('clk', 'P P P P P P P P P P', 'Rising edges delimit the allocation, writeback and retirement events.'),
        ('dispatch', 'U0 U1 U2 _ _ _ _ U3 _ _', 'Instruction entering in program order; a tag denotes a dispatch event.'),
        ('alloc', '=0 1 2 _ _ _ _ 0 _ _', 'Physical slot assigned to the instruction on this edge.'),
        ('wb slot', '=_ _ _ 2 1 0 _ _ 0 _', 'Execution unit’s destination slot; a number denotes writeback.'),
        ('wb data', '=_ _ _ 73 21 86 _ _ 40 _', 'Decimal result supplied with the writeback slot.'),
        ('done', '000 . . 100 110 111 110 100 001 000', 'Post-edge completion bits for slots 2, 1, 0 from left to right. A free slot has its bit cleared.'),
        ('head', 'U0 . . . . . U1 U2 U3 _', 'Oldest live instruction after this edge, not the one just retired.'),
        ('live', '=1 2 3 . . . 2 . 1 0', 'Allocated slots after this edge, including completed but unretired instructions.'),
        ('ret valid', '0 0 0 0 0 0 1 1 1 1', 'A retirement takes place at this edge.'),
        ('retire', '_ _ _ _ _ _ U0 U1 U2 U3', 'Instruction leaving the pre-edge head on a retirement event.'),
        ('result', '=_ _ _ _ _ _ 86 21 73 40', 'Value retired with that instruction, read from the head slot.')],
       [(3, 'Reserve slots in program order', 'U0, U1 and U2 take slots 0, 1 and 2. The tail wraps to 0, but all three slots are live. No result is ready and U0 is still the head.', 'dispatch,alloc,done,head,live'),
        (6, 'Let younger instructions finish first', 'Slot 2 receives 73 and slot 1 receives 21. Mask 110 leaves slot 0 unfinished, so neither result retires. Edge 5 finally writes 86 into slot 0. The head was not done before that edge.', 'wb slot,wb data,done,head,ret valid'),
        (8, 'Release and reuse slot 0', 'Edge 6 retires U0 with 86 and clears bit 0. Edge 7 allocates that slot to U3 while U1 retires with 21. Occupancy stays at two; U3 does not inherit U0’s completion.', 'dispatch,alloc,done,live,retire,result'),
        (10, 'Read results by age, not slot number', 'Edge 8 retires U2 with 73 as slot 0 receives U3’s 40. The post-edge head is now U3. Edge 9 retires it and clears the last completion bit.', 'wb slot,wb data,done,head,ret valid,retire,result')],
       ('Keep the first three dispatches and writebacks, but omit U3. What can retire on edge 6?',
        [('U2 with 73', 'Slot 2 finished first, but it is still behind both older instructions.'),
         ('U0 with 86', 'Before edge 6 the head is U0 and its done bit is set. Only that head can leave.'),
         ('All three results', 'Mask 111 makes each instruction complete, but this retirement port removes only one per edge.')], 1),
       ('With only U0, U1 and U2 dispatched, delay U0’s writeback from edge 5 to edge 8. When do the three results retire, and when is slot 0 available to allocate again?',
        'Edge 8 records U0’s result. U0 retires at 9, U1 at 10 and U2 at 11. Slot 0 first becomes available for a new dispatch at edge 10, one edge after U0 leaves.'),
       reorder, ('result', 8, '40'), unit='cycle',
       timing='At each rising edge, retire from the old head and sample dispatch and writeback. Head, live and done show the updated buffer.')


def clock_mux(t):
    owner = 'A'
    prev_a, prev_b, prev_out = 0, 0, 0
    rise = fall = None
    widths = []
    selection = t['select B']
    assert selection[0] == '0'
    for n, req in enumerate(selection):
        a, b = int(t['A'][n]), int(t['B'][n])
        assert a == int(n % 4 < 2) and b == int((n - 1) % 4 < 2)
        assert req in ('0', '1')
        if n and selection[n - 1] == '1':
            assert req == '1'
        target = 'B' if req == '1' else 'A'
        falling = {'A': prev_a and not a, 'B': prev_b and not b}
        if owner is not None:
            if target != owner and falling[owner]:
                owner = None
        elif falling[target]:
            owner = target
        pass_a, pass_b = int(owner == 'A'), int(owner == 'B')
        assert t['pass A'][n] == str(pass_a) and t['pass B'][n] == str(pass_b)
        assert pass_a + pass_b <= 1
        out = (pass_a & a) | (pass_b & b)
        assert t['out'][n] == str(out)
        width = '_'
        if out and not prev_out:
            assert (pass_a and not prev_a) or (pass_b and not prev_b)
            assert fall is None or n - fall >= 2
            rise = n
        if prev_out and not out:
            assert rise is not None and n - rise == 2
            widths.append(n - rise)
            width = str(widths[-1])
            fall, rise = n, None
        assert t['width'][n] == width
        prev_a, prev_b, prev_out = a, b, out
    assert owner == target == 'B' and rise is None and widths


lesson('logic/clock-mux', 45, 'Glitch-free clock mux: disable A before enabling B',
       'Find the first output edge from the new clock and measure the low interval inserted to preserve complete high pulses.',
       'clock selection switching break before make BUFGCTRL glitchless phase falling edge pulse width',
       'A initially drives. Both clocks run continuously at period T and 50% duty; B lags A by T/4. Model the default low-hold BUFGCTRL select sequence with IGNORE inactive. Ownership flags are explanatory, not CE pins. Ideal edges omit cell delays and do not establish hardware timing margins.',
       ('AMD UG572 · UltraScale Architecture Clocking Resources User Guide, BUFGCTRL · S0/S1 switching sequence',
        'https://docs.amd.com/r/en-US/ug572-ultrascale-clocking/BUFGCTRL'),
       [('A', '1 1 0 0 1 1 0 0 1 1 0 0 1 1 0 0', 'Original clock, rising at step 0 and every four steps thereafter.'),
        ('B', '0 1 1 0 0 1 1 0 0 1 1 0 0 1 1 0', 'New clock, rising one step after each A rise.'),
        ('select B', '0 0 0 0 0 1 1 1 1 1 1 1 1 1 1 1', 'This example requires one switch from 0 (A) to 1 (B). Hold the new selection for the rest of the trace.'),
        ('pass A', '1 1 1 1 1 1 0 0 0 0 0 0 0 0 0 0', 'Ownership annotation: A can drive the output until its falling edge.'),
        ('pass B', '0 0 0 0 0 0 0 1 1 1 1 1 1 1 1 1', 'Ownership annotation: B can drive only after A is off and B has fallen.'),
        ('out', '1 1 0 0 1 1 0 0 0 1 1 0 0 1 1 0', 'Selected clock level, held low while neither source owns the output.'),
        ('width', '=_ _ 2 _ _ _ 2 _ _ _ _ 2 _ _ _ 2', 'Measurement at each output fall: preceding high time in steps. An x means no pulse ended here.')],
       [(5, 'Measure an ordinary A pulse', 'The first rise at step 0 and fall at step 2 give a high time of two steps, or T/2. A starts another pulse at step 4.', 'A,pass A,out,width'),
        (7, 'Finish the pulse already in progress', 'The request changes at step 5 while A is high. A retains ownership until its fall at step 6. B is still high at that point, so passing it immediately would extend the pulse.', 'A,B,select B,pass A,pass B,out'),
        (9, 'Wait for B to go low', 'Both paths are off during step 6. B falls at step 7 and takes ownership while low. The A rise at step 8 no longer reaches the output.', 'A,B,pass A,pass B,out'),
        (16, 'Count the first complete B pulse', 'B’s rise at step 9, or 2.25T, ends a three-step output low. Its fall at step 11 records a two-step high, as does the fall at 15. A longer gap between edges is compatible with glitch-free switching.', 'B,pass B,out,width')],
       ('Move the selection request to step 7. Under the same falling-edge rule, when is the first B rise passed?',
        [('Step 9', 'A’s fall at step 6 preceded the request, so A still owns the output at step 9.'),
         ('Step 11', 'A releases on its fall at 10. Step 11 is the B fall that grants ownership, not a rise.'),
         ('Step 13', 'After the request, A falls at 10 and B falls at 11. The following B rise is at 13.')], 2),
       ('A divide-by-two flip-flop starts at 0 and toggles on every rising edge of the displayed output. Which of its low intervals is stretched, and by how much?',
        'It toggles at steps 0, 4, 9 and 13. Its low from 4 to 9 lasts five steps instead of four, an extension of T/4. Every incoming high pulse was still T/2 wide.'),
       clock_mux, ('pass B', 6, '1'), unit='step',
       timing='Each step is T/4. Read levels after the left boundary. The old source releases on its fall; the new source takes over on its next fall.')


def _check_source_holds():
    # Neither violation changes sampled outputs, so check the source contract too.
    for name, lane, n, value in (('logic/fsm', 'start', 3, '1'),
                                 ('logic/clock-mux', 'select B', 9, '0')):
        item = next(e for e in entries if e['id'] == name)
        rows = decode(item['wave'])
        assert rows[lane][n] != value
        rows[lane][n] = value
        try:
            item['simulate'](rows)
        except AssertionError:
            continue
        raise AssertionError((name, 'accepted broken hold', lane, n))


_check_source_holds()
