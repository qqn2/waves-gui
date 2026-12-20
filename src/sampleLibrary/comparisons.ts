/** Each insight is symmetric: it stays correct after exchanging the panes. */
export interface Comparison {
  a: string;
  b: string;
  question: string;
  insight: string;
}

export const comparisons: readonly Comparison[] = [
  {
    a: 'amba/apb/write', b: 'amba/apb/write-wait',
    question: 'Does a longer ACCESS phase write the register twice?',
    insight: 'Count edges with PSEL, PENABLE and PREADY all high. The wait extends the same transfer; it does not repeat SETUP.',
  },
  {
    a: 'iommu/page-walk', b: 'iommu/iotlb-hit',
    question: 'What work does a translation hit save?',
    insight: 'The walk reads page-table entries before issuing the payload request. A cached translation skips those lookups, but still combines the saved frame with the current offset. It does not cache the payload.',
  },
  {
    a: 'iommu/device-context', b: 'iommu/pasid',
    question: 'Who chooses the address space?',
    insight: 'Compare two engines using the same IOVA with two processes sharing one function. The device identity selects a context; a PASID can refine that selection. A transaction tag serves a different purpose: matching a reply.',
  },
  {
    a: 'iommu/ats', b: 'iommu/pri',
    question: 'Which reply actually supplies the translation?',
    insight: 'A successful PRI group response says page service finished. Watch the requester translate again: the ATS reply supplies the mapping and permissions, and a later data completion supplies the word.',
  },
  {
    a: 'iommu/remap', b: 'iommu/device-invalidation',
    question: 'Why does page reuse need another acknowledgement with ATS?',
    insight: 'A device can hold its own translation even after IOMMU invalidation. Follow the device invalidation request, acknowledgement and final fence separately from the drain of already issued DMA.',
  },
  {
    a: 'iommu/two-stage', b: 'iommu/page-walk',
    question: 'Why can a page-table read itself need translation?',
    insight: 'A guest page-table entry lives at a guest physical address. Translate that address to fetch the entry, then translate the resulting data address. Count dependencies rather than comparing the widths of the drawings.',
  },
  {
    a: 'iommu/permissions', b: 'pcie/unsupported-request',
    question: 'Where was the access refused?',
    insight: 'A local permission check can prevent the physical write altogether. The PCIe example instead follows a transmitted read to its tagged, unsuccessful completion without data.',
  },
  {
    a: 'pcie/payload-limit', b: 'pcie/read-limit',
    question: 'Is this limit on bytes carried or bytes requested?',
    insight: 'MPS limits a packet’s data payload. MRRS limits the length requested by a Memory Read. Count the requests and data completions separately: one read can still return in several pieces.',
  },
  {
    a: 'pcie/reordered-completions', b: 'pcie/split-completion',
    question: 'Two replies: two reads, or two parts of one read?',
    insight: 'Group by Requester ID and Tag. Distinct reads can finish in reverse order. Pieces of the same read advance through its address range; track the remaining byte count before releasing the tag.',
  },
  {
    a: 'pcie/tag-window', b: 'pcie/credits',
    question: 'What resource is holding up the next request?',
    insight: 'A tag identifies a live request awaiting completion. Flow-control credits represent receiver capacity in a particular credit pool. A free tag does not create buffer space, and returned credits do not retire a read.',
  },
  {
    a: 'pcie/posted-write-read', b: 'pcie/replay',
    question: 'Can a posted write be acknowledged without a Completion TLP?',
    insight: 'Yes. A link acknowledgement covers sequence numbers on one hop. It is not a transaction-layer reply or proof that a posted write has reached its final consumer.',
  },
  {
    a: 'pcie/page-boundary', b: 'pcie/payload-limit',
    question: 'Why can a Memory Write carry less than its configured Maximum Payload Size?',
    insight: 'Compare bytes left in the job, MPS and room to the next 4 KiB boundary. The write at 0x1FC0 must split. The E4 write is short because the job ends. Each carries just 64 bytes of data.',
  },
  {
    a: 'ddr/activate-read', b: 'ddr/row-conflict',
    question: 'Which waits precede READ, and which follow it?',
    insight: 'A row hit can issue READ directly when other timing constraints allow it. A conflict requires PRE, then ACT, before the new READ. Only the activate-and-read example shows the return: count its latency from READ, not ACT.',
  },
  {
    a: 'ddr/write-recovery', b: 'ddr/turnaround',
    question: 'Are we waiting for the bank or for the data bus?',
    insight: 'Write recovery constrains when the bank can precharge after data. A read-to-write turnaround schedules a change in the DQ driver. Mark the data windows first, then work back to the command edges.',
  },
  {
    a: 'cdc/pulse-loss', b: 'cdc/pulse-stretch',
    question: 'Which rising edges sample the pulse launched at step 3?',
    insight: 'Follow the pulse launched at step 3. The narrow pulse misses both rising edges. The stretched one is sampled at 6 and 10, giving a single continuous output high, not two events. The later narrow pulse is a separate event.',
  },
  {
    a: 'cdc/toggle', b: 'cdc/handshake',
    question: 'How does the source know it can send another event?',
    insight: 'The toggle model relies on spacing between transitions. The four-phase protocol returns an acknowledgement and completes the return-to-zero sequence before reuse.',
  },
  {
    a: 'amba/axi/outstanding-reads', b: 'fabric/axi-ids',
    question: 'Is the oldest outstanding read always the next one to finish?',
    insight: 'AXI4-Lite has no response IDs. In the full AXI trace different IDs can complete in a different order, while requests within one ID retain their ordering obligations.',
  },
  {
    a: 'fabric/round-robin', b: 'fabric/packet-lock',
    question: 'Which accepted beat can move the grant?',
    insight: 'One arbiter advances on accepted service. The packet arbiter holds ownership through the accepted last beat. A stalled final beat has not yet ended the packet.',
  },
  {
    a: 'general/elastic-buffer', b: 'logic/skid-buffer',
    question: 'Where does the extra word go when READY drops?',
    insight: 'Track which input and output handshakes actually occurred. The skid slot absorbs a word accepted before registered backpressure reaches the producer; the elastic example emphasizes simultaneous drain and refill.',
  },
  {
    a: 'serial/clock-stretch', b: 'serial/arbitration',
    question: 'Which shared line stays low after a participant releases it?',
    insight: 'For stretching, compare the controller’s SCL intent with the observed clock. For arbitration, compare the intended SDA bit with the observed bus while SCL is high.',
  },
  {
    a: 'cache/hit-miss', b: 'cache/dirty-eviction',
    question: 'What must survive replacement of a cache line?',
    insight: 'An invalid entry needs no writeback. A dirty victim must preserve its modified bytes. Reconstruct the address from its old tag and index: write 10 99 30 40 to 0x24, not the incoming 0x34, before refill in this model.',
  },
  {
    a: 'power/isolation', b: 'power/retention',
    question: 'Which value is protected while the domain is off?',
    insight: 'Isolation controls what a powered neighbor observes. Retention preserves selected internal state for restoration. A safe clamp value alone says nothing about what will come back.',
  },
  {
    a: 'dma/copy', b: 'dma/completion',
    question: 'Does the last data word mean that software can observe completion?',
    insight: 'The copy trace accounts for addresses and data. The response-tracked engine separately waits for the final successful write response before raising its completion interrupt.',
  },
  {
    a: 'streams/byte-mask', b: 'streams/video-line',
    question: 'What does an accepted TLAST actually end?',
    insight: 'In the packet stream TLAST marks a packet boundary. In the video profile it ends one line. Count only accepted transfers; the frame can continue beyond the line.',
  },
  {
    a: 'iommu/device-directory', b: 'iommu/process-directory',
    question: 'Which identifier indexes the next table?',
    insight: 'In the device-only example PDTV=0: stop at the device context. In the process example PDTV=1: the PID indexes the process directory. Here DPE=1 selects default index 00 when PID is absent; it does not remember 2A.',
  },
  {
    a: 'iommu/command-ring', b: 'iommu/fence',
    question: 'Does an empty command queue mean an invalidation has finished?',
    insight: 'In the ring example, equal pointers mean no published commands remain to fetch. In the fence example, CQ read shows F fetched while cqh stays at 2. Only after both invalidations commit does the fence write C0DE and release its slot.',
  },
  {
    a: 'iommu/superpage', b: 'iommu/page-split',
    question: 'Where does the page offset end?',
    insight: 'Identify the leaf size first. The 2 MiB leaf preserves 21 offset bits. Across separate 4 KiB mappings, the next byte of a logical buffer can be far from the previous byte in physical memory.',
  },
  {
    a: 'iommu/nested-permissions', b: 'iommu/two-stage',
    question: 'Where can an access stop during two-stage translation?',
    insight: 'Follow the requested operation through each permission check. A first-stage denial stops before the data GPA is shown. A G-stage denial can leave a GPA but no bus access. Both stages must allow the operation.',
  },
  {
    a: 'iommu/interrupt-remap', b: 'pcie/msix',
    question: 'Who supplies the interrupt address, and who can redirect it?',
    insight: 'The host programs the MSI-X entry and the endpoint emits its address and data. In the separate IOMMU example, the remapper recognizes a guest interrupt page and selects the destination. These are not synchronized captures.',
  },
  {
    a: 'pcie/bar-size', b: 'pcie/bar-window',
    question: 'Which low address bits belong to the device?',
    insight: 'The sizing readback gives a 16 KiB aperture, leaving bits 13:0 as the byte offset on an enabled, in-range hit. 90004024 misses with MSE=0. 90008000 has matching low bits but lies outside the window.',
  },
  {
    a: 'pcie/function-reset', b: 'pcie/hot-reset',
    question: 'How far does a reset reach?',
    insight: 'Follow a single function through quiesce and recovery, then find the in-band reset signal on a link. Reset scope determines whether neighboring functions can be assumed to keep operating.',
  },
  {
    a: 'pcie/l0s', b: 'pcie/l1',
    question: 'Can the opposite direction keep sending packets?',
    insight: 'Look at both transmitters. L0s can idle one transmitter while the reverse path carries traffic. L1 requires coordination between link partners.',
  },
  {
    a: 'pcie/retrain', b: 'pcie/replay',
    question: 'What is actually repeated?',
    insight: 'During replay, follow the sequence numbers of buffered packets. During retraining, follow the link through Recovery and look for the return to L0. These are different recovery mechanisms.',
  },
  {
    a: 'ddr/column-spacing', b: 'ddr/turnaround',
    question: 'Is another column command the same as a change of bus driver?',
    insight: 'Two reads can occupy adjacent data windows with the same driver. A write after a read also has to fit the handover between DRAM and controller. Mark command spacing and bus occupancy separately.',
  },
  {
    a: 'ddr/refresh', b: 'ddr/self-refresh',
    question: 'Who initiates refresh while the interface is quiet?',
    insight: 'An external REF command starts a refresh operation. In self-refresh the DRAM maintains its own refresh schedule until exit. Look for entry prerequisites and the wait before the next access.',
  },
  {
    a: 'streams/width', b: 'streams/position-bytes',
    question: 'What must survive a change in stream width?',
    insight: 'The downsizer converts packed data bytes only. The separate TSTRB trace shows a position byte: TKEEP=1 and TSTRB=0 preserve the slot, not its data bits. A converter supporting these bytes must preserve the slots and packet boundaries.',
  },
  {
    a: 'fabric/axi-narrow', b: 'fabric/axi-unaligned',
    question: 'Does a partial strobe imply a narrow transfer?',
    insight: 'Compare 2^AWSIZE with bus width: two bytes on eight lanes versus four bytes on four lanes. For the full-width transfer, 1110 reflects the starting offset and 0011 a short tail.',
  },
  {
    a: 'logic/packet-fifo', b: 'logic/cut-through',
    question: 'When can the first word leave?',
    insight: 'Mark the first time a complete packet is committed, then compare it with a forwarding threshold reached before the tail arrives. Both first offers transfer immediately here: A0 at C8 and P0 at C4. Later, P2 is offered at C7 but transfers at C8.',
  },
  {
    a: 'coherence/false-sharing', b: 'coherence/upgrade',
    question: 'Why can writes to different words force an ownership change?',
    insight: 'Identify the line address, not just the byte address. An upgrade obtains permission for a line. Two writers touching different words of that same line can repeatedly take ownership from each other.',
  },
  {
    a: 'iommu/ats-range', b: 'iommu/device-invalidation',
    question: 'What can be evicted even though its mapping did not change?',
    insight: 'One aligned range can cover more pages than changed. Here pages 41 and 42 require a cover of 40 through 43 in hex. Count the grants actually present, then find the acknowledgement. A later cache miss alone does not prove a mapping changed.',
  },
  {
    a: 'iommu/context-cache', b: 'iommu/selective-invalidation',
    question: 'What exactly has become stale?',
    insight: 'A cached device context can retain an old resource-control ID even when no page moved. Compare the device-directory invalidation with the targeted first-stage translation invalidation. Invalidation removes cached state; a later lookup repopulates it.',
  },
  {
    a: 'iommu/pri-window', b: 'iommu/demand-page',
    question: 'Does one page-in release every waiting requester?',
    insight: 'Count reserved pages and occupied group slots separately from requests already sent. The pager can combine work for one backing page, but each requester still needs its own authorized mapping and response before retrying translation.',
  },
  {
    a: 'iommu/bare', b: 'iommu/permissions',
    question: 'Can you detect bypass by comparing the input and output addresses?',
    insight: 'No. A checked mapping can return the same numeric address. Look for a context lookup and permission checks. In the Bare example ordinary untranslated requests go directly to the physical address; a read-only mapping can instead prevent a write.',
  },
  {
    a: 'pcie/completion-boundary', b: 'pcie/page-boundary',
    question: 'Which boundary splits the request, and which constrains a split reply?',
    insight: 'The requester separates Memory Requests at 4 KiB boundaries. RCB constrains where a completer can split a read reply. For the read starting at 0x1035, count 11 useful bytes to 0x1040, not the full 12 payload bytes.',
  },
  {
    a: 'pcie/tag-namespaces', b: 'pcie/reordered-completions',
    question: 'Who owns the remaining bytes when the tag numbers match?',
    insight: 'Match Requester ID and Tag together. A partial reply reduces only that pair’s remaining count. One endpoint can finish and reuse Tag 05 while the other still has bytes due. Compare that with two complete replies returned in reverse order.',
  },
  {
    a: 'pcie/msi', b: 'pcie/msix',
    question: 'Where do the address and data of an interrupt write come from?',
    insight: 'In the single-vector MSI example they come from the programmed capability. The MSI-X example uses a table entry and retains a masked interrupt as pending. Both eventually send a posted write, not a request for interrupt data.',
  },
  {
    a: 'pcie/switch-routing', b: 'pcie/peer-write',
    question: 'Which routing decision requires a Requester ID?',
    insight: 'A memory window selects where the switch sends an addressed request. A returning completion is routed by requester identity, not by its Lower Address. The posted peer write has no matching Completion TLP to route back.',
  },
  {
    a: 'pcie/power-budget', b: 'pcie/l1',
    question: 'Does a successful L1 handshake prove the path meets its latency budget?',
    insight: 'No. The handshake trace ends at L1 entry. The Linux latency check compares the slower advertised exit latency of the two ports on each link, plus the modeled switch allowance, against the endpoint budget. It does not measure a wake-up.',
  },
  {
    a: 'coherence/chi-read', b: 'coherence/chi-retry',
    question: 'Is a protocol credit the data response?',
    insight: 'No. A matching protocol credit and RetryAck allow a saved request to be retried when transport capacity is available. For a completed data read, follow TxnID and the returning DataID positions until the requested line is present.',
  },
  {
    a: 'coherence/snoop-filter', b: 'coherence/directory',
    question: 'Which agents actually hold a copy?',
    insight: 'The filter probes two possible holders of X and finds only one copy. Its Done ends a survey, not an ownership transfer. In the directory example the original sharer mask stays fixed while invalidations complete. Look at the pending replies before deciding who may write.',
  },
  {
    a: 'chiplets/cxl-cache', b: 'coherence/read-unique',
    question: 'When is a peer’s clean copy no longer an obstacle to exclusive use?',
    insight: 'The CXL host waits for Q7 even after the device invalidates. In ACE the interconnect receives CR and two CD beats. The requester installs UniqueClean only after both R beats. Neither permission change is the later store.',
  },
  {
    a: 'chiplets/cxl-mem', b: 'chiplets/hdm',
    question: 'Does the target address tell you which read just returned?',
    insight: 'First use the decoder to select a target and device-local address. Two targets can have the same numeric local address. For an outstanding memory read, follow the returning tag rather than assuming that earlier requests return first.',
  },
  {
    a: 'chiplets/ucie-flit', b: 'chiplets/ucie-retry',
    question: 'Does finishing the local flit transfer mean the sender can discard its replay copy?',
    insight: 'Count accepted slices at the local interface. The last slice completes the local handoff. In the separate retry model, follow the retained copy until feedback retires it. Local acceptance is not remote confirmation.',
  },
  {
    a: 'boardbus/wishbone-read', b: 'boardbus/wishbone-pipeline',
    question: 'Does a waiting strobe represent one read or several?',
    insight: 'In the Classic example the master holds one request through wait states until ACK. On the pipelined interface count each strobe accepted without STALL, then subtract the replies. An ACK may retire an earlier request.',
  },
  {
    a: 'boardbus/tilelink-get', b: 'boardbus/tilelink-put',
    question: 'What does accepting the D response deliver?',
    insight: 'A Get returns data. A PutFullData receives an acknowledgement without a data word. In both examples match the source and count the D handshake; in the write example the target has already updated storage at the A handshake.',
  },
  {
    a: 'usb/bulk-out', b: 'usb/isochronous',
    question: 'Will the host send this payload again?',
    insight: 'The bulk transfer can retry. The receiver uses the data toggle to avoid storing a duplicate. The isochronous example has no handshake or transaction retry; follow the next scheduled setpoint and the local output policy.',
  },
  {
    a: 'networking/mii', b: 'networking/rgmii',
    question: 'How many clock edges reconstruct one octet?',
    insight: 'MII transfers the low and high nibbles on consecutive rising edges. The gigabit RGMII example uses both edges of one clock period. Rebuild the byte in nibble order before interpreting frame boundaries.',
  },
  {
    a: 'media/short-packet', b: 'media/long-packet',
    question: 'Do the two bytes after the CSI-2 Data ID always give a payload length?',
    insight: 'Check the CSI-2 data type first. The illustrated short packets carry a frame or line number in the header and have no payload. For the long packet, Word Count counts payload bytes, not pixels or the footer.',
  },
  {
    a: 'dma/coherent', b: 'dma/noncoherent',
    question: 'How can a device obtain the newest word while RAM is stale?',
    insight: 'In the coherent model, the directory locates a dirty CPU copy and the device can receive fresh data before writeback finishes. In the noncoherent model, follow the explicit cache maintenance and ownership handoff instead.',
  },
  {
    a: 'dma/pause', b: 'dma/completion',
    question: 'Does an empty set of outstanding writes mean the job is done?',
    insight: 'A pause can stop new issues and drain the accepted writes while work remains at the issue cursor. For completion, check both the end of the job and the required responses. A drained channel is not necessarily a finished descriptor.',
  },
];
