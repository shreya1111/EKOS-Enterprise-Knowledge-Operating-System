import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { teamService } from '@/services/teamService';

export const teamController = {
  async create(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = req.user?.organizationId;
      if (!organizationId) {
        res.status(403).json({ success: false, message: 'Organization required' });
        return;
      }

      const { name, description } = req.body;

      const team = await teamService.create({
        name,
        description,
        organizationId,
      });

      res.status(201).json({
        success: true,
        message: 'Team created successfully',
        data: { team },
      });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const team = await teamService.findById(id);

      res.json({
        success: true,
        data: { team },
      });
    } catch (error) {
      next(error);
    }
  },

  async getAll(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = req.user?.organizationId;
      if (!organizationId) {
        res.status(403).json({ success: false, message: 'Organization required' });
        return;
      }

      const teams = await teamService.findByOrganization(organizationId);

      res.json({
        success: true,
        data: { teams },
      });
    } catch (error) {
      next(error);
    }
  },

  async update(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const { name, description } = req.body;

      const team = await teamService.update(id, { name, description });

      res.json({
        success: true,
        message: 'Team updated successfully',
        data: { team },
      });
    } catch (error) {
      next(error);
    }
  },

  async delete(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      await teamService.delete(id);

      res.json({
        success: true,
        message: 'Team deleted successfully',
      });
    } catch (error) {
      next(error);
    }
  },

  async addMember(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const { userId, roleSlug } = req.body;

      await teamService.addMember(id, userId, roleSlug);

      res.json({
        success: true,
        message: 'Member added successfully',
      });
    } catch (error) {
      next(error);
    }
  },

  async removeMember(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const { userId } = req.body;

      await teamService.removeMember(id, userId);

      res.json({
        success: true,
        message: 'Member removed successfully',
      });
    } catch (error) {
      next(error);
    }
  },

  async getMembers(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const members = await teamService.getMembers(id);

      res.json({
        success: true,
        data: { members },
      });
    } catch (error) {
      next(error);
    }
  },
};
