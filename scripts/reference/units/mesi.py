"""Serialized MESI examples. Only Op and Store in (or Core/Address/Value) drive replay."""
from kit import lesson


class Line:
    """Track backing and private copies independently of the last-store scoreboard."""
    def __init__(self, states, home, dirty=None):
        self.state = list(states)
        self.home = home
        self.data = [None if s == 'I' else dirty if s == 'M' else home for s in states]
        self.latest = list(dirty if dirty is not None else home)
        self.check()

    def holders(self):
        return {i for i, s in enumerate(self.state) if s != 'I'}

    def check(self):
        for i, s in enumerate(self.state):
            assert s in ('I', 'S', 'E', 'M')
            if s in ('E', 'M'):
                assert self.holders() == {i}
            assert self.data[i] == (None if s == 'I' else tuple(self.latest))
        if 'M' not in self.state:
            assert self.home == tuple(self.latest)

    def invalidate(self, i):
        assert self.state[i] != 'I'
        self.state[i], self.data[i] = 'I', None

    def store(self, i, offset, value):
        assert self.holders() == {i} and self.state[i] in ('E', 'M')
        words = list(self.data[i])
        words[offset] = value
        self.data[i] = tuple(words)
        self.state[i] = 'M'
        self.latest[offset] = value

    def write_allocate(self, i, offset, value):
        # Atomic GetM on a miss. A dirty transfer moves responsibility, not a copy to home.
        source = 'Local'
        if self.state[i] == 'I':
            peers = self.holders()
            assert len(peers) <= 1
            if peers:
                j = next(iter(peers))
                assert self.state[j] == 'M'
                source, block = 'P' + str(j), self.data[j]
                self.invalidate(j)
            else:
                source, block = 'Home', self.home
            self.state[i], self.data[i] = 'M', block
        self.store(i, offset, value)
        self.check()
        return source


def _mask(agents):
    return format(sum(1 << i for i in agents), '04b')


def _check_column(t, k, inputs, observed):
    for name in t.keys() - inputs:
        assert t[name][k] == str(observed[name]), (name, k, t[name][k], observed[name])


def _transactions(t, start, home, dirty=None):
    line = Line(start, (home,), None if dirty is None else (dirty,))
    directory = line.holders()  # Frozen at admission until the transaction closes.
    reader = reply = writer = buffered = None
    due, in_flight = set(), set()
    for k, op in enumerate(t['Op']):
        incoming = t['Store in'][k] if 'Store in' in t else '_'
        assert (incoming != '_') == op.startswith('Wr')
        load = wb = targets = '_'
        get_s = applied = 0
        if op == 'Wait':
            assert reader is not None or writer is not None
        elif op == 'Probe':
            assert reader is not None and reply is None
            peers = line.holders()
            assert len(peers) <= 1  # A second reader of a sole private copy, or a cold fill.
            reply = line.data[next(iter(peers))] if peers else line.home
        elif op == 'Fill':
            assert reader is not None and reply is not None
            peers = line.holders()
            if 'M' in line.state:
                line.home = reply
                wb = reply[0]
            for i in peers:
                line.state[i] = 'S'
            line.state[reader] = 'S' if peers else 'E'
            line.data[reader] = reply
            load = reply[0]
            reader = reply = None
        elif op.startswith('Inv'):
            i = int(op[3:])
            assert writer is not None and i in in_flight and line.state[i] == 'S'
            line.invalidate(i)
            in_flight.remove(i)  # Delivery alone cannot retire the ack debt.
        elif op.startswith('Ack'):
            i = int(op[3:])
            assert writer is not None and i in due - in_flight and line.state[i] == 'I'
            due.remove(i)
            if not due:
                assert line.holders() == {writer}
                line.state[writer] = 'M'
                line.store(writer, 0, buffered)
                applied = 1
                writer = buffered = None
        else:
            assert reader is None and writer is None
            i = int(op[2:])
            if op.startswith('Rd'):
                if line.state[i] == 'I':
                    reader, get_s = i, 1
                else:
                    load = line.data[i][0]
            else:
                assert op.startswith('Wr') and line.state[i] != 'I'
                if len(start) == 4:
                    assert i in (0, 2)  # The other two local caches are read-only.
                value = int(incoming)
                if line.state[i] == 'S':
                    writer, buffered = i, value
                    due = directory - {writer}
                    assert due  # These upgrade examples have at least one other sharer.
                    in_flight = due.copy()
                    targets = _mask(due)
                else:
                    line.store(i, 0, value)
                    applied = 1

        if reader is None and writer is None:
            directory = line.holders()
            assert not due and not in_flight
        if writer is not None:
            assert line.state[writer] == 'S' and due and in_flight <= due
            assert line.holders() == {writer} | in_flight
        line.check()
        if load != '_':
            assert load == line.latest[0]
        obs = {'Load': load, 'GetS': get_s, 'Reply': '_' if reply is None else reply[0],
               'Home': line.home[0], 'Home WB': wb, 'Applied': applied, 'Ack due': len(due),
               'Dir mask': _mask(directory), 'Targets': targets, 'Owed': _mask(due)}
        for i, (s, data) in enumerate(zip(line.state, line.data)):
            obs[f'P{i}'] = s
            obs[f'P{i} word'] = '_' if data is None else data[0]
            obs[f'Agent {i}'] = 'I' if data is None else f'{s}:{data[0]}'
        _check_column(t, k, {'Op', 'Store in'}, obs)
    assert reader is None and writer is None and reply is None and not due and not in_flight
    return line


def shared(t):
    line = _transactions(t, 'EI', 37)
    assert line.state == ['S', 'S'] and line.data[0] == line.data[1] == line.home


def upgrade(t):
    line = _transactions(t, 'SS', 12)
    assert line.state == ['M', 'I'] and line.data[0] != line.home


def intervention(t):
    line = _transactions(t, 'MI', 17, dirty=42)
    assert line.state == ['S', 'S'] and line.data[0] == line.data[1] == line.home


def directory(t):
    line = _transactions(t, 'SISS', 31)
    assert line.holders() == {2} and line.state[2] == 'M' and line.data[2] != line.home


def false_sharing(t):
    packed, padded = {}, {}
    moves = separate_moves = 0

    def access(cache, addr, actor, value):
        tag, byte = divmod(addr, 64)
        assert byte % 4 == 0
        if tag not in cache:
            cache[tag] = Line('II', (0,) * 16)
        block = cache[tag]
        return block, block.write_allocate(actor, byte // 4, value)

    for k, core in enumerate(t['Core']):
        assert core in ('P0', 'P1')
        i = int(core[1])
        addr, value = int(t['Address'][k], 16), int(t['Value'][k])
        assert addr == 0x1000 + 4 * i
        block, source = access(packed, addr, i, value)
        _, alt = access(padded, 0x1040 if addr == 0x1004 else addr, i, value)
        moves += source in ('P0', 'P1')
        separate_moves += alt in ('P0', 'P1')
        x, y = block.data[i][:2]
        for j, word in enumerate((x, y)):
            if 0x1000 // 64 + j in padded:
                assert padded[0x1000 // 64 + j].data[j][0] == word
        _check_column(t, k, {'Core', 'Address', 'Value'}, {
            'From': source, 'P0': block.state[0], 'P1': block.state[1],
            'Owner x:y': f'{x}:{y}', 'Home x:y': f'{block.home[0]}:{block.home[1]}',
            'Moves': moves, 'Apart': alt, 'Alt moves': separate_moves})
    assert len(packed) == 1 and len(padded) == 2 and separate_moves == 0
    assert moves == sum(a != b for a, b in zip(t['Core'], t['Core'][1:]))
    assert all(line.holders() == {j} for j, line in enumerate(padded[tag] for tag in sorted(padded)))


_REF = 'https://github.com/gem5/gem5/blob/v24.1.0.3/src/mem/ruby/protocol/MESI_Two_Level-'
_L1 = _REF + 'L1cache.sm'
_BASE = ('Two processors, write-back MESI, one 64-byte line. Home is the coherent backing cache, not DRAM. '
         'One transaction at a time; letters show committed permissions, not transient controller states. ')
_TIME = ('Each position takes one Op. States and words are shown after it; events are ordered, not timed in cycles.')
_READ = 'A miss locks the line. Probe captures the sole peer’s reply; Fill accepts it at both the reader and home.'
_HOME = 'Decimal word at the backing cache. A Modified owner may have newer data.'
_LOAD = 'Word delivered to the processor whose read completes here; x means no completed load.'
_IN = 'Decimal store operand presented with Wr; x means no new store.'
_GETS = 'One when the reader issues a request for a readable copy; zero on a local hit.'
_REPLY = 'Word in the locked response buffer after this event; x means the buffer is empty.'
_P0 = 'P0’s permission for this line: E Exclusive, S Shared, M Modified or I Invalid.'
_P1 = 'P1’s permission for the same line. I grants neither read nor write access.'
_WORD0 = 'Decimal word in P0’s valid copy; x means no usable copy.'
_WORD1 = 'Decimal word in P1’s valid copy; x means no usable copy.'


lesson('coherence/shared', 262, 'MESI: a second reader ends exclusivity',
       'Decide whether a read miss earns Exclusive or Shared when another cache holds the clean line.',
       'cache coherence clean snoop GetS downgrade exclusive shared hit peer read miss',
       _BASE + 'P0 starts Exclusive with 37, P1 Invalid, home 37. ' + _READ,
       ('gem5 v24.1.0.3 · MESI Two Level L1 · E on Fwd_GETS and IS on DataS_fromL1', _L1 + '#L1292-L1296'),
       [('Op', 'Rd0 Rd1 Probe Fill Rd0 Rd1', 'RdN is a load by PN. Probe samples the holder; Fill completes the pending miss.'),
        ('GetS', '0 1 0 0 0 0', _GETS),
        ('Reply', '_ _ 37 _ _ _', _REPLY),
        ('P0', 'E . . S . .', _P0), ('P1', 'I . . S . .', _P1),
        ('P0 word', '37 . . . . .', _WORD0), ('P1 word', '_ _ _ 37 . .', _WORD1),
        ('Home', '37 . . . . .', _HOME), ('Load', '37 _ _ 37 37 37', _LOAD)],
       [(1, 'Read without a request', 'P0 already holds the only private copy. Rd0 returns 37 locally. E permits a silent store, but this load leaves the word clean.', 'Op,P0,GetS,Load'),
        (3, 'Find the other copy', 'Rd1 misses and issues GetS. Probe captures 37 from P0. The line is locked: P0 cannot use its old E permission to race the fill, and P1 has no load result yet.', 'Op,GetS,Reply,P0,P1,Load'),
        (4, 'Give up the silent write', 'Fill completes Rd1 with 37. The peer still has a copy, so both caches commit S. Home already held 37; sharing clean data requires no dirty writeback.', 'P0,P1,P0 word,P1 word,Home,Load'),
        (6, 'Check two local hits', 'Rd0 and Rd1 each return 37 with GetS low. Shared permits both loads, but either writer would first need sole permission.', 'Op,GetS,P0,P1,Load')],
       ('Suppose P0 had evicted its clean copy before Rd1. With no other holder and an exclusive-on-first-read policy, what does P1 receive?',
        [('S with 37', 'Shared would be needed if a peer retained a copy. No peer remains in this case.'),
         ('E with 37', 'Home has the clean word, and the first reader can hold it exclusively.'),
         ('M with 37', 'A read of clean backing data has not modified the line.')], 1),
       ('Instead, let P0 store 41 while still in E, before Rd1. How many upgrades does that store need, and where must Rd1 get its value?',
        'Zero upgrades: E already grants sole access. P0 changes to M with 41 while home retains 37. The peer reply must carry 41; Fill updates home and both readers end in S.'),
       shared, ('P1', 3, 'E'), timing=_TIME)


lesson('coherence/upgrade', 265, 'MESI: wait for the invalidation acknowledgment',
       'Find the first event at which a buffered store can change a Shared word without fetching the line again.',
       'cache coherence upgrade invalidate ack shared modified write permission buffered store serialization',
       _BASE + 'Both caches start Shared at 12. Wr0 buffers one store and sends an invalidation. The last acknowledgment grants M and applies the store together.',
       ('gem5 v24.1.0.3 · MESI Two Level L1 · S + Store issues UPGRADE; SM + Ack_all completes the store', _L1 + '#L1532-L1543'),
       [('Op', 'Rd1 Wr0 Wait Inv1 Wait Wait Ack1 Rd0', 'RdN loads at PN; Wr0 submits a store. Inv1 delivers the probe, Ack1 returns confirmation. Wait advances no transaction.'),
        ('Store in', '_ 28 _ _ _ _ _ _', _IN),
        ('Ack due', '0 1 . . . . 0 .', 'One while P0 still needs P1’s acknowledgment, including its return trip.'),
        ('Applied', '0 0 0 0 0 0 1 0', 'One only when the buffered store modifies the cache word.'),
        ('P0', 'S . . . . . M .', _P0), ('P1', 'S . . I . . . .', _P1),
        ('P0 word', '12 . . . . . 28 .', _WORD0), ('P1 word', '12 . . _ _ _ _ _', _WORD1),
        ('Home', '12 . . . . . . .', _HOME), ('Load', '12 _ _ _ _ _ _ 28', _LOAD)],
       [(1, 'Start with two readers', 'Rd1 returns 12. P0 has the same clean word, so it needs permission, not another data fill.', 'Op,P0,P1,P0 word,Load'),
        (3, 'Hold the new word aside', 'Wr0 presents 28 and requests an upgrade. The controller tracks one expected acknowledgment. Even after Wait, both private words still read 12.', 'Op,Store in,Ack due,P0 word,P1 word'),
        (6, 'Separate invalidation from confirmation', 'Inv1 makes P1 Invalid. For two more Wait positions the acknowledgment is still outstanding. P0 has no confirmation of sole access and cannot apply 28.', 'Op,P1,P1 word,Ack due,Applied,P0'),
        (8, 'Commit on Ack1', 'Ack1 clears the debt. P0 changes to M and applies 28 in that event. Rd0 then hits on 28, even though the write-back cache has not updated home.', 'Ack due,Applied,P0,P0 word,Home,Load')],
       ('If Ack1 arrives one event after Inv1, at which event does the P0 word lane first change to 28?',
        [('At Wr0', 'Wr0 captures the operand but another readable copy still exists.'),
         ('At Inv1', 'P1 has discarded its copy, but confirmation has not reached P0.'),
         ('At the earlier Ack1', 'The grant follows the acknowledgment, not a fixed number of Wait events.')], 2),
       ('P0 stores 35 immediately after Ack1, then reads twice. How many new invalidations are sent, and what do the loads and home show?',
        'No new invalidations. P0 already holds M and changes 28 to 35 locally. Both loads return 35; home stays at 12 until a writeback or a read intervention.'),
       upgrade, ('Applied', 3, '1'), timing=_TIME)


lesson('coherence/intervention', 266, 'MESI: read a dirty peer’s latest word',
       'Follow the owner’s forwarded data through a stalled response and identify when home becomes current again.',
       'cache coherence modified dirty intervention snoop forward GetS writeback downgrade backing cache freshness',
       _BASE + 'P0 starts Modified at 42, P1 Invalid, home stale at 17. ' + _READ + ' A dirty Fill refreshes home atomically with the downgrade.',
       ('gem5 v24.1.0.3 · MESI Two Level L1 · M on Fwd_GETS sends data to the requester and L2', _L1 + '#L1338-L1342'),
       [('Op', 'Rd0 Wr0 Rd1 Probe Wait Fill Rd0 Rd1', 'RdN loads at PN. Wr0 stores locally. Probe captures the response; Wait stalls acceptance; Fill consumes it.'),
        ('Store in', '_ 53 _ _ _ _ _ _', _IN), ('GetS', '0 0 1 0 0 0 0 0', _GETS),
        ('Reply', '_ _ _ 53 . _ _ _', _REPLY),
        ('Home WB', '_ _ _ _ _ 53 _ _', 'Dirty word accepted by home in this event; x means no writeback. It is not a second processor store.'),
        ('P0', 'M . . . . S . .', _P0), ('P1', 'I . . . . S . .', _P1),
        ('P0 word', '42 53 . . . . . .', _WORD0), ('P1 word', '_ _ _ _ _ 53 . .', _WORD1),
        ('Home', '17 . . . . 53 . .', _HOME), ('Load', '42 _ _ _ _ 53 53 53', _LOAD)],
       [(2, 'Identify the authoritative copy', 'Rd0 returns 42, not home’s 17. Wr0 then changes the Modified word to 53 locally. The upcoming reader needs 53, not either older value.', 'Op,Store in,P0,P0 word,Home,Load'),
        (5, 'Hold a dirty response', 'Rd1 issues GetS. Probe captures 53 from P0 and Wait holds it in Reply. Forwarding supplies the reader’s data, but neither the load nor the writeback has completed yet.', 'Op,GetS,Reply,Home WB,Load'),
        (6, 'Refresh home at the downgrade', 'Fill delivers 53 to P1 and writes 53 back to home. P0 keeps a readable copy. With both caches now S, neither is responsible for dirty data.', 'Home WB,Home,P0,P1,P1 word,Load'),
        (8, 'Read from either side', 'The last two loads both return 53 without another GetS. This was a read intervention, not an eviction of P0 or a transfer of sole write permission to P1.', 'Op,GetS,P0,P1,Load')],
       ('If Wr0 were omitted, which word would this same dirty Fill deliver to P1 and home?',
        [('42 to both', 'The initial Modified copy is newer than home even without the second store.'),
         ('17 to both', 'Home is stale before the intervention and cannot supply this read.'),
         ('42 only to P1', 'That would leave home stale with only Shared copies. This model refreshes home at Fill.')], 0),
       ('Replace Rd1 with a completed dirty eviction by P0 after Wr0. What are the states and backing value then, and who supplies a later Rd1?',
        'The eviction writes 53 to home and leaves I/I. No load completed during that writeback. A later Rd1 can fetch 53 from home rather than intervening at P0.'),
       intervention, ('Home WB', 5, '17'), timing=_TIME)


lesson('coherence/false-sharing', 270, 'MESI: count handoffs between independent words',
       'Compare six alternating stores with the words four bytes apart and then one cache line apart.',
       'cache coherence false sharing ping pong line alignment padding GetM ownership transfer invalidate write allocate',
       'Two processors, 64-byte write-back MESI lines, initially Invalid and zero at home. Each aligned store replaces one 32-bit word. A write miss takes the whole line from home or the Modified peer, invalidating that peer without updating home. No evictions. The alternate run changes only y’s address.',
       ('Linux kernel documentation · False Sharing · What is False Sharing and mitigation by separating hot data',
        'https://docs.kernel.org/kernel-hacking/false-sharing.html#what-is-false-sharing'),
       [('Core', 'P0 P1 P0 P1 P0 P1', 'Processor completing the store. P0 writes x only; P1 writes y only.'),
        ('Address', '0x1000 0x1004 0x1000 0x1004 0x1000 0x1004', 'Hex byte address in the packed layout. Both words lie in the line starting at 0x1000.'),
        ('Value', '1 4 2 5 3 6', 'New decimal word supplied by the writer.'),
        ('From', 'Home P0 P1 P0 P1 P0', 'Source of the packed line for this store: backing cache, other processor or Local hit.'),
        ('P0', 'M I M I M I', _P0), ('P1', 'I M I M I M', _P1),
        ('Owner x:y', '1:0 1:4 2:4 2:5 3:5 3:6', 'Decimal x and y in the current Modified copy after merging one word.'),
        ('Home x:y', '0:0 . . . . .', 'Packed backing words. A direct dirty handoff moves writeback responsibility with the line.'),
        ('Moves', '=0 1 2 3 4 5', 'Cumulative packed transfers from one private owner to the other. A home fill does not count.'),
        ('Apart', 'Home Home Local Local Local Local', 'Line source if y moves to 0x1040. The first store to each line allocates it; Local means an M hit.'),
        ('Alt moves', '=0 . . . . .', 'Cumulative private-owner transfers in the separate-line replay.')],
       [(1, 'Allocate the first line', 'P0 writes x = 1. The first allocation comes from home, so Moves is still zero. P0 now owns the full line, including y = 0.', 'Core,Address,From,P0,Owner x:y,Moves'),
        (2, 'Transfer an untouched word too', 'P1 writes bytes 4–7, not P0’s bytes 0–3. But both addresses round down to 0x1000 at 64-byte granularity. P1 must take the line from P0, preserve x = 1 and merge y = 4.', 'Address,From,P0,P1,Owner x:y,Moves'),
        (4, 'Follow the newest pair', 'P0 takes back 1:4 and changes it to 2:4. P1 then produces 2:5. Neither can use home’s old 0:0; the dirty peer carries the other word across every handoff.', 'From,Value,Owner x:y,Home x:y,Moves'),
        (6, 'Compare against the padded layout', 'The packed run ends at 3:6 after five owner changes. With y at 0x1040, two home fills give each writer its own line. The other four stores hit locally, for zero handoffs. This counts transfers, not elapsed time.', 'Owner x:y,Moves,Apart,Alt moves')],
       ('Move y to 0x103C instead, still aligned to four bytes. How many handoffs occur in the same six stores?',
        [('Zero', '0x103C starts the last word of the original line, not the next line.'),
         ('Five', 'The bytes at offsets 60–63 still belong to the 0x1000 line, so every change of writer transfers it.'),
         ('Six', 'There are six stores but the first obtains a line from home, not another writer.')], 1),
       ('Keep x and y packed. Issue P0’s three stores first and P1’s three stores second, preserving each writer’s order. Count home fills, handoffs and local hits. What pair remains?',
        'One home fill, one handoff at the first P1 store and four local hits. P1 receives 3:0, then writes y three times to finish with 3:6. The final data matches even though the traffic differs.'),
       false_sharing, ('Owner x:y', 2, '2:0'),
       timing='Each position is one complete serialized store in both layouts. Sources describe acquisition; states, words and counts are post-store.')


lesson('coherence/directory', 274, 'MESI directory: select targets and retire two replies',
       'Derive an invalidation mask from the sharers, then track acknowledgments that return out of delivery order.',
       'cache coherence directory sharer vector bitmask upgrade targeted invalidation acknowledgment snoop filter serialization',
       _BASE + 'Each processor has a data cache and a separate coherent read-only cache: agents 0/1 on P0 and 2/3 on P1. Initially 0, 2 and 3 share 31. The directory is exact at transaction boundaries and freezes its entry during an upgrade. No silent evictions.',
       ('gem5 v24.1.0.3 · MESI Two Level L2 · fwm_sendFwdInvToSharersMinusRequestor on L1_UPGRADE',
        _REF + 'L2cache.sm#L598-L610'),
       [('Op', 'Rd2 Wr2 Inv3 Inv0 Ack0 Wait Ack3 Rd2', 'Suffixes identify cache agents. Rd loads, Wr requests an upgrade, Inv delivers the invalidation, Ack confirms it. Wait has no delivery.'),
        ('Store in', '_ 72 _ _ _ _ _ _', _IN),
        ('Dir mask', '1101 . . . . . 0100 .', 'Committed holder set, bits 3 through 0 from left to right. In M the single bit identifies the owner, not a clean sharer.'),
        ('Targets', '_ 1001 _ _ _ _ _ _', 'Invalidation destinations at issue, in bit order 3:0. x means no new probes were sent.'),
        ('Owed', '0000 1001 . . 1000 . 0000 .', 'Mask of confirmations still required after this event. Delivering a probe does not clear its bit.'),
        ('Agent 0', 'S:31 . . I . . . .', 'P0 data cache. S:31 means Shared with word 31; I means Invalid, no usable word.'),
        ('Agent 1', 'I . . . . . . .', 'P0 read-only cache. It starts Invalid and is not a destination.'),
        ('Agent 2', 'S:31 . . . . . M:72 .', 'P1 data cache, the requester. M:72 means sole Modified copy with word 72.'),
        ('Agent 3', 'S:31 . I . . . . .', 'P1 read-only cache. Its copy must be revoked even though it shares a processor with the writer.'),
        ('Home', '31 . . . . . . .', _HOME), ('Load', '31 _ _ _ _ _ _ 72', _LOAD)],
       [(1, 'Decode the holder set', 'Read 1101 from bit 3 down to bit 0. Agents 3, 2 and 0 each have 31; agent 1 has no copy. Rd2 hits without changing the directory.', 'Op,Dir mask,Agent 0,Agent 1,Agent 2,Agent 3'),
        (2, 'Remove the requester', 'Wr2 buffers 72. Clear bit 2 of 1101 to get 1001: send probes to 3 and 0 only. Skipping agent 1 saves a probe; skipping 2 preserves the writer’s own data.', 'Store in,Dir mask,Targets,Owed,Agent 2'),
        (4, 'Track delivery separately', 'Inv3 arrives before Inv0. Both targets are now Invalid, but neither confirmation has returned. The locked directory still shows its admission snapshot and Owed is still 1001.', 'Op,Agent 3,Agent 0,Dir mask,Owed'),
        (6, 'Accept the first return', 'Ack0 returns first and clears bit 0, leaving 1000. Wait does not clear bit 3. Agent 2 still holds 31 and cannot yet publish 72.', 'Op,Owed,Agent 2,Home'),
        (8, 'Close the directory transaction', 'Ack3 clears the last bit. The directory commits 0100, agent 2 applies 72 in M, and Rd2 returns 72. Home can remain at 31 because the directory identifies the dirty owner.', 'Op,Owed,Dir mask,Agent 2,Load,Home')],
       ('If Ack3 returned first instead, which Owed mask would remain after that one acknowledgment?',
        [('1000', 'That leaves agent 3 outstanding, which is the result of receiving Ack0 first.'),
         ('0100', 'Bit 2 identifies the requester. It was never an invalidation target.'),
         ('0001', 'Clearing bit 3 of 1001 leaves only agent 0 to confirm.')], 2),
       ('In a fresh transaction the holder mask is 0111 and agent 0 upgrades. Which probes go out? If Ack2 returns first, can the writer commit?',
        'Clear requester bit 0: Targets = 0110, for agents 1 and 2. Ack2 leaves 0010, so agent 1 still owes a reply. Its acknowledgment permits the grant and a final owner mask of 0001.'),
       directory, ('Owed', 4, '0000'), timing=_TIME)
