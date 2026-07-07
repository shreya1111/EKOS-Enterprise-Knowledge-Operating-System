import { Router } from 'express';
import { authController } from '@/controllers/authController';
import { validate } from '@/middlewares/validate';
import { registerSchema, loginSchema } from '@/validations/authValidations';
import { authenticate } from '@/middlewares/auth';

const router = Router();

router.post('/register', validate(registerSchema), authController.register);
router.post('/login', validate(loginSchema), authController.login);
router.post('/logout', authController.logout);
router.post('/refresh', authController.refreshToken);
router.get('/me', authenticate, authController.getMe);

export default router;
