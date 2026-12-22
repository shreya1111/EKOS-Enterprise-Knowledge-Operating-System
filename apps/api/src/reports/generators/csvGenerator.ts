import { ReportData } from './reportDataProvider';

function escapeCsvCell(value: unknown): string {
  const str = value === null || value === undefined ? '' : String(value);
  if (str.includes(',') || str.includes('"') || str.includes('\n')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

/** Renders ReportData as CSV. Multiple sections are concatenated with a blank-line separator and a section header row. */
export function generateCsv(data: ReportData): string {
  const lines: string[] = [];

  for (const section of data.sections) {
    lines.push(`# ${section.title}`);
    if (section.rows.length === 0) {
      lines.push('(no data)');
      lines.push('');
      continue;
    }

    const headers = Object.keys(section.rows[0]);
    lines.push(headers.join(','));
    for (const row of section.rows) {
      lines.push(headers.map((h) => escapeCsvCell(row[h])).join(','));
    }
    lines.push('');
  }

  return lines.join('\n');
}
