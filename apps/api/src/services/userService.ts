import { userRepository } from '@/repositories/userRepository';
import { NotFoundError } from '@/utils/errors';
import { User } from '@prisma/client';
import { hashService } from '@/utils/hash';

interface UpdateUserInput {
  firstName?: string;
  lastName?: string;
  email?: string;
  password?: string;
}

export const userService = {
  async findById(id: string): Promise<User> {
    const user = await userRepository.findById(id);
    if (!user) {
      throw new NotFoundError('User not found');
    }
    return user;
  },

  async update(id: string, data: UpdateUserInput): Promise<User> {
    await this.findById(id);

    const updateData: Parameters<typeof userRepository.update>[1] = {};

    if (data.firstName) updateData.firstName = data.firstName;
    if (data.lastName) updateData.lastName = data.lastName;
    if (data.email) updateData.email = data.email;
    if (data.password) {
      updateData.password = await hashService.hash(data.password);
    }

    return await userRepository.update(id, updateData);
  },

  async getCurrentUser(id: string) {
    const user = await this.findById(id);
    // Remove sensitive data
    const { password: _password, ...userWithoutPassword } = user;
    return userWithoutPassword;
  },
};
