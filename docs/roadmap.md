# Roadmap and architecture

A school management system (ERP-style) built as a real, deployed project: a Django REST API with role-scoped permissions behind a Next.js dashboard. Backend depth matters more than UI polish.

## Origin
- Started as a fork of `safak/next-dashboard-ui` (Lama Dev tutorial, UI only). The full tutorial `safak/full-stack-school` (Next.js 14, Prisma, Clerk, Cloudinary, server actions) was used as a reference for the frontend. See the README for credit.
- Gaps in the tutorial that this project fixes: CRUD for every entity, not five; user accounts and profile rows created in one transaction; permissions enforced on the server, not just in pages; a `Result` must have exactly one of exam/assignment; real data for the finance chart; tests, an audit log and attendance taking.

## Architecture
- **Frontend:** Next.js (App Router), TypeScript 7 (`typescript@^7`), react-hook-form + zod, recharts, react-big-calendar. Data access goes through a typed API client (`frontend/src/lib/api/`).
  - Type checks run on TS 7 (`npx tsc --noEmit`) in scripts, CI and the editor. Tools that still need the old TypeScript JS API (ESLint plugins) get TS 6 through an npm alias (ADR-007).
- **Backend:** Django + Django REST Framework, PostgreSQL, drf-spectacular (OpenAPI), django-filter, pytest-django.
- **Local dev:** Docker Compose (Django, Postgres; Redis/worker added when needed). Docker is for local development and portability, not the deploy target.
- **Deploy:** Vercel Hobby (frontend + backend) and Neon free Postgres. CI/CD with GitHub Actions (ADR-014).

## Deployment (Vercel Hobby + Neon)
- One Vercel project using Vercel Services: the Next.js frontend and the Django backend (Python runtime, WSGI, a Vercel Function on Fluid compute). Real CPython, so normal pip packages work.
- Same origin: the frontend serves the app and `/api/*` routes to Django, so session cookies work without cross-site setup.
- Database: Neon free Postgres, pooled connection string at runtime. Migrations run as a controlled deploy step, never on a cold start.
- Static files: WhiteNoise. Media uploads: Vercel Blob or Cloudflare R2 free.
- Background jobs: Vercel Queues + Vercel Cron. Long jobs (CSV import, bulk report cards) are split into queued chunks; each function run finishes within 300 s.
- Realtime: WebSockets on Vercel Functions (connections close at the function's max duration, so the client auto-reconnects); SSE for one-way feeds. Fallback for heavy realtime: Cloudflare Durable Objects.
- Always-on workers: Vercel Daemons only where a long-running process is the point, switched on for demos. Queues are preferred.
- AI: an external LLM API through environment secrets.

### Limits
- Serverless: 300 s max function duration, no persistent local disk, Python cold starts. Requests stay short and stateless.
- Free quotas reset monthly; when exceeded, the feature pauses until the window resets.
- Budget: Vercel Hobby and Neon free. The only paid service allowed is Cloudflare Workers Paid ($5/month). Cloudflare Containers have an ephemeral disk, so the database never lives there.

### Deployment-change flags
A feature that needs any of these is flagged and decided before it is built, with the cheapest option, and recorded in `docs/decisions.md`:
- Work that cannot be chunked under 300 s, a truly always-on worker, Redis, or Docker in production (option: Cloudflare Workers Paid).
- Exceeding Vercel Hobby or Neon free quotas.
- Heavy AI workloads beyond free allowances.
- Any paid service other than Cloudflare's $5 plan.

## Auth (hybrid)
- Browser: Django session cookie (httpOnly, Secure, SameSite=Lax) + CSRF. The browser sees one origin.
- Services, AI agent, future mobile: short-lived JWT via `djangorestframework-simplejwt` (access ~10 min, refresh rotation + blacklist).
- DRF authentication: `SessionAuthentication`, then `JWTAuthentication`.
- Custom `User` for identity; a `Membership` gives the user a role in each school; profile models link one-to-one to `User` (ADR-010, ADR-017).
- Authorization is enforced on the server: querysets filter by school, then by role (a teacher sees their own lessons' data, a student their own, a parent their children's) and object-level checks. Frontend route guards are UX only.

## Domain model
School, SchoolSettings, Role, Membership, AuditLog, PermissionRequest, Student, Teacher, Parent, Grade, Class, Subject, Lesson, Exam, Assignment, Result, Attendance, Event, Announcement. Enums: sex, weekday. The school week defaults to **Sunday to Thursday**; each school sets its own days and hours.

Integrity rules (ADR-011): `Result` has exactly one of exam/assignment; attendance is unique per (student, lesson, date); lesson time overlap is rejected per class and per teacher; class capacity is enforced; `created_at`/`updated_at` everywhere; people are deactivated, not deleted; user + profile are created in one `transaction.atomic`.

## Role access
- platform admin: all schools' settings, permission requests and audit log, through the platform API. No access to a school's records.
- manager (`admin` in the API): everything in their school.
- teacher: teachers, students, parents, classes, lessons, and the academic lists for their own lessons.
- student / parent: exams, assignments, results, attendance, events, announcements, scoped to themselves / their children.

## Release plan
- **v0.1** Repo reset, Next.js upgrade, frontend on a mock API client, first live frontend deploy.
- **v0.2** Backend foundation: Docker Compose, custom User, hybrid auth, models + migrations, seed command (demo data + one account per role), OpenAPI docs; Django on Vercel Services + Neon.
- **v0.3** CI/CD: lint, type check, backend tests, deploy on push to `main`, preview per PR with its own Neon branch, migrations as a deploy step.
- **v0.4** Full CRUD for every entity: serializers, validation, filtering/search/pagination matching the UI, role-scoped permissions, tests; frontend wired to the real API.
- **v1.0** MVP: production settings, demo logins, README with architecture diagram + ERD + live link. Shipped: JSON API errors, 8 hour sessions, security headers, N+1 query guards, one-click demo logins and a nightly demo reset (ADR-016).
- **v1.1** Multi-school tenancy and platform control. Done:
  - several schools in one database, isolated and tested (ADR-017)
  - roles and memberships: one login, several schools
  - append-only audit log and permission requests (ADR-018)
  - platform admin API, per-school settings, working days and hours (ADR-019)
  - two demo schools; no demo account has Django admin
- **v1.2** Accounts and school data model: phone or email login, families and the combined picker, Arabic/English names, identity documents, custom roles, password reset, setup wizard, periods, sections, grade scales.
- **v1.3** Frontend refactor: shadcn/ui, school branding, dark mode, Arabic/English/French with RTL, parent multi-child view.
- **v1.4** Daily operations: attendance taking, fees, notifications, complaints, at-risk alerts, fixed automations.
- **v1.5** Reports and bulk data: PDF report cards, CSV/Excel import and export.
- **v2.0** AI (role-scoped, server-side, every call logged): ask-your-data and quiz generation.
- **v2.1** Hardening: Redis caching and rate limiting, Sentry.

## Conventions
- Small commits per feature, conventional commit messages, a tag per release.
- Every endpoint gets permission tests per role.
- README and the ADR log (`docs/decisions.md`) stay up to date.
