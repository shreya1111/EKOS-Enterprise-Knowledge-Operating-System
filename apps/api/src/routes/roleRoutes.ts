import { Router } from 'express';
import { roleController } from '@/controllers/roleController';
import { authenticate } from '@/middlewares/auth';

const router = Router();

router.use(authenticate);

router.get('/', roleController.getAll);
router.get('/:id', roleController.getById);

export default router;
