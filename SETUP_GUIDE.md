# Setup Guide

Complete step-by-step guide to set up and run the EKOS application.

## Prerequisites

Before starting, ensure you have the following installed:

1. **Node.js** (v18 or higher)
   - Download from: https://nodejs.org/
   - Verify: `node --version`

2. **npm** (v9 or higher, comes with Node.js)
   - Verify: `npm --version`

3. **Docker Desktop**
   - Download from: https://www.docker.com/products/docker-desktop
   - Verify: `docker --version` and `docker-compose --version`

4. **Git** (optional, for version control)
   - Download from: https://git-scm.com/

## Installation Steps

### Step 1: Navigate to Project Directory

```bash
cd "d:\claude testing\Enterprise Knowledge Operating System (EKOS)"
```

### Step 2: Install Dependencies

Install all dependencies for the monorepo:

```bash
npm install
```

This will install dependencies for:
- Root workspace
- Backend API (apps/api)
- Frontend Web (apps/web)
- All shared packages

### Step 3: Configure Environment Variables

#### Backend API Environment

1. Copy the example environment file:
```bash
copy apps\api\.env.example apps\api\.env
```

2. Edit `apps/api/.env` if needed (defaults are fine for development)

#### Frontend Web Environment

1. Copy the example environment file:
```bash
copy apps\web\.env.example apps\web\.env
```

2. The default configuration points to `http://localhost:4000/api`

### Step 4: Start Infrastructure Services

Start PostgreSQL and Redis using Docker:

```bash
npm run docker:up
```

This will start:
- **PostgreSQL** on port 5432
- **Redis** on port 6379

Verify services are running:
```bash
docker ps
```

### Step 5: Initialize Database

#### Run Migrations

Create the database schema:

```bash
npm run db:migrate
```

This will:
- Create all database tables
- Set up relationships
- Create indexes

#### Seed Database

Populate the database with initial data:

```bash
npm run db:seed
```

This creates:
- System roles (Owner, Admin, Manager, Employee, Viewer)
- Permissions
- Sample users
- Sample organization
- Sample teams

**Default Test Credentials:**
```
Email: admin@ekos.com
Password: <set-locally>
```

### Step 6: Start Development Servers

Start both backend and frontend in development mode:

```bash
npm run dev
```

This will start:
- **Backend API** on http://localhost:4000
- **Frontend Web** on http://localhost:3000

## Accessing the Application

### Frontend
Open your browser and navigate to:
```
http://localhost:3000
```

### API
The API is available at:
```
http://localhost:4000/api
```

Health check:
```
http://localhost:4000/health
```

### Database Studio

To view and edit database contents with Prisma Studio:

```bash
cd apps/api
npm run db:studio
```

This opens Prisma Studio at http://localhost:5555

## Testing the Setup

### 1. Test Backend Health

```bash
curl http://localhost:4000/health
```

Expected response:
```json
{
  "status": "ok",
  "timestamp": "2024-01-01T00:00:00.000Z",
  "uptime": 123.456
}
```

### 2. Test User Registration

```bash
curl -X POST http://localhost:4000/api/auth/register \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"test@example.com\",\"password\":\"<set-locally>\",\"firstName\":\"Test\",\"lastName\":\"User\"}"
```

### 3. Test Login with Seeded User

```bash
curl -X POST http://localhost:4000/api/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"admin@ekos.com\",\"password\":\"<set-locally>\"}"
```

### 4. Access Frontend

1. Open http://localhost:3000
2. Click "Sign In"
3. Enter credentials:
   - Email: admin@ekos.com
   - Password: <set-locally>
4. You should be redirected to the dashboard

## Troubleshooting

### Port Already in Use

If ports 3000, 4000, 5432, or 6379 are already in use:

1. Stop conflicting services
2. Or modify ports in:
   - `docker-compose.yml` (PostgreSQL, Redis)
   - `apps/api/.env` (Backend PORT)
   - `apps/web/vite.config.ts` (Frontend port)

### Docker Issues

If Docker services fail to start:

```bash
# Stop all containers
npm run docker:down

# Remove volumes (WARNING: This deletes all data)
docker-compose down -v

# Start fresh
npm run docker:up
```

### Database Connection Issues

If migrations fail:

1. Ensure PostgreSQL is running:
```bash
docker ps
```

2. Check database URL in `apps/api/.env`:
```env
DATABASE_URL=postgresql://ekos:<set-locally>@localhost:5432/ekos
```

3. Reset database:
```bash
cd apps/api
npx prisma migrate reset
```

### Frontend Build Issues

If frontend fails to start:

```bash
cd apps/web
npm install
npm run dev
```

### Clear Everything and Start Fresh

```bash
# Stop Docker services
npm run docker:down

# Clean node_modules
npm run clean

# Remove Docker volumes
docker-compose down -v

# Start from Step 2 (Install Dependencies)
```

## Development Workflow

### Making Database Changes

1. Edit `apps/api/prisma/schema.prisma`
2. Create migration:
```bash
cd apps/api
npx prisma migrate dev --name your_migration_name
```
3. Migration will auto-apply

### Adding New API Endpoints

1. Add route in `apps/api/src/routes/`
2. Add controller in `apps/api/src/controllers/`
3. Add service in `apps/api/src/services/`
4. Add repository if needed in `apps/api/src/repositories/`
5. Add validation schema in `apps/api/src/validations/`

### Adding New Frontend Pages

1. Create page component in `apps/web/src/pages/`
2. Add route in `apps/web/src/App.tsx`
3. Add any required hooks in `apps/web/src/hooks/`
4. Update navigation in `apps/web/src/components/Layout/Header.tsx`

## Production Build

### Build All Applications

```bash
npm run build
```

### Build Docker Images

```bash
npm run docker:build
```

### Run Production Containers

```bash
docker-compose -f docker-compose.prod.yml up -d
```

## Environment Variables Reference

### Backend (apps/api/.env)

```env
NODE_ENV=development              # development | production
PORT=4000                         # API server port
DATABASE_URL=postgresql://...     # PostgreSQL connection string
REDIS_URL=redis://...            # Redis connection string
JWT_SECRET=...                   # JWT signing secret
JWT_REFRESH_SECRET=...           # Refresh token secret
JWT_EXPIRY=15m                   # Access token expiry
JWT_REFRESH_EXPIRY=7d            # Refresh token expiry
CORS_ORIGIN=http://localhost:3000 # Allowed CORS origin
RATE_LIMIT_WINDOW_MS=900000      # Rate limit window (15 min)
RATE_LIMIT_MAX_REQUESTS=100      # Max requests per window
```

### Frontend (apps/web/.env)

```env
VITE_API_URL=http://localhost:4000/api  # Backend API URL
```

## Next Steps

Now that your development environment is set up, you can:

1. Explore the codebase
2. Create new features
3. Customize the UI
4. Add new API endpoints
5. Implement Phase 2 features

Refer to README.md for more information about the project structure and architecture.
