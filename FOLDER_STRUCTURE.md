# Complete Folder Structure

This document provides a complete visual map of the project structure.

```
enterprise-knowledge-os/
│
├── 📄 Root Configuration Files
│   ├── package.json                    # Monorepo package configuration
│   ├── turbo.json                      # Turborepo configuration
│   ├── .gitignore                      # Git ignore rules
│   ├── .prettierrc                     # Prettier formatting rules
│   ├── .eslintrc.json                  # ESLint linting rules
│   ├── .editorconfig                   # Editor configuration
│   ├── .nvmrc                          # Node version specification
│   ├── docker-compose.yml              # Docker services configuration
│   └── LICENSE                         # MIT License
│
├── 📚 Documentation Files
│   ├── README.md                       # Project overview ⭐ START HERE
│   ├── START_HERE.md                   # Quick start guide
│   ├── SETUP_GUIDE.md                  # Detailed setup instructions
│   ├── API_DOCUMENTATION.md            # Complete API reference
│   ├── PROJECT_SUMMARY.md              # Implementation summary
│   ├── DEPLOYMENT.md                   # Production deployment guide
│   ├── CONTRIBUTING.md                 # Contribution guidelines
│   ├── CHANGELOG.md                    # Version history
│   ├── ARCHITECTURE.md                 # Architecture decisions
│   ├── CODING_RULES.md                 # Code standards
│   ├── PROJECT_CONTEXT.md              # Project context
│   ├── ROADMAP.md                      # Future plans
│   ├── FINAL_CHECKLIST.md              # Completion checklist
│   └── FOLDER_STRUCTURE.md             # This file
│
├── 📱 apps/
│   │
│   ├── 🔧 api/                         # Backend API Application
│   │   ├── src/
│   │   │   ├── config/
│   │   │   │   ├── database.ts        # Prisma database configuration
│   │   │   │   └── redis.ts           # Redis client configuration
│   │   │   │
│   │   │   ├── controllers/           # HTTP request handlers
│   │   │   │   ├── authController.ts
│   │   │   │   ├── organizationController.ts
│   │   │   │   ├── teamController.ts
│   │   │   │   ├── roleController.ts
│   │   │   │   └── permissionController.ts
│   │   │   │
│   │   │   ├── services/              # Business logic layer
│   │   │   │   ├── authService.ts
│   │   │   │   ├── userService.ts
│   │   │   │   ├── organizationService.ts
│   │   │   │   ├── teamService.ts
│   │   │   │   ├── roleService.ts
│   │   │   │   └── permissionService.ts
│   │   │   │
│   │   │   ├── repositories/          # Data access layer
│   │   │   │   ├── userRepository.ts
│   │   │   │   ├── organizationRepository.ts
│   │   │   │   ├── teamRepository.ts
│   │   │   │   ├── roleRepository.ts
│   │   │   │   ├── permissionRepository.ts
│   │   │   │   ├── sessionRepository.ts
│   │   │   │   └── auditLogRepository.ts
│   │   │   │
│   │   │   ├── routes/                # API route definitions
│   │   │   │   ├── index.ts          # Main router
│   │   │   │   ├── authRoutes.ts
│   │   │   │   ├── userRoutes.ts
│   │   │   │   ├── organizationRoutes.ts
│   │   │   │   ├── teamRoutes.ts
│   │   │   │   ├── roleRoutes.ts
│   │   │   │   └── permissionRoutes.ts
│   │   │   │
│   │   │   ├── middlewares/           # Express middleware
│   │   │   │   ├── auth.ts           # JWT authentication
│   │   │   │   ├── role.ts           # Role checking
│   │   │   │   ├── permission.ts     # Permission checking
│   │   │   │   ├── organization.ts   # Organization context
│   │   │   │   ├── validate.ts       # Request validation
│   │   │   │   ├── errorHandler.ts   # Global error handler
│   │   │   │   ├── requestLogger.ts  # Request logging
│   │   │   │   └── rateLimiter.ts    # Rate limiting
│   │   │   │
│   │   │   ├── utils/                # Utility functions
│   │   │   │   ├── errors.ts        # Custom error classes
│   │   │   │   ├── jwt.ts           # JWT utilities
│   │   │   │   ├── hash.ts          # Password hashing
│   │   │   │   ├── logger.ts        # Winston logger
│   │   │   │   └── slug.ts          # Slug generation
│   │   │   │
│   │   │   ├── validations/          # Zod validation schemas
│   │   │   │   ├── authValidations.ts
│   │   │   │   ├── organizationValidations.ts
│   │   │   │   └── teamValidations.ts
│   │   │   │
│   │   │   ├── types/                # TypeScript definitions
│   │   │   │   └── express.d.ts     # Express type extensions
│   │   │   │
│   │   │   ├── index.ts              # Application entry point
│   │   │   └── server.ts             # Express app setup
│   │   │
│   │   ├── prisma/
│   │   │   ├── schema.prisma         # Database schema definition
│   │   │   ├── seed.ts               # Database seed script
│   │   │   └── migrations/           # Database migrations (auto-generated)
│   │   │
│   │   ├── logs/                     # Application logs (auto-generated)
│   │   │   ├── error.log
│   │   │   └── combined.log
│   │   │
│   │   ├── .env.example              # Environment variables template
│   │   ├── .eslintrc.json            # ESLint configuration
│   │   ├── package.json              # Dependencies and scripts
│   │   ├── tsconfig.json             # TypeScript configuration
│   │   └── vitest.config.ts          # Vitest test configuration
│   │
│   └── 🌐 web/                       # Frontend Web Application
│       ├── src/
│       │   ├── components/
│       │   │   ├── Layout/
│       │   │   │   ├── Layout.tsx   # Main layout wrapper
│       │   │   │   └── Header.tsx   # Application header
│       │   │   └── ProtectedRoute.tsx  # Route protection HOC
│       │   │
│       │   ├── pages/               # Page components
│       │   │   ├── Landing.tsx     # Landing/home page
│       │   │   ├── Login.tsx       # Login page
│       │   │   ├── Register.tsx    # Registration page
│       │   │   ├── Dashboard.tsx   # Main dashboard
│       │   │   ├── Forbidden.tsx   # 403 error page
│       │   │   └── NotFound.tsx    # 404 error page
│       │   │
│       │   ├── stores/             # Zustand state stores
│       │   │   ├── authStore.ts   # Authentication state
│       │   │   ├── organizationStore.ts  # Organization state
│       │   │   └── themeStore.ts  # Theme state
│       │   │
│       │   ├── hooks/              # Custom React hooks
│       │   │   └── useAuth.ts     # Authentication hook
│       │   │
│       │   ├── lib/                # Utilities and clients
│       │   │   └── api.ts         # Axios API client
│       │   │
│       │   ├── test/               # Test utilities
│       │   │   └── setup.ts       # Test setup
│       │   │
│       │   ├── App.tsx             # Main app component
│       │   ├── main.tsx            # Application entry point
│       │   └── index.css           # Global styles
│       │
│       ├── public/                 # Static assets
│       │
│       ├── .env.example            # Environment variables template
│       ├── .eslintrc.json          # ESLint configuration
│       ├── index.html              # HTML template
│       ├── package.json            # Dependencies and scripts
│       ├── postcss.config.js       # PostCSS configuration
│       ├── tailwind.config.js      # TailwindCSS configuration
│       ├── tsconfig.json           # TypeScript configuration
│       ├── tsconfig.node.json      # TypeScript config for Vite
│       ├── vite.config.ts          # Vite configuration
│       └── vitest.config.ts        # Vitest test configuration
│
├── 📦 packages/                    # Shared Packages
│   │
│   ├── ui/                         # Shared UI Components
│   │   ├── src/
│   │   │   ├── Button.tsx         # Button component
│   │   │   ├── Input.tsx          # Input component
│   │   │   ├── Card.tsx           # Card component
│   │   │   └── index.ts           # Package exports
│   │   ├── package.json
│   │   └── tsconfig.json
│   │
│   ├── types/                      # Shared TypeScript Types
│   │   ├── src/
│   │   │   └── index.ts           # Type definitions
│   │   ├── package.json
│   │   └── tsconfig.json
│   │
│   ├── shared/                     # Shared Utilities
│   │   ├── src/
│   │   │   └── index.ts           # Utility functions and constants
│   │   ├── package.json
│   │   └── tsconfig.json
│   │
│   └── config/                     # Shared Configuration
│       ├── src/
│       │   └── index.ts           # Configuration constants
│       ├── package.json
│       └── tsconfig.json
│
└── 🐳 docker/                      # Docker Configurations
    ├── Dockerfile.api              # API Docker image
    └── Dockerfile.web              # Web Docker image
```

---

## 📊 File Count by Category

### Backend API
- **Controllers**: 5 files
- **Services**: 6 files
- **Repositories**: 7 files
- **Routes**: 7 files
- **Middlewares**: 8 files
- **Utils**: 5 files
- **Validations**: 3 files
- **Config**: 4 files

### Frontend Web
- **Pages**: 7 files
- **Components**: 3 files
- **Stores**: 3 files
- **Hooks**: 1 file
- **Utilities**: 1 file

### Shared Packages
- **UI Components**: 4 files
- **Types**: 1 file
- **Shared Utils**: 1 file
- **Config**: 1 file

### Documentation
- **Documentation Files**: 14 files

### Configuration
- **Root Config**: 8 files
- **Package Configs**: 6 files
- **Docker Files**: 3 files

### **Total Files**: 110+ files

---

## 🗂️ Key Directories Explained

### `/apps/api/src/`
The backend API organized by Clean Architecture layers:
- **config/** - External service configurations
- **controllers/** - HTTP request handling
- **services/** - Business logic
- **repositories/** - Database access
- **routes/** - API endpoint definitions
- **middlewares/** - Request processing
- **utils/** - Helper functions
- **validations/** - Input validation schemas

### `/apps/web/src/`
The frontend React application:
- **components/** - Reusable React components
- **pages/** - Full page components
- **stores/** - Global state management
- **hooks/** - Custom React hooks
- **lib/** - Client utilities and APIs

### `/packages/`
Shared code across applications:
- **ui/** - Reusable UI components
- **types/** - Shared TypeScript types
- **shared/** - Common utilities
- **config/** - Configuration constants

### `/docker/`
Docker container definitions:
- **Dockerfile.api** - Backend container
- **Dockerfile.web** - Frontend container

---

## 🔍 Finding Files Quickly

### By Feature

**Authentication:**
- Backend: `apps/api/src/controllers/authController.ts`
- Frontend: `apps/web/src/pages/Login.tsx`, `apps/web/src/pages/Register.tsx`
- Store: `apps/web/src/stores/authStore.ts`

**Organizations:**
- Backend: `apps/api/src/controllers/organizationController.ts`
- Service: `apps/api/src/services/organizationService.ts`
- Repository: `apps/api/src/repositories/organizationRepository.ts`

**Teams:**
- Backend: `apps/api/src/controllers/teamController.ts`
- Service: `apps/api/src/services/teamService.ts`
- Repository: `apps/api/src/repositories/teamRepository.ts`

### By Concern

**Database:**
- Schema: `apps/api/prisma/schema.prisma`
- Seed: `apps/api/prisma/seed.ts`
- Config: `apps/api/src/config/database.ts`

**Security:**
- Auth Middleware: `apps/api/src/middlewares/auth.ts`
- Role Middleware: `apps/api/src/middlewares/role.ts`
- Permission Middleware: `apps/api/src/middlewares/permission.ts`
- JWT Utils: `apps/api/src/utils/jwt.ts`
- Hash Utils: `apps/api/src/utils/hash.ts`

**Validation:**
- Auth Validation: `apps/api/src/validations/authValidations.ts`
- Org Validation: `apps/api/src/validations/organizationValidations.ts`
- Team Validation: `apps/api/src/validations/teamValidations.ts`

---

## 📝 Important Entry Points

### Backend
- **Start**: `apps/api/src/index.ts`
- **Server Setup**: `apps/api/src/server.ts`
- **Routes**: `apps/api/src/routes/index.ts`

### Frontend
- **Start**: `apps/web/src/main.tsx`
- **App**: `apps/web/src/App.tsx`
- **API Client**: `apps/web/src/lib/api.ts`

### Database
- **Schema**: `apps/api/prisma/schema.prisma`
- **Seed**: `apps/api/prisma/seed.ts`

---

## 🎯 Where to Start

### New Developer
1. Start with `START_HERE.md`
2. Read `README.md`
3. Explore `apps/api/src/routes/index.ts` to see all endpoints
4. Check `apps/web/src/App.tsx` for page routing
5. Look at `apps/api/prisma/schema.prisma` for data model

### Frontend Developer
1. `apps/web/src/App.tsx` - Routing
2. `apps/web/src/pages/` - All pages
3. `apps/web/src/stores/` - State management
4. `packages/ui/src/` - Reusable components

### Backend Developer
1. `apps/api/src/routes/` - API endpoints
2. `apps/api/src/controllers/` - Request handlers
3. `apps/api/src/services/` - Business logic
4. `apps/api/prisma/schema.prisma` - Database schema

### DevOps
1. `docker-compose.yml` - Services setup
2. `docker/` - Container definitions
3. `DEPLOYMENT.md` - Deployment guide
4. Environment files - `.env.example` files

---

This structure follows industry best practices for monorepo organization,
clean architecture, and separation of concerns.
