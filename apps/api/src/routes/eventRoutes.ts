import { Router, Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { validate } from '@/middlewares/validate';
import { dispatchEventSchema } from '@/validations/eventValidations';
import { eventTriggerDispatcher } from '@/workflow/automation/triggers/eventTriggerDispatcher';
import { ForbiddenError } from '@/utils/errors';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);

/**
 * Dispatches a Phase 3/4 domain event (document uploaded/updated, chat
 * completed, search executed) to any workflow with a matching active
 * trigger. This is Phase 5's event-based trigger ingestion point --
 * intentionally requires the SAME auth as any other apps/api route (Bearer
 * JWT + x-organization-id) since it's called authenticated, either by an
 * operator/integration or by apps/ai's own backend (which already validates
 * JWTs against the same secret, so it can forward the caller's token here
 * after completing a Phase 3/4 action).
 */
router.post('/dispatch', validate(dispatchEventSchema), async (req: AuthRequest, res: Response, next: NextFunction) => {
  try {
    const organizationId = req.user?.organizationId;
    if (!organizationId) throw new ForbiddenError('Organization required');

    const { type, payload } = req.body;
    const result = await eventTriggerDispatcher.dispatch(type, organizationId, payload, req.user?.userId);

    res.status(202).json({ success: true, message: 'Event dispatched to matching workflow triggers', data: result });
  } catch (error) {
    next(error);
  }
});

export default router;
