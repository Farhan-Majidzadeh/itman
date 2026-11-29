# ITMan Enterprise — Core v0.1

نسخه اولیه On-Premise: Django REST Framework + PostgreSQL + Next.js + Docker Compose.

## Requirements
- Docker Engine + Docker Compose plugin
- At least 2GB free RAM (4GB recommended)

## Installation
```bash
cp .env.example .env
# Edit .env: use unique strong POSTGRES_PASSWORD and DJANGO_SECRET_KEY
# For remote browser access, change NEXT_PUBLIC_API_URL to https://YOUR_DOMAIN/api
# and configure a TLS reverse proxy; do not expose the database.
docker compose up -d --build
docker compose exec api python manage.py createsuperuser
docker compose exec api python manage.py test core
```

Local access (on Docker host): http://localhost:3000
API: http://localhost:8000/api/
Admin: http://localhost:8000/admin/

**Note:** Compose binds web/API to loopback intentionally. Configure Nginx/HAProxy with HTTPS and route /api and /admin to 127.0.0.1:8000 and / to 127.0.0.1:3000. Update CORS_ALLOWED_ORIGINS and DJANGO_ALLOWED_HOSTS accordingly. In production set secure proxy headers/cookie policy only behind a trusted proxy and enable TLS. Do not expose port 5432.

## First steps
1. Log into Django Admin with the superuser.
2. Create companies and branches (or create companies in the web UI).
3. Create users and company memberships.
4. Create roles per company and PermissionGrant records.
5. Assign roles to memberships, ensuring company IDs match.

## API routes
- POST /api/auth/login/  {"username":"...","password":"..."}
- POST /api/auth/refresh/
- GET /api/me/
- GET/POST /api/companies/
- GET/POST /api/branches/?company=UUID
- GET/POST /api/users/?company=UUID
- GET/POST /api/memberships/?company=UUID
- GET/POST /api/roles/?company=UUID
- GET/POST /api/roles/{role_uuid}/grants/
- GET/POST /api/assignments/?company=UUID

Use Authorization: Bearer ACCESS_TOKEN. Scoped endpoints require company query parameter. The backend enforces per-company authorization. Company admins bypass role grants only within their own company; superusers have global access.

## Current scope / limitations
- Backend CRUD + tenant RBAC and basic Persian frontend for login, companies and branches.
- Users, roles, grants and memberships are manageable via Django Admin/API; dedicated frontend screens are not built yet.
- No ticketing, scheduler, vault, telephony or MFA yet.
- JWT access token held in browser memory (not localStorage). Refresh flow not wired into UI.
- For production, add reverse-proxy HTTPS, central audit logging, backups, MFA, throttling, and reviewed migrations before rollout.
- Automatic Django migrations are run at startup. For production, run them as a controlled deployment step.
