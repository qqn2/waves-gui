import { describe, expect, it } from 'vitest';
import { collectSampleLeaves } from '../shell/samples';
import { filterSampleLibrary, SAMPLE_LIBRARY_CATALOG } from './catalog';
import { protocolLessons } from './learningNotes';

describe('sample browser catalog', () => {
  it('preserves exactly the bundled stable sample IDs', () => {
    expect(SAMPLE_LIBRARY_CATALOG.map(({ id }) => id)).toEqual(collectSampleLeaves().map(({ id }) => id));
    expect(new Set(SAMPLE_LIBRARY_CATALOG.map(({ id }) => id)).size).toBe(16);
  });

  it('disambiguates AMBA titles and searches words across protocol and description', () => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', '  WRITE   apb '))
      .toEqual(expect.arrayContaining([expect.objectContaining({ id: 'amba/apb/write', title: expect.stringMatching(/^APB write/) })]));
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', 'axi RLAST read'))
      .toMatchObject([{ id: 'amba/axi/read', title: expect.stringMatching(/^AXI /) }]);
    expect(new Set(SAMPLE_LIBRARY_CATALOG.map(({ title }) => title)).size).toBe(16);
  });

  it('combines category and search without leaking results from other categories', () => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'general', 'APB')).toEqual([]);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'amba', '')).toHaveLength(10);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'undulate', 'analogue'))
      .toMatchObject([{ id: 'undulate/adc-conversion', source: 'Undulate' }]);
  });

  it('keeps a compact collection and makes distinct concepts searchable', () => {
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'general', '')).toHaveLength(2);
    expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'undulate', '')).toHaveLength(4);
    for (const protocol of ['AHB', 'AXI']) {
      expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'amba', protocol)).toHaveLength(2);
    }
    for (const [query, id] of [['FIFO full', 'general/synchronous-fifo'], ['SPI MISO', 'undulate/spi-mode0'],
      ['SAR comparator', 'undulate/adc-conversion'], ['AXI strobes', 'amba/axi/write']]) {
      expect(filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', query)).toMatchObject([{ id }]);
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
