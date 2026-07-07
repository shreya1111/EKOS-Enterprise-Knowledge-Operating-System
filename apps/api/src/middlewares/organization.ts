import { Response, NextFunction } from 'express';
import { AuthRequest } from './auth';
import { ForbiddenError, NotFoundError } from '@/utils/errors';
import { organizationRepository } from '@/repositories/organizationRepository';

export async function requireOrganization(
  req: AuthRequest,
  res: Response,
  next: NextFunction
): Promise<void> {
  try {
    const organizationId = req.headers['x-organization-id'] as string;

    if (!organizationId) {
      throw new ForbiddenError('Organization ID is required');
    }

    if (!req.user) {
      throw new ForbiddenError('User not authenticated');
    }

    // Verify user belongs to organization
    const userOrg = await organizationRepository.findUserOrganization(
      req.user.userId,
      organizationId
    );

    if (!userOrg) {
      throw new NotFoundError('User is not a member of this organization');
    }

    if (!userOrg.isActive) {
      throw new ForbiddenError('User membership is inactive');
    }

    req.user.organizationId = organizationId;
    next();
  } catch (error) {
    next(error);
  }
}
