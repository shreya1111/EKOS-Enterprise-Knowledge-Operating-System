import { Router } from 'express';
import authRoutes from './authRoutes';
import userRoutes from './userRoutes';
import organizationRoutes from './organizationRoutes';
import teamRoutes from './teamRoutes';
import roleRoutes from './roleRoutes';
import permissionRoutes from './permissionRoutes';

const router = Router();

router.use('/auth', authRoutes);
router.use('/users', userRoutes);
router.use('/organizations', organizationRoutes);
router.use('/teams', teamRoutes);
router.use('/roles', roleRoutes);
router.use('/permissions', permissionRoutes);

export { router as routes };
