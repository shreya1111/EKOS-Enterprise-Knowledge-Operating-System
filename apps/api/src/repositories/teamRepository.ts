import { prisma } from '@/config/database';
import { Team, TeamMember, Prisma } from '@prisma/client';

export const teamRepository = {
  async create(data: Prisma.TeamCreateInput): Promise<Team> {
    return await prisma.team.create({
      data,
    });
  },

  async findById(id: string): Promise<Team | null> {
    return await prisma.team.findFirst({
      where: {
        id,
        deletedAt: null,
      },
    });
  },

  async findByOrganization(organizationId: string): Promise<Team[]> {
    return await prisma.team.findMany({
      where: {
        organizationId,
        deletedAt: null,
      },
      include: {
        members: {
          where: {
            deletedAt: null,
          },
        },
      },
    });
  },

  async update(id: string, data: Prisma.TeamUpdateInput): Promise<Team> {
    return await prisma.team.update({
      where: { id },
      data,
    });
  },

  async softDelete(id: string): Promise<Team> {
    return await prisma.team.update({
      where: { id },
      data: {
        deletedAt: new Date(),
        isActive: false,
      },
    });
  },

  async addMember(teamId: string, userId: string, roleId: string): Promise<TeamMember> {
    return await prisma.teamMember.upsert({
      where: { teamId_userId: { teamId, userId } },
      update: { deletedAt: null, roleId },
      create: {
        teamId,
        userId,
        roleId,
      },
    });
  },

  async removeMember(teamId: string, userId: string): Promise<void> {
    await prisma.teamMember.updateMany({
      where: {
        teamId,
        userId,
      },
      data: {
        deletedAt: new Date(),
      },
    });
  },

  async findTeamMembers(teamId: string): Promise<TeamMember[]> {
    return await prisma.teamMember.findMany({
      where: {
        teamId,
        deletedAt: null,
      },
      include: {
        role: true,
      },
    });
  },
};
