import { Router } from 'express';
import authRoutes from './authRoutes';
import userRoutes from './userRoutes';
import organizationRoutes from './organizationRoutes';
import teamRoutes from './teamRoutes';
import roleRoutes from './roleRoutes';
import permissionRoutes from './permissionRoutes';
// Phase 5: Workflow Automation & Enterprise Analytics
import workflowRoutes from './workflowRoutes';
import executionRoutes from './executionRoutes';
import approvalRoutes from './approvalRoutes';
import notificationRoutes from './notificationRoutes';
import analyticsRoutes from './analyticsRoutes';
import reportRoutes from './reportRoutes';
import webhookTriggerRoutes from './webhookTriggerRoutes';
import eventRoutes from './eventRoutes';

const router = Router();

router.use('/auth', authRoutes);
router.use('/users', userRoutes);
router.use('/organizations', organizationRoutes);
router.use('/teams', teamRoutes);
router.use('/roles', roleRoutes);
router.use('/permissions', permissionRoutes);
// Phase 5
router.use('/workflows', workflowRoutes);
router.use('/executions', executionRoutes);
router.use('/approvals', approvalRoutes);
router.use('/notifications', notificationRoutes);
router.use('/analytics', analyticsRoutes);
router.use('/reports', reportRoutes);
router.use('/webhooks/workflows', webhookTriggerRoutes);
router.use('/events', eventRoutes);

export { router as routes };