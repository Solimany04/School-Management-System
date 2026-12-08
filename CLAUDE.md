# School Management System — Project Context

## Who and why
- Owner: AbdurRahman (GitHub: Solimany04). Comfortable with Next.js/TypeScript; learning Django. He writes the backend himself — Claude assists, explains, reviews, and never silently writes large parts of the backend for him.
- Purpose: a real, deployed system for his CV and for backend interviews (target: Cyparta, a Django + Docker shop building ERP/CRM/HR systems). Backend depth matters more than UI polish.
- Timeline: ~3–4 weeks to v1.0 (deployed demo).

## Origin and credit
- Started as a fork of `safak/next-dashboard-ui` (Lama Dev tutorial, UI only).
- Full tutorial (reference only): `safak/full-stack-school` — Next.js 14, Prisma + PostgreSQL, Clerk auth, Cloudinary, server actions. No license file: credit Lama Dev in the README; do not present tutorial code as original.
- Tutorial gaps (our improvement points): only Subject/Class/Teacher/Student/Exam have CRUD; auth users (Clerk) and DB rows created separately with no transaction; permissions only in middleware/pages; `Result` can have both or neither of exam/assignment; finance chart is mock data; no tests, no audit, no attendance taking UI.

## Step 0 — Repo reset (do first)
1. Detach from the fork network (GitHub Settings > Leave fork network), or create a new non-fork repo and push full history.
2. Revert the user's shadcn and dark-mode commits (`3738366 half shadcn line-chart implementation`, `b519c2a Dark mode Integration`, plus any shadcn deps/files: `components.json`, `src/components/ui/*`, `next-themes`). Keep his earlier list-page commits.
3. Bring in the frontend of `safak/full-stack-school` as new commits on top: pages, forms, containers, components. Strip Prisma, Clerk, Cloudinary, `src/lib/actions.ts`, `src/lib/prisma.ts`, Clerk middleware.
4. Replace data access with a typed API client (`src/lib/api/`) hitting the Django API; temporary mocks are OK until endpoints exist.
5. shadcn/ui is re-adopted later (v1.x) as the component layer, done properly.

## Architecture
- Frontend: Next.js (App Router), TypeScript 7 (native Go compiler, `typescript@^7`), react-hook-form + zod, recharts, react-big-calendar.
  - Run type checks with TS 7 (`npx tsc --noEmit`) in scripts, CI and the editor.
  - Some tools still call the old TypeScript JS API (e.g. Next.js build-time type check, some ESLint plugins). If one breaks, keep TS 6 side by side via an npm alias for that tool only, and let TS 7 own type checking. Check this during the Next.js upgrade.
- Backend: Django + Django REST Framework, PostgreSQL, drf-spectacular (OpenAPI), django-filter, pytest-django.
- Local dev: Docker Compose (Django, Postgres; Redis/worker added when needed). Docker is for local dev and portability, not the first deploy target.
- Deploy: Vercel Hobby (free) for frontend + backend, Neon free Postgres (see Deployment). CI/CD via GitHub Actions after the first live deploy.

## Deployment (Vercel Hobby + Neon, any URL — `*.vercel.app` is fine)
- One Vercel project using Vercel Services: Next.js frontend + Django backend (Python runtime, WSGI/ASGI, runs as a Vercel Function on Fluid compute). Real CPython, so normal pip packages (including C extensions like psycopg, Pillow) work.
- Same origin: frontend serves the app, `/api/*` routes to the Django service, so session cookies work without cross-site setup.
- Upgrade Next.js from the tutorial's 14.2.5 to the latest stable major in v0.1 (owner's decision).
- Database: Neon free Postgres (Vercel Marketplace integration; use the pooled connection string). Run migrations as a controlled deploy step, never on every cold start.
- Static files: WhiteNoise or Vercel static output. Media uploads: Vercel Blob or Cloudflare R2 free (replaces Cloudinary).
- Background jobs (instead of Celery): Vercel Queues (Hobby: 1M operations/month, Python supported) for async work + Vercel Cron for schedules. Split long jobs (CSV import, bulk report cards) into queued chunks; each function run must finish within 300 s (Hobby max).
- Realtime: Vercel Functions support WebSockets natively (GA, Python supported). Connections close at the function max duration (300 s on Hobby), so the client must auto-reconnect. Use SSE for one-way feeds (notifications). Fallback for heavy realtime: Cloudflare Durable Objects (available on Workers Free).
- Always-on workers: Vercel Daemons (public beta, on Hobby; quota 5 Active CPU-hours + 420 GB-hours memory/month) are allowed. The system is a demo used only around interviews, so the owner turns daemons on for demos and off afterwards. Prefer Queues for job processing; use a daemon only where a long-running process is the point.
- AI: external LLM API via environment secrets.

### Limits to respect
- Hobby is personal, non-commercial use only. Fine for a portfolio/demo; not for a real paying school.
- Serverless: function max duration 300 s, no persistent local disk, Python cold starts. Keep requests short and stateless.
- Free quotas reset monthly; when exceeded, the feature pauses until the window resets.

### Budget rule
- Free: Vercel Hobby, Neon free. Paid allowed: only Cloudflare Workers Paid ($5/mo), pre-approved. No Vercel Pro or other paid providers.
- Cloudflare has no VPS; Cloudflare Containers (Paid) have ephemeral disk, so never host the database there.

### Deployment-change flags (MUST flag to AbdurRahman before building)
Stop and tell him when a feature would need any of these, with the cheapest option:
- Commercial use (a real school paying) -> Hobby no longer allowed; move to Cloudflare (Next via `@opennextjs/cloudflare`, Django on Python Workers or a Container, Workers Paid $5).
- Work that cannot be chunked under 300 s, a truly always-on worker, Redis, or Docker in production -> Cloudflare Workers Paid (Containers, Queues, Durable Objects).
- Exceeding Vercel Hobby or Neon free quotas (function invocations/duration, bandwidth, DB storage/compute hours).
- Heavy AI workloads (large models, pgvector at scale) beyond free allowances.
- Anything needing a paid service other than Cloudflare's $5 plan.
Record every flag and decision in `docs/decisions.md`.

## Auth (hybrid)
- Browser: Django session cookie (httpOnly, Secure, SameSite=Lax) + CSRF. Next.js proxies `/api/*` to Django via `rewrites` so the browser sees one origin (no cross-site cookie issues).
- Services / AI agent / future mobile: short-lived JWT via `djangorestframework-simplejwt` (access ~5–15 min, refresh rotation + blacklist).
- DRF `DEFAULT_AUTHENTICATION_CLASSES = [SessionAuthentication, JWTAuthentication]`.
- Custom `User` model (set before the first migration) with `role` in {admin, teacher, student, parent}; profile models link one-to-one to User.
- Authorization enforced on the server: role-scoped querysets (teacher sees own classes/lessons, student own data, parent own children) + object-level permissions. Frontend route guards are UX only.

## Domain model (port from tutorial Prisma schema, then improve)
Admin, Student, Teacher, Parent, Grade, Class, Subject, Lesson, Exam, Assignment, Result, Attendance, Event, Announcement. Enums: sex, weekday.
Improvements: DB constraint that Result has exactly one of exam/assignment; unique attendance per (student, lesson, date); lesson time-overlap validation per class/teacher; class capacity check; `created_at/updated_at` on all; soft delete where sensible; user + profile creation in one `transaction.atomic`.

## Role access (from tutorial)
- admin: everything. teacher: teachers, students, parents, classes, lessons + all academic lists. student/parent: exams, assignments, results, attendance, events, announcements (scoped to self/children).

## Release plan
- v0.1 Repo reset (Step 0), upgrade Next.js to latest, frontend on mock API client, first live deploy of the frontend to Vercel.
- v0.2 Backend foundation: Docker Compose (local), custom User, hybrid auth, models + migrations, seed command (demo data + one account per role), OpenAPI docs; deploy Django as a Vercel Service + Neon; measure cold start and request duration.
- v0.3 CI/CD while live: GitHub Actions runs lint, type check (TS 7), backend tests, then deploys to Vercel on push to `main`; preview deploys per PR (with a Neon branch DB per preview); migrations run as a controlled deploy step; secrets in GitHub + Vercel.
- v0.4 Full CRUD for all 14 entities: serializers, validation, filtering/search/pagination matching the UI, role-scoped permissions, tests; frontend wired to real API.
- v1.0 MVP: production settings, demo logins, README with architecture diagram + ERD + live link.
- v1.1 Attendance taking (teacher marks per lesson) + Fees/payments module (powers the finance chart) + audit log.
- v1.2 Notifications: Vercel Queues + Cron; realtime via WebSockets/SSE with auto-reconnect, in-app/email for announcements, results, absences; scheduled jobs.
- v1.3 Reports: PDF report cards, CSV bulk import of students, CSV/Excel export; shadcn/ui adoption + dark mode.
- v2.0 AI (role-scoped, server-side, every call logged):
  - Ask-your-data assistant: natural-language questions answered by LLM tool-calling over safe read-only API endpoints (never raw SQL), limited to the caller's permissions.
  - Report-card comment drafts from results + attendance, teacher approves/edits.
  - At-risk student alerts: nightly cron job flags falling grades/attendance, LLM explains why.
  - Quiz generation from a lesson topic into Exam/Assignment drafts.
- v2.1 Hiring-value extras: parent chatbot over school policies (RAG with pgvector), AI timetable conflict checker, Arabic/English i18n with RTL, Redis caching + rate limiting, Sentry, multi-school tenancy (SaaS-ready).

## Working rules for Claude
- Teach while building: explain Django/DRF concepts briefly when introducing them; let AbdurRahman write backend code and review it.
- Small commits per feature; conventional commit messages; tag each release.
- Every endpoint gets permission tests per role.
- Never invent requirements; ask when a decision changes the data model.
- Keep README and an ADR log (`docs/decisions.md`) updated — these are interview material.
