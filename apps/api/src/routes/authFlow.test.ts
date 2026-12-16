import { expect, it, vi } from 'vitest';
import { randomUUID } from 'node:crypto';
import express from 'express';
import cookieParser from 'cookie-parser';
import request from 'supertest';
import routes from './authRoutes';
import { requirePermission } from '@/middlewares/permission';
import { permissionRepository } from '@/repositories/permissionRepository';
import { AppError } from '@/utils/errors';

vi.mock('@/repositories/permissionRepository', () => ({
  permissionRepository: { getUserPermissions: vi.fn() },
}));
const state = vi.hoisted(() => ({
  user: { id: 'user', isActive: true, email: '', password: '' },
  sessions: new Map<string, string>(),
}));
vi.mock('@/repositories/userRepository', () => ({
  userRepository: {
    create: (data: object) => Object.assign(state.user, data),
    findByEmail: () => state.user.email ? state.user : null,
    findById: () => state.user,
    updateLastLogin: vi.fn(),
  },
}));
vi.mock('@/config/database', () => ({
  prisma: { session: {
    create: ({ data }: { data: { refreshToken: string } }) => {
      state.sessions.set(data.refreshToken, data.refreshToken);
    },
    findUnique: ({ where }: { where: { refreshToken: string } }) =>
      state.sessions.has(where.refreshToken) ? {
        id: where.refreshToken, userId: 'user', expiresAt: new Date(Date.now() + 60000),
      } : null,
    deleteMany: ({ where }: { where: { id?: string; refreshToken: string } }) =>
      ({ count: Number(state.sessions.delete(where.id ?? where.refreshToken)) }),
  } },
}));

it('registers, logs in, rotates once, rejects replay, logs out and blocks disabled users', async () => {
  const app = express();
  app.use(express.json(), cookieParser(), routes);
  app.use(((err: AppError, _req, res, _next) => res.sendStatus(err.statusCode || 500)) as express.ErrorRequestHandler);
  const credentials = { email: 'demo@example.org', password: randomUUID() + 'Ab2' };
  const reg = await request(app).post('/register').send({ ...credentials, firstName: 'Test', lastName: 'User' }).expect(201);
  expect(reg.body.data.user.password).toBeUndefined();
  expect(state.user.password).not.toBe(credentials.password);
  await request(app).post('/login').send({ ...credentials, password: 'incorrect' }).expect(401);
  const login = await request(app).post('/login').send(credentials).expect(200);
  const cookie = login.headers['set-cookie'][0];
  expect(cookie).toContain('HttpOnly');
  expect(cookie).toContain('SameSite=Strict');
  expect([...state.sessions.keys()].every(key => /^[a-f0-9]{64}$/.test(key))).toBe(true);
  const refresh = (value: string) => request(app).post('/refresh').set('Cookie', value.split(';')[0]);
  const rotated = await refresh(cookie).expect(200);
  await refresh(cookie).expect(401);
  const next = rotated.headers['set-cookie'][0];
  await request(app).post('/logout').set('Cookie', next.split(';')[0]).expect(200);
  await refresh(next).expect(401);
  state.user.isActive = false;
  await request(app).post('/login').send(credentials).expect(401);
});

it.each([false, true])('enforces role permission, granted=%s', async granted => {
  vi.mocked(permissionRepository.getUserPermissions).mockResolvedValueOnce((granted ? [{ slug: 'edit' }] : []) as never);
  const next = vi.fn();
  await requirePermission('edit')({ user: { userId: 'u', organizationId: 'o' } } as never, {} as never, next);
  if (granted) expect(next).toHaveBeenCalledWith();
  else expect(next).toHaveBeenCalledWith(expect.objectContaining({ statusCode: 403 }));
});
