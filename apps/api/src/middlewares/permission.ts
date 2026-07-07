import { Response, NextFunction } from 'express';
import { AuthRequest } from './auth';
import { ForbiddenError } from '@/utils/errors';
import { permissionRepository } from '@/repositories/permissionRepository';

export function requirePermission(...requiredPermissions: string[]) {
  return async (req: AuthRequest, res: Response, next: NextFunction): Promise<void> => {
    try {
      if (!req.user?.userId || !req.user?.organizationId) {
        throw new ForbiddenError('User or organization not found');
      }

      const userPermissions = await permissionRepository.getUserPermissions(
        req.user.userId,
        req.user.organizationId
      );

      const hasPermission = requiredPermissions.every((permission) =>
        userPermissions.some((p) => p.slug === permission)
      );

      if (!hasPermission) {
        throw new ForbiddenError('Insufficient permissions');
      }

      next();
    } catch (error) {
      next(error);
    }
  };
}
