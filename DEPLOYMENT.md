# Deployment Guide

This guide covers deploying EKOS to production environments.

## Prerequisites

- Docker & Docker Compose
- Domain name configured
- SSL certificate (Let's Encrypt recommended)
- Cloud provider account (AWS, GCP, Azure, or DigitalOcean)

## Environment Setup

### 1. Production Environment Variables

#### Backend (apps/api/.env.production)
```env
NODE_ENV=production
PORT=4000

# Database - Use managed PostgreSQL service
DATABASE_URL=postgresql://user:password@production-db-host:5432/ekos

# Redis - Use managed Redis service
REDIS_URL=redis://production-redis-host:6379

# JWT - Generate strong secrets
JWT_SECRET=<generate-strong-random-string-64-chars>
JWT_REFRESH_SECRET=<generate-strong-random-string-64-chars>
JWT_EXPIRY=15m
JWT_REFRESH_EXPIRY=7d

# CORS - Your production domain
CORS_ORIGIN=https://yourdomain.com

# Rate Limiting
RATE_LIMIT_WINDOW_MS=900000
RATE_LIMIT_MAX_REQUESTS=100

# Logging
LOG_LEVEL=info
```

#### Frontend (apps/web/.env.production)
```env
VITE_API_URL=https://api.yourdomain.com/api
```

### 2. Generate Secrets

```bash
# Generate JWT secrets (Linux/Mac)
openssl rand -base64 64

# Or using Node.js
node -e "console.log(require('crypto').randomBytes(64).toString('base64'))"
```

## Deployment Options

## Option 1: Docker Compose (Single Server)

Best for small to medium deployments.

### 1. Create Production Docker Compose

Create `docker-compose.prod.yml`:

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:16-alpine
    container_name: ekos-postgres-prod
    restart: always
    environment:
      POSTGRES_USER: ekos
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ekos
    volumes:
      - postgres_data:/var/lib/postgresql/data
    networks:
      - ekos-network

  redis:
    image: redis:7-alpine
    container_name: ekos-redis-prod
    restart: always
    volumes:
      - redis_data:/data
    networks:
      - ekos-network

  api:
    build:
      context: .
      dockerfile: docker/Dockerfile.api
    container_name: ekos-api-prod
    restart: always
    env_file:
      - apps/api/.env.production
    depends_on:
      - postgres
      - redis
    networks:
      - ekos-network
    ports:
      - "4000:4000"

  web:
    build:
      context: .
      dockerfile: docker/Dockerfile.web
      args:
        - VITE_API_URL=${VITE_API_URL}
    container_name: ekos-web-prod
    restart: always
    depends_on:
      - api
    networks:
      - ekos-network
    ports:
      - "3000:3000"

  nginx:
    image: nginx:alpine
    container_name: ekos-nginx
    restart: always
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/ssl:/etc/nginx/ssl:ro
    depends_on:
      - api
      - web
    networks:
      - ekos-network

volumes:
  postgres_data:
  redis_data:

networks:
  ekos-network:
    driver: bridge
```

### 2. Nginx Configuration

Create `nginx/nginx.conf`:

```nginx
events {
    worker_connections 1024;
}

http {
    upstream api {
        server api:4000;
    }

    upstream web {
        server web:3000;
    }

    # HTTP to HTTPS redirect
    server {
        listen 80;
        server_name yourdomain.com;
        return 301 https://$server_name$request_uri;
    }

    # HTTPS - Frontend
    server {
        listen 443 ssl http2;
        server_name yourdomain.com;

        ssl_certificate /etc/nginx/ssl/cert.pem;
        ssl_certificate_key /etc/nginx/ssl/key.pem;

        location / {
            proxy_pass http://web;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }
    }

    # HTTPS - API
    server {
        listen 443 ssl http2;
        server_name api.yourdomain.com;

        ssl_certificate /etc/nginx/ssl/cert.pem;
        ssl_certificate_key /etc/nginx/ssl/key.pem;

        location / {
            proxy_pass http://api;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }
    }
}
```

### 3. Deploy

```bash
# Build images
docker-compose -f docker-compose.prod.yml build

# Run migrations
docker-compose -f docker-compose.prod.yml run --rm api npx prisma migrate deploy

# Start services
docker-compose -f docker-compose.prod.yml up -d

# Check logs
docker-compose -f docker-compose.prod.yml logs -f
```

## Option 2: Cloud Platform (AWS, GCP, Azure)

### AWS Deployment with ECS

1. **Setup RDS (PostgreSQL)**
   - Create RDS PostgreSQL instance
   - Note connection string

2. **Setup ElastiCache (Redis)**
   - Create Redis cluster
   - Note connection string

3. **Build and Push Docker Images**
```bash
# Login to ECR
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-east-1.amazonaws.com

# Build and push API
docker build -f docker/Dockerfile.api -t ekos-api .
docker tag ekos-api:latest <account-id>.dkr.ecr.us-east-1.amazonaws.com/ekos-api:latest
docker push <account-id>.dkr.ecr.us-east-1.amazonaws.com/ekos-api:latest

# Build and push Web
docker build -f docker/Dockerfile.web -t ekos-web .
docker tag ekos-web:latest <account-id>.dkr.ecr.us-east-1.amazonaws.com/ekos-web:latest
docker push <account-id>.dkr.ecr.us-east-1.amazonaws.com/ekos-web:latest
```

4. **Create ECS Task Definitions**
   - API task with environment variables
   - Web task with environment variables

5. **Setup Application Load Balancer**
   - Configure health checks
   - Setup SSL certificate
   - Route traffic to services

6. **Create ECS Services**
   - API service (min 2 tasks)
   - Web service (min 2 tasks)

### DigitalOcean App Platform

1. **Create PostgreSQL Database**
   - Managed PostgreSQL
   - Note connection string

2. **Create Redis**
   - Managed Redis
   - Note connection string

3. **Deploy via GitHub**
   - Connect repository
   - Configure build settings
   - Set environment variables
   - Deploy

## Database Migrations

### Production Migration Strategy

```bash
# 1. Backup database first
pg_dump $DATABASE_URL > backup.sql

# 2. Run migrations
cd apps/api
npx prisma migrate deploy

# 3. Verify migration
npx prisma migrate status
```

### Zero-Downtime Migrations

1. Add new columns as nullable
2. Deploy code that writes to both old and new columns
3. Backfill data
4. Deploy code that only uses new columns
5. Remove old columns in next migration

## Monitoring

### Health Checks

API health endpoint: `GET /health`

Expected response:
```json
{
  "status": "ok",
  "timestamp": "2024-01-01T00:00:00.000Z",
  "uptime": 12345.67
}
```

### Logging

Logs are written to:
- Console (captured by Docker)
- `logs/error.log` - Error logs
- `logs/combined.log` - All logs

Use log aggregation service:
- AWS CloudWatch
- Datadog
- Loggly
- Papertrail

### Monitoring Tools

Recommended:
- **Uptime**: UptimeRobot, Pingdom
- **APM**: New Relic, Datadog, AppDynamics
- **Error Tracking**: Sentry
- **Metrics**: Prometheus + Grafana

## Backup Strategy

### Database Backup

```bash
# Daily automated backups
0 2 * * * pg_dump $DATABASE_URL | gzip > /backups/ekos-$(date +\%Y\%m\%d).sql.gz

# Keep last 30 days
find /backups -name "ekos-*.sql.gz" -mtime +30 -delete
```

### Redis Backup

Redis automatically persists data. Configure:
```
save 900 1
save 300 10
save 60 10000
```

## Security Checklist

- [ ] Strong JWT secrets generated
- [ ] Database uses strong password
- [ ] SSL/TLS enabled
- [ ] Rate limiting configured
- [ ] CORS properly configured
- [ ] Helmet security headers enabled
- [ ] Database not publicly accessible
- [ ] Redis not publicly accessible
- [ ] Environment variables secured
- [ ] Regular security updates
- [ ] Firewall rules configured
- [ ] Backup encryption enabled

## Scaling

### Horizontal Scaling

1. **API Scaling**
   - Run multiple API instances
   - Use load balancer
   - Share Redis for sessions
   - Stateless architecture enables easy scaling

2. **Database Scaling**
   - Read replicas for queries
   - Connection pooling (PgBouncer)
   - Consider partitioning for very large datasets

3. **Redis Scaling**
   - Redis Cluster for larger datasets
   - Redis Sentinel for high availability

### Performance Optimization

1. **Database**
   - Add indexes for frequent queries
   - Use database caching
   - Optimize slow queries

2. **API**
   - Enable Redis caching
   - Implement response caching
   - Use compression

3. **Frontend**
   - Enable CDN for static assets
   - Implement code splitting
   - Use service workers

## Rollback Strategy

```bash
# Rollback to previous version
docker-compose -f docker-compose.prod.yml down
docker-compose -f docker-compose.prod.yml pull
docker-compose -f docker-compose.prod.yml up -d

# Rollback database migration
cd apps/api
npx prisma migrate resolve --rolled-back <migration_name>
```

## Cost Optimization

### Recommended Tier (Small Scale)
- Database: 2 vCPU, 4GB RAM ($25-50/month)
- Redis: 1GB ($15-25/month)
- App Server: 2 vCPU, 4GB RAM ($24-40/month)
- **Total**: ~$70-120/month

### Managed Services vs Self-Hosted

**Managed (Recommended)**
- Less operational overhead
- Automatic backups
- High availability built-in
- Professional support

**Self-Hosted**
- Lower cost at scale
- More control
- Requires DevOps expertise

## Troubleshooting

### Connection Issues
1. Check security groups/firewall
2. Verify environment variables
3. Check service logs
4. Test connectivity between services

### Performance Issues
1. Check database slow queries
2. Monitor Redis memory usage
3. Check API response times
4. Review error logs

### Database Migration Failures
1. Check migration logs
2. Verify database permissions
3. Test migration in staging first
4. Have rollback plan ready

## Support & Maintenance

### Regular Tasks
- Weekly: Review error logs
- Monthly: Security updates
- Quarterly: Performance review
- Yearly: Architecture review

### Update Strategy
1. Test in staging environment
2. Schedule maintenance window
3. Backup before updates
4. Update one service at a time
5. Monitor for issues
6. Rollback if needed

---

For questions or issues, refer to the main README.md and SETUP_GUIDE.md
