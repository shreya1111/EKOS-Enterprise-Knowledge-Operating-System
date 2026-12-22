import { Router } from 'express';
import { reportController } from '@/controllers/reportController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requirePermission } from '@/middlewares/permission';
import { validate } from '@/middlewares/validate';
import { generateReportSchema } from '@/validations/reportValidations';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);

router.post(
  '/generate',
  requirePermission('report:generate'),
  validate(generateReportSchema),
  reportController.generate
);
router.get('/', requirePermission('report:view'), reportController.getAll);
router.get('/:id', requirePermission('report:view'), reportController.getById);
router.get('/:id/download', requirePermission('report:view'), reportController.download);

export default router;
