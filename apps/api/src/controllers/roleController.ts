import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { organizationRepository } from '@/repositories/organizationRepository';
import { NotFoundError } from '@/utils/errors';
import { roleService } from '@/services/roleService';

export const roleController = {
  async getAll(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = req.user?.organizationId;

      const roles = organizationId
        ? await roleService.findOrganizationRoles(organizationId)
        : await roleService.findSystemRoles();

      res.json({
        success: true,
        data: { roles },
      });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const role = await roleService.findById(id);
      if (role.organizationId && !(await organizationRepository.findUserOrganization(
        req.user!.userId, role.organizationId
      ))?.isActive) throw new NotFoundError('Role not found');

      res.json({
        success: true,
        data: { role },
      });
    } catch (error) {
      next(error);
    }
  },
};
