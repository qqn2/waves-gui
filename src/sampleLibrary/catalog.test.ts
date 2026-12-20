import referenceIndex from '../../docs/REFERENCE_INDEX.json';
import { describe, expect, it } from 'vitest';
import { collectSampleLeaves } from '../shell/samples';
import { filterSampleLibrary, SAMPLE_LIBRARY_CATALOG } from './catalog';
import { protocolLessons } from './learningNotes';

describe('sample browser catalog', () => {
  it('preserves exactly the bundled stable sample IDs', () => {
    expect(SAMPLE_LIBRARY_CATALOG.map(({ id }) => id)).toEqual(collectSampleLeaves().map(({ id }) => id));
    expect(new Set(SAMPLE_LIBRARY_CATALOG.map(({ id }) => id)).size).toBe(53 + referenceIndex.length);
  });

  it('disambiguates AMBA titles and searches words across protocol and description', () => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', '  WRITE   apb '))
      .toEqual(expect.arrayContaining([expect.objectContaining({ id: 'amba/apb/write', title: expect.stringMatching(/^APB write/) })]));
    const reads = filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', 'axi RLAST read');
    expect(reads[0]).toMatchObject({ id: 'amba/axi/read', title: expect.stringMatching(/^AXI /) });
    expect(reads.map(entry => entry.id)).toEqual(expect.arrayContaining(['fabric/axi-ids', 'fabric/axi-interleave']));
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', 'AXI read').map(e => e.id)).not.toContain('pcie/read-limit');
    expect(new Set(SAMPLE_LIBRARY_CATALOG.map(({ title }) => title)).size).toBe(53 + referenceIndex.length);
  });

  it('combines category and search without leaking results from other categories', () => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'general', 'APB')).toEqual([]);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'amba', '')).toHaveLength(23);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'undulate', 'analogue'))
      .toMatchObject([{ id: 'undulate/adc-conversion', source: 'Undulate' }]);
  });

  it('keeps a compact collection and makes distinct concepts searchable', () => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', 'SPI MISO').map(entry => entry.id))
      .toEqual(expect.arrayContaining(['serial/flash-id', 'undulate/spi-mode0']));
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'general', '')).toHaveLength(7);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'undulate', '')).toHaveLength(4);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'amba', 'AXI')).toHaveLength(6);
    for (const [query, id] of [['elastic refill', 'general/elastic-buffer'], ['W1C', 'amba/apb/clear-flags'],
      ['AXI SLVERR', 'amba/axi/delayed-response'], ['FIFO full', 'general/synchronous-fifo'], ['SPI MISO', 'undulate/spi-mode0'],
      ['SAR comparator', 'undulate/adc-conversion'], ['AXI strobes', 'amba/axi/write']]) {
      expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', query).map(entry => entry.id)).toContain(id);
    }
  });

  it('lists AHB in teaching order and links each lesson to its Arm figure', () => {
    const path = [
      ['amba/ahb/single-read', 28], ['amba/ahb/single-write', 28], ['amba/ahb/error', 61],
      ['amba/ahb/write', 29], ['amba/ahb/transfer-types', 31], ['amba/ahb/wrap4', 37],
      ['amba/ahb/pipeline-stall', 29],
    ] as const;
    const ids = path.map(([id]) => id);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'amba', 'AHB').map((entry) => entry.id)).toEqual(ids);
    const lessons = protocolLessons('AHB');
    expect(lessons.map(([id]) => id)).toEqual(ids);
    for (const [index, [, lesson]] of lessons.entries()) {
      expect(lesson.order).toBe(index + 1);
      expect(lesson.reference?.url).toBe(`https://documentation-service.arm.com/static/6141bf0d674a052ae36ca811#page=${path[index][1]}`);
    }
  });

  it('leads with worked Undulate sequences while keeping basics in their own learning path', () => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'undulate', '').slice(0, 2).map(({ id }) => id))
      .toEqual(['undulate/conversion-average', 'undulate/program-sequence']);
    expect(protocolLessons('Undulate', 'worked').map(([id]) => id))
      .toEqual(['undulate/conversion-average', 'undulate/program-sequence']);
    expect(protocolLessons('Undulate').map(([id]) => id))
      .toEqual(['undulate/spi-mode0', 'undulate/adc-conversion']);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'undulate', 'settling average'))
      .toMatchObject([{ id: 'undulate/conversion-average' }]);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'undulate', 'programming recovery'))
      .toMatchObject([{ id: 'undulate/program-sequence' }]);
  });
});
