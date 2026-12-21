import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { SAMPLE_LIBRARY_CATALOG } from './catalog';
import { SAMPLE_LEARNING_NOTES } from './learningNotes';

// Development-only evidence. This file and the historical records are not browser assets.
const rows = readFileSync('docs/SAMPLE_REVIEW.tsv', 'utf8').trimEnd().split('\n').slice(1).map(line => {
  const [n, id, group, status, kind, decision, target, finding, check, importer, hash] = line.split('\t');
  return { n, id, group, status, kind, decision, target, finding, check, importer, hash };
});
const live = new Set(SAMPLE_LIBRARY_CATALOG.map(x => x.id));
const byNumber = new Map(rows.map(r => [r.n, r]));

describe('historical curriculum decisions, reference 093ddb4', () => {
  it('preserves the complete original ID and asset identity, independent of display order', () => {
    expect(rows).toHaveLength(869);
    expect(new Set(rows.map(r => r.id)).size).toBe(869);
    expect(byNumber.size).toBe(869);
    expect(new Set(rows.map(r => r.group)).size).toBe(13);
    const manifest = rows.map(({ n, id, group, status, kind, hash }) => [n, id, group, status, kind, hash].join('\t')).sort().join('\n');
    expect(createHash('sha256').update(manifest).digest('hex')).toBe('2f368573b73e1bc4c51c54638a69f412015bc2970a284b4968d8c8af19de99b3');
  });

  it('requires an individual finding and acceptance check; proposals are never parsed assets', () => {
    expect(new Set(rows.map(r => r.finding)).size).toBe(rows.length);
    expect(new Set(rows.map(r => r.check)).size).toBe(rows.length);
    for (const row of rows) {
      expect(row.finding.trim().length, row.id).toBeGreaterThan(15);
      expect(row.check.trim().length, row.id).toBeGreaterThan(15);
      expect(['COVERED', 'MERGE', 'RETAIN', 'REBUILD', 'AUTHOR', 'PARK', 'REJECT', 'FIXTURE']).toContain(row.decision);
      expect(row.importer === 'none', row.id).toBe(row.status === 'index-only');
      if (row.decision === 'RETAIN') expect(row.importer, row.id).toBe('parsed');
      if (row.status === 'index-only') expect(['REBUILD', 'RETAIN']).not.toContain(row.decision);
      if (row.kind === 'fixture') expect(row.decision).toBe('FIXTURE');
    }
  });

  it('rejects broken links, unresolved merge chains and any claimed coverage without a real walkthrough', () => {
    for (const row of rows) {
      if (row.decision === 'COVERED' || (row.decision === 'MERGE' && live.has(row.target))) {
        expect(live.has(row.target), row.id).toBe(true);
        expect(SAMPLE_LEARNING_NOTES[row.target]?.stages.length, row.id).toBeGreaterThan(0);
      } else if (row.decision === 'MERGE') {
        expect(['AUTHOR', 'REBUILD', 'RETAIN'], row.id).toContain(byNumber.get(row.target)?.decision);
      } else {
        expect(row.target, row.id).toBe('-');
      }
    }
    for (const id of ['pcie/split-completion', 'networking/interpacket-gap', 'serial/repeated-start',
      'cdc/pulse-stretch', 'general/credit-recovery', 'general/pipeline-flush',
      'amba/axi/outstanding-reads', 'amba/apb/target-switch', 'ddr/row-conflict']) {
      expect(rows.some(r => r.decision === 'COVERED' && r.target === id), id).toBe(true);
    }
  });
});
