import { organizationRepository } from '@/repositories/organizationRepository';
import { teamRepository } from '@/repositories/teamRepository';
import { roleRepository } from '@/repositories/roleRepository';
import { NotFoundError } from '@/utils/errors';
import { Team } from '@prisma/client';

interface CreateTeamInput {
  name: string;
  description?: string;
  organizationId: string;
}

interface UpdateTeamInput {
  name?: string;
  description?: string;
}

export const teamService = {
  async create(data: CreateTeamInput): Promise<Team> {
    return await teamRepository.create({
      name: data.name,
      description: data.description,
      organization: { connect: { id: data.organizationId } },
    });
  },

  async findById(id: string): Promise<Team> {
    const team = await teamRepository.findById(id);
    if (!team) {
      throw new NotFoundError('Team not found');
    }
    return team;
  },

  async findByOrganization(organizationId: string): Promise<Team[]> {
    return await teamRepository.findByOrganization(organizationId);
  },

  async update(id: string, data: UpdateTeamInput): Promise<Team> {
    await this.findById(id);
    return await teamRepository.update(id, data);
  },

  async delete(id: string): Promise<void> {
    await this.findById(id);
    await teamRepository.softDelete(id);
  },

  async addMember(teamId: string, userId: string, roleSlug: string = 'employee'): Promise<void> {
    // Verify team exists
    const team = await this.findById(teamId);

    // Get role
    const member = await organizationRepository.findUserOrganization(userId, team.organizationId);
    if (!member?.isActive) throw new NotFoundError('Active organization member not found');
    const role = await roleRepository.findBySlug(roleSlug, team.organizationId)
      ?? await roleRepository.findBySlug(roleSlug);
    if (!role) {
      throw new NotFoundError('Role not found');
    }

    await teamRepository.addMember(teamId, userId, role.id);
  },

  async removeMember(teamId: string, userId: string): Promise<void> {
    await this.findById(teamId);
    await teamRepository.removeMember(teamId, userId);
  },

  async getMembers(teamId: string) {
    await this.findById(teamId);
    return await teamRepository.findTeamMembers(teamId);
  },
};
