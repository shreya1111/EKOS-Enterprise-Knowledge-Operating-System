import { Router } from 'express';
import { approvalController } from '@/controllers/approvalController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requirePermission } from '@/middlewares/permission';
import { validate } from '@/middlewares/validate';
import { createApprovalSchema, decideApprovalStepSchema } from '@/validations/approvalValidations';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);

// NOTE: '/my-pending' must be registered before '/:id' so it is not
// swallowed by the generic id param route (same ordering concern as
// documented in apps/ai/api/main.py for search vs documents routes).
router.get('/my-pending', approvalController.getMyPending);

router.post('/', requirePermission('approval:create'), validate(createApprovalSchema), approvalController.create);
router.get('/', requirePermission('approval:view'), approvalController.getAll);
router.get('/:id', requirePermission('approval:view'), approvalController.getById);
router.post(
  '/steps/:stepId/decide',
  requirePermission('approval:decide'),
  validate(decideApprovalStepSchema),
  approvalController.decide
);

export default router;
