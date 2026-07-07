import { Router } from 'express';
import { permissionController } from '@/controllers/permissionController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';

const router = Router();

router.use(authenticate);

router.get('/', permissionController.getAll);
router.get('/me', requireOrganization, permissionController.getUserPermissions);

export default router;
