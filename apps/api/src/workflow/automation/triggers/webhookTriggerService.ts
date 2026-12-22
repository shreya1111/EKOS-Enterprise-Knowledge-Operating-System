import crypto from 'crypto';
import { workflowTriggerRepository } from '@/repositories/workflowTriggerRepository';
import { workflowExecutionService } from '@/services/workflowExecutionService';
import { workflowConfig } from '@/config/workflowConfig';
import { NotFoundError } from '@/utils/errors';

/**
 * Handles inbound webhook trigger requests (POST /webhooks/workflows/:path).
 * Each WEBHOOK-type WorkflowTrigger stores a unique `config.path` segment;
 * requests are authenticated via an HMAC-SHA256 signature over the raw body
 * using a shared secret (WEBHOOK_TRIGGER_SECRET), sent in the
 * `x-webhook-signature` header -- NOT via the organization's JWT, since
 * external systems triggering a webhook typically cannot obtain a user
 * session token.
 */
export const webhookTriggerService = {
  verifySignature(rawBody: string, signatureHeader: string | undefined): boolean {
    if (!signatureHeader || !workflowConfig.webhookTrigger.secret) return false;

    const expected = crypto
      .createHmac('sha256', workflowConfig.webhookTrigger.secret)
      .update(rawBody)
      .digest('hex');

    // Timing-safe comparison to avoid signature-guessing via response timing.
    const expectedBuffer = Buffer.from(expected);
    const providedBuffer = Buffer.from(signatureHeader);
    if (expectedBuffer.length !== providedBuffer.length) return false;
    return crypto.timingSafeEqual(expectedBuffer, providedBuffer);
  },

  async handle(path: string, payload: Record<string, unknown>): Promise<{ jobId: string }> {
    const trigger = await workflowTriggerRepository.findByWebhookPath(path);
    if (!trigger) throw new NotFoundError('No active webhook trigger found for this path');

    const workflowId = (trigger as unknown as { workflowId: string }).workflowId;
    const organizationId = (trigger as unknown as { workflow: { organizationId: string } }).workflow.organizationId;

    return await workflowExecutionService.start({
      workflowId,
      organizationId,
      triggerType: 'WEBHOOK',
      triggerPayload: payload,
    });
  },
};
