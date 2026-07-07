import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { organizationService } from '@/services/organizationService';

export const organizationController = {
  async create(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const userId = req.user?.userId;
      if (!userId) {
        res.status(401).json({ success: false, message: 'Unauthorized' });
        return;
      }

      const { name, description, logoUrl } = req.body;

      const organization = await organizationService.create({
        name,
        description,
        logoUrl,
        createdById: userId,
      });

      res.status(201).json({
        success: true,
        message: 'Organization created successfully',
        data: { organization },
      });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const organization = await organizationService.findById(id);

      res.json({
        success: true,
        data: { organization },
      });
    } catch (error) {
      next(error);
    }
  },

  async update(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const { name, description, logoUrl } = req.body;

      const organization = await organizationService.update(id, {
        name,
        description,
        logoUrl,
      });

      res.json({
        success: true,
        message: 'Organization updated successfully',
        data: { organization },
      });
    } catch (error) {
      next(error);
    }
  },

  async delete(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      await organizationService.delete(id);

      res.json({
        success: true,
        message: 'Organization deleted successfully',
      });
    } catch (error) {
      next(error);
    }
  },

  async getUserOrganizations(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const userId = req.user?.userId;
      if (!userId) {
        res.status(401).json({ success: false, message: 'Unauthorized' });
        return;
      }

      const organizations = await organizationService.getUserOrganizations(userId);

      res.json({
        success: true,
        data: { organizations },
      });
    } catch (error) {
      next(error);
    }
  },

  async inviteUser(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const { userId, roleSlug } = req.body;
      const inviterId = req.user?.userId;

      if (!inviterId) {
        res.status(401).json({ success: false, message: 'Unauthorized' });
        return;
      }

      await organizationService.inviteUser(id, userId, inviterId, roleSlug);

      res.json({
        success: true,
        message: 'User invited successfully',
      });
    } catch (error) {
      next(error);
    }
  },

  async removeUser(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const { userId } = req.body;
      const removerId = req.user?.userId;

      if (!removerId) {
        res.status(401).json({ success: false, message: 'Unauthorized' });
        return;
      }

      await organizationService.removeUser(id, userId, removerId);

      res.json({
        success: true,
        message: 'User removed successfully',
      });
    } catch (error) {
      next(error);
    }
  },
};
