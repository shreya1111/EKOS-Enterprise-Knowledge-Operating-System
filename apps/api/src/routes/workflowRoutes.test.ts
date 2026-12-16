/**
 * Integration tests for the Phase 5 Workflow REST API routes.
 *
 * Follows the existing apps/api test conventions: Vitest, supertest, all
 * infrastructure (Prisma, Redis, BullMQ, services) mocked at the module
 * boundary so no running services are needed.
 */
import { describe, it, expect, vi, beforeAll, afterAll } from 'vitest';
import supertest from 'supertest';
import { createServer } from '../server';

// ---- mock every service / external dep used by the Phase 5 routes ----

vi.mock('../services/workflowService', () => ({
  workflowService: {
    create: vi.fn().mockResolvedValue({ id: 'wf-1', name: 'Test Workflow', status: 'DRAFT' }),
    list: vi.fn().mockResolvedValue({ workflows: [], total: 0 }),
    getByIdWithVersions: vi.fn().mockResolvedValue({ id: 'wf-1', versions: [] }),
    update: vi.fn().mockResolvedValue({ id: 'wf-1', name: 'Updated' }),
    delete: vi.fn().mockResolvedValue(undefined),
    publish: vi.fn().mockResolvedValue({ id: 'wf-1', status: 'PUBLISHED' }),
    rollback: vi.fn().mockResolvedValue({ id: 'wf-1', status: 'PUBLISHED' }),
    listVersions: vi.fn().mockResolvedValue([]),
    archive: vi.fn().mockResolvedValue({ id: 'wf-1', status: 'ARCHIVED' }),
    addTrigger: vi.fn().mockResolvedValue({ id: 'trig-1' }),
    listTriggers: vi.fn().mockResolvedValue([]),
    removeTrigger: vi.fn().mockResolvedValue(undefined),
  },
}));

vi.mock('../services/workflowExecutionService', () => ({
  workflowExecutionService: {
    start: vi.fn().mockResolvedValue({ jobId: 'job-1' }),
    list: vi.fn().mockResolvedValue({ executions: [], total: 0 }),
    getByIdWithSteps: vi.fn().mockResolvedValue({ id: 'exec-1', steps: [] }),
    cancel: vi.fn().mockResolvedValue({ id: 'exec-1', status: 'CANCELLED' }),
  },
}));

vi.mock('../jobs/queues/workflowQueue', () => ({
  workflowQueue: {
    getJobCounts: vi.fn().mockResolvedValue({ active: 0, waiting: 0, completed: 5, failed: 1, delayed: 0, paused: 0 }),
    getFailed: vi.fn().mockResolvedValue([]),
    getJob: vi.fn().mockResolvedValue(null),
  },
  enqueueWorkflowExecution: vi.fn().mockResolvedValue({ id: 'job-1' }),
}));

vi.mock('../config/redis', () => ({
  redisClient: { get: vi.fn(), set: vi.fn(), del: vi.fn(), connect: vi.fn(), quit: vi.fn() },
}));

vi.mock('../repositories/permissionRepository', () => ({
  permissionRepository: {
    getUserPermissions: vi.fn().mockResolvedValue([
      { slug: 'workflow:create', resource: 'workflow', action: 'create' },
      { slug: 'workflow:view', resource: 'workflow', action: 'view' },
      { slug: 'workflow:update', resource: 'workflow', action: 'update' },
      { slug: 'workflow:delete', resource: 'workflow', action: 'delete' },
      { slug: 'workflow:execute', resource: 'workflow', action: 'execute' },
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
  jwtService: {
    verifyAccessToken: vi.fn().mockReturnValue({ userId: 'user-1', email: 'test@ekos.com' }),
  },
}));

// ---- helpers ----

const AUTH_HEADER = { Authorization: 'Bearer fake-token', 'x-organization-id': 'org-1' };
// Route param schemas require `z.string().uuid()`, so tests must use real UUIDs.
const WORKFLOW_ID = '11111111-1111-4111-8111-111111111111';

let app: ReturnType<typeof createServer>;
beforeAll(() => {
  app = createServer();
});

describe('POST /api/workflows', () => {
  it('returns 201 and workflow on valid input', async () => {
    const res = await supertest(app)
      .post('/api/workflows')
      .set(AUTH_HEADER)
      .send({ name: 'My Workflow', description: 'Test' });

    expect(res.status).toBe(201);
    expect(res.body.success).toBe(true);
    expect(res.body.data.workflow.id).toBe('wf-1');
  });

  it('returns 400 when name is missing (validate middleware maps ZodError -> ValidationError/400)', async () => {
    const res = await supertest(app)
      .post('/api/workflows')
      .set(AUTH_HEADER)
      .send({ description: 'No name' });

    expect(res.status).toBe(400);
  });

  it('returns 401 without auth token', async () => {
    const res = await supertest(app).post('/api/workflows').send({ name: 'Test' });
    expect(res.status).toBe(401);
  });
});

describe('GET /api/workflows', () => {
  it('returns 200 with empty list', async () => {
    const res = await supertest(app).get('/api/workflows').set(AUTH_HEADER);
    expect(res.status).toBe(200);
    expect(res.body.success).toBe(true);
    expect(Array.isArray(res.body.data.workflows)).toBe(true);
  });
});

describe('GET /api/workflows/:id', () => {
  it('returns 200 for existing workflow', async () => {
    const res = await supertest(app).get(`/api/workflows/${WORKFLOW_ID}`).set(AUTH_HEADER);
    expect(res.status).toBe(200);
    expect(res.body.data.workflow.id).toBe('wf-1');
  });
});

describe('POST /api/workflows/:id/execute', () => {
  it('returns 202 with jobId', async () => {
    const res = await supertest(app)
      .post(`/api/workflows/${WORKFLOW_ID}/execute`)
      .set(AUTH_HEADER)
      .send({ payload: { key: 'value' } });

    expect(res.status).toBe(202);
    expect(res.body.data.jobId).toBe('job-1');
  });

  it('returns 400 when the workflow id is not a valid uuid', async () => {
    const res = await supertest(app)
      .post('/api/workflows/not-a-uuid/execute')
      .set(AUTH_HEADER)
      .send({ payload: {} });

    expect(res.status).toBe(400);
  });
});

describe('POST /api/workflows/:id/publish', () => {
  it('returns 200 with published workflow', async () => {
    const res = await supertest(app)
      .post(`/api/workflows/${WORKFLOW_ID}/publish`)
      .set(AUTH_HEADER)
      .send({});

    expect(res.status).toBe(200);
    expect(res.body.data.workflow.status).toBe('PUBLISHED');
  });
});

describe('GET /api/executions/queue/stats', () => {
  it('returns queue depth counts', async () => {
    const res = await supertest(app).get('/api/executions/queue/stats').set(AUTH_HEADER);
    expect(res.status).toBe(200);
    expect(res.body.data.counts).toBeDefined();
    expect(res.body.data.counts.completed).toBe(5);
  });
});
