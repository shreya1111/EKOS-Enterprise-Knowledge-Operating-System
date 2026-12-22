import { Router } from 'express';
import { analyticsController } from '@/controllers/analyticsController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requirePermission } from '@/middlewares/permission';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);
router.use(requirePermission('analytics:view'));

router.get('/', analyticsController.getSummary);
router.get('/workflows', analyticsController.getWorkflowStats);
router.get('/tasks', analyticsController.getTaskStats);
router.get('/approvals', analyticsController.getApprovalStats);
router.get('/ai-usage', analyticsController.getAiUsageStats);
router.get('/users', analyticsController.getUserActivityStats);
router.get('/organization', analyticsController.getOrganizationActivityStats);

export default router;
