import PDFDocument from 'pdfkit';
import { ReportData } from './reportDataProvider';

/** Renders ReportData as a simple tabular PDF. Returns the file buffer. */
export function generatePdf(data: ReportData): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const doc = new PDFDocument({ margin: 40 });
    const chunks: Buffer[] = [];

    doc.on('data', (chunk) => chunks.push(chunk));
    doc.on('end', () => resolve(Buffer.concat(chunks)));
    doc.on('error', reject);

    doc.fontSize(20).text(data.title, { align: 'center' });
    doc.fontSize(10).fillColor('gray').text(`Generated: ${data.generatedAt.toISOString()}`, { align: 'center' });
    doc.moveDown();
    doc.fillColor('black');

    for (const section of data.sections) {
      doc.fontSize(14).text(section.title);
      doc.moveDown(0.5);

      if (section.rows.length === 0) {
        doc.fontSize(10).text('(no data)');
      } else {
        const headers = Object.keys(section.rows[0]);
        doc.fontSize(9).font('Helvetica-Bold').text(headers.join('  |  '));
        doc.font('Helvetica');
        for (const row of section.rows) {
          const line = headers.map((h) => String(row[h] ?? '')).join('  |  ');
          doc.fontSize(9).text(line);
        }
      }

      doc.moveDown();
    }

    doc.end();
  });
}
