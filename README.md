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

## دسترسی ریموت از تیکت

اتصال ریموت با MeshCentral انجام می‌شود و به نصب agent روی رایانهٔ کاربر نیاز دارد. قبل از فعال‌سازی، یک سرور MeshCentral با HTTPS معتبر و قابل‌دسترسی از مرورگر کارشناسان و رایانه‌های کاربران راه‌اندازی کنید. دسترسی اپراتورها را در MeshCentral به گروه دستگاه‌های مجاز محدود و احراز هویت دومرحله‌ای را فعال کنید. در سیاست گروه دستگاه، درخواست رضایت کاربر و نشانگر جلسه را اجباری کنید؛ گزینهٔ «Ask Consent + Bar» در MeshCentral نمونهٔ این سیاست است.

پس از آماده‌شدن MeshCentral، در `.env` بک‌اند این مقادیر را تنظیم کنید:

```env
MESHCENTRAL_URL=https://remote.example.org
MESHCENTRAL_CONSENT_POLICY_CONFIRMED=1
```

مقدار دوم را فقط پس از بررسی و اجباری‌شدن سیاست رضایت در گروه agentها برابر `1` کنید. سپس تصویر API را بازسازی و سرویس را راه‌اندازی کنید. مدیر سامانه شناسهٔ node هر رایانه را در فرم ویرایش همان کاربر در بخش کاربران ثبت می‌کند. در درخت مجوزهای نقش، مجوز «دسترسی ریموت با تأیید کاربر» را فقط به نقش کارشناسان پشتیبانی بدهید.

دکمهٔ Remote Access فقط برای تیکت باز، کاربر دارای دستگاه ثبت‌شده و نقش دارای مجوز فعال می‌شود. اتصال در MeshCentral باز می‌شود و رویداد درخواست در تاریخچهٔ تیکت ثبت خواهد شد. کارشناس باید در MeshCentral هم حساب مجاز داشته باشد.
