import { Router } from 'express';
import { workflowController } from '@/controllers/workflowController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requirePermission } from '@/middlewares/permission';
import { validate } from '@/middlewares/validate';
import {
  createWorkflowSchema,
  updateWorkflowSchema,
  publishWorkflowSchema,
  rollbackWorkflowSchema,
  executeWorkflowSchema,
  addTriggerSchema,
} from '@/validations/workflowValidations';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);

router.post('/', requirePermission('workflow:create'), validate(createWorkflowSchema), workflowController.create);
router.get('/', requirePermission('workflow:view'), workflowController.getAll);
router.get('/:id', requirePermission('workflow:view'), workflowController.getById);
router.put('/:id', requirePermission('workflow:update'), validate(updateWorkflowSchema), workflowController.update);
router.delete('/:id', requirePermission('workflow:delete'), workflowController.delete);

router.post(
  '/:id/publish',
  requirePermission('workflow:update'),
  validate(publishWorkflowSchema),
  workflowController.publish
);
router.post(
  '/:id/rollback',
  requirePermission('workflow:update'),
  validate(rollbackWorkflowSchema),
  workflowController.rollback
);
router.get('/:id/versions', requirePermission('workflow:view'), workflowController.listVersions);
router.post('/:id/archive', requirePermission('workflow:update'), workflowController.archive);

router.post(
  '/:id/execute',
  requirePermission('workflow:execute'),
  validate(executeWorkflowSchema),
  workflowController.execute
);

router.post(
  '/:id/triggers',
  requirePermission('workflow:update'),
  validate(addTriggerSchema),
  workflowController.addTrigger
);
router.get('/:id/triggers', requirePermission('workflow:view'), workflowController.listTriggers);
router.delete('/triggers/:triggerId', requirePermission('workflow:update'), workflowController.removeTrigger);

export default router;
