import { roleRepository } from '@/repositories/roleRepository';
import { NotFoundError } from '@/utils/errors';
import { Role } from '@prisma/client';
import { generateSlug } from '@/utils/slug';

interface CreateRoleInput {
  name: string;
  description?: string;
  organizationId?: string;
}

export const roleService = {
  async findById(id: string): Promise<Role> {
    const role = await roleRepository.findById(id);
    if (!role) {
      throw new NotFoundError('Role not found');
    }
    return role;
  },

  async findSystemRoles(): Promise<Role[]> {
    return await roleRepository.findSystemRoles();
  },

  async findOrganizationRoles(organizationId: string): Promise<Role[]> {
    return await roleRepository.findOrganizationRoles(organizationId);
  },

  async create(data: CreateRoleInput): Promise<Role> {
    const slug = generateSlug(data.name);

    return await roleRepository.create({
      name: data.name,
      slug,
      description: data.description,
      organization: data.organizationId ? { connect: { id: data.organizationId } } : undefined,
    });
  },
};
