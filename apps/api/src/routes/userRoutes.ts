import { Router } from 'express';
import { authenticate } from '@/middlewares/auth';
import { authController } from '@/controllers/authController';

const router = Router();

router.use(authenticate);

router.get('/me', authController.getMe);

export default router;
