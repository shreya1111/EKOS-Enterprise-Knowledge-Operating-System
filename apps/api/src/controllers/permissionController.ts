import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { permissionService } from '@/services/permissionService';

export const permissionController = {
  async getAll(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const permissions = await permissionService.findAll();

      res.json({
        success: true,
        data: { permissions },
      });
    } catch (error) {
      next(error);
    }
  },

  async getUserPermissions(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const userId = req.user?.userId;
      const organizationId = req.user?.organizationId;

      if (!userId || !organizationId) {
        res.status(403).json({ success: false, message: 'User or organization not found' });
        return;
      }

      const permissions = await permissionService.getUserPermissions(userId, organizationId);

      res.json({
        success: true,
        data: { permissions },
      });
    } catch (error) {
      next(error);
    }
  },
};
