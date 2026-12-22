import { describe, it, expect, vi, beforeAll } from 'vitest';
import supertest from 'supertest';
import { createServer } from '../server';

vi.mock('../workflow/approvals/approvalService', () => ({
  approvalService: {
    create: vi.fn().mockResolvedValue({ id: 'req-1', status: 'PENDING', type: 'SINGLE' }),
    list: vi.fn().mockResolvedValue({ requests: [], total: 0 }),
    getByIdWithSteps: vi.fn().mockResolvedValue({ id: 'req-1', steps: [] }),
    listPendingForApprover: vi.fn().mockResolvedValue([]),
    decide: vi.fn().mockResolvedValue({ id: 'step-1', status: 'APPROVED' }),
  },
}));

vi.mock('../config/redis', () => ({
  redisClient: { get: vi.fn(), set: vi.fn(), del: vi.fn(), connect: vi.fn(), quit: vi.fn() },
}));

vi.mock('../repositories/permissionRepository', () => ({
  permissionRepository: {
    getUserPermissions: vi.fn().mockResolvedValue([
      { slug: 'approval:create' }, { slug: 'approval:view' }, { slug: 'approval:decide' },
    ]),
  },
}));

vi.mock('../repositories/userRepository', () => ({
  userRepository: { findById: vi.fn().mockResolvedValue({ id: 'user-1', isActive: true, deletedAt: null }) },
}));

vi.mock('../repositories/organizationRepository', () => ({
  organizationRepository: {
    findUserOrganization: vi.fn().mockResolvedValue({ isActive: true }),
  },
}));

vi.mock('../utils/jwt', () => ({
  jwtService: { verifyAccessToken: vi.fn().mockReturnValue({ userId: 'user-1', email: 'test@ekos.com' }) },
}));

const AUTH_HEADER = { Authorization: 'Bearer fake-token', 'x-organization-id': 'org-1' };
// Schemas require z.string().uuid() for ids, so tests must use real UUIDs.
const APPROVER_ID = '22222222-2222-4222-8222-222222222222';
const STEP_ID = '33333333-3333-4333-8333-333333333333';

let app: ReturnType<typeof createServer>;
beforeAll(() => { app = createServer(); });

describe('GET /api/approvals/my-pending', () => {
  it('returns empty array for user with no pending steps', async () => {
    const res = await supertest(app).get('/api/approvals/my-pending').set(AUTH_HEADER);
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body.data.steps)).toBe(true);
  });
});

describe('POST /api/approvals', () => {
  it('creates approval request and returns 201', async () => {
    const res = await supertest(app)
      .post('/api/approvals')
      .set(AUTH_HEADER)
      .send({ title: 'Review contract', type: 'SINGLE', approverIds: [APPROVER_ID] });

    expect(res.status).toBe(201);
    expect(res.body.data.request.id).toBe('req-1');
  });

  it('returns 400 when approverIds is empty', async () => {
    const res = await supertest(app)
      .post('/api/approvals')
      .set(AUTH_HEADER)
      .send({ title: 'Bad', type: 'SINGLE', approverIds: [] });

    expect(res.status).toBe(400);
  });

  it('returns 400 when approval type is invalid', async () => {
    const res = await supertest(app)
      .post('/api/approvals')
      .set(AUTH_HEADER)
      .send({ title: 'Bad type', type: 'NOT_A_TYPE', approverIds: [APPROVER_ID] });

    expect(res.status).toBe(400);
  });
});

describe('POST /api/approvals/steps/:stepId/decide', () => {
  it('records APPROVED decision', async () => {
    const res = await supertest(app)
      .post(`/api/approvals/steps/${STEP_ID}/decide`)
      .set(AUTH_HEADER)
      .send({ decision: 'APPROVED', comment: 'LGTM' });

    expect(res.status).toBe(200);
    expect(res.body.data.step.status).toBe('APPROVED');
  });

  it('returns 400 for invalid decision value', async () => {
    const res = await supertest(app)
      .post(`/api/approvals/steps/${STEP_ID}/decide`)
      .set(AUTH_HEADER)
      .send({ decision: 'MAYBE' });

    expect(res.status).toBe(400);
  });
});
