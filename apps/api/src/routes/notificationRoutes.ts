import { Router } from 'express';
import { notificationController } from '@/controllers/notificationController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requirePermission } from '@/middlewares/permission';
import { validate } from '@/middlewares/validate';
import { createNotificationTemplateSchema, sendNotificationSchema } from '@/validations/notificationValidations';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);

router.get('/', notificationController.getMine);
router.patch('/:id/read', notificationController.markRead);
router.post('/', requirePermission('notification:send'), validate(sendNotificationSchema), notificationController.send);

router.post(
  '/templates',
  requirePermission('notification:manage_templates'),
  validate(createNotificationTemplateSchema),
  notificationController.createTemplate
);
router.get('/templates', notificationController.listTemplates);

export default router;
