import { prisma } from '@/config/database';
import { User, Prisma } from '@prisma/client';

export const userRepository = {
  async create(data: Prisma.UserCreateInput): Promise<User> {
    return await prisma.user.create({
      data,
    });
  },

  async findById(id: string): Promise<User | null> {
    return await prisma.user.findFirst({
      where: {
        id,
        deletedAt: null,
      },
    });
  },

  async findByEmail(email: string): Promise<User | null> {
    return await prisma.user.findFirst({
      where: {
        email,
        deletedAt: null,
      },
    });
  },

  async update(id: string, data: Prisma.UserUpdateInput): Promise<User> {
    return await prisma.user.update({
      where: { id },
      data,
    });
  },

  async updateLastLogin(id: string): Promise<void> {
    await prisma.user.update({
      where: { id },
      data: {
        lastLoginAt: new Date(),
      },
    });
  },

  async softDelete(id: string): Promise<User> {
    return await prisma.user.update({
      where: { id },
      data: {
        deletedAt: new Date(),
        isActive: false,
      },
    });
  },

  async findMany(
    where?: Prisma.UserWhereInput,
    options?: {
      skip?: number;
      take?: number;
      orderBy?: Prisma.UserOrderByWithRelationInput;
    }
  ): Promise<User[]> {
    return await prisma.user.findMany({
      where: {
        ...where,
        deletedAt: null,
      },
      skip: options?.skip,
      take: options?.take,
      orderBy: options?.orderBy,
    });
  },
};
