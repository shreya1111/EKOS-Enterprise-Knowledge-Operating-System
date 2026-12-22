import ExcelJS from 'exceljs';
import { ReportData } from './reportDataProvider';

/** Renders ReportData as an .xlsx workbook, one worksheet per section. Returns the file buffer. */
export async function generateExcel(data: ReportData): Promise<Buffer> {
  const workbook = new ExcelJS.Workbook();
  workbook.creator = 'EKOS';
  workbook.created = data.generatedAt;

  for (const section of data.sections) {
    const sheetName = section.title.slice(0, 31); // Excel sheet name length limit
    const sheet = workbook.addWorksheet(sheetName);

    if (section.rows.length === 0) {
      sheet.addRow(['(no data)']);
      continue;
    }

    const headers = Object.keys(section.rows[0]);
    sheet.addRow(headers).font = { bold: true };
    for (const row of section.rows) {
      sheet.addRow(headers.map((h) => row[h] as ExcelJS.CellValue));
    }
    sheet.columns.forEach((col) => {
      col.width = 22;
    });
  }

  const buffer = await workbook.xlsx.writeBuffer();
  return Buffer.from(buffer);
}
