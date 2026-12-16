import { Router } from 'express';
import { executionController } from '@/controllers/executionController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requirePermission } from '@/middlewares/permission';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);

router.get('/', requirePermission('workflow:view'), executionController.getAll);
router.get('/queue/stats', requirePermission('workflow:view'), executionController.getQueueStats);
router.get('/queue/failed', requirePermission('workflow:view'), executionController.getFailedJobs);
router.post('/queue/failed/:jobId/retry', requirePermission('workflow:update'), executionController.retryFailedJob);
router.get('/:id', requirePermission('workflow:view'), executionController.getById);
router.post('/:id/cancel', requirePermission('workflow:execute'), executionController.cancel);

export default router;
