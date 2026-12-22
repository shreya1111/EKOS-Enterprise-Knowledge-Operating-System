import { describe, it, expect } from 'vitest';
import { generateCsv } from './csvGenerator';
import type { ReportData } from './reportDataProvider';

describe('generateCsv', () => {
  it('generates headers and data rows for a section', () => {
    const data: ReportData = {
      title: 'Test',
      generatedAt: new Date('2026-07-01T00:00:00Z'),
      sections: [
        {
          title: 'Summary',
          rows: [
            { metric: 'Total', value: 10 },
            { metric: 'Failed', value: 2 },
          ],
        },
      ],
    };

    const csv = generateCsv(data);
    const lines = csv.split('\n').filter(Boolean);

    expect(lines[0]).toBe('# Summary');
    expect(lines[1]).toBe('metric,value');
    expect(lines[2]).toBe('Total,10');
    expect(lines[3]).toBe('Failed,2');
  });

  it('escapes commas and quotes in cell values', () => {
    const data: ReportData = {
      title: 'Test',
      generatedAt: new Date(),
      sections: [
        {
          title: 'Data',
          rows: [{ name: 'Smith, Jr.', desc: 'Has "quotes"' }],
        },
      ],
    };

    const csv = generateCsv(data);
    expect(csv).toContain('"Smith, Jr."');
    expect(csv).toContain('"Has ""quotes"""');
  });

  it('outputs (no data) when section is empty', () => {
    const data: ReportData = {
      title: 'Empty',
      generatedAt: new Date(),
      sections: [{ title: 'Nothing', rows: [] }],
    };

    const csv = generateCsv(data);
    expect(csv).toContain('(no data)');
  });

  it('handles multiple sections separated by blank lines', () => {
    const data: ReportData = {
      title: 'Multi',
      generatedAt: new Date(),
      sections: [
        { title: 'A', rows: [{ x: 1 }] },
        { title: 'B', rows: [{ y: 2 }] },
      ],
    };

    const csv = generateCsv(data);
    expect(csv).toContain('# A');
    expect(csv).toContain('# B');
    expect(csv).toContain('x\n1');
    expect(csv).toContain('y\n2');
  });

  it('handles null and undefined cell values', () => {
    const data: ReportData = {
      title: 'Nulls',
      generatedAt: new Date(),
      sections: [{ title: 'X', rows: [{ a: null, b: undefined }] }],
    };
    const csv = generateCsv(data);
    // Both should produce empty cells, not "null"/"undefined"
    expect(csv).toContain('a,b\n,');
  });
});
