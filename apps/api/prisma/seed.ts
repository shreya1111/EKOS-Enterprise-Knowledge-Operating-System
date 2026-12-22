import { PrismaClient } from '@prisma/client';
import bcrypt from 'bcrypt';

const prisma = new PrismaClient();

async function main() {
  console.log('Starting database seed...');

  // Create system roles - find or create
  let ownerRole = await prisma.role.findFirst({
    where: { slug: 'owner', organizationId: null },
  });
  if (!ownerRole) {
    ownerRole = await prisma.role.create({
      data: {
        name: 'Owner',
        slug: 'owner',
        description: 'Full access to all organization resources',
        isSystem: true,
      },
    });
  }

  let adminRole = await prisma.role.findFirst({
    where: { slug: 'admin', organizationId: null },
  });
  if (!adminRole) {
    adminRole = await prisma.role.create({
      data: {
        name: 'Admin',
        slug: 'admin',
        description: 'Administrative access to organization resources',
        isSystem: true,
      },
    });
  }

  let managerRole = await prisma.role.findFirst({
    where: { slug: 'manager', organizationId: null },
  });
  if (!managerRole) {
    managerRole = await prisma.role.create({
      data: {
        name: 'Manager',
        slug: 'manager',
        description: 'Manage teams and members',
        isSystem: true,
      },
    });
  }

  let employeeRole = await prisma.role.findFirst({
    where: { slug: 'employee', organizationId: null },
  });
  if (!employeeRole) {
    employeeRole = await prisma.role.create({
      data: {
        name: 'Employee',
        slug: 'employee',
        description: 'Standard employee access',
        isSystem: true,
      },
    });
  }

  let viewerRole = await prisma.role.findFirst({
    where: { slug: 'viewer', organizationId: null },
  });
  if (!viewerRole) {
    viewerRole = await prisma.role.create({
      data: {
        name: 'Viewer',
        slug: 'viewer',
        description: 'Read-only access',
        isSystem: true,
      },
    });
  }

  console.log('✅ Created system roles');

  // Create permissions
  const permissions = [
    // Organization permissions
    { name: 'View Organization', slug: 'organization:view', resource: 'organization', action: 'view' },
    { name: 'Create Organization', slug: 'organization:create', resource: 'organization', action: 'create' },
    { name: 'Update Organization', slug: 'organization:update', resource: 'organization', action: 'update' },
    { name: 'Delete Organization', slug: 'organization:delete', resource: 'organization', action: 'delete' },
    // User permissions
    { name: 'View Users', slug: 'user:view', resource: 'user', action: 'view' },
    { name: 'Invite Users', slug: 'user:invite', resource: 'user', action: 'invite' },
    { name: 'Update Users', slug: 'user:update', resource: 'user', action: 'update' },
    { name: 'Remove Users', slug: 'user:remove', resource: 'user', action: 'remove' },
    // Team permissions
    { name: 'View Teams', slug: 'team:view', resource: 'team', action: 'view' },
    { name: 'Create Teams', slug: 'team:create', resource: 'team', action: 'create' },
    { name: 'Update Teams', slug: 'team:update', resource: 'team', action: 'update' },
    { name: 'Delete Teams', slug: 'team:delete', resource: 'team', action: 'delete' },
    // Phase 5: Workflow Automation & Enterprise Analytics permissions
    { name: 'View Workflows', slug: 'workflow:view', resource: 'workflow', action: 'view' },
    { name: 'Create Workflows', slug: 'workflow:create', resource: 'workflow', action: 'create' },
    { name: 'Update Workflows', slug: 'workflow:update', resource: 'workflow', action: 'update' },
    { name: 'Delete Workflows', slug: 'workflow:delete', resource: 'workflow', action: 'delete' },
    { name: 'Execute Workflows', slug: 'workflow:execute', resource: 'workflow', action: 'execute' },
    { name: 'View Approvals', slug: 'approval:view', resource: 'approval', action: 'view' },
    { name: 'Create Approvals', slug: 'approval:create', resource: 'approval', action: 'create' },
    { name: 'Decide Approvals', slug: 'approval:decide', resource: 'approval', action: 'decide' },
    { name: 'View Analytics', slug: 'analytics:view', resource: 'analytics', action: 'view' },
    { name: 'View Reports', slug: 'report:view', resource: 'report', action: 'view' },
    { name: 'Generate Reports', slug: 'report:generate', resource: 'report', action: 'generate' },
    { name: 'Send Notifications', slug: 'notification:send', resource: 'notification', action: 'send' },
    { name: 'Manage Notification Templates', slug: 'notification:manage_templates', resource: 'notification', action: 'manage_templates' },
  ];

  const createdPermissions = [];
  for (const permission of permissions) {
    const p = await prisma.permission.upsert({
      where: { slug: permission.slug },
      update: {},
      create: permission,
    });
    createdPermissions.push(p);
  }

  console.log('✅ Created permissions');

  // Assign permissions to roles
  const rolePermissions = {
    owner: createdPermissions.map((p) => p.id),
    admin: createdPermissions
      .filter((p) => !p.slug.includes('delete') && p.slug !== 'organization:create')
      .map((p) => p.id),
    manager: createdPermissions
      .filter((p) => p.resource === 'team' || p.resource === 'user' && p.action === 'view')
      .map((p) => p.id),
    employee: createdPermissions.filter((p) => p.action === 'view').map((p) => p.id),
    viewer: createdPermissions.filter((p) => p.action === 'view').map((p) => p.id),
  };

  for (const [roleSlug, permissionIds] of Object.entries(rolePermissions)) {
    const role = [ownerRole, adminRole, managerRole, employeeRole, viewerRole].find(
      (r) => r.slug === roleSlug
    );
    if (role) {
      for (const permissionId of permissionIds) {
        await prisma.rolePermission.upsert({
          where: {
            roleId_permissionId: {
              roleId: role.id,
              permissionId,
            },
          },
          update: {},
          create: {
            roleId: role.id,
            permissionId,
          },
        });
      }
    }
  }

  console.log('✅ Assigned permissions to roles');

  if (process.argv.includes('--roles-only')) return;
  // Create sample users and organization
  const password = process.env.SEED_PASSWORD;
  if (!password || password.length < 16 || process.env.NODE_ENV === 'production') throw new Error('Development only: set SEED_PASSWORD (16+ characters)');
  const hashedPassword = await bcrypt.hash(password, 12);

  let user1 = await prisma.user.findUnique({ where: { email: 'admin@ekos.com' } });
  if (!user1) {
    user1 = await prisma.user.create({
      data: {
        email: 'admin@ekos.com',
        password: hashedPassword,
        firstName: 'Admin',
        lastName: 'User',
        isEmailVerified: true,
      },
    });
  }

  let user2 = await prisma.user.findUnique({ where: { email: 'john.doe@ekos.com' } });
  if (!user2) {
    user2 = await prisma.user.create({
      data: {
        email: 'john.doe@ekos.com',
        password: hashedPassword,
        firstName: 'John',
        lastName: 'Doe',
        isEmailVerified: true,
      },
    });
  }

  console.log('✅ Created sample users');

  // Create sample organization
  let organization = await prisma.organization.findUnique({ where: { slug: 'ekos-corp' } });
  if (!organization) {
    organization = await prisma.organization.create({
      data: {
        name: 'EKOS Corp',
        slug: 'ekos-corp',
        description: 'Enterprise Knowledge Operating System Corporation',
        createdById: user1.id,
      },
    });
  }

  // Add users to organization
  const existingUserOrg1 = await prisma.userOrganization.findUnique({
    where: { userId_organizationId: { userId: user1.id, organizationId: organization.id } },
  });
  if (!existingUserOrg1) {
    await prisma.userOrganization.create({
      data: {
        userId: user1.id,
        organizationId: organization.id,
        roleId: ownerRole.id,
      },
    });
  }

  const existingUserOrg2 = await prisma.userOrganization.findUnique({
    where: { userId_organizationId: { userId: user2.id, organizationId: organization.id } },
  });
  if (!existingUserOrg2) {
    await prisma.userOrganization.create({
      data: {
        userId: user2.id,
        organizationId: organization.id,
        roleId: employeeRole.id,
      },
    });
  }

  console.log('✅ Created sample organization and memberships');

  // Create sample teams
  let team1 = await prisma.team.findFirst({
    where: { name: 'Engineering', organizationId: organization.id },
  });
  if (!team1) {
    team1 = await prisma.team.create({
      data: {
        name: 'Engineering',
        description: 'Engineering team',
        organizationId: organization.id,
      },
    });
  }

  let team2 = await prisma.team.findFirst({
    where: { name: 'Product', organizationId: organization.id },
  });
  if (!team2) {
    team2 = await prisma.team.create({
      data: {
        name: 'Product',
        description: 'Product team',
        organizationId: organization.id,
      },
    });
  }

  // Add team members
  const existingTeamMember1 = await prisma.teamMember.findUnique({
    where: { teamId_userId: { teamId: team1.id, userId: user1.id } },
  });
  if (!existingTeamMember1) {
    await prisma.teamMember.create({
      data: {
        teamId: team1.id,
        userId: user1.id,
        roleId: managerRole.id,
      },
    });
  }

  const existingTeamMember2 = await prisma.teamMember.findUnique({
    where: { teamId_userId: { teamId: team1.id, userId: user2.id } },
  });
  if (!existingTeamMember2) {
    await prisma.teamMember.create({
      data: {
        teamId: team1.id,
        userId: user2.id,
        roleId: employeeRole.id,
      },
    });
  }

  console.log('✅ Created sample teams and members');

  console.log('\n🎉 Seed completed successfully!\n');
  console.log('Sample credentials:');
  console.log('Email: admin@ekos.com');

}

main()
  .catch((e) => {
    console.error('❌ Error seeding database:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
