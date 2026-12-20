"""Rebuild from scripts/reference in Waves GUI. --check validates rather than rewriting assets."""
from pathlib import Path
import argparse,json,runpy,collections
import kit
root=Path(__file__).resolve().parent
labels={
 'pcie':('PCIe','PCIe','Follow requests through completion, flow control, replay and device management.'),
 'iommu':('IOMMU','IOMMU','Follow a DMA address to memory. Separate context lookup, page translation, permissions and invalidation.'),
 'ddr':('DDR memory','DDR','Distinguish bank timing, commands and the data-bus windows they reserve.'),
 'sram':('SRAM & arrays','SRAM','Predict what an array returns from its port and collision rules.'),
 'cdc':('Clocks & CDC','CDC','Follow events and state across clock domains. Count sampling edges, not elapsed columns.'),
 'streams':('Streams & video','Streams','Count accepted bytes and follow stream identity, routing and frame boundaries.'),
 'serial':('Serial buses','Serial','Decode bit order, bus ownership and framing from sampled signals.'),
 'networking':('Networking','Ethernet','Translate MAC and PHY events into frame boundaries, lane positions and time on the wire.'),
 'cache':('Caches','Cache','Track a line, outstanding misses, freshness and writeback ownership.'),
 'power':('Low power','Power','Check prerequisites for power, clocks, reset and state restoration.'),
 'fabric':('Interconnect','Interconnect','Track AXI transactions and grants by identity, accepted beat and ownership.'),
 'dma':('DMA','DMA','Follow buffers, descriptors and ownership from submission to visible completion.'),
 'logic':('Logic & buffers','Logic','Trace control state, pipelines and buffer occupancy across active edges.'),
 'coherence':('Coherence','Coherence','Follow data ownership between caches, a directory and a requester.'),
 'noc':('On-chip networks','NoC','Track flits, virtual channels and resource reservations across hops.'),
 'firmware':('Firmware & IRQ','Firmware','Connect software-visible status to interrupts, ordering and device state.'),
 'boardbus':('Other buses','Wishbone & TileLink','Compare request acceptance with acknowledgement and response across on-chip buses.'),
 'chiplets':('CXL & UCIe','CXL & UCIe','Read scoped coherent, memory and adapter transactions across components.'),
 'media':('Display & camera','Display & camera','Connect exposure, blanking and packet boundaries to individual samples.'),
 'usb':('USB','USB','Track host scheduling and handshakes in decoded USB transfers.'),
 'peripherals':('Peripherals','Peripherals','Trace timer, capture and actuator events back to programmed values.'),
}

def assemble(base,keys,check,alternate):
    source=base/'src/sampleLibrary/reference';samples=base/'public/samples';index=[];meta={};predictions={};pkg=collections.defaultdict(list);answer=[];targets=set()
    if not check:source.mkdir(exist_ok=True,parents=True)
    def material(path,obj):
        data=json.dumps(obj,ensure_ascii=False,indent=2)+'\n'
        if check: assert path.read_text()==data,f'Generated file changed: {path.name}'
        else:path.write_text(data)
    for key,expected in keys.items():
        kit.entries.clear();runpy.run_path(str(root/'units'/(key+'.py')));assert [e['id'] for e in kit.entries]==expected,(key,[e['id'] for e in kit.entries],expected)
        for entry in kit.entries:
            id=entry['id'];track,slug=id.split('/');label,protocol,desc=labels[track];file=id.replace('/','-')+'.json';assert id not in meta and file not in targets;targets.add(file)
            obj=entry['meta'];notes=obj['notes'];q=obj['prediction'];assert obj['source']
            pkg[track].append([slug,obj['title'],notes['summary'],obj['keywords']]);answer.append([label,id,q['answers'][q['correct']]])
            meta[id]=dict(protocol=protocol,**notes);predictions[id]=q
            index.append({'id':id,'source':obj['source'],'unit':key,'file':file,'stages':len(notes['stages']),'model':entry['simulate'].__name__})
            material(samples/file,entry['wave']);wave=json.loads(((alternate or samples)/file).read_text());kit.replay(entry,wave);assert wave==entry['wave'],id
    material(source/'guide.json',meta);material(source/'questions.json',predictions);material(source/'paths.json',[dict(id=k,label=labels[k][0],description=labels[k][2],lessons=v) for k,v in pkg.items()])
    material(base/'docs/REFERENCE_INDEX.json',index);material(base/'tests/e2e/reference-answers.json',answer)
    print('PASS',len(index),'behavioral simulations and negative controls;',sum(x['stages'] for x in index),'walkthrough stages')
if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__);arg.add_argument('--check',action='store_true');arg.add_argument('--samples',type=Path,help='Replay over an alternate samples directory, e.g. dist/samples');args=arg.parse_args()
    keys=json.loads((root/'manifest.json').read_text());assemble(root.parent.parent,keys,args.check,args.samples)
