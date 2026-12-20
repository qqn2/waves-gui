/** Each chapter starts from an engineering question, not an alphabetic list of protocols. */
export interface Chapter {
  name: string;
  question: string;
  ids: string[];
}

function chapter(track: string, name: string, question: string, slugs: string): Chapter {
  return { name, question, ids: slugs.split(' ').map(slug => `${track}/${slug}`) };
}

export const studyPaths: Partial<Record<string, Chapter[]>> = {
  iommu: [
    chapter('iommu', 'From DMA to physical memory', 'Which context, page and offset determine the physical byte? Compare a cold walk with a cached translation.',
      'device-context page-walk iotlb-hit superpage page-split'),
    chapter('iommu', 'Isolation and virtualization', 'Which stage grants access? Follow a denied write to its fault record, then distinguish bypass from a checked identity mapping.',
      'permissions fault-queue bare two-stage nested-permissions'),
    chapter('iommu', 'Selecting an address space', 'Which ID picks a device, which picks a process, and which device attributes can remain cached?',
      'device-directory pasid process-directory context-cache'),
    chapter('iommu', 'Publishing a new mapping', 'Which work has only been fetched, and which has finished? Find what must drain before a frame can be reused.',
      'command-ring selective-invalidation fence remap'),
    chapter('iommu', 'Device-side translation', 'Which translation can the endpoint still use? Trace an ATS fill, a device invalidation and the range that it covers.',
      'ats device-invalidation ats-range'),
    chapter('iommu', 'Demand paging and interrupts', 'Who resolves a missing page? Count request groups, share a page-in, then follow an interrupt write through remapping.',
      'pri pri-window demand-page interrupt-remap'),
  ],
  pcie: [
    chapter('pcie', 'Following a transaction', 'Which requests need a reply? Identify the requester and tag, then find the exact completion that releases it.',
      'posted-write-read reordered-completions split-completion tag-window tag-namespaces unsupported-request'),
    chapter('pcie', 'Byte accounting and boundaries', 'Separate valid byte lanes, payload size, read length, the 4 KiB request boundary and the legal places to split a reply.',
      'byte-enables payload-limit read-limit page-boundary completion-boundary'),
    chapter('pcie', 'Enumeration and routing', 'How does software establish an address window, and why can the data reply take a different routing decision?',
      'config-read bar-size bar-window switch-routing peer-write'),
    chapter('pcie', 'Functions and interrupts', 'Which function owns the transaction, and where does it get the address and data for its interrupt write?',
      'virtual-function msi msix function-reset'),
    chapter('pcie', 'Link reliability', 'What stalls a packet, what causes retransmission, and what has to recover when the link itself changes state?',
      'credits replay correctable retrain hot-reset'),
    chapter('pcie', 'Power and latency', 'Which direction goes idle? Compare the entry handshake with a path-level exit latency budget.',
      'l0s l1 power-budget'),
  ],
};
