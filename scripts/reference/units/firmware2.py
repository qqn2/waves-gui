from kit import lesson


def start(t):
    addr, active, held = '00', None, None
    starts = finishes = 0
    for i, edge in enumerate(t['clk']):
        reg, data, reply = (t[k][i] for k in ('Reg', 'WData', 'Reply'))
        assert edge == 'P' and t['Done'][i] in ('0', '1')
        if held is not None:
            assert (reg, data) == held
        if reg == '_':
            assert data == reply == '_'
        else:
            assert reg in ('ADDR', 'CTRL') and reply in ('WAIT', 'OK', 'ERR')
            assert len(data) == 2 and 0 <= int(data, 16) <= 255
            if reg == 'CTRL':
                assert active is None and int(data, 16) <= 1
        held = (reg, data) if reply == 'WAIT' else None
        commit = reply == 'OK'
        launch = commit and reg == 'CTRL' and bool(int(data, 16) & 1)
        if t['Done'][i] == '1':
            assert active is not None
            active = None
            finishes += 1
        if commit and reg == 'ADDR':
            addr = data
        if launch:
            active = addr
            starts += 1
        assert t['Commit'][i] == str(int(commit)) and t['Launch'][i] == str(int(launch))
        assert t['Addr'][i] == addr and t['Active'][i] == (active or '_')
        assert starts - finishes == int(active is not None)
    assert held is None and active is None and starts == finishes > 0


lesson('firmware/start', 727, 'START writes: launch once and snapshot the address',
       'Decide which writes launch work and which address the engine keeps when firmware stages its next job.',
       'firmware MMIO command CSR START side effect commit wait states error retry address shadow register',
       'This custom engine starts idle with ADDR=00. ADDR stages an 8-bit word index even during work. Firmware writes CTRL only while idle; bit 0 is a START strobe. WAIT holds one write, OK commits it, and ERR ends it without side effects. These bus and staging rules are local, not a flash controller specification.',
       ('OpenTitan flash controller · CONTROL.START and address setup',
        'https://opentitan.org/book/hw/ip/flash_ctrl/doc/registers.html#control--start'),
       [('clk', 'P P P P P P P P P P', 'Register and engine clock; edge numbers start at 0.'),
        ('Reg', 'ADDR CTRL . . ADDR _ CTRL CTRL CTRL _', 'Decoded write destination; x means no write. Adjacent CTRL boxes without a hold are separate writes.'),
        ('WData', '25 01 . . 38 _ 00 01 01 _', 'Hex byte held with Reg during a wait; x when idle.'),
        ('Reply', 'OK WAIT WAIT OK OK _ OK ERR OK _', 'Target response to this attempt. Only WAIT keeps the transfer open; x when idle.'),
        ('Done', '0 0 0 0 0 1 0 0 0 1', 'Engine retires its current operation on this edge.'),
        ('Commit', '1 0 0 1 1 0 1 0 1 0', 'Successful register write, including writes that do not start work.'),
        ('Addr', '25 . . . 38 . . . . .', 'Staged word index after the edge, in hex.'),
        ('Launch', '0 0 0 1 0 0 0 0 1 0', 'One pulse per committed CTRL write with bit 0 set.'),
        ('Active', '_ _ _ 25 . _ _ _ 38 _', 'Index captured by the running job; x means the engine is idle.')],
       [(1, 'Decode the destination first', 'The write of 0x25 commits at edge 0. Its low bit is one, but the destination is ADDR. Firmware has selected a word, not started the engine.', 'Reg,WData,Commit,Addr,Launch'),
        (4, 'Two waits, one launch', 'CTRL=01 stays on the interface at edges 1 and 2. Neither WAIT changes the engine. The OK at edge 3 qualifies the strobe once and copies 0x25 into Active.', 'Reg,WData,Reply,Commit,Launch,Active'),
        (6, 'Prepare the next word independently', 'At edge 4, Addr changes to 0x38 while Active still reads 0x25. The snapshot protects the running job from that write. Done at edge 5 frees the engine.', 'Addr,Active,Done'),
        (8, 'Separate a zero strobe from an error', 'CTRL=00 commits at edge 6 but requests no work. CTRL=01 at edge 7 requests work but receives ERR. Neither edge launches anything, for different reasons.', 'Reg,WData,Reply,Commit,Launch'),
        (10, 'Retry as a new write', 'ERR ended the previous transfer. The fresh CTRL=01 at edge 8 receives OK and captures 0x38. Done at edge 9 retires this second job.', 'Reply,Launch,Addr,Active,Done')],
       ('Just after edge 4, which word is the engine processing?',
        [('0x38', 'That is the new staging value. It has not been launched yet.'),
         ('0x25', 'Edge 3 captured 0x25. The ADDR write at edge 4 cannot redirect this job.'),
         ('No word', 'The first job remains active until Done at edge 5.')], 1),
       ('Starting idle with Addr=0x12, an ADDR=0x41 write ends in ERR. CTRL=01 then gets three WAITs and an OK. How many commits and launches occur, and for which word?',
        'One commit and one launch, both on the final OK. The failed address write left 0x12 staged. The three WAITs neither commit nor resample an active job.'),
       start, ('Launch', 2, '1'), unit='cycle',
       timing='Sample Reg, WData, Reply and Done at each left rising edge. Commit and Launch mark that edge; Addr and Active are post-edge.')


def set_clear(t):
    set_first = clear_first = 0
    collisions = 0
    for i, edge in enumerate(t['clk']):
        access, mask, event = (t[k][i] for k in ('Access', 'W1C', 'Event'))
        assert edge == 'P' and access in ('Idle', 'Read', 'Write')
        assert (mask != '_') == (access == 'Write')
        hw = int(event, 2)
        sw = int(mask, 2) if access == 'Write' else 0
        assert 0 <= hw < 4 and 0 <= sw < 4
        for lane, old in (('Read S', set_first), ('Read C', clear_first)):
            assert t[lane][i] == (f'{old:02b}' if access == 'Read' else '_')
        set_first = (set_first & ~sw) | hw
        clear_first = (clear_first | hw) & ~sw
        collisions |= hw & sw
        assert t['Set wins'][i] == f'{set_first:02b}'
        assert t['Clr wins'][i] == f'{clear_first:02b}'
        assert clear_first & ~set_first == 0
    assert collisions and set_first == clear_first == 0


lesson('firmware/set-clear', 732, 'W1C status: which update wins on the same bit?',
       'Compare two sticky status registers under the same writes, then predict what a read captures when another event arrives.',
       'hardware software concurrency CSR write one to clear W1C RW1C simultaneous collision priority sticky status readback',
       'Two alternative implementations start at 00. Bit 1 flags overrun and bit 0 flags a dropped sample. Each event sets its bit; a write of one requests a clear, and zero leaves that bit alone. Set wins gives the event priority. Clr wins follows the cited RW1C rule with hardware feeding back old status OR events. Reads have no side effects.',
       ('OpenTitan reggen · Simultaneous SW and HW access, RW1C equation',
        'https://opentitan.org/book/util/reggen/index.html#simultaneous-sw-and-hw-access'),
       [('clk', 'P P P P P P P P', 'Common status update and firmware access clock.'),
        ('Event', '01 10 10 00 01 01 01 00', 'Binary hardware set mask [1:0]. Each column is a fresh sample.'),
        ('Access', 'Idle Read Write Read Write Write Read Write', 'Completed firmware access, or Idle if there is none.'),
        ('W1C', '_ _ 11 _ 10 01 _ 01', 'Binary write mask; x means no write and therefore no clear request.'),
        ('Set wins', '01 11 10 . 01 . . 00', 'Status S after clearing selected old bits and then applying events.'),
        ('Clr wins', '01 11 00 . 01 00 01 00', 'Status C after applying events and then clearing selected bits.'),
        ('Read S', '_ 01 _ 10 _ _ 01 _', 'Pre-edge value returned by a read of S; x outside reads.'),
        ('Read C', '_ 01 _ 00 _ _ 00 _', 'Pre-edge value returned by a read of C; x outside reads.')],
       [(2, 'Read the old word', 'A dropped sample sets bit 0 at edge 0. The read at edge 1 captures 01 in both designs, even though the overrun at that edge takes both stored words to 11.', 'Event,Access,Read S,Read C,Set wins,Clr wins'),
        (4, 'Resolve only the overlapping bit', 'At edge 2 the mask 11 clears bit 0 unopposed. Bit 1 also sees a new overrun: S keeps it and C clears it. The edge 3 read distinguishes 10 from 00. W1C alone does not specify that choice.', 'Event,W1C,Set wins,Clr wins,Read S,Read C'),
        (5, 'Update separate bits together', 'At edge 4 firmware clears bit 1 while hardware sets bit 0. The masks do not overlap. Both designs reach 01 even though their old words differed.', 'W1C,Event,Set wins,Clr wins'),
        (8, 'Distinguish a fresh event from the readback', 'At edge 5 bit 0 is both set and cleared. The edge 6 read still sees S=01 and C=00. Another dropped sample on edge 6 restores C to 01 after that read. The unopposed clear at edge 7 empties both words.', 'Event,W1C,Read S,Read C,Set wins,Clr wins')],
       ('If edge 2 instead wrote 01 with the same event 10, what would the edge 3 reads return?',
        [('S=10, C=00', 'C only suppresses an event on a selected bit. Mask 01 does not select bit 1.'),
         ('S=11, C=11', 'The clear of bit 0 is unopposed, so neither design retains it.'),
         ('S=10, C=10', 'Both clear bit 0 and keep bit 1. No bit has competing updates.')], 2),
       ('Start both words at 10. Write 11 with Event=01, then read on the next edge with Event=10. What is read, and what is stored afterward?',
        'The write clears bit 1 in both words. Only S retains the colliding bit 0, so the read returns S=01 and C=00. The new bit 1 then leaves S=11 and C=10.'),
       set_clear, ('Read C', 6, '01'), unit='cycle',
       timing='At each left rising edge, sample events and one access. Reads capture old status; Set wins and Clr wins show the updated words.')


def mailbox(t):
    owner, tag, value = 'Free', '_', '_'
    history, consumed = {}, set()
    for i, op in enumerate(t['Action']):
        token, data = t['ID'][i], t['Byte'][i]
        read = '_'
        if op == 'Post':
            assert token != '_' and len(data) == 2 and 0 <= int(data, 16) < 256
            if owner == 'Free':
                assert token not in history
                history[token] = int(data, 16)
                owner, tag, value, effect = 'Peer', token, data, 'Claim'
            else:
                effect = 'Busy'
        elif op == 'Reply':
            assert token in history and data == f'{(history[token] + 1) % 256:02X}'
            if owner == 'Peer' and token == tag:
                owner, value, effect = 'Host', data, 'Deliver'
            else:
                effect = 'Drop'
        else:
            assert op == 'Take' and token == data == '_' and owner == 'Host'
            assert tag in history and tag not in consumed
            consumed.add(tag)
            read = value
            owner, tag, value, effect = 'Free', '_', '_', 'Free'
        assert t['Effect'][i] == effect and t['Owner'][i] == owner
        assert t['Tag'][i] == tag and t['Slot'][i] == value and t['Read'][i] == read
        assert len(history) - len(consumed) == int(owner != 'Free')
    assert owner == 'Free' and consumed == set(history) and consumed


lesson('firmware/mailbox', 734, 'Mailbox: protect the unread reply and match its token',
       'Follow a single shared slot through two commands, including a busy retry and a duplicate reply after reuse.',
       'firmware IPC single slot mailbox shared memory ownership request response token sequence number busy duplicate',
       'One free slot, one host and one peer. Post is a single attempt; Busy requires a fresh attempt. A reply passes a token check before reaching the slot. The peer adds one modulo 256; duplicate deliveries are possible. Tokens are unique across accepted posts. Holding the reply until Take is a local mailbox policy, not an SCMI transport definition.',
       ('Linux v6.12 · Arm SCMI shmem.c, channel ownership and shmem_poll_done token check',
        'https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/firmware/arm_scmi/shmem.c'),
       [('Action', 'Post Post Reply Post Take Post Reply Reply Take', 'Host offers a command or takes a result; the peer transport supplies Reply.'),
        ('ID', 'A B A B _ B A B _', 'Token carried by this post or reply; x on a host Take.'),
        ('Byte', '2A FF 2B FF _ FF 2B 00 _', 'Hex operand or incoming result; x on Take.'),
        ('Effect', 'Claim Busy Deliver Busy Free Claim Drop Deliver Free', 'Disposition of this attempt. Busy and Drop leave the entire slot untouched.'),
        ('Owner', 'Peer . Host . Free Peer . Host Free', 'Peer owes a reply, Host owns unread data, or Free permits a post.'),
        ('Tag', 'A . . . _ B . . _', 'Token retained from the accepted post until Take; x when free.'),
        ('Slot', '2A . 2B . _ FF . 00 _', 'Stored byte: operand under Peer, result under Host, x when free.'),
        ('Read', '_ _ _ _ 2B _ _ _ 00', 'Byte transferred to firmware by Take; x means no transfer.')],
       [(2, 'Reserve the only slot', 'Post A claims the slot with operand 0x2A. The attempt to post B at position 1 gets Busy, so the peer still sees A and 0x2A. There is no hidden queue for B.', 'Action,ID,Effect,Owner,Tag,Slot'),
        (5, 'Protect a result until the host takes it', 'Reply A replaces 0x2A with 0x2B. Ownership passes to the host, not to a new command. B still gets Busy at position 3. Take at position 4 reads 0x2B and frees the slot.', 'Action,Effect,Owner,Slot,Read'),
        (7, 'Filter the previous token', 'The new post at position 5 installs B and 0xFF. The duplicate 0x2B at position 6 was a valid answer for A, but A no longer owns this slot. Drop preserves B and its operand.', 'ID,Byte,Effect,Owner,Tag,Slot'),
        (9, 'Deliver zero as data', 'Reply B matches at position 7. Adding one to 0xFF wraps to 0x00. Host ownership marks that zero as a valid result, and the final Take consumes it once.', 'ID,Byte,Owner,Slot,Read')],
       ('What can firmware do immediately after the first Reply A, before Take?',
        [('Read 0x2B with Take', 'The reply belongs to the host. Taking it returns the byte and frees the slot.'),
         ('Claim the slot for B', 'The peer finished, but the host still owns unread data.'),
         ('Wait for A to run', 'The matching reply already completed A. No further peer action is needed.')], 0),
       ('After the last Take, post C with 0x7F. A duplicate Reply B arrives, followed by Reply C and Take. How many replies change the slot, and what does the host receive?',
        'Only one reply changes it. B cannot replace the pending C operand. C delivers 0x80, and Take returns 0x80 and releases the slot.'),
       mailbox, ('Slot', 6, '2B'), unit='position',
       timing='Each position is one ordered attempt, not a clock interval. Effect and Read describe that attempt; Owner, Tag and Slot show its result.')


def timeout(t):
    gen, age, result = 4, 0, '00'
    state, live = 'Idle', '_'
    issued, returned = set(), set()
    expired = applied = 0
    for i, edge in enumerate(t['clk']):
        cmd, reply, byte = (t[k][i] for k in ('Cmd', 'Reply', 'Byte'))
        assert edge == 'P' and (reply == '_') == (byte == '_')
        if reply != '_':
            assert reply in issued and reply not in returned and len(byte) == 2
            assert 0 <= int(byte, 16) < 256
            returned.add(reply)
        write = False
        if cmd == 'Start':
            assert state == 'Idle' and reply == '_'
            live = f'{gen}:2'
            assert live not in issued
            issued.add(live)
            state, age = 'Wait', 0
        elif cmd == 'Reset':
            assert state == 'Expired' and reply == '_'
            gen += 1
            age, state, live = 0, 'Idle', '_'
        else:
            assert cmd == '_'
            if state == 'Wait':
                if reply == live:
                    result, write = byte, True
                    applied += 1
                    state, live, age = 'Idle', '_', 0
                else:
                    age += 1
                    if age == 3:
                        expired += 1
                        state, live = 'Expired', '_'
        assert t['Gen'][i] == str(gen) and t['Age'][i] == str(age)
        assert t['State'][i] == state and t['Live'][i] == live
        assert t['Write'][i] == str(int(write)) and t['Result'][i] == result
        assert len(issued) == applied + expired + int(state == 'Wait')
    assert state == 'Idle' and not age and expired and applied and issued == returned


lesson('firmware/timeout', 739, 'Timeout recovery: reuse a slot without accepting its old result',
       'Count a three-edge deadline, reset the local request state and decide which returning byte may update firmware’s result.',
       'firmware watchdog timeout local reset recovery generation tag stale late completion slot reuse deadline counter',
       'Slot 2 starts idle in generation 4, with Result=00. A matching reply wins even on the third edge after Start. Expiry blocks reuse until a local Reset advances the generation; it neither drains the return path nor clears Result. One start per generation here, no wrap. Only the local result write is modeled, not cancellation of remote work.',
       ('Linux v6.12 · nvme.h lines 571–605, nvme_cid and nvme_find_rq generation check',
        'https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/nvme/host/nvme.h'),
       [('clk', 'P P P P P P P P P P', 'Local firmware interface clock, independent of remote execution.'),
        ('Cmd', 'Start _ _ _ Reset Start _ _ _ _', 'Accepted local command; x if firmware issues none.'),
        ('Reply', '_ _ _ _ _ _ 4:2 _ 5:2 _', 'Returning generation:slot pair; x means no reply.'),
        ('Byte', '_ _ _ _ _ _ DE _ 3C _', 'Hex result offered with the reply; x if absent.'),
        ('Gen', '4 . . . 5 . . . . .', 'Generation retained by the local recovery controller across a slot reset.'),
        ('Live', '4:2 . . _ _ 5:2 . . _ _', 'Only tag eligible to complete the active job; x when none is eligible.'),
        ('Age', '0 1 2 3 0 . 1 2 0 .', 'Edges since Start without a match. Holds at 3 on expiry; clears on reset or success.'),
        ('State', 'Wait . . Expired Idle Wait . . Idle .', 'Wait accepts a matching reply. Expired requires recovery. Idle permits a new job.'),
        ('Write', '0 0 0 0 0 0 0 0 1 0', 'Pulse that authorizes a change to the firmware-visible result.'),
        ('Result', '00 . . . . . . . 3C .', 'Last accepted byte in hex; a late return cannot write it.')],
       [(4, 'Start counting after launch', 'Start at edge 0 creates tag 4:2 with Age=0. Edges 1, 2 and 3 bring no match. The third miss expires the job and removes its live tag; no result has been written.', 'Cmd,Age,Live,State,Write'),
        (6, 'Change the identity before restarting', 'The local Reset at edge 4 advances Gen to 5 and returns the slot to Idle. Start at edge 5 reuses slot 2 with tag 5:2. The old request may still have a reply in flight.', 'Cmd,Gen,Live,Age,State'),
        (8, 'Discard a late byte without extending the deadline', 'At edge 6 the slot number matches, but generation 4 does not. Write stays low, Result holds 0x00 and Age reaches 1. The empty edge 7 is the second miss for 5:2.', 'Reply,Byte,Live,Age,Write,Result'),
        (10, 'Accept the last eligible reply', 'Edge 8 is the third edge after the restart. The full 5:2 match takes priority over expiry, so 0x3C commits once. At edge 9 the tag is gone and Result still holds 0x3C.', 'Reply,Live,State,Age,Write,Result')],
       ('If the 5:2 reply first arrived at edge 9 instead of edge 8, what would edge 9 leave behind?',
        [('Idle, Result=3C', 'The third opportunity was edge 8. There is no live tag left at edge 9.'),
         ('Expired, Result=00', 'Edge 8 would expire the job. A late reply cannot release Expired or write Result.'),
         ('Wait, Age=2', 'The old reply at edge 6 counted as a miss. It did not pause or restart the timer.')], 1),
       ('With a two-bit generation counter starting at 2, how many reset increments would recreate tag 2:2? What must the controller guarantee before that reuse?',
        'Four increments: 3, 0, 1, 2. Before reissuing 2:2, rule out any old 2:2 return, for example by draining the path. Comparing a wrapped tag alone cannot distinguish the two jobs.'),
       timeout, ('Result', 6, 'DE'), unit='cycle',
       timing='Sample commands and replies at each left rising edge against the old Live tag. Write marks that edge; all state and counters are post-edge.')


def clock_enable(t):
    enabled = running = False
    pending, cfg = None, '00'
    issued = committed = 0
    for i, edge in enumerate(t['clk']):
        enable, ack, issue = (t[k][i] for k in ('Set EN', 'Running', 'Issue'))
        assert edge == 'P' and enable in ('0', '1') and ack in ('0', '1')
        assert not running or ack == '1'
        running = ack == '1'
        assert not running or enabled
        if enable == '1':
            assert not enabled and issue == '_'
            enabled = True
        if issue != '_':
            assert enabled and pending is None and len(issue) == 2
            assert 0 <= int(issue, 16) < 256
            pending = issue
            issued += 1
        commit = running and pending is not None
        bus = '_'
        if commit:
            cfg = bus = pending
            pending = None
            committed += 1
        assert t['Enable'][i] == str(int(enabled))
        assert t['Pending'][i] == (pending or '_') and t['Stall'][i] == str(int(pending is not None))
        assert t['Commit'][i] == str(int(commit)) and t['WData'][i] == bus
        assert t['CFG'][i] == cfg and issued - committed == int(pending is not None)
    assert enabled and running and pending is None and issued == committed > 0


lesson('firmware/clock-enable', 743, 'Clock enable: when can the first MMIO write commit?',
       'Trace a configuration byte from CPU issue through a stalled bridge to the first edge with a usable peripheral clock.',
       'firmware MMIO clock enable ready acknowledgement register access peripheral startup bridge stall pending write',
       'The bridge is always clocked and starts empty. Enable and CFG start at zero. Running is a synchronized acknowledgment that the peripheral clock is usable and reset is complete; it stays high here. One CPU write may wait in the bridge. This custom bridge stalls early access; the TI reference describes readiness, not a promise that early accesses stall.',
       ('TI TM4C123GH6PM · System Control, register 108 PRGPIO, p. 406',
        'https://www.ti.com/lit/ds/symlink/tm4c123gh6pm.pdf#page=406'),
       [('clk', 'P P P P P P P P P', 'Always-on bridge clock, not the clock being enabled.'),
        ('Set EN', '0 1 0 0 0 0 0 0 0', 'Completed firmware write to the always-on clock control register.'),
        ('Enable', '0 1 . . . . . . .', 'Latched request for the peripheral clock, not proof of readiness.'),
        ('Running', '0 0 0 0 0 1 1 1 1', 'Clock controller acknowledgment sampled by the bridge; startup latency is an input.'),
        ('Issue', '_ _ 36 _ _ _ _ A1 _', 'One-shot CPU issue of a hex CFG byte; x means no new write. No further issue while stalled.'),
        ('Pending', '_ _ 36 . . _ _ _ _', 'Buffered byte after the edge, or x when no write remains pending.'),
        ('Stall', '0 0 1 1 1 0 0 0 0', 'CPU is still waiting for its outstanding CFG write after this edge.'),
        ('Commit', '0 0 0 0 0 1 0 1 0', 'The peripheral accepts one CFG write and the bridge completes it to the CPU.'),
        ('WData', '_ _ _ _ _ 36 _ A1 _', 'Hex byte delivered at Commit; x when no peripheral transfer occurs.'),
        ('CFG', '00 . . . . 36 . A1 .', 'Peripheral register contents in hex, shown as model state even while inaccessible.')],
       [(2, 'Request the clock in the always-on domain', 'Set EN at edge 1 latches Enable=1. Running is still low. The clock control write has finished, but that says nothing yet about whether the peripheral can take a CFG write.', 'clk,Set EN,Enable,Running'),
        (5, 'Hold the byte, not a series of writes', 'The CPU issues 0x36 once at edge 2. The bridge retains it over edges 2, 3 and 4. Stall stays high and CFG stays at 0x00 because Running has not arrived.', 'Issue,Pending,Running,Stall,Commit,CFG'),
        (7, 'Commit on the acknowledgment', 'Running first samples high at edge 5. The bridge sends the stored 0x36, clears Pending and releases the CPU on that edge. Running remains high at edge 6 but the empty bridge has nothing to send.', 'Running,Pending,Stall,Commit,WData,CFG'),
        (9, 'Bypass the empty buffer', 'With Running already high at edge 7, 0xA1 passes directly from Issue to the peripheral. The write commits without a stalled cycle. CFG holds 0xA1 at edge 8.', 'Issue,Running,Pending,Commit,WData,CFG')],
       ('If Running first sampled high at edge 4, when would 0x36 commit and how many columns would show Stall high?',
        [('Edge 2, zero', 'Issue cannot reach CFG at edge 2 because Running is still low.'),
         ('Edge 5, three', 'The bridge does not add a register delay after sampling the acknowledgment.'),
         ('Edge 4, two', 'Edges 2 and 3 retain the byte. Edge 4 commits it and clears Stall.')], 2),
       ('Keep the original Running trace but delay the first issue until edge 5 and issue 0xA1 at edge 6 instead of edge 7. Which bytes reach CFG, and how many stalled columns remain?',
        '0x36 commits at edge 5 and 0xA1 at edge 6. Both issues find an empty bridge and Running high, so neither leaves a pending byte and there are zero stalled columns.'),
       clock_enable, ('Commit', 4, '1'), unit='cycle',
       timing='Sample Set EN, Running and Issue at each left bridge edge. Commit and WData apply on that edge; Enable, Pending, Stall and CFG are post-edge.')
