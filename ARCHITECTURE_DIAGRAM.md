# Architecture Diagram

Visual representation of the EKOS architecture.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLIENT BROWSER                           │
│                      http://localhost:3000                       │
└─────────────────────┬───────────────────────────────────────────┘
                      │
                      │ HTTP/HTTPS
                      │
┌─────────────────────▼───────────────────────────────────────────┐
│                      FRONTEND (React)                            │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Pages: Landing, Login, Register, Dashboard, etc.        │  │
│  └──────────────────┬───────────────────────────────────────┘  │
│  ┌──────────────────▼───────────────────────────────────────┐  │
│  │  State Management: Zustand (Auth, Org, Theme)            │  │
│  └──────────────────┬───────────────────────────────────────┘  │
│  ┌──────────────────▼───────────────────────────────────────┐  │
│  │  API Client: Axios with Auto Token Refresh               │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────┬───────────────────────────────────────────┘
                      │
                      │ REST API
                      │ JWT Bearer Token
                      │
┌─────────────────────▼───────────────────────────────────────────┐
│                   BACKEND API (Express)                          │
│                  http://localhost:4000                           │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Middleware Chain                                         │  │
│  │  ├─ Rate Limiter                                          │  │
│  │  ├─ Request Logger                                        │  │
│  │  ├─ CORS                                                  │  │
│  │  ├─ Helmet (Security)                                     │  │
│  │  ├─ JWT Authentication                                    │  │
│  │  ├─ Organization Context                                  │  │
│  │  ├─ Role Check                                            │  │
│  │  └─ Permission Check                                      │  │
│  └──────────────────┬───────────────────────────────────────┘  │
│  ┌──────────────────▼───────────────────────────────────────┐  │
│  │  Routes → Controllers → Services → Repositories          │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────┬───────────────────┬───────────────────────────┘
                  │                   │
    ┌─────────────▼──────────┐  ┌────▼──────────┐
    │   PostgreSQL           │  │    Redis      │
    │   port: 5432           │  │   port: 6379  │
    │   ┌─────────────────┐  │  │  ┌─────────┐  │
    │   │ Users           │  │  │  │ Sessions│  │
    │   │ Organizations   │  │  │  │ Cache   │  │
    │   │ Teams           │  │  │  └─────────┘  │
    │   │ Roles           │  │  └───────────────┘
    │   │ Permissions     │  │
    │   │ AuditLogs       │  │
    │   └─────────────────┘  │
    └────────────────────────┘
```

---

## Request Flow

### Authentication Flow

```
┌────────┐                                                   ┌────────┐
│ Client │                                                   │ Server │
└───┬────┘                                                   └───┬────┘
    │                                                            │
    │ 1. POST /api/auth/login                                   │
    │    { email, password }                                    │
    ├──────────────────────────────────────────────────────────>│
    │                                                            │
    │                         2. Validate credentials           │
    │                            Hash password                  │
    │                            Query database                 │
    │                                                            │
    │                         3. Generate JWT                   │
    │                            Access Token (15 min)          │
    │                            Refresh Token (7 days)         │
    │                                                            │
    │                         4. Store session in Redis         │
    │                                                            │
    │ 5. Return tokens                                          │
    │    { accessToken, user }                                  │
    │    Set-Cookie: refreshToken (HTTP-only)                   │
    │<──────────────────────────────────────────────────────────┤
    │                                                            │
    │ 6. Store accessToken in localStorage                      │
    │                                                            │
    │ 7. Future requests include:                               │
    │    Authorization: Bearer <accessToken>                    │
    ├──────────────────────────────────────────────────────────>│
    │                                                            │
```

### Protected API Request Flow

```
┌────────┐                                                   ┌────────┐
│ Client │                                                   │ Server │
└───┬────┘                                                   └───┬────┘
    │                                                            │
    │ 1. GET /api/organizations                                 │
    │    Authorization: Bearer <token>                          │
    │    x-organization-id: <org-id>                            │
    ├──────────────────────────────────────────────────────────>│
    │                                                            │
    │                         2. Rate Limiter Check             │
    │                                                            │
    │                         3. JWT Verification               │
    │                            Decode token                   │
    │                            Verify signature               │
    │                            Check expiration               │
    │                                                            │
    │                         4. Organization Check             │
    │                            Verify user membership         │
    │                                                            │
    │                         5. Role Check (if required)       │
    │                            Get user's role                │
    │                                                            │
    │                         6. Permission Check (if required) │
    │                            Get user's permissions         │
    │                                                            │
    │                         7. Controller → Service           │
    │                            → Repository → Database        │
    │                                                            │
    │ 8. Return data                                            │
    │<──────────────────────────────────────────────────────────┤
    │                                                            │
```

---

## Clean Architecture Layers

```
┌────────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER                       │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐ │
│  │  Routes (Express Router)                             │ │
│  │  - Define endpoints                                   │ │
│  │  - Apply middleware                                   │ │
│  │  - Map to controllers                                 │ │
│  └─────────────────┬────────────────────────────────────┘ │
└────────────────────┼────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│                   CONTROLLER LAYER                          │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐ │
│  │  Controllers                                          │ │
│  │  - Handle HTTP requests/responses                     │ │
│  │  - Validate input (Zod)                               │ │
│  │  - Call services                                      │ │
│  │  - Format responses                                   │ │
│  │  - Handle errors                                      │ │
│  └─────────────────┬────────────────────────────────────┘ │
└────────────────────┼────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│                    SERVICE LAYER                            │
│                    (Business Logic)                         │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐ │
│  │  Services                                             │ │
│  │  - Implement business rules                           │ │
│  │  - Orchestrate operations                             │ │
│  │  - Call repositories                                  │ │
│  │  - Handle transactions                                │ │
│  │  - Throw business errors                              │ │
│  └─────────────────┬────────────────────────────────────┘ │
└────────────────────┼────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│                  REPOSITORY LAYER                           │
│                  (Data Access)                              │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐ │
│  │  Repositories                                         │ │
│  │  - Database operations (CRUD)                         │ │
│  │  - Query building                                     │ │
│  │  - Data mapping                                       │ │
│  │  - Prisma ORM                                         │ │
│  └─────────────────┬────────────────────────────────────┘ │
└────────────────────┼────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│                   DATABASE LAYER                            │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐ │
│  │  PostgreSQL Database                                  │ │
│  │  - Tables                                             │ │
│  │  - Indexes                                            │ │
│  │  - Constraints                                        │ │
│  │  - Relationships                                      │ │
│  └──────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

---

## Database Schema Relationships

```
┌──────────────┐         ┌──────────────────────┐         ┌──────────────┐
│    User      │         │  UserOrganization    │         │ Organization │
│──────────────│         │──────────────────────│         │──────────────│
│ id (PK)      │────────>│ userId (FK)          │<────────│ id (PK)      │
│ email        │         │ organizationId (FK)  │         │ name         │
│ password     │         │ roleId (FK)          │         │ slug         │
│ firstName    │         │ isActive             │         │ createdById  │
│ lastName     │         │ joinedAt             │         │ isActive     │
│ isActive     │         └──────────────────────┘         └──────────────┘
│ createdAt    │                   │
└──────────────┘                   │
       │                           │
       │                           ▼
       │                    ┌──────────────┐
       │                    │     Role     │
       │                    │──────────────│
       │                    │ id (PK)      │
       │                    │ name         │
       │                    │ slug         │
       │                    │ isSystem     │
       │                    └──────────────┘
       │                           │
       │                           │
       ▼                           ▼
┌──────────────┐         ┌──────────────────────┐         ┌──────────────┐
│   Session    │         │  RolePermission      │         │  Permission  │
│──────────────│         │──────────────────────│         │──────────────│
│ id (PK)      │         │ roleId (FK)          │────────>│ id (PK)      │
│ userId (FK)  │         │ permissionId (FK)    │         │ name         │
│ refreshToken │         └──────────────────────┘         │ slug         │
│ expiresAt    │                                          │ resource     │
└──────────────┘                                          │ action       │
                                                          └──────────────┘

┌──────────────┐         ┌──────────────────────┐         ┌──────────────┐
│ Organization │         │        Team          │         │  TeamMember  │
│──────────────│         │──────────────────────│         │──────────────│
│ id (PK)      │────────>│ organizationId (FK)  │<────────│ teamId (FK)  │
└──────────────┘         │ name                 │         │ userId (FK)  │
                         │ isActive             │         │ roleId (FK)  │
                         └──────────────────────┘         └──────────────┘
```

---

## Multi-Tenancy Architecture

```
                         ┌─────────────────┐
                         │  Organization A │
                         └────────┬────────┘
                                  │
        ┌─────────────────────────┼─────────────────────────┐
        │                         │                         │
   ┌────▼─────┐            ┌──────▼──────┐          ┌──────▼──────┐
   │  User 1  │            │   Team 1    │          │   Team 2    │
   │  (Owner) │            │             │          │             │
   └──────────┘            └─────────────┘          └─────────────┘

                         ┌─────────────────┐
                         │  Organization B │
                         └────────┬────────┘
                                  │
        ┌─────────────────────────┼─────────────────────────┐
        │                         │                         │
   ┌────▼─────┐            ┌──────▼──────┐          ┌──────▼──────┐
   │  User 2  │            │   Team 3    │          │   Team 4    │
   │  (Owner) │            │             │          │             │
   └──────────┘            └─────────────┘          └─────────────┘

Key Principles:
- Complete data isolation between organizations
- Users can belong to multiple organizations
- Each organization has its own teams
- Roles and permissions are org-specific (except system roles)
- All queries filtered by organizationId
```

---

## State Management (Frontend)

```
┌────────────────────────────────────────────────────────────┐
│                    React Components                         │
└────────────┬───────────────────────┬───────────────────────┘
             │                       │
             │                       │
    ┌────────▼─────────┐    ┌───────▼────────┐
    │  Zustand Stores  │    │ TanStack Query │
    │  (Client State)  │    │ (Server State) │
    ├──────────────────┤    ├────────────────┤
    │ • authStore      │    │ • useQuery     │
    │ • orgStore       │    │ • useMutation  │
    │ • themeStore     │    │ • Caching      │
    └────────┬─────────┘    │ • Auto-refetch │
             │               └───────┬────────┘
             │                       │
             └───────────┬───────────┘
                         │
                 ┌───────▼────────┐
                 │   Axios Client │
                 │  (API Wrapper) │
                 └───────┬────────┘
                         │
                         ▼
                    Backend API
```

---

## Security Layers

```
┌─────────────────────────────────────────────────────────────┐
│  Layer 1: Network Security                                  │
│  ├─ HTTPS/TLS                                               │
│  ├─ CORS                                                    │
│  └─ Rate Limiting                                           │
└─────────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────▼───────────────────────────────────┐
│  Layer 2: Authentication                                    │
│  ├─ JWT Token Verification                                  │
│  ├─ Token Expiration Check                                  │
│  └─ Session Validation                                      │
└─────────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────▼───────────────────────────────────┐
│  Layer 3: Multi-Tenancy                                     │
│  ├─ Organization Context                                    │
│  ├─ Data Isolation                                          │
│  └─ Membership Verification                                 │
└─────────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────▼───────────────────────────────────┐
│  Layer 4: Authorization                                     │
│  ├─ Role Check                                              │
│  ├─ Permission Check                                        │
│  └─ Resource Ownership                                      │
└─────────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────▼───────────────────────────────────┐
│  Layer 5: Input Validation                                  │
│  ├─ Zod Schema Validation                                   │
│  ├─ SQL Injection Prevention                                │
│  └─ XSS Protection                                          │
└─────────────────────────────────────────────────────────────┘
```

---

This architecture ensures:
- Scalability through stateless design
- Security through multiple layers
- Maintainability through clean separation
- Flexibility for future enhancements
