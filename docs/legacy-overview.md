> Historical development notes. Use the root deployment guide for current settings.

# Enterprise Knowledge Operating System (EKOS)

A production-grade, enterprise-scale monorepo featuring authentication, multi-tenancy, role-based access control, and clean architecture principles.

## 🏗️ Architecture

This project follows Clean Architecture and implements enterprise best practices:

- **Monorepo Structure**: Organized workspace with apps and shared packages
- **Multi-Tenancy**: Complete data isolation per organization
- **RBAC**: Comprehensive role-based access control system
- **Authentication**: JWT with refresh token rotation
- **Clean Architecture**: Separation of concerns (Routes → Controllers → Services → Repositories)

## 🚀 Tech Stack

### Backend
- Node.js + Express
- TypeScript
- Prisma ORM + PostgreSQL
- Redis (session management)
- JWT Authentication
- Winston (logging)
- Zod (validation)

### Frontend
- React 18
- TypeScript
- Vite
- TailwindCSS
- React Router
- TanStack Query
- Zustand (state management)
- React Hook Form + Zod

### DevOps
- Docker + Docker Compose
- Turborepo (monorepo management)
- ESLint + Prettier

## 📁 Project Structure

```
enterprise-knowledge-os/
├── apps/
│   ├── api/                    # Backend API
│   │   ├── src/
│   │   │   ├── config/        # Database, Redis config
│   │   │   ├── controllers/   # Request handlers
│   │   │   ├── services/      # Business logic
│   │   │   ├── repositories/  # Data access layer
│   │   │   ├── routes/        # API routes
│   │   │   ├── middlewares/   # Auth, validation, error handling
│   │   │   ├── utils/         # Utilities
│   │   │   └── validations/   # Zod schemas
│   │   ├── prisma/
│   │   │   ├── schema.prisma  # Database schema
│   │   │   └── seed.ts        # Seed data
│   │   └── package.json
│   └── web/                    # Frontend application
│       ├── src/
│       │   ├── components/    # React components
│       │   ├── pages/         # Page components
│       │   ├── stores/        # Zustand stores
│       │   ├── hooks/         # Custom hooks
│       │   └── lib/           # API client
│       └── package.json
├── packages/
│   ├── ui/                     # Shared UI components
│   ├── types/                  # Shared TypeScript types
│   ├── shared/                 # Shared utilities
│   └── config/                 # Shared configuration
├── docker/
│   ├── Dockerfile.api
│   └── Dockerfile.web
├── docker-compose.yml
├── turbo.json
└── package.json
```

## 🗄️ Database Schema

### Core Models
- **User**: User accounts with authentication
- **Organization**: Multi-tenant organizations
- **Team**: Teams within organizations
- **Role**: System and custom roles
- **Permission**: Granular permissions
- **UserOrganization**: User-organization memberships
- **TeamMember**: Team memberships
- **Session**: JWT refresh tokens
- **AuditLog**: Comprehensive audit trail

### Default Roles
- **Owner**: Full organization access
- **Admin**: Administrative access
- **Manager**: Team and member management
- **Employee**: Standard access
- **Viewer**: Read-only access

## 🚀 Getting Started

### Prerequisites
- Node.js 18+
- Docker & Docker Compose
- npm 9+

### Installation

1. **Clone the repository**
```bash
cd "d:\claude testing\Enterprise Knowledge Operating System (EKOS)"
```

2. **Install dependencies**
```bash
npm install
```

3. **Setup environment variables**
```bash
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env
```

4. **Start infrastructure (PostgreSQL + Redis)**
```bash
npm run docker:up
```

5. **Run database migrations**
```bash
npm run db:migrate
```

6. **Seed the database**
```bash
npm run db:seed
```

7. **Start development servers**
```bash
npm run dev
```

The application will be available at:
- Frontend: http://localhost:3000
- Backend API: http://localhost:4000
- API Health: http://localhost:4000/health

### Default Credentials
```
Email: admin@ekos.com
Password: <set-locally>
```

## 📡 API Endpoints

### Authentication
- `POST /api/auth/register` - Register new user
- `POST /api/auth/login` - Login
- `POST /api/auth/logout` - Logout
- `POST /api/auth/refresh` - Refresh access token
- `GET /api/auth/me` - Get current user

### Users
- `GET /api/users/me` - Get current user profile

### Organizations
- `POST /api/organizations` - Create organization
- `GET /api/organizations` - Get user's organizations
- `GET /api/organizations/:id` - Get organization details
- `PUT /api/organizations/:id` - Update organization
- `DELETE /api/organizations/:id` - Delete organization
- `POST /api/organizations/:id/invite` - Invite user
- `POST /api/organizations/:id/remove` - Remove user

### Teams
- `POST /api/teams` - Create team
- `GET /api/teams` - Get organization teams
- `GET /api/teams/:id` - Get team details
- `PUT /api/teams/:id` - Update team
- `DELETE /api/teams/:id` - Delete team
- `POST /api/teams/:id/members` - Add member
- `DELETE /api/teams/:id/members` - Remove member
- `GET /api/teams/:id/members` - Get team members

### Roles & Permissions
- `GET /api/roles` - Get roles
- `GET /api/roles/:id` - Get role details
- `GET /api/permissions` - Get all permissions
- `GET /api/permissions/me` - Get user permissions

## 🔒 Security Features

- JWT access tokens (15 min expiry)
- HTTP-only refresh tokens (7 day expiry)
- Token rotation on refresh
- Password hashing with bcrypt
- Rate limiting
- CORS protection
- Helmet security headers
- Input validation with Zod
- SQL injection protection (Prisma)
- XSS protection

## 🧪 Testing

```bash
# Run tests
npm run test

# Run tests in watch mode
npm run test:watch
```

## 🏗️ Building for Production

```bash
# Build all apps
npm run build

# Build with Docker
npm run docker:build

# Start production containers
docker-compose -f docker-compose.prod.yml up -d
```

## 📝 Environment Variables

### API (.env)
```env
NODE_ENV=development
PORT=4000
DATABASE_URL=postgresql://ekos:<set-locally>@localhost:5432/ekos
REDIS_URL=redis://localhost:6379
JWT_SECRET=<set-locally>
JWT_REFRESH_SECRET=<set-locally>
JWT_EXPIRY=15m
JWT_REFRESH_EXPIRY=7d
CORS_ORIGIN=http://localhost:3000
```

### Web (.env)
```env
VITE_API_URL=http://localhost:4000/api
```

## 🎯 Phase 1 Features (Completed)

✅ Monorepo architecture with Turborepo
✅ PostgreSQL database with Prisma ORM
✅ Redis for caching and sessions
✅ JWT authentication with refresh tokens
✅ Multi-tenancy support
✅ Role-based access control (RBAC)
✅ Permission system
✅ Organization management
✅ Team management
✅ User management
✅ Audit logging
✅ Clean architecture (Routes → Controllers → Services → Repositories)
✅ Input validation with Zod
✅ Error handling middleware
✅ Request logging
✅ Rate limiting
✅ Security headers
✅ Docker containerization
✅ Database seeding
✅ React frontend with TypeScript
✅ Tailwind CSS styling
✅ State management (Zustand)
✅ Server state management (TanStack Query)
✅ Form validation (React Hook Form + Zod)
✅ Responsive design
✅ Authentication UI
✅ Protected routes
✅ Organization switcher
✅ Landing page
✅ Dashboard

## 🚦 Next Steps (Phase 2)

- [ ] Document management
- [ ] File upload/download
- [ ] Search functionality
- [ ] Activity feed
- [ ] Notifications
- [ ] Email service integration
- [ ] Advanced team management UI
- [ ] User profile management
- [ ] Organization settings
- [ ] API documentation (Swagger)

## 📚 Additional Resources

- [Prisma Documentation](https://www.prisma.io/docs)
- [Express.js Best Practices](https://expressjs.com/en/advanced/best-practice-performance.html)
- [React Documentation](https://react.dev)
- [TanStack Query](https://tanstack.com/query/latest)

## 📄 License

MIT License - feel free to use this project for learning or as a foundation for your own applications.

## 🤝 Contributing

This is a demonstration project showcasing enterprise architecture patterns. Feel free to fork and adapt for your needs.

---

Built with ❤️ using modern enterprise development practices
