import { prisma } from '@/config/database';
import { Session, Prisma } from '@prisma/client';

export const sessionRepository = {
  async create(data: Prisma.SessionCreateInput): Promise<Session> {
    return await prisma.session.create({
      data,
    });
  },

  async findByRefreshToken(refreshToken: string): Promise<Session | null> {
    return await prisma.session.findUnique({
      where: {
        refreshToken,
      },
    });
  },

  async findUserSessions(userId: string): Promise<Session[]> {
    return await prisma.session.findMany({
      where: {
        userId,
        expiresAt: {
          gt: new Date(),
        },
      },
    });
  },

  async delete(id: string): Promise<void> {
    await prisma.session.delete({
      where: { id },
    });
  },

  async deleteByRefreshToken(refreshToken: string): Promise<void> {
    await prisma.session.deleteMany({
      where: {
        refreshToken,
      },
    });
  },

  async deleteExpired(): Promise<void> {
    await prisma.session.deleteMany({
      where: {
        expiresAt: {
          lt: new Date(),
        },
      },
    });
  },

  async deleteUserSessions(userId: string): Promise<void> {
    await prisma.session.deleteMany({
      where: {
        userId,
      },
    });
  },
};
