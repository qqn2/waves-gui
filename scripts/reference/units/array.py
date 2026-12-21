"""Array datapaths: edge samples, state transitions and registered observations."""
from kit import lesson


YOSYS_MEM = 'https://yosyshq.readthedocs.io/projects/yosys/en/stable/using_yosys/synthesis/memory.html'


def byte_array(t):
    # Store individual bytes at their bus addresses, not a pre-merged word.
    mem = {base + j: (word >> (8*j)) & 255
           for base, word in ((0x10, 0x11223344), (0x14, 0x55667788)) for j in range(4)}

    def read(base):
        return ''.join(f'{mem[base+j]:02X}' for j in (3, 2, 1, 0))

    dirty = set()
    checked = set()
    for i, clk in enumerate(t['clk']):
        addr = int(t['Base'][i], 16)
        op, be, data = (t[k][i] for k in ('Op', 'BE', 'WData'))
        assert clk == 'P' and addr in (0x10, 0x14) and op in ('R', 'W')
        result = '_'
        if op == 'W':
            assert len(be) == 4 and set(be) <= set('01') and len(data) == 8
            for j, enabled in enumerate(reversed(be)):
                if enabled == '1':
                    mem[addr+j] = (int(data, 16) >> (8*j)) & 255
                    dirty.add(addr)
        else:
            assert be == data == '_'
            result = read(addr)
            if addr in dirty:
                dirty.remove(addr)
                checked.add(addr)
        assert t['RData'][i] == result
        assert t['Word10'][i] == read(0x10) and t['Word14'][i] == read(0x14)
    assert not dirty and checked == {0x10, 0x14}


lesson('sram/byte-enable', 318, 'SRAM byte enables: which addresses change?',
       'Map each mask bit to a byte address, then read back two words after three partial writes.',
       'sram byte enable byte address mask strobe little endian partial write byte lanes',
       'One 32-bit port, little-endian. The aligned byte bases 0x10 and 0x14 start with 11223344 and 55667788. Addresses and words are hex; BE is binary. Each edge accepts one read or write. An x marks a field unused by that operation.',
       ('Yosys · Memory handling · Write port with byte enables', YOSYS_MEM + '#write-port-with-byte-enables'),
       [('clk', 'P P P P P P P', 'Each rising edge accepts the operation in its column.'),
        ('Op', 'R W R W W R R', 'R reads the complete word; W updates only enabled bytes.'),
        ('Base', '10 10 10 14 10 10 14', 'Aligned byte address. Add the lane number to find the individual byte.'),
        ('BE', '_ 0101 _ 1000 0010 _ _', 'Write enables [3:0]. The rightmost bit controls bits 7:0 at Base.'),
        ('WData', '_ AABBCCDD _ E7000000 00005A00 _ _', 'Each selected byte comes from its own lane, without shifting or packing.'),
        ('Word10', '11223344 11BB33DD . . 11BB5ADD . .', 'Stored bytes 13 through 10, high address first. Internal state after the edge.'),
        ('Word14', '55667788 . . E7667788 . . .', 'Stored bytes 17 through 14, high address first. Internal state after the edge.'),
        ('RData', '11223344 _ 11BB33DD _ _ 11BB5ADD E7667788', 'Registered response on a read. The output is not sampled on writes.')],
       [(1, 'Locate the low byte', 'The first read returns 11223344. Byte 44 lives at 0x10, 33 at 0x11, 22 at 0x12 and 11 at 0x13. The printed word runs from high address to low.', 'Base,Word10,RData'),
        (3, 'Replace two separated bytes', 'At edge 1, BE=0101 selects lanes 2 and 0. BB goes to 0x12 and DD to 0x10. The read at edge 2 returns 11BB33DD: AA and CC never entered the word.', 'Op,Base,BE,WData,Word10,RData'),
        (5, 'Move the base, then the mask', 'Edge 3 writes E7 at 0x14 + 3 = 0x17. Edge 4 returns to base 0x10 and puts 5A at 0x11. The zero bytes in WData cannot clear disabled lanes.', 'Base,BE,WData,Word10,Word14'),
        (7, 'Read both complete words', 'The two reads return 11BB5ADD and E7667788. Each address selects a whole word; the last write mask does not filter the read data.', 'Op,Base,Word10,Word14,RData')],
       ('Starting with the final word at 0x10, write DEADBEEF with BE=1010. What will a read return?',
        [('11AD5AEF', 'That replaces lanes 2 and 0. The ones in 1010 select lanes 3 and 1.'),
         ('DEBBBEDD', 'DE replaces 11 and BE replaces 5A. BB and DD retain their old values.'),
         ('DEADBEEF', 'Only 1111 would replace every byte. Lanes 2 and 0 are disabled here.')], 1),
       ('From the displayed final state, store CC at 0x13 and 99 at 0x14. Which writes are needed, and what remains in each word?',
        'Use base 0x10, BE=1000, WData=CC000000, then base 0x14, BE=0001, WData=00000099. The addresses straddle an aligned boundary, so the two words become CCBB5ADD and E7667799.'),
       byte_array, ('Word10', 1, 'AA22CC44'), unit='cycle', scale=4,
       timing='Sample Op, Base, BE and WData at each left rising edge. Stored words and read responses are post-edge.')


def dual_port(t):
    mem = {'A': 1, 'B': 4}
    q = [None, None]
    writes = [set(), set()]
    for i, clk in enumerate(t['clk']):
        assert clk == 'P' and t['Addr0'][i] != t['Addr1'][i]
        pending = {}
        for p in range(2):
            op, addr, d = (t[f'{k}{p}'][i] for k in ('Op', 'Addr', 'D'))
            assert addr in mem and op in ('R', 'W')
            if op == 'R':
                assert d == '_'
                q[p] = mem[addr]
            else:
                assert 0 <= int(d) < 16
                pending[addr] = int(d)
                writes[p].add(addr)
        # Both reads see the pre-edge snapshot; both pending writes commit together.
        mem.update(pending)
        for p in range(2):
            assert q[p] is not None and t[f'Q{p}'][i] == str(q[p])
        for addr in mem:
            assert t[f'Cell{addr}'][i] == str(mem[addr])
    assert all(w == set(mem) for w in writes) and not pending
    assert all(q[p] == mem[t[f'Addr{p}'][-1]] for p in range(2))


lesson('sram/dual-port', 319, 'True dual-port SRAM: two operations on one edge',
       'Track concurrent reads and writes to different addresses and distinguish each port’s output register from the shared cells.',
       'true dual port SRAM TDP independent ports common clock parallel access output register',
       'Two symmetric ports share one clock and two 4-bit cells, A=1 and B=4 initially. Values are decimal. Each port reads or writes on every edge. Only distinct addresses are used; no collision policy is assumed. An x means no write payload.',
       ('Yosys · Memory handling · TDP with same clock, read-first behavior', YOSYS_MEM + '#tdp-with-same-clock-read-first-behavior'),
       [('clk', 'P P P P P P', 'The same rising edge clocks both ports.'),
        ('Op0', 'R W R R W R', 'Port 0: R captures a read, W commits a write.'),
        ('Addr0', 'A A A B B A', 'Cell selected by port 0, independent of port 1.'),
        ('D0', '_ 6 _ _ 7 _', 'Write payload for the cell selected by Addr0.'),
        ('Q0', '1 . 6 9 . 3', 'Port 0 read register. It holds its previous value on a port 0 write.'),
        ('Op1', 'R R W R W R', 'Port 1: R captures a read, W commits a write.'),
        ('Addr1', 'B B B A A B', 'Cell selected by port 1, independent of port 0.'),
        ('D1', '_ _ 9 _ 3 _', 'Write payload for the cell selected by Addr1.'),
        ('Q1', '4 4 . 6 . 7', 'Port 1 read register. It holds its previous value on a port 1 write.'),
        ('CellA', '1 6 . . 3 .', 'Shared cell A after both operations, shown for inspection.'),
        ('CellB', '4 . 9 . 7 .', 'Shared cell B after both operations, shown for inspection.')],
       [(1, 'Seed both read registers', 'Port 0 reads A and port 1 reads B. The two output registers capture 1 and 4 on the same edge. Neither port owns its cell permanently.', 'Op0,Addr0,Q0,Op1,Addr1,Q1'),
        (2, 'Write A while B is read', 'Edge 1 stores 6 in A. Port 0 is writing, so Q0 still holds 1. Port 1 takes a fresh read of B and gets 4 again; it did not have to wait for the write.', 'Op0,D0,Q0,Op1,Addr1,Q1,CellA'),
        (4, 'Read through the other port', 'At edge 2, Q0 captures 6 from A while port 1 writes B=9. Swap the addresses at edge 3: port 0 now sees 9 and port 1 sees 6. Both read the same physical array.', 'Addr0,Q0,Op1,Addr1,D1,Q1,CellB'),
        (6, 'Commit both writes together', 'Edge 4 writes B=7 and A=3 without changing either Q. The final reads cross ports again: Q0 gets the 3 written by port 1 and Q1 gets the 7 written by port 0.', 'Op0,D0,Q0,Op1,D1,Q1,CellA,CellB')],
       ('Immediately after the two writes at edge 4, what is (Q0, Q1)?',
        [('(7, 3)', 'Those are the input payloads. Neither output register loads on a write.'),
         ('(6, 9)', 'That was the cell order A, B before the writes. The preceding reads addressed B, A.'),
         ('(9, 6)', 'Each Q retains the read captured at edge 3, even though both cells change.')], 2),
       ('After the trace, port 0 writes A=2 while port 1 reads B. On the next edge port 0 reads B and port 1 reads A. What two output pairs result?',
        'First (3, 7): Q0 holds and Q1 rereads B. Then (7, 2): Q0 loads B and Q1 sees the new A through the shared array.'),
       dual_port, ('Q0', 4, '7'), unit='cycle',
       timing='Both ports sample commands at the left rising edge. Cell contents and Q registers show the resulting state.')


def register_file(t):
    regs = {'R3': 2, 'R4': 5}
    selections = set()
    for i, clk in enumerate(t['clk']):
        we, wa, wd = (t[k][i] for k in ('WE', 'WA', 'WD'))
        assert clk == 'P' and we in ('0', '1') and wa in regs and 0 <= int(wd) < 16
        mask = 0
        for bit, port in enumerate('AB'):
            ra = t['RA' if port == 'A' else 'RB'][i]
            assert ra in regs
            value = regs[ra]
            assert t['Raw'+port][i] == str(value)
            if we == '1' and wa == ra:
                value = int(wd)
                mask |= 1 << bit
            assert t['Src'+port][i] == str(value)
        assert t['Fwd'][i] == f'{mask:02b}'
        selections.add(mask)
        if we == '1':
            regs[wa] = int(wd)
    assert selections == set(range(4)) and we == '0'
    assert {t['RA'][-1], t['RB'][-1]} == set(regs)


lesson('sram/register-bypass', 331, 'Register file: bypass a write to either operand',
       'Decide independently for each read port whether to capture old array data or the value being written now.',
       'register file RAW read after write forwarding bypass mux two read ports writeback hazard',
       'Two combinational reads and one synchronous write; R3 starts at 2 and R4 at 5. Data is decimal. The producer’s result is ready before the edge. This model uses ordinary writable registers only, without late loads, stalls or other forwarding sources.',
       ('lowRISC Ibex · ibex_id_stage.sv · writeback address matches and operand muxes',
        'https://github.com/lowRISC/ibex/blob/b7dbf47a631d6b6485e3a06a8183d33dfc26c5d7/rtl/ibex_id_stage.sv#L1107-L1122'),
       [('clk', 'P P P P P P', 'Rising edge for both operand capture and register writeback.'),
        ('WE', '0 1 0 1 1 0', 'Write enable. A low value disables both forwarding paths as well as the write.'),
        ('WA', 'R4 R3 R3 R4 R3 R3', 'Destination register on the write port, even when WE is low.'),
        ('WD', '7 8 1 9 6 4', 'Available writeback value. Ignored when WE is low.'),
        ('RA', 'R3 R3 R3 R3 R3 R4', 'Register requested for operand A.'),
        ('RB', 'R4 R4 R4 R4 R3 R3', 'Register requested for operand B.'),
        ('RawA', '2 . 8 . . 9', 'Value at RA just before the edge, before the bypass mux.'),
        ('RawB', '5 . . . 8 6', 'Value at RB just before the edge, before the bypass mux.'),
        ('Fwd', '00 01 00 10 11 00', 'Mux selects [B,A]. A set bit chooses WD instead of that port’s raw value.'),
        ('SrcA', '2 8 8 8 6 9', 'Operand A captured after selecting its source.'),
        ('SrcB', '5 5 5 9 6 6', 'Operand B captured after selecting its source.')],
       [(1, 'An address match alone does nothing', 'At edge 0, WA and RB both name R4 but WE is low. Neither mux selects WD=7. The operand registers capture 2 and 5.', 'WE,WA,WD,RB,Fwd,SrcA,SrcB'),
        (3, 'Same value, two different paths', 'At edge 1, R3 still reads as 2 before the write. Only A matches the enabled destination, so Fwd=01 delivers 8 to A and leaves B at 5. At edge 2, A gets 8 from the array itself; WE=0 excludes WD=1.', 'WE,WA,WD,RA,RawA,Fwd,SrcA,SrcB'),
        (5, 'Test B independently', 'Edge 3 targets R4, so only B takes 9. At edge 4 both ports ask for R3. Both see an old 8, but the two comparisons select the same new 6. Forwarding is not an arbitration decision.', 'WA,WD,RA,RB,RawA,RawB,Fwd,SrcA,SrcB'),
        (6, 'Swap the source addresses', 'With WE low at edge 5, R4 supplies 9 to A and R3 supplies 6 to B. These reads confirm the writes persisted after the bypass selections went away.', 'WE,RA,RB,Fwd,SrcA,SrcB')],
       ('Repeat edge 1’s addresses with WE=0 and WD=1 immediately after writing R3=8. What are Fwd and (SrcA, SrcB)?',
        [('00, (8, 5)', 'R3 already contains 8. Both operands use the array because no write is enabled.'),
         ('01, (1, 5)', 'The address comparison succeeds, but WE=0 prevents the A mux from selecting 1.'),
         ('00, (2, 5)', 'The old 2 was visible before edge 1. That edge committed 8 to R3.')], 0),
       ('From the end state, enable a write of 3 to R4 with both reads at R4. Then disable the write and repeat the reads. What changes across the two edges?',
        'RawA and RawB are first 9, then 3. Fwd goes from 11 to 00. Both captures are (3, 3): first from WD, then from the updated register.'),
       register_file, ('SrcA', 1, '2'), unit='cycle',
       timing='Addresses, write inputs, Raw and Fwd are pre-edge samples. At each left rising edge the operands capture and the write commits together.')


def associative(t):
    keys = ('A', 'B', 'A')
    valid = {0, 1}
    seen = set()
    for i, clk in enumerate(t['clk']):
        key, cfg = t['Key'][i], t['Cfg'][i]
        assert clk == 'P' and cfg in ('Hold', 'Set2', 'Clr0')
        equal = {j for j, stored in enumerate(keys) if stored == key}
        hits = valid & equal
        for name, indices in (('Valid', valid), ('Equal', equal), ('Hits', hits)):
            assert t[name][i] == format(sum(1 << j for j in indices), '03b')
        assert t['Found'][i] == str(int(bool(hits)))
        assert t['Multi'][i] == str(int(len(hits) > 1))
        assert t['Index'][i] == (str(min(hits)) if hits else '_')
        seen.add(len(hits))
        # Validity updates share the edge with result capture; the old mask won this lookup.
        if cfg == 'Set2':
            valid.add(2)
        elif cfg == 'Clr0':
            valid.discard(0)
    assert seen == {0, 1, 2} and valid == {1, 2}


lesson('sram/cam', 332, 'CAM: qualify all hits before choosing an index',
       'Follow a duplicate key through a validity change, a two-hit lookup and a miss. Separate the hit mask from the winning index.',
       'CAM content addressable memory associative search key valid match vector priority encoder multi hit miss',
       'Three exact-match rows hold keys A, B, A at indices 0, 1, 2. Initially only rows 0 and 1 are valid. Masks read [2:0]. This teaching CAM permits duplicates, chooses the lowest valid match and updates validity without rewriting keys. An x means no index applies.',
       ('Alex Forencich · verilog-cam · cam_srl.v · registered match mask and LSB-first priority encoder',
        'https://github.com/alexforencich/verilog-cam/blob/69002598f12d7418d44bbaa88ea0be3bf3b14e6c/rtl/cam_srl.v#L89-L109'),
       [('clk', 'P P P P P P P', 'Each rising edge captures one search result and applies any validity change.'),
        ('Key', 'A A A A A B C', 'Search key presented to all three comparators.'),
        ('Cfg', 'Hold Set2 Hold Clr0 Hold Hold Hold', 'Set2 enables row 2; Clr0 disables row 0. Hold leaves validity unchanged.'),
        ('Valid', '011 . 111 . 110 . .', 'Eligible rows immediately before this edge. A configuration update appears here one column later.'),
        ('Equal', '101 . . . . 010 000', 'Raw key comparisons before qualification. The rightmost bit is row 0.'),
        ('Hits', '001 001 101 101 100 010 000', 'Registered bitwise AND of Equal and the pre-edge Valid mask.'),
        ('Multi', '0 0 1 1 0 0 0', 'High when at least two qualified hits survive, even though only one index is returned.'),
        ('Found', '1 1 1 1 1 1 0', 'High if any qualified row matched. Use this to qualify Index.'),
        ('Index', '0 0 0 0 2 1 _', 'Decimal number of the least significant set bit in Hits, meaningful only with Found high.')],
       [(2, 'Gate the duplicate with Valid', 'Both A comparators assert, giving Equal=101. At edges 0 and 1 the mask is still 011, so Hits=001. Set2 at edge 1 changes eligibility for the next search, not the result being captured.', 'Key,Cfg,Valid,Equal,Hits'),
        (4, 'Keep both hits, return one index', 'At edges 2 and 3, 101 AND 111 leaves 101. Multi rises and row 0 wins because it is the lower index. Clr0 at edge 3 does not retroactively give that search to row 2.', 'Cfg,Valid,Hits,Multi,Found,Index'),
        (5, 'Expose the other A', 'Edge 4 still compares equal at rows 0 and 2. Valid=110 removes row 0, leaving Hits=100. Index changes to 2 without a key rewrite.', 'Key,Valid,Equal,Hits,Multi,Index'),
        (7, 'Distinguish a miss from index zero', 'B selects row 1 at edge 5. C matches no row at edge 6, so Found falls and the consumer must ignore Index. Row 0 was a real result earlier, not a miss code.', 'Key,Hits,Found,Index')],
       ('What does the A lookup captured on the Clr0 edge return?',
        [('100, index 2', 'That is the following search, after the validity change has taken effect.'),
         ('101, index 0', 'Both matches qualify under 111. Row 0 wins this lookup before the clear takes effect.'),
         ('001, index 0', 'Priority chooses one index but does not remove row 2 from the full hit mask.')], 1),
       ('Starting from Valid=110, issue Set2 with another A search, then search B. Does Set2 restore the duplicate hit? Give both masks and indices.',
        'No. Row 2 is already enabled and row 0 remains disabled. A yields 101 AND 110 = 100, index 2. B yields 010 AND 110 = 010, index 1. Multi stays low.'),
       associative, ('Index', 2, '2'), unit='cycle',
       timing='At each left rising edge, sample Key, Equal and the old Valid mask. Hits and its decoded outputs follow that edge; Cfg affects the next lookup.')


# Code layout and parity groups: University of New Brunswick, The Hamming Code with Matrices
# https://www.ece.unb.ca/tervo/ee4253/hamming2.shtml (D7,D6,D5,D3; even parity).
# The scrub sequence is a local controller, not a particular DRAM command protocol.
def scrub(t):
    data_positions = (3, 5, 6, 7)

    def encode(data):
        code = sum(((data >> k) & 1) << (pos-1) for k, pos in enumerate(data_positions))
        for p in (1, 2, 4):
            parity = sum((code >> (pos-1)) & 1 for pos in data_positions if pos & p) % 2
            code |= parity << (p-1)
        return code

    def check(code):
        # XOR the positions whose bits are 1: equivalent to the three parity checks.
        syndrome = 0
        for pos in range(1, 8):
            if code & (1 << (pos-1)):
                syndrome ^= pos
        fixed = code ^ (1 << (syndrome-1)) if syndrome else code
        data = sum(((fixed >> (pos-1)) & 1) << k for k, pos in enumerate(data_positions))
        assert encode(data) == fixed
        return syndrome, data, fixed

    original = 0b1011
    cell = encode(original)
    phase, sample, repair = 'Idle', None, None
    faults = writes = starts = completions = 0
    for i, clk in enumerate(t['clk']):
        flip, start = int(t['Flip'][i]), int(t['Start'][i])
        assert clk == 'P' and 0 <= flip <= 7 and start in (0, 1)
        owned = phase not in ('Idle', 'Done')
        assert t['Phase'][i] == phase and t['Lock'][i] == str(int(owned))
        assert not (flip or start) or phase == 'Idle'
        assert not (flip and start)
        assert t['WE'][i] == str(int(phase == 'Write'))
        q = syn = payload = wcode = '_'
        if phase == 'Idle':
            if flip:
                assert cell == encode(original)
                cell ^= 1 << (flip-1)
                faults += 1
            if start:
                starts += 1
                phase = 'Read'
        elif phase in ('Read', 'Reread'):
            assert owned and sample is None
            sample = cell
            q = f'{sample:07b}'
            phase = 'Check' if phase == 'Read' else 'Verify'
        elif phase in ('Check', 'Verify'):
            assert owned and sample is not None and sample == cell
            s, data, fixed = check(sample)
            assert data == original and (phase != 'Verify' or s == 0)
            syn, payload = f'{s:03b}', f'{data:04b}'
            sample = None
            if s:
                repair = fixed
                phase = 'Write'
            else:
                phase = 'Done'
        elif phase == 'Write':
            assert owned and repair is not None and (cell ^ repair).bit_count() == 1
            wcode = f'{repair:07b}'
            cell, repair = repair, None
            writes += 1
            phase = 'Reread'
        else:
            assert phase == 'Done' and cell == encode(original) and sample is repair is None
            completions += 1
            phase = 'Idle'
        assert t['Stored'][i] == f'{cell:07b}' and t['Q'][i] == q
        assert t['S'][i] == syn and t['Data'][i] == payload and t['WCode'][i] == wcode
    assert phase == 'Idle' and starts == completions == 2 and faults == writes == 1
    assert cell == encode(original)


lesson('sram/scrub', 360, 'ECC scrub: correct the read, then repair the cell',
       'Decode a Hamming syndrome, trace the separate writeback and verify that a second scrub needs no write.',
       'SRAM ECC memory scrub Hamming 7 4 syndrome single error correction parity writeback verify',
       'One word holds payload 1011, encoded as 1010101 with even-parity Hamming(7,4). Number positions 7 through 1 from left to right; data occupies 7,6,5,3. One test upset is allowed, not multiple errors. The scrubber gets exclusive access on request. An x marks an unused result or bus.',
       ('Linux kernel · Scrub Control · Introduction: read, correct and write back to the same location',
        'https://docs.kernel.org/edac/scrub.html#introduction'),
       [('clk', 'P P P P P P P P P P P P', 'Rising edge of the single-word scrub controller.'),
        ('Flip', '5 0 . . . . . . . . . .', 'Test stimulus: toggle the numbered storage bit on this edge. Zero means no upset.'),
        ('Start', '0 1 0 0 0 0 0 0 1 0 0 0', 'An idle request starts an exclusive read on the following edge.'),
        ('Phase', 'Idle . Read Check Write Reread Verify Done Idle Read Check Done', 'Controller action at this edge. Done reports completion after the word checks clean.'),
        ('Lock', '0 0 1 1 1 1 1 0 0 1 1 0', 'Exclusive ownership during the action. Other writers cannot change the word between read and repair.'),
        ('Stored', '1000101 . . . 1010101 . . . . . . .', 'Seven storage bits after the edge, shown as internal state, not a response bus.'),
        ('Q', '_ _ 1000101 _ _ 1010101 _ _ _ 1010101 _ _', 'Raw code captured on Read or Reread. The decoder uses this sample at the next edge.'),
        ('S', '_ _ _ 101 _ _ 000 _ _ _ 000 _', 'Syndrome [s4,s2,s1]. XOR positions 4,5,6,7 for s4; 2,3,6,7 for s2; 1,3,5,7 for s1.'),
        ('Data', '_ _ _ 1011 _ _ 1011 _ _ _ 1011 _', 'Decoded payload after any single-bit correction, valid at Check or Verify.'),
        ('WE', '0 0 0 0 1 0 0 0 0 0 0 0', 'Scrub write enable. Decoding alone never changes the stored code.'),
        ('WCode', '_ _ _ _ 1010101 _ _ _ _ _ _ _', 'Corrected seven-bit code presented to the array on a write.')],
       [(2, 'Start with one controlled upset', 'Flip=5 toggles position 5 of 1010101, leaving 1000101 in storage. This test event is separate from the scrub write port. Start at edge 1 schedules the read.', 'Flip,Start,Phase,Stored,WE'),
        (4, 'Locate the bit from two odd groups', 'Read captures 1000101 at edge 2. At edge 3, groups 4 and 1 have odd parity; group 2 is even. S=101 means 4 + 1 = 5. Toggling position 5 in the decoder restores payload 1011, but WE is still low and storage has not changed.', 'Q,S,Data,Stored,WE'),
        (5, 'Write the repaired code under lock', 'At edge 4, WE commits all seven bits of 1010101 to the same cell. Lock has covered the entire read–modify–write interval so the repair cannot overwrite a newer client value.', 'Phase,Lock,WCode,WE,Stored'),
        (8, 'Check a fresh array sample', 'Reread at edge 5 captures the stored code, not the saved correction. Verify at edge 6 produces S=000 and Data=1011. The controller releases the word for Done at edge 7.', 'Phase,Lock,Q,S,Data'),
        (12, 'Skip the write on a clean pass', 'A new Start at edge 8 leads to Read and Check. All three parity checks pass at edge 10, so the controller goes straight to Done. WE never rises on this pass.', 'Start,Phase,Q,S,WE')],
       ('Immediately after the first Check at edge 3, what are Data and Stored?',
        [('1011 and 1000101', 'The decoder has corrected its result. The array still awaits the write edge.'),
         ('1011 and 1010101', 'That storage value appears at edge 4, when the scrubber actually asserts WE.'),
         ('1001 and 1000101', '1001 is the uncorrected payload. The decoder applies the position-5 correction before producing Data.')], 0),
       ('On a later clean word 1010101, suppose only parity position 2 toggles. What will Q, S and Data be, and is a write needed?',
        'Q=1010111. Only group 2 has odd parity, so S=010. Data stays 1011 because position 2 is not payload. Write 1010101 anyway: leaving the parity bit changed would trigger correction again on the next read.'),
       scrub, ('S', 3, '100'), unit='cycle',
       timing='Phase, Lock and controls apply at the left rising edge. Stored and results are post-edge; Check and Verify decode the preceding read.')
