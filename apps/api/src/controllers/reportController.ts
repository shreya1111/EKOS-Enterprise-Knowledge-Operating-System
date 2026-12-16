import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { reportService } from '@/services/reportService';
import { ForbiddenError } from '@/utils/errors';

function requireOrganizationId(req: AuthRequest): string {
  const organizationId = req.user?.organizationId;
  if (!organizationId) throw new ForbiddenError('Organization required');
  return organizationId;
}

const MIME_BY_FORMAT: Record<string, string> = {
  PDF: 'application/pdf',
  EXCEL: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  CSV: 'text/csv',
};

export const reportController = {
  async generate(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { type, format, name, filters } = req.body;

      const report = await reportService.request({
        organizationId,
        requestedById: req.user!.userId,
        type,
        format,
        name,
        filters,
      });

      res.status(202).json({ success: true, message: 'Report generation queued', data: { report } });
    } catch (error) {
      next(error);
    }
  },

  async getAll(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const page = parseInt((req.query.page as string) || '1', 10);
      const pageSize = parseInt((req.query.pageSize as string) || '20', 10);

      const { reports, total } = await reportService.list(organizationId, page, pageSize);
      res.json({ success: true, data: { reports, total, page, pageSize } });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const report = await reportService.getById(id);
      res.json({ success: true, data: { report } });
    } catch (error) {
      next(error);
    }
  },

  async download(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const report = await reportService.getById(id);
      const buffer = await reportService.readFile(report);

      res.setHeader('Content-Type', MIME_BY_FORMAT[report.format] ?? 'application/octet-stream');
      res.setHeader('Content-Disposition', `attachment; filename="${report.name}.${report.format.toLowerCase()}"`);
      res.send(buffer);
    } catch (error) {
      next(error);
    }
  },
};
