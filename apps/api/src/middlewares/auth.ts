import { Request, Response, NextFunction } from 'express';
import { jwtService } from '@/utils/jwt';
import { UnauthorizedError } from '@/utils/errors';
import { userRepository } from '@/repositories/userRepository';

export interface AuthRequest extends Request {
  user?: {
    userId: string;
    email: string;
    organizationId?: string;
  };
}

export async function authenticate(
  req: AuthRequest,
  res: Response,
  next: NextFunction
): Promise<void> {
  try {
    const authHeader = req.headers.authorization;

    if (!authHeader || !authHeader.startsWith('Bearer ')) {
      throw new UnauthorizedError('No token provided');
    }

    const token = authHeader.substring(7);
    const payload = jwtService.verifyAccessToken(token);

    // Verify user exists and is active
    const user = await userRepository.findById(payload.userId);
    if (!user || !user.isActive || user.deletedAt) {
      throw new UnauthorizedError('User not found or inactive');
    }

    req.user = payload;
    next();
  } catch (error) {
    next(error);
  }
}
