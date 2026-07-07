import { Router } from 'express';
import { teamController } from '@/controllers/teamController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requireRole } from '@/middlewares/role';
import { validate } from '@/middlewares/validate';
import {
  createTeamSchema,
  updateTeamSchema,
  addTeamMemberSchema,
  removeTeamMemberSchema,
} from '@/validations/teamValidations';

const router = Router();

router.use(authenticate);
router.use(requireOrganization);

router.post('/', requireRole('owner', 'admin', 'manager'), validate(createTeamSchema), teamController.create);
router.get('/', teamController.getAll);
router.get('/:id', teamController.getById);
router.put(
  '/:id',
  requireRole('owner', 'admin', 'manager'),
  validate(updateTeamSchema),
  teamController.update
);
router.delete('/:id', requireRole('owner', 'admin', 'manager'), teamController.delete);
router.post(
  '/:id/members',
  requireRole('owner', 'admin', 'manager'),
  validate(addTeamMemberSchema),
  teamController.addMember
);
router.delete(
  '/:id/members',
  requireRole('owner', 'admin', 'manager'),
  validate(removeTeamMemberSchema),
  teamController.removeMember
);
router.get('/:id/members', teamController.getMembers);

export default router;
