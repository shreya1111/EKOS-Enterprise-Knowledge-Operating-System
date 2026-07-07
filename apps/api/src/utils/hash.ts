import bcrypt from 'bcrypt';

const SALT_ROUNDS = 10;

export const hashService = {
  async hash(value: string): Promise<string> {
    return await bcrypt.hash(value, SALT_ROUNDS);
  },

  async compare(value: string, hash: string): Promise<boolean> {
    return await bcrypt.compare(value, hash);
  },
};
