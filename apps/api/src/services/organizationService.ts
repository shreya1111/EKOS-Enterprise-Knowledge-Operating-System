import { organizationRepository } from '@/repositories/organizationRepository';
import { roleRepository } from '@/repositories/roleRepository';
import { generateSlug, generateUniqueSlug } from '@/utils/slug';
import { NotFoundError, ConflictError, ForbiddenError } from '@/utils/errors';
import { Organization } from '@prisma/client';

interface CreateOrganizationInput {
  name: string;
  description?: string;
  logoUrl?: string;
  createdById: string;
}

interface UpdateOrganizationInput {
  name?: string;
  description?: string;
  logoUrl?: string;
}

export const organizationService = {
  async create(data: CreateOrganizationInput): Promise<Organization> {
    // Generate unique slug
    const baseSlug = generateSlug(data.name);
    const existingOrgs = await organizationRepository.findBySlug(baseSlug);
    const slug = existingOrgs ? generateUniqueSlug(data.name, [existingOrgs.slug]) : baseSlug;

    const organization = await organizationRepository.create({
      name: data.name,
      slug,
      description: data.description,
      logoUrl: data.logoUrl,
      createdBy: { connect: { id: data.createdById } },
    });

    // Get owner role
    const ownerRole = await roleRepository.findBySlug('owner');
    if (!ownerRole) {
      throw new Error('Owner role not found');
    }

    // Add creator as owner
    await organizationRepository.addUserToOrganization(
      data.createdById,
      organization.id,
      ownerRole.id
    );

    return organization;
  },

  async findById(id: string): Promise<Organization> {
    const organization = await organizationRepository.findById(id);
    if (!organization) {
      throw new NotFoundError('Organization not found');
    }
    return organization;
  },

  async update(id: string, data: UpdateOrganizationInput): Promise<Organization> {
    const organization = await this.findById(id);

    const updateData: Parameters<typeof organizationRepository.update>[1] = {};

    if (data.name) {
      updateData.name = data.name;
      const slug = generateSlug(data.name);
      if (slug !== organization.slug) {
        const existingOrg = await organizationRepository.findBySlug(slug);
        if (existingOrg && existingOrg.id !== id) {
          throw new ConflictError('Organization with this name already exists');
        }
        updateData.slug = slug;
      }
    }

    if (data.description !== undefined) updateData.description = data.description;
    if (data.logoUrl !== undefined) updateData.logoUrl = data.logoUrl;

    return await organizationRepository.update(id, updateData);
  },

  async delete(id: string): Promise<void> {
    await this.findById(id);
    await organizationRepository.softDelete(id);
  },

  async getUserOrganizations(userId: string) {
    return await organizationRepository.findUserOrganizations(userId);
  },

  async inviteUser(
    organizationId: string,
    userId: string,
    inviterId: string,
    roleSlug: string = 'employee'
  ): Promise<void> {
    // Verify organization exists
    await this.findById(organizationId);

    // Verify inviter has permission (should be done via middleware)
    const inviterOrg = await organizationRepository.findUserOrganization(inviterId, organizationId);
    if (!inviterOrg) {
      throw new ForbiddenError('You are not a member of this organization');
    }

    // Check if user is already a member
    const existingMembership = await organizationRepository.findUserOrganization(
      userId,
      organizationId
    );
    if (existingMembership) {
      throw new ConflictError('User is already a member of this organization');
    }

    // Get role
    const actor = await roleRepository.getUserRole(inviterId, organizationId);
    if (!actor || roleSlug === 'owner' || (roleSlug === 'admin' && actor.slug !== 'owner') ||
        (actor.slug === 'manager' && !['employee', 'viewer'].includes(roleSlug))) {
      throw new ForbiddenError('Cannot grant this role');
    }
    const role = await roleRepository.findBySlug(roleSlug, organizationId)
      ?? await roleRepository.findBySlug(roleSlug);
    if (!role) {
      throw new NotFoundError('Role not found');
    }

    // Add user to organization
    await organizationRepository.addUserToOrganization(userId, organizationId, role.id);
  },

  async removeUser(organizationId: string, userId: string, removerId: string): Promise<void> {
    // Verify organization exists
    await this.findById(organizationId);

    // Verify remover has permission
    const removerOrg = await organizationRepository.findUserOrganization(removerId, organizationId);
    if (!removerOrg) {
      throw new ForbiddenError('You are not a member of this organization');
    }

    // Cannot remove yourself
    if (userId === removerId) {
      throw new ForbiddenError('You cannot remove yourself from the organization');
    }

    const target = await roleRepository.getUserRole(userId, organizationId);
    if (target?.slug === 'owner') throw new ForbiddenError('Cannot remove an owner');
    // Remove user
    await organizationRepository.removeUserFromOrganization(userId, organizationId);
  },
};
