import { Response, NextFunction } from 'express';
import { AuthRequest } from './auth';
import { ForbiddenError } from '@/utils/errors';
import { roleRepository } from '@/repositories/roleRepository';

export function requireRole(...allowedRoles: string[]) {
  return async (req: AuthRequest, res: Response, next: NextFunction): Promise<void> => {
    try {
      if (!req.user?.userId || !req.user?.organizationId) {
        throw new ForbiddenError('User or organization not found');
      }

      const userRole = await roleRepository.getUserRole(
        req.user.userId,
        req.user.organizationId
      );

      if (!userRole || !allowedRoles.includes(userRole.slug)) {
        throw new ForbiddenError('Insufficient permissions');
      }

      next();
    } catch (error) {
      next(error);
    }
  };
}
