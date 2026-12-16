import { it, vi } from 'vitest';
import express from 'express';
import request from 'supertest';
import { jwtService } from '@/utils/jwt';
import organizations from './organizationRoutes';
import teams from './teamRoutes';
import { AppError } from '@/utils/errors';

vi.mock('@/repositories/userRepository', () => ({
  userRepository: { findById: () => ({ isActive: true }) },
}));
vi.mock('@/repositories/organizationRepository', () => ({
  organizationRepository: {
    findUserOrganization: (_user: string, org: string) => org === 'a' ? { isActive: true } : null,
    findById: (id: string) => ({ id }),
  },
}));
vi.mock('@/repositories/teamRepository', () => ({
  teamRepository: { findById: () => ({ organizationId: 'b' }) },
}));
const app = express();
app.use('/organizations', organizations);
app.use('/teams', teams);
app.use(((err: AppError, _req, res, _next) => res.sendStatus(err.statusCode || 500)) as express.ErrorRequestHandler);
const token = jwtService.generateAccessToken({ userId: 'u', email: 'u@example.org' });
const read = (path: string) => request(app).get(path).set('Authorization', 'Bearer ' + token);
it('checks the requested organization even without a header', async () => {
  await read('/organizations/a').expect(200);
  await read('/organizations/b').expect(404);
});
it('rejects a conflicting path and header', async () => {
  await read('/organizations/b').set('x-organization-id', 'a').expect(403);
});
it('checks the team against the active organization', async () => {
  await read('/teams/other').set('x-organization-id', 'a').expect(404);
});
