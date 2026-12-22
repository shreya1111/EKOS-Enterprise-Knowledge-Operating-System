import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { ApprovalRequest, ApprovalStep } from '@prisma/client';
import { ValidationError, ForbiddenError } from '../../utils/errors';

// ---------- mock all external dependencies before importing the service ----------
vi.mock('../../repositories/approvalRepository', () => ({
  approvalRepository: {
    create: vi.fn(),
    findById: vi.fn(),
    findByIdWithSteps: vi.fn(),
    findByOrganization: vi.fn(),
    findPendingForApprover: vi.fn(),
    findOverdue: vi.fn(),
    createStep: vi.fn(),
    findStepById: vi.fn(),
    updateStep: vi.fn(),
    update: vi.fn(),
    statsByStatus: vi.fn(),
  },
}));

vi.mock('../../audit/auditService', () => ({
  auditService: {
    approvalDecided: vi.fn().mockResolvedValue(undefined),
    approvalEscalated: vi.fn().mockResolvedValue(undefined),
  },
}));

vi.mock('../../services/notificationService', () => ({
  notificationService: {
    send: vi.fn().mockResolvedValue({ id: 'notif-1', status: 'PENDING' }),
  },
}));

import { approvalService } from './approvalService';
import { approvalRepository } from '../../repositories/approvalRepository';

const mockRepo = approvalRepository as ReturnType<typeof vi.mocked<typeof approvalRepository>>;

function makeRequest(overrides: Partial<ApprovalRequest> = {}): ApprovalRequest {
  return {
    id: 'req-1',
    organizationId: 'org-1',
    executionId: null,
    title: 'Test Approval',
    description: null,
    type: 'SINGLE',
    status: 'PENDING',
    requestedById: 'user-1',
    timeoutAt: null,
    escalatedToId: null,
    resolvedAt: null,
    createdAt: new Date(),
    updatedAt: new Date(),
    ...overrides,
  };
}

function makeStep(overrides: Partial<ApprovalStep> = {}): ApprovalStep {
  return {
    id: 'step-1',
    approvalRequestId: 'req-1',
    approverId: 'user-approver',
    level: 0,
    status: 'PENDING',
    comment: null,
    decidedAt: null,
    createdAt: new Date(),
    ...overrides,
  };
}

describe('approvalService.create', () => {
  beforeEach(() => vi.clearAllMocks());

  it('throws ValidationError when approverIds is empty', async () => {
    await expect(
      approvalService.create({
        organizationId: 'org-1',
        title: 'Test',
        type: 'SINGLE',
        requestedById: 'user-1',
        approverIds: [],
      })
    ).rejects.toThrow(ValidationError);
  });

  it('creates request and steps successfully', async () => {
    const request = makeRequest();
    mockRepo.create.mockResolvedValue(request);
    mockRepo.createStep.mockResolvedValue(makeStep());

    const result = await approvalService.create({
      organizationId: 'org-1',
      title: 'Test',
      type: 'SINGLE',
      requestedById: 'user-1',
      approverIds: ['user-approver'],
    });

    expect(result).toBe(request);
    expect(mockRepo.create).toHaveBeenCalledOnce();
    expect(mockRepo.createStep).toHaveBeenCalledOnce();
  });

  it('assigns sequential levels for SEQUENTIAL type', async () => {
    mockRepo.create.mockResolvedValue(makeRequest({ type: 'SEQUENTIAL' }));
    mockRepo.createStep.mockResolvedValue(makeStep());

    await approvalService.create({
      organizationId: 'org-1',
      title: 'Sequential',
      type: 'SEQUENTIAL',
      requestedById: 'user-1',
      approverIds: ['approver-1', 'approver-2'],
    });

    expect(mockRepo.createStep).toHaveBeenCalledTimes(2);
    const calls = mockRepo.createStep.mock.calls;
    const levels = calls.map((call) => (call[0].level as number));
    expect(levels).toEqual([0, 1]);
  });

  it('assigns all approvers to level 0 for PARALLEL type', async () => {
    mockRepo.create.mockResolvedValue(makeRequest({ type: 'PARALLEL' }));
    mockRepo.createStep.mockResolvedValue(makeStep());

    await approvalService.create({
      organizationId: 'org-1',
      title: 'Parallel',
      type: 'PARALLEL',
      requestedById: 'user-1',
      approverIds: ['approver-1', 'approver-2'],
    });

    const calls = mockRepo.createStep.mock.calls;
    const levels = calls.map((call) => (call[0].level as number));
    expect(levels).toEqual([0, 0]);
  });
});

describe('approvalService.decide', () => {
  beforeEach(() => vi.clearAllMocks());

  it('throws ForbiddenError when a different user tries to decide', async () => {
    const step = makeStep({ approverId: 'user-approver' });
    mockRepo.findStepById.mockResolvedValue(step);
    mockRepo.findByIdWithSteps.mockResolvedValue({
      ...makeRequest(),
      steps: [step],
    });

    await expect(
      approvalService.decide('step-1', 'wrong-user', 'APPROVED', undefined)
    ).rejects.toThrow(ForbiddenError);
  });

  it('throws ValidationError when step is already decided', async () => {
    const step = makeStep({ status: 'APPROVED' });
    mockRepo.findStepById.mockResolvedValue(step);
    mockRepo.findByIdWithSteps.mockResolvedValue({ ...makeRequest(), steps: [step] });

    await expect(
      approvalService.decide('step-1', 'user-approver', 'APPROVED', undefined)
    ).rejects.toThrow(ValidationError);
  });

  it('records approval decision and triggers recomputeStatus', async () => {
    const step = makeStep();
    const updatedStep = makeStep({ status: 'APPROVED', decidedAt: new Date() });
    mockRepo.findStepById.mockResolvedValue(step);
    mockRepo.updateStep.mockResolvedValue(updatedStep);
    mockRepo.findByIdWithSteps
      .mockResolvedValueOnce({ ...makeRequest(), steps: [step] }) // during decide()
      .mockResolvedValueOnce({ ...makeRequest({ status: 'APPROVED' }), steps: [{ ...step, status: 'APPROVED' }] }); // during recomputeStatus()
    mockRepo.update.mockResolvedValue(makeRequest({ status: 'APPROVED' }));

    const result = await approvalService.decide('step-1', 'user-approver', 'APPROVED', 'LGTM');

    expect(result.status).toBe('APPROVED');
    expect(mockRepo.updateStep).toHaveBeenCalledWith('step-1', expect.objectContaining({ status: 'APPROVED' }));
  });
});

describe('approvalService.recomputeStatus', () => {
  beforeEach(() => vi.clearAllMocks());

  it('marks APPROVED when all steps are APPROVED', async () => {
    const request = makeRequest();
    const steps = [makeStep({ status: 'APPROVED' })];
    mockRepo.findByIdWithSteps.mockResolvedValue({ ...request, steps });
    mockRepo.update.mockResolvedValue({ ...request, status: 'APPROVED' });

    const status = await approvalService.recomputeStatus('req-1');
    expect(status).toBe('APPROVED');
    expect(mockRepo.update).toHaveBeenCalledWith('req-1', expect.objectContaining({ status: 'APPROVED' }));
  });

  it('marks REJECTED when any step is REJECTED', async () => {
    const request = makeRequest();
    const steps = [makeStep({ status: 'REJECTED' })];
    mockRepo.findByIdWithSteps.mockResolvedValue({ ...request, steps });
    mockRepo.update.mockResolvedValue({ ...request, status: 'REJECTED' });

    const status = await approvalService.recomputeStatus('req-1');
    expect(status).toBe('REJECTED');
  });

  it('leaves status PENDING when some steps are still pending', async () => {
    const request = makeRequest();
    const steps = [makeStep({ status: 'APPROVED' }), makeStep({ id: 'step-2', status: 'PENDING' })];
    mockRepo.findByIdWithSteps.mockResolvedValue({ ...request, steps });

    const status = await approvalService.recomputeStatus('req-1');
    expect(status).toBe('PENDING');
    expect(mockRepo.update).not.toHaveBeenCalled();
  });
});
