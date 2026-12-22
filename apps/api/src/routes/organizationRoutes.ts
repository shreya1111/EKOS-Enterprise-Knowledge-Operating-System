import { Router } from 'express';
import { organizationController } from '@/controllers/organizationController';
import { authenticate } from '@/middlewares/auth';
import { requireOrganization } from '@/middlewares/organization';
import { requireRole } from '@/middlewares/role';
import { validate } from '@/middlewares/validate';
import {
  createOrganizationSchema,
  updateOrganizationSchema,
  inviteUserSchema,
} from '@/validations/organizationValidations';

const router = Router();

router.use(authenticate);

router.post('/', validate(createOrganizationSchema), organizationController.create);
router.get('/', organizationController.getUserOrganizations);
// Authorize the resource named by the URL, including reads.
router.use('/:id', (req, res, next) => {
  const supplied = req.headers['x-organization-id'];
  if (supplied && supplied !== req.params.id) {
    res.sendStatus(403);
    return;
  }
  req.headers['x-organization-id'] = req.params.id;
  return requireOrganization(req, res, next);
});
router.get('/:id', organizationController.getById);

router.put(
  '/:id',
  requireRole('owner', 'admin'),
  validate(updateOrganizationSchema),
  organizationController.update
);
router.delete('/:id', requireRole('owner'), organizationController.delete);

router.post(
  '/:id/invite',
  requireRole('owner', 'admin', 'manager'),
  validate(inviteUserSchema),
  organizationController.inviteUser
);
router.post(
  '/:id/remove',
  requireRole('owner', 'admin'),
  organizationController.removeUser
);

export default router;