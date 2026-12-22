import { TriggerType } from '@prisma/client';
import { workflowTriggerRepository } from '@/repositories/workflowTriggerRepository';
import { workflowExecutionService } from '@/services/workflowExecutionService';
import { logger } from '@/utils/logger';

/**
 * Dispatches an event (e.g. "a document was uploaded in apps/ai") to every
 * PUBLISHED workflow with a matching, active trigger of that type within
 * the SAME organization as the event.
 *
 * This module does not itself detect these events -- Phase 5 does not
 * modify Phase 1-4 code to emit them. It is invoked either:
 *   (a) by the DOCUMENT_UPLOADED/DOCUMENT_UPDATED/CHAT_COMPLETED/
 *       SEARCH_EXECUTED event webhook route (see routes/eventWebhookRoutes.ts),
 *       which apps/ai (or an operator) can optionally POST to after those
 *       phases complete their own work, or
 *   (b) directly from a test/integration harness.
 * This keeps the dependency direction one-way: Phase 5 depends on Phase
 * 3/4's HTTP APIs; Phase 3/4 are never modified to depend on Phase 5.
 */
export const eventTriggerDispatcher = {
  async dispatch(
    type: TriggerType,
    organizationId: string,
    payload: Record<string, unknown>,
    triggeredById?: string
  ): Promise<{ dispatchedTo: number }> {
    const triggers = await workflowTriggerRepository.findActiveByType(type);
    const orgTriggers = triggers.filter(
      (t) => (t as unknown as { workflow: { organizationId: string } }).workflow.organizationId === organizationId
    );

    for (const trigger of orgTriggers) {
      const workflowId = (trigger as unknown as { workflowId: string }).workflowId;
      try {
        await workflowExecutionService.start({
          workflowId,
          organizationId,
          triggerType: type,
          triggerPayload: payload,
          triggeredById,
        });
      } catch (error) {
        logger.error('Failed to dispatch event trigger to workflow', {
          workflowId,
          triggerType: type,
          error: (error as Error).message,
        });
      }
    }

    return { dispatchedTo: orgTriggers.length };
  },
};
