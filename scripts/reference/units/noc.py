"""Five small NoC models. All edge numbers are zero-based."""
from kit import lesson


L16 = 'https://csg.csail.mit.edu/6.823S21/Lectures/L16.pdf'
L17 = 'https://csg.csail.mit.edu/6.823S21/Lectures/L17.pdf'


def edges(t):
    for i, edge in enumerate(t['clk']):
        assert edge == 'P'
        yield i


def route_packet(t):
    route = held = None
    heads = tails = 0
    for i in edges(t):
        kind, word = t['Kind'][i], t['Word'][i]
        assert held is None or held == (kind, word)
        assert kind in ('H', 'B', 'T') and 0 <= int(word, 16) < 256
        assert (kind == 'H') == (route is None)
        port = f'P{int(word, 16) & 3}' if kind == 'H' else route
        assert t['Select'][i] == port
        take = t['Ready'][i] == '1'
        held = None if take else (kind, word)
        assert t['Cross'][i] == (kind + word if take else '_')
        if take and kind == 'H':
            heads += 1
            route = port
        if take and kind == 'T':
            tails += 1
            route = None
        assert heads - tails == int(route is not None)
        assert t['Saved'][i] == (route or 'free')
    assert heads == tails == 2 and held is route is None


lesson('noc/flits', 296, 'NoC flits: which port gets the tail?',
       'Follow a packet through one router. Use the accepted head to route the body and distinguish an offered tail from a transferred one.',
       'network on chip flit head header body payload tail route compute switch port stall',
       'A flit is one unit of flow control. R0 has one always-valid input and no saved route initially. Only a head decodes bits 1:0 of its byte as output P0–P3. The source holds a stalled flit. This example combines route selection and forwarding on one hop.',
       ('D. Sanchez · MIT 6.823, Spring 2021 · L17-15, Baseline Router Pipeline', L17 + '#page=15'),
       [('clk',    'P P P P P P P P P', 'R0 samples the offered flit and output readiness on each rising edge.'),
        ('Kind',   'H . B . B T . H T', 'Input flit type: H starts a packet, B carries body data, T carries its last data.'),
        ('Word',   '32 . 41 . 9C 83 . 05 70', 'Hex byte offered with Kind. Body and tail bytes contain data, not a new port number.'),
        ('Ready',  '0 1 0 1 1 0 1 1 1', 'The selected output can accept one flit at this edge.'),
        ('Select', 'P2 . . . . . . P1 .', 'Output requested before the edge, even if it cannot take the flit.'),
        ('Cross',  '_ H32 _ B41 B9C _ T83 H05 T70', 'Transfer annotation: type and hex byte that crossed the switch. x means no transfer.'),
        ('Saved',  'free P2 . . . . free P1 free', 'Route stored after the edge for subsequent flits. Free means no open packet.')],
       [(2, 'Decode first, save on acceptance', 'At edge 0 the low bits of 0x32 are binary 10, so Select is P2. Ready is low: nothing crosses and Saved stays free. The same head crosses at 1 and installs P2.', 'Kind,Word,Ready,Select,Cross,Saved'),
        (5, 'Read 0x41 as data', 'The body waits at 2 and crosses once at 3. Its low bits would select P1 in a head. Here both 0x41 and the next byte, 0x9C, follow the saved P2 route.', 'Word,Ready,Select,Cross,Saved'),
        (7, 'Keep the route through the stall', 'T83 is present at 5, but P2 cannot take it. At 6 the tail still uses P2 for its transfer. Only the post-edge state is free.', 'Kind,Ready,Select,Cross,Saved'),
        (9, 'Let the next head choose', 'At 7 there is no open packet. H05 selects P1, and T70 follows it at 8 despite ending in binary 00. No idle edge is required between packets here.', 'Word,Select,Cross,Saved')],
       ('If Ready stayed low at edge 6, what would Cross and Saved show in that column?',
        [('T83, free', 'That requires an accepted tail. With Ready low, the source must keep offering it.'),
         ('No transfer, P2', 'The tail is still pending, so the open packet retains P2.'),
         ('No transfer, P3', 'The low bits of 0x83 are payload. Only a head can choose a new port.')], 1),
       ('Replace H32 with H30, keeping the same readiness pattern for the selected port. Which flits cross P0, and when does P1 see a head?',
        '0x30 ends in binary 00. P0 gets H30 at 1, B41 at 3, B9C at 4 and T83 at 6. The accepted tail clears the route, so P1 gets H05 at 7.'),
       route_packet, ('Select', 3, 'P1'), unit='cycle',
       timing='Left rising edge: sample Kind, Word and Ready. Select and Cross describe that edge; Saved is the resulting state.')


def allocate_vcs(t):
    pin = {'A': 1, 'B': 1, 'C': 0}
    owner = [None, None]
    waiting = {}
    finished = set()
    for i in edges(t):
        req = {p: t[p + ' req'][i] for p in pin}
        assert all(req[p] == kind for p, kind in waiting.items())
        eligible = []
        for p, kind in req.items():
            if kind == '_':
                continue
            assert p not in finished and kind in ('H', 'D', 'T')
            current = owner[pin[p]]
            if kind == 'H':
                assert current != p
                if current is None:
                    eligible.append(p)
            else:
                assert current == p
                eligible.append(p)
        assert t['Eligible'][i] == (''.join(eligible) or '_')
        winner = next((p for p in 'BCA' if p in eligible), None) if t['Ready'][i] == '1' else None
        sent = '_'
        if winner:
            v, kind = pin[winner], req[winner]
            sent = f'{winner}{kind}:{v}'
            if kind == 'H':
                assert owner[v] is None
                owner[v] = winner
            elif kind == 'T':
                owner[v] = None
                finished.add(winner)
        waiting = {p: k for p, k in req.items() if k != '_' and p != winner}
        assert t['Link'][i] == sent
        for v, p in enumerate(owner):
            assert t[f'Owner{v}'][i] == (p or 'free')
            assert p is None or pin[p] == v
    assert not any(owner) and not waiting and finished == set(pin)


lesson('noc/virtual-channels', 298, 'NoC virtual channels: who owns the next link slot?',
       'Separate a packet’s virtual-channel reservation from the per-flit grant on the shared R0 to R1 link.',
       'network on chip VC assignment virtual channel allocation arbitration shared link switch grant interleave release',
       'Two initially free virtual channels (VCs) share one physical link. A and B require VC1; C requires VC0. Among eligible offers, priority is B then C then A. Unserved offers persist. A head transfer binds its VC locally until the tail transfer; reuse starts next edge. Ready gates the link; buffer credit latency is omitted.',
       ('D. Sanchez · MIT 6.823, Spring 2021 · L16-31–32, Virtual-Channel Flow Control', L16 + '#page=31'),
       [('clk',      'P P P P P P P P P', 'One opportunity to transfer a flit on R0 to R1 per rising edge.'),
        ('A req',    'H D . . _ T . _ _', 'Packet A on input A requests VC1. H, D and T are head, data and tail; x means no offer.'),
        ('B req',    '_ H . . . . . . T', 'Packet B on a second input also requests VC1. Its head waits until accepted.'),
        ('C req',    '_ H T _ _ _ _ _ _', 'Packet C on a third input uses VC0. A head can compete only if its VC is free.'),
        ('Ready',    '1 1 1 1 1 0 1 1 1', 'The physical link can accept the winner. Low prevents any transfer.'),
        ('Eligible', 'A AC . A _ A . B .', 'Requesters that pass the opening VC ownership test, before link readiness or priority. x means none.'),
        ('Link',     'AH:1 CH:0 CT:0 AD:1 _ _ AT:1 BH:1 BT:1', 'Accepted packet, type and VC number. CH:0 is C’s head on VC0; x means idle.'),
        ('Owner0',   'free C free . . . . . .', 'Local packet binding for VC0 after the edge; free permits a new head next edge.'),
        ('Owner1',   'A . . . . . free B free', 'Local packet binding for VC1 after the edge, independent of which VC used the wire.')],
       [(1, 'Bind VC1 to A', 'At 0 only A offers a head. AH:1 crosses and Owner1 becomes A. That reserves packet state, not every future slot on the wire.', 'A req,Eligible,Link,Owner1'),
        (3, 'Arbitrate between A and C', 'B has highest priority but cannot enter A’s VC1. At 1 and 2 the eligible pair is AC. C wins both slots, sends its head and tail on VC0, and frees VC0. A’s data waits.', 'A req,B req,C req,Eligible,Link,Owner0,Owner1'),
        (5, 'See an idle slot with a pending head', 'AD:1 finally crosses at 3. A offers nothing at 4, but still owns VC1. B cannot take VC0 under this mapping, so an otherwise ready link goes idle.', 'A req,B req,Ready,Eligible,Link,Owner1'),
        (7, 'Retire the tail, not the request', 'At 5 A’s tail is eligible but Ready is low. Owner1 stays A. AT:1 uses the only slot at 6 and leaves VC1 free.', 'A req,Ready,Eligible,Link,Owner1'),
        (9, 'Grant B its own packet context', 'B first sees VC1 free at the start of 7. BH:1 binds it to B and BT:1 releases it at 8. Two VCs never gave this link two transfers in one cycle.', 'B req,Eligible,Link,Owner1')],
       ('If a fresh packet on input C offered a head at edge 4, what could cross?',
        [('C’s head on VC0', 'VC0 has been free since C’s earlier tail. A still owns VC1, so only the new VC0 head is eligible.'),
         ('B’s head on VC1', 'Priority applies after the VC test. A has not sent its tail yet.'),
         ('Neither head', 'A holds only VC1. Its reservation does not block a free VC0 from using the link.')], 0),
       ('Start A and C together at 0, then B at 1. Keep Ready high, hold losing requests and offer each of B’s and C’s tails immediately after its head. When does A’s head cross?',
        'At 4. C beats A at 0. VC1 is still free at 1, so B wins it and sends its tail at 2. At 3 C’s pending tail beats A. Only then is A the sole contender.'),
       allocate_vcs, ('Owner1', 5, 'free'), unit='cycle',
       timing='At each left rising edge, filter requests using prior owners, then grant at most one ready transfer. Owner rows show the update.')


def credit_link(t):
    assert t['Req0'][0] != '_' and t['Req1'][0] != '_', 'Opening tie required'
    credit = [1, 1]
    slot = [None, None]
    pending = None
    waiting = [None, None]
    issued, consumed = [[], []], [[], []]
    for i in edges(t):
        offer = [t[f'Req{v}'][i] for v in range(2)]
        for v, flit in enumerate(offer):
            assert not waiting[v] or waiting[v] == flit
            assert flit == '_' or flit.startswith('AB'[v])
        # Choose from opening balances. A credit arriving now cannot fund this grant.
        send = next((v for v in range(2) if offer[v] != '_' and credit[v]), None)
        pop = t['Pop'][i]
        assert pop in ('_', 'V0', 'V1')
        drain = None if pop == '_' else int(pop[1])
        assert t['Return'][i] == ('_' if pending is None else f'V{pending}')
        assert t['Sent'][i] == ('_' if send is None else offer[send])
        if drain is not None:
            assert slot[drain] is not None
            consumed[drain].append(slot[drain])
            slot[drain] = None
        if send is not None:
            assert slot[send] is None and credit[send] == 1
            credit[send] -= 1
            slot[send] = offer[send]
            issued[send].append(offer[send])
        if pending is not None:
            credit[pending] += 1
        pending = drain
        for v in range(2):
            waiting[v] = offer[v] if offer[v] != '_' and v != send else None
            assert credit[v] in (0, 1)
            assert credit[v] + int(slot[v] is not None) + int(pending == v) == 1
            assert t[f'C{v}'][i] == str(credit[v])
            assert t[f'Slot{v}'][i] == (slot[v] or '_')
            assert issued[v] == consumed[v] + ([slot[v]] if slot[v] else [])
    assert credit == [1, 1] and pending is None and not any(waiting)
    assert issued == consumed and all(len(q) == 2 for q in consumed)


lesson('noc/vc-credits', 299, 'NoC VC credits: a free slot before the return arrives',
       'Decide which virtual channel can send by tracking each slot at R1, its credit at R0 and the return in flight.',
       'network on chip virtual channel credit conservation per VC buffer backpressure round trip arbitration',
       'R0 sends at most one flit per edge to R1. Each assigned VC starts with one empty receive slot and one sender credit. VC0 wins eligible ties. A send fills a slot on that edge. A pop removes a previously buffered flit and launches a credit that reaches R0 one edge later, usable the following edge. Packet allocation is outside this model.',
       ('gem5 · Garnet2.0, Lifecycle of a Network Traversal · per-VC credit accounting, not grant order or return timing',
        'https://www.gem5.org/documentation/general_docs/ruby/garnet-2/#lifecycle-of-a-network-traversal'),
       [('clk',    'P P P P P P P P', 'R0 and R1 update on the same rising edge.'),
        ('Req0',   'A0 A1 . . . _ _ _', 'VC0 flit offered at R0, held until sent. A0 and A1 are distinct flits; x means idle.'),
        ('Req1',   'B0 . B1 . . . _ _', 'VC1 flit offered at R0. A losing request remains pending.'),
        ('Pop',    '_ _ V0 V1 _ V0 V1 _', 'R1 removes a flit from the named VC and launches its return credit. x means no pop.'),
        ('Sent',   'A0 B0 _ _ A1 B1 _ _', 'Flit transferred from R0 into R1 this edge, or x for no send.'),
        ('Return', '_ _ _ V0 V1 _ V0 V1', 'Credit arriving at R0, identified by VC. x means no arrival.'),
        ('C0',     '0 0 0 1 0 0 1 1', 'VC0 sender credit after this edge. A 1 permits a VC0 send next edge.'),
        ('C1',     '1 0 0 0 1 0 0 1', 'VC1 sender credit after this edge. It cannot fund a VC0 send.'),
        ('Slot0',  'A0 . _ _ A1 _ _ _', 'VC0 contents at R1 after the edge. x means empty, not necessarily credited yet.'),
        ('Slot1',  '_ B0 . _ _ B1 _ _', 'VC1 contents at R1 after the edge. x means empty.')],
       [(2, 'Spend one credit from each account', 'Both counts start at 1. A0 wins the tie at 0, leaving (C0,C1) = (0,1). A1 is already waiting at 1, but only B0 can spend the remaining credit. Both slots are now full.', 'Req0,Req1,Sent,C0,C1,Slot0,Slot1'),
        (4, 'Locate the missing credit', 'R1 pops A0 at 2. Slot0 is empty, but its credit is on the return path. At 3 it arrives too late for that edge’s grant. R1 also pops B0, so both slots are empty while only C0 has risen.', 'Pop,Sent,Return,C0,C1,Slot0,Slot1'),
        (6, 'Overlap a send with a return', 'A1 uses VC0’s restored credit at 4 just as VC1’s return arrives. At 5 B1 uses that VC1 credit while R1 pops A1. Sending on one VC never consumes the other’s credit.', 'Req0,Req1,Pop,Sent,Return,C0,C1'),
        (8, 'Balance both slots', 'At 6 VC0 is credited and VC1 has a return in flight from the B1 pop. At 7 both counts are back to 1. For each VC after every edge, sender credit + occupied slot + newly launched return equals 1.', 'Pop,Return,C0,C1,Slot0,Slot1')],
       ('If A2 were waiting at edge 6, when could it first use the slot vacated by A1?',
        [('Edge 5', 'The pop at 5 only launches the credit. B1 also takes that edge’s link slot.'),
         ('Edge 6', 'The return arrives at 6, but the grant uses the opening count of zero.'),
         ('Edge 7', 'C0 rises after 6. At 7 the opening balance is one and the link is available.')], 2),
       ('Instead, pop VC1 at 2 and VC0 at 3, then pause pops. With A1 and B1 still offered, what crosses at 4 and 5?',
        'B1 at 4, then A1 at 5. The VC1 return arrives at 3 and the VC0 return at 4. VC0 priority cannot turn a closing balance at 4 into an opening credit for that same edge.'),
       credit_link, ('C0', 2, '1'), unit='cycle',
       timing='Left rising edge: send from opening credits and pop from opening slots. Return arrives on that edge; counts and slots are post-edge.')


def compare_queues(t):
    fifo, split = [], {'E': [], 'N': []}
    dest, arrived, departed, bypassed = {}, [], [], []
    for i in edges(t):
        ready = {p: t[p + ' open'][i] == '1' for p in split}
        head = fifo[0] if fifo else '_'
        assert t['FIFO head'][i] == head
        first = second = '_'
        if fifo and ready[dest[head]]:
            first = fifo.pop(0)
            departed.append(first)
        for p in ('E', 'N'):
            if ready[p] and split[p]:
                second = split[p].pop(0)
                bypassed.append(second)
                break
        assert t['FIFO sent'][i] == first and t['VOQ sent'][i] == second
        arrival = t['Arrive'][i]
        if arrival != '_':
            packet, p = arrival.split(':')
            assert packet not in dest and p in split
            dest[packet] = p
            arrived.append(packet)
            fifo.append(packet)
            split[p].append(packet)
        assert len(fifo) <= 4 and arrived == departed + fifo
        assert t['FIFO left'][i] == (''.join(fifo) or '_')
        for p, q in split.items():
            assert len(q) <= 2 and t[p + ' left'][i] == (''.join(q) or '_')
            assert [a for a in arrived if dest[a] == p] == [b for b in bypassed if dest[b] == p] + q
    assert not fifo and not any(split.values()) and len(arrived) == len(bypassed) == 4


lesson('noc/head-of-line', 301, 'NoC head-of-line blocking: north is open, so why wait?',
       'Compare a single input FIFO with two virtual output queues under identical traffic. Measure how long a blocked eastbound packet hides a northbound one.',
       'network on chip head of line HOL blocking input queued switch FIFO VOQ virtual output queue scheduler',
       'Run two alternatives side by side: one four-entry input FIFO, or two depth-two virtual output queues (VOQs) at the same input, one per destination. All start empty. Each design dispatches at most one single-flit packet before enqueueing the arrival. East wins ready VOQ ties. Only per-destination order is required.',
       ('McKeown et al. · Achieving 100% Throughput in an Input-Queued Switch · PDF p. 2, HOL blocking and virtual output queueing',
        'https://tiny-tera.stanford.edu/~nickm/papers/IEEE_COMM_V3.pdf#page=2'),
       [('clk',       'P P P P P P P P', 'One scheduling decision per design at each rising edge.'),
        ('Arrive',    'A:E B:N C:E D:N _ _ _ _', 'Identical packet and destination in each design: E for east, N for north. x means no arrival.'),
        ('E open',    '0 0 0 0 1 0 1 1', 'East can accept a packet this edge. Each design sees the same availability.'),
        ('N open',    '1 1 1 1 1 1 1 1', 'North can accept a packet throughout the example.'),
        ('FIFO head', '_ A . . . B C D', 'Only this pre-edge packet may request an output in the single FIFO. x means empty.'),
        ('FIFO sent', '_ _ _ _ A B C D', 'Packet dispatched from the single FIFO; x means no departure.'),
        ('FIFO left', 'A AB ABC ABCD BCD CD D _', 'Single FIFO after departure and arrival, oldest at left. x means empty.'),
        ('E left',    'A . AC . C . _ _', 'East VOQ after the edge, oldest at left. x means empty.'),
        ('N left',    '_ B _ D . _ _ _', 'North VOQ after the edge, oldest at left. x means empty.'),
        ('VOQ sent',  '_ _ B _ A D C _', 'Packet sent by the split-queue design, or x for idle. This is an alternative to FIFO sent, not an extra port.')],
       [(2, 'Put B behind A', 'A arrives at 0 for closed east. At 1 the FIFO can still offer only A. B joins behind it after dispatch; in the split design B becomes the north queue’s head.', 'Arrive,E open,N open,FIFO head,FIFO left,E left,N left'),
        (4, 'Expose a ready destination', 'At 2 north is open in both designs. The FIFO head is A, so B cannot request north. The VOQ scheduler sees B directly and sends it. By 3 the single FIFO holds ABCD.', 'E open,N open,FIFO head,FIFO sent,FIFO left,VOQ sent'),
        (6, 'Use the same openings differently', 'At 4 both designs send A. In the split design D also had a ready output, but east won the one input slot. At 5 east closes again: the FIFO finally sends B, three edges after the VOQ design did, while the VOQs send D.', 'E open,N open,FIFO sent,E left,N left,VOQ sent'),
        (8, 'Check order per destination', 'Both designs send C at 6. Only the FIFO still owes D at 7. The split order B, A, D, C kept A before C and B before D without imposing an order across outputs.', 'FIFO sent,FIFO left,VOQ sent,E left,N left')],
       ('If east also stayed open at 5, which packets would leave the FIFO and the VOQs at that edge?',
        [('B and D', 'B is the FIFO head. D is ready too, but it would lose the VOQ tie to eastbound C.'),
         ('B and C', 'The FIFO still has B first. The split scheduler sees C and D and picks eastbound C.'),
         ('C and C', 'Only the split design can pick C over B. The single FIFO must first retire B.')], 1),
       ('Keep east closed through edge 4, then open it continuously from 5. North stays open. When do B and D depart in each design?',
        'The north VOQ sends B at 2 and D at 4, each one edge after arrival. The FIFO must wait for A at 5, then sends B at 6, C at 7 and D at 8.'),
       compare_queues, ('VOQ sent', 2, '_'), unit='cycle',
       timing='At each left rising edge, dispatch from existing heads, then enqueue Arrive. Rows marked left show the resulting queues.')


def wormhole_path(t):
    blocked_tail = 0
    r1 = r2 = held = None
    locked = [False] * 3
    history = [[], [], []]
    for i in edges(t):
        offer = t['Offer'][i]
        assert held is None or held == offer
        # Work upstream from sink readiness. A slot may drain and refill, never bypass.
        end = r2 if t['S ready'][i] == '1' else None
        middle = r1 if r2 is None or end is not None else None
        start = offer if offer != '_' and (r1 is None or middle is not None) else None
        blocked_tail += int(offer == 'T' and start is None)
        held = offer if offer != '_' and start is None else None
        for j, (name, flit) in enumerate(zip(('01', '12', '2S'), (start, middle, end))):
            assert t['Hop' + name][i] == (flit or '_')
            if flit:
                assert (flit == 'H') == (not locked[j])
                if flit == 'H':
                    locked[j] = True
                elif flit == 'T':
                    locked[j] = False
                else:
                    assert flit == f'D{len(history[j])}'
                history[j].append(flit)
            assert t['Lock' + name][i] == str(int(locked[j]))
        r1 = start if middle or r1 is None else r1
        r2 = middle if end or r2 is None else r2
        for j, slot in enumerate((r1, r2)):
            assert t[f'R{j + 1} slot'][i] == (slot or '_')
            assert history[j] == history[j + 1] + ([slot] if slot else [])
    assert blocked_tail >= 2, 'Show a sustained stall of the tail flit'
    assert r1 is r2 is held is None and not any(locked)
    assert len(history[-1]) == 4 and history[-1].count('T') == 1


lesson('noc/wormhole', 302, 'NoC wormhole routing: follow the tail across three hops',
       'Locate a packet spread across two routers during a sink stall, then determine when each output can serve another packet.',
       'network on chip wormhole routing cut through flit forwarding multihop backpressure reservation path tail release',
       'One packet goes R0 → R1 → R2 → sink S. R1 and R2 each start with one empty flit slot. A slot may drain and refill on one edge, but cannot forward a new arrival until the next edge. Ready propagates upstream combinationally. Each output starts unlocked, binds locally on a head transfer and releases on its own tail transfer. Locks are not downstream credits.',
       ('D. Sanchez · MIT 6.823, Spring 2021 · L17-2, Recap: Wormhole Flow Control', L17 + '#page=2'),
       [('clk',     'P P P P P P P P', 'All three hops sample on the same rising edge.'),
        ('Offer',   'H D1 D2 T . . _ _', 'R0 offers a head, two data flits and a tail in order. It holds an unaccepted flit; x means no offer.'),
        ('S ready', '1 1 1 0 0 1 1 1', 'The sink can take R2’s buffered flit at this edge.'),
        ('Hop01',   'H D1 D2 _ _ T _ _', 'Flit accepted from R0 into R1 at this edge. x means no transfer on a hop.'),
        ('Hop12',   '_ H D1 _ _ D2 T _', 'Flit accepted from R1 into R2, drawn from R1’s opening slot.'),
        ('Hop2S',   '_ _ H _ _ D1 D2 T', 'Flit delivered from R2 to the sink, drawn from R2’s opening slot.'),
        ('R1 slot', 'H D1 D2 . . T _ _', 'Flit buffered at R1 after the edge, or x if empty.'),
        ('R2 slot', '_ H D1 . . D2 T _', 'Flit buffered at R2 after the edge, or x if empty.'),
        ('Lock01',  '1 1 1 1 1 0 0 0', 'R0’s output to R1 is reserved for this packet after the edge.'),
        ('Lock12',  '0 1 1 1 1 1 0 0', 'R1’s output to R2 is reserved after the edge, even when idle.'),
        ('Lock2S',  '0 0 1 1 1 1 1 0', 'R2’s sink output remains bound until it delivers the tail.')],
       [(3, 'Deliver the head before injecting the tail', 'H crosses Hop01 at 0, Hop12 at 1 and Hop2S at 2. The head has reached S while D1 sits in R2 and D2 in R1. Neither router had to buffer a complete packet.', 'Offer,Hop01,Hop12,Hop2S,R1 slot,R2 slot'),
        (5, 'Trace the stall backward', 'At 3 and 4 S cannot take D1. R2 has no room for D2, so R1 cannot take T. Every hop is idle, yet all three output locks stay set. The tail is still at R0.', 'S ready,Offer,R1 slot,R2 slot,Lock01,Lock12,Lock2S'),
        (6, 'Advance three different flits', 'At 5 S takes D1. R2 can replace it with D2, and R1 can replace D2 with T. The tail crossed only Hop01, so only Lock01 clears.', 'S ready,Hop2S,Hop12,Hop01,Lock01,Lock12,Lock2S'),
        (8, 'Release each remaining hop in turn', 'At 6 T reaches R2 and releases R1’s output. R2 still owes T to S, so Lock2S stays high until the transfer at 7. A free first hop was not proof of delivery.', 'Hop12,Hop2S,R2 slot,Lock01,Lock12,Lock2S')],
       ('Suppose S paused again at edge 6. Which locks would be set just after that edge?',
        [('Lock12 and Lock2S', 'D2 would stay in R2, trapping T in R1. Neither remaining output could pass the tail.'),
         ('All three', 'T already crossed Hop01 at 5. A later stall cannot reacquire that output.'),
         ('Only Lock2S', 'Lock12 cannot clear until T enters R2. D2 still occupies its only slot.')], 0),
       ('Add a single-flit packet X that acts as both head and tail at R0 on edge 6. With S ready from 5 onward, when does X reach S?',
        'At 8. At 6 D2 leaves R2, T enters R2 and X enters R1 on the released first hop. At 7 T reaches S while X enters R2. Without bypass, X can reach S only on the next edge.'),
       wormhole_path, ('Lock12', 5, '0'), unit='cycle',
       timing='Left rising edge: compute simultaneous hop transfers from opening slots and S ready. Slots and local output locks show post-edge state.')
