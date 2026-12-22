import { describe, expect, it, vi } from 'vitest';
import { requireOrganization } from './organization';
import { organizationRepository } from '@/repositories/organizationRepository';
vi.mock('@/repositories/organizationRepository', () => ({
  organizationRepository: { findUserOrganization: vi.fn() },
}));
describe('organization boundary', () => {
  it.each([null, { isActive: false }, { isActive: true }])('checks membership %j', async membership => {
    vi.mocked(organizationRepository.findUserOrganization).mockResolvedValueOnce(membership as never);
    const req = { headers: { 'x-organization-id': 'target' }, user: { userId: 'caller' } };
    const next = vi.fn();
    await requireOrganization(req as never, {} as never, next);
    expect(organizationRepository.findUserOrganization).toHaveBeenCalledWith('caller', 'target');
    if (membership?.isActive) {
      expect(next).toHaveBeenCalledWith();
      expect(req.user).toHaveProperty('organizationId', 'target');
    } else {
      expect(next).toHaveBeenCalledWith(expect.any(Error));
      expect(req.user).not.toHaveProperty('organizationId');
    }
  });
});
