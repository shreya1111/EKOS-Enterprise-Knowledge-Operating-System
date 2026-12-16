# 🚀 START HERE - Quick Start Guide

Welcome to the **Enterprise Knowledge Operating System (EKOS)**!

This is your starting point for getting the project up and running.

---

## ⚡ Quick Start (5 Minutes)

### Prerequisites Check

Before starting, ensure you have:

- ✅ **Node.js 18+** installed → [Download](https://nodejs.org/)
- ✅ **Docker Desktop** running → [Download](https://www.docker.com/products/docker-desktop)
- ✅ **Terminal/Command Prompt** open

### Step-by-Step Setup

Open your terminal and run these commands:

```bash
# 1. Navigate to project directory
cd "d:\claude testing\Enterprise Knowledge Operating System (EKOS)"

# 2. Install all dependencies (this may take 2-3 minutes)
npm install

# 3. Start PostgreSQL and Redis
npm run docker:up

# 4. Setup the database
npm run db:migrate
npm run db:seed

# 5. Start the application
npm run dev
```

### Access the Application

Once running, open your browser:

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:4000
- **API Health Check**: http://localhost:4000/health

### Login Credentials

Use these credentials to log in:

```
Email: admin@ekos.com
Password: <set-locally>
```

---

## 🎯 What You'll See

### Landing Page (http://localhost:3000)
- Professional hero section
- Feature highlights
- "Sign In" and "Get Started" buttons

### After Login
- Dashboard with statistics
- Organization switcher in header
- Navigation to Teams and Settings

---

## 📚 Important Documents

Read these in order:

1. **README.md** - Project overview and features
2. **SETUP_GUIDE.md** - Detailed setup instructions
3. **API_DOCUMENTATION.md** - Complete API reference
4. **FINAL_CHECKLIST.md** - Verify everything is working

---

## 🏗️ Project Structure (High Level)

```
enterprise-knowledge-os/
├── apps/
│   ├── api/          ← Backend API (Node.js + Express)
│   └── web/          ← Frontend (React + TypeScript)
├── packages/         ← Shared code
├── docker/           ← Docker configurations
└── docs/             ← All documentation
```

---

## 🧪 Test the Setup

### 1. Check Backend Health

Open http://localhost:4000/health

You should see:
```json
{
  "status": "ok",
  "timestamp": "2024-01-15T10:00:00.000Z",
  "uptime": 123.45
}
```

### 2. Test Login API

```bash
curl -X POST http://localhost:4000/api/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"admin@ekos.com\",\"password\":\"<set-locally>\"}"
```

You should get a response with `success: true` and a user object.

### 3. Test Frontend

1. Open http://localhost:3000
2. Click "Sign In"
3. Enter the credentials above
4. You should see the dashboard

---

## 🎨 What's Built (Phase 1)

### ✅ Backend
- 25+ REST API endpoints
- JWT authentication
- Multi-tenancy support
- Role-based access control
- PostgreSQL database

### ✅ Frontend
- Modern React application
- 7 responsive pages
- Authentication flow
- State management

### ✅ Features
- User registration & login
- Organization management
- Team management
- Permission system
- Audit logging

---

## 🛠️ Common Commands

```bash
# Start development (backend + frontend)
npm run dev

# Stop Docker services
npm run docker:down

# View database in browser
cd apps/api
npm run db:studio

# Run linting
npm run lint

# Format code
npm run format

# Build for production
npm run build
```

---

## 🐛 Troubleshooting

### Port Already in Use

If you see "port already in use" errors:

**Option 1**: Stop other services using those ports
- Port 3000 (Frontend)
- Port 4000 (Backend)
- Port 5432 (PostgreSQL)
- Port 6379 (Redis)

**Option 2**: Change ports in configuration files

### Docker Not Running

Make sure Docker Desktop is running:
- Windows: Check system tray
- Mac: Check menu bar
- Linux: Run `docker ps`

### Database Connection Error

```bash
# Reset Docker services
npm run docker:down
npm run docker:up

# Re-run migrations
npm run db:migrate
```

### Frontend Won't Start

```bash
# Clean install
cd apps/web
rm -rf node_modules
npm install
npm run dev
```

---

## 📖 Learning Path

If you're new to the project:

### Day 1: Get Familiar
1. ✅ Run the quick start above
2. ✅ Explore the frontend at http://localhost:3000
3. ✅ Read README.md
4. ✅ Check API_DOCUMENTATION.md

### Day 2: Understand Structure
1. ✅ Review PROJECT_SUMMARY.md
2. ✅ Explore the code in `apps/api/src/`
3. ✅ Explore the code in `apps/web/src/`
4. ✅ Look at the database schema in `apps/api/prisma/schema.prisma`

### Day 3: Make Changes
1. ✅ Try creating a new organization
2. ✅ Try creating a new team
3. ✅ Read CONTRIBUTING.md
4. ✅ Make a small code change

---

## 🎯 Key Features to Explore

### 1. Multi-Tenancy
- Register and create an organization
- Switch between organizations
- Invite users to your organization

### 2. Teams
- Create a team
- Add members
- Assign roles

### 3. Permissions
- View your permissions at http://localhost:4000/api/permissions/me
- Different roles have different permissions

### 4. Audit Trail
- All actions are logged
- Check the `audit_logs` table in Prisma Studio

---

## 🚦 Next Steps

### For Developers

1. Read **ARCHITECTURE.md** to understand design decisions
2. Read **CODING_RULES.md** for code standards
3. Read **CONTRIBUTING.md** to start contributing

### For DevOps

1. Read **DEPLOYMENT.md** for production setup
2. Configure environment variables
3. Set up CI/CD pipelines

### For Product

1. Review **ROADMAP.md** for future features
2. Explore the current functionality
3. Provide feedback on UX

---

## 💡 Tips

### Development Tips

- **Hot Reload**: Frontend changes auto-refresh
- **API Changes**: Backend auto-restarts (tsx watch)
- **Database Studio**: View data at http://localhost:5555
- **Logs**: Check terminal for backend logs

### Database Tips

```bash
# View data in browser
cd apps/api
npm run db:studio

# Create new migration
npx prisma migrate dev --name your_migration_name

# Reset database (WARNING: deletes all data)
npx prisma migrate reset
```

### Frontend Tips

- State is managed with Zustand
- Server data is cached with TanStack Query
- Forms use React Hook Form + Zod
- Styling uses TailwindCSS utility classes

---

## 📞 Need Help?

### Resources

1. **README.md** - General information
2. **SETUP_GUIDE.md** - Detailed setup
3. **API_DOCUMENTATION.md** - API reference
4. **TROUBLESHOOTING.md** - Common issues
5. **CONTRIBUTING.md** - How to contribute

### Documentation Files

All documentation is in the root directory:
```
📄 README.md
📄 SETUP_GUIDE.md
📄 API_DOCUMENTATION.md
📄 PROJECT_SUMMARY.md
📄 DEPLOYMENT.md
📄 CONTRIBUTING.md
📄 CHANGELOG.md
📄 ARCHITECTURE.md
📄 CODING_RULES.md
📄 PROJECT_CONTEXT.md
📄 ROADMAP.md
📄 FINAL_CHECKLIST.md
```

---

## ✅ Success Checklist

After following this guide, you should have:

- [x] All dependencies installed
- [x] Docker services running (PostgreSQL + Redis)
- [x] Database created and seeded
- [x] Backend running on port 4000
- [x] Frontend running on port 3000
- [x] Able to login with test credentials
- [x] Able to navigate the dashboard

---

## 🎉 You're Ready!

If you've completed the quick start above and can log in, you're all set!

**Explore the application and happy coding!** 🚀

---

**Questions?** Check the documentation files listed above.

**Found a bug?** Read CONTRIBUTING.md to report it.

**Want to contribute?** Read CONTRIBUTING.md to get started.
