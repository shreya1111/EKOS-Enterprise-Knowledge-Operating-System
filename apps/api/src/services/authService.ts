import { userRepository } from '@/repositories/userRepository';
import { sessionRepository } from '@/repositories/sessionRepository';
import { organizationRepository } from '@/repositories/organizationRepository';
import { roleRepository } from '@/repositories/roleRepository';
import { hashService } from '@/utils/hash';
import { jwtService } from '@/utils/jwt';
import { UnauthorizedError, ConflictError, ValidationError } from '@/utils/errors';
import { User } from '@prisma/client';

interface RegisterInput {
  email: string;
  password: string;
  firstName: string;
  lastName: string;
  organizationName?: string;
}

interface LoginInput {
  email: string;
  password: string;
}

interface AuthTokens {
  accessToken: string;
  refreshToken: string;
}

export const authService = {
  async register(data: RegisterInput, ipAddress?: string, userAgent?: string) {
    // Check if user already exists
    const existingUser = await userRepository.findByEmail(data.email);
    if (existingUser) {
      throw new ConflictError('User with this email already exists');
    }

    // Hash password
    const hashedPassword = await hashService.hash(data.password);

    // Create user
    const user = await userRepository.create({
      email: data.email,
      password: hashedPassword,
      firstName: data.firstName,
      lastName: data.lastName,
    });

    // Create organization if provided
    if (data.organizationName) {
      const { generateSlug } = await import('@/utils/slug');
      const slug = generateSlug(data.organizationName);

      // Check if slug exists
      const existingOrg = await organizationRepository.findBySlug(slug);
      if (existingOrg) {
        throw new ConflictError('Organization with this name already exists');
      }

      const organization = await organizationRepository.create({
        name: data.organizationName,
        slug,
        createdBy: { connect: { id: user.id } },
      });

      // Get owner role
      const ownerRole = await roleRepository.findBySlug('owner');
      if (!ownerRole) {
        throw new ValidationError('Owner role not found');
      }

      // Add user to organization
      await organizationRepository.addUserToOrganization(user.id, organization.id, ownerRole.id);
    }

    // Generate tokens
    const tokens = await this.generateTokens(user, ipAddress, userAgent);

    return {
      user,
      ...tokens,
    };
  },

  async login(data: LoginInput, ipAddress?: string, userAgent?: string): Promise<AuthTokens & { user: User }> {
    // Find user
    const user = await userRepository.findByEmail(data.email);
    if (!user || !user.isActive || user.deletedAt) {
      throw new UnauthorizedError('Invalid credentials');
    }

    // Check password
    const isValid = await hashService.compare(data.password, user.password);
    if (!isValid) {
      throw new UnauthorizedError('Invalid credentials');
    }

    // Update last login
    await userRepository.updateLastLogin(user.id);

    // Generate tokens
    const tokens = await this.generateTokens(user, ipAddress, userAgent);

    return {
      user,
      ...tokens,
    };
  },

  async generateTokens(user: User, ipAddress?: string, userAgent?: string): Promise<AuthTokens> {
    const payload = {
      userId: user.id,
      email: user.email,
    };

    const accessToken = jwtService.generateAccessToken(payload);
    const refreshToken = jwtService.generateRefreshToken(payload);

    // Store refresh token in database
    await sessionRepository.create({
      user: { connect: { id: user.id } },
      refreshToken,
      ipAddress,
      userAgent,
      expiresAt: new Date((jwtService.verifyRefreshToken(refreshToken) as { exp?: number }).exp! * 1000),
    });

    return {
      accessToken,
      refreshToken,
    };
  },

  async refreshToken(refreshToken: string, ipAddress?: string, userAgent?: string): Promise<AuthTokens> {
    // Verify refresh token
    const payload = jwtService.verifyRefreshToken(refreshToken);

    // Check if session exists
    const session = await sessionRepository.findByRefreshToken(refreshToken);
    if (!session) {
      throw new UnauthorizedError('Invalid refresh token');
    }

    // Check if session expired
    if (session.expiresAt < new Date()) {
      await sessionRepository.delete(session.id);
      throw new UnauthorizedError('Refresh token expired');
    }

    // Get user
    const user = await userRepository.findById(payload.userId);
    if (!user || !user.isActive || user.deletedAt) {
      throw new UnauthorizedError('User not found or inactive');
    }

    if (session.userId !== payload.userId || !(await sessionRepository.consume(session.id))) {
      throw new UnauthorizedError('Invalid refresh token');
    }

    // Generate new tokens
    return await this.generateTokens(user, ipAddress, userAgent);
  },

  async logout(refreshToken: string): Promise<void> {
    await sessionRepository.deleteByRefreshToken(refreshToken);
  },

  async logoutAll(userId: string): Promise<void> {
    await sessionRepository.deleteUserSessions(userId);
  },
};
