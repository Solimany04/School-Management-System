# School Management System

[![CI](https://github.com/Solimany04/School-Management-System/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Solimany04/School-Management-System/actions/workflows/ci.yml) [![Deploy production](https://github.com/Solimany04/School-Management-System/actions/workflows/deploy-production.yml/badge.svg)](https://github.com/Solimany04/School-Management-System/actions/workflows/deploy-production.yml)

Live demo: https://school-tutorial-next-dashboard-ui.vercel.app (API docs at `/api/docs/`)

A role-based school management dashboard (admin, teacher, student, parent) covering teachers, students, parents, classes, subjects, lessons, exams, assignments, results, attendance, events and announcements.

The goal is a real, deployed system: a Django REST API that enforces every permission on the server (role-scoped querysets), behind a Next.js dashboard that talks to it through a typed API client.

## Stack

- Frontend: Next.js 16 (App Router, Turbopack), React 19, TypeScript 7 (native compiler), Tailwind CSS 4, recharts 3, react-big-calendar, react-hook-form + zod 4.
- Backend: Django 6.1 + Django REST Framework, PostgreSQL 17, drf-spectacular (OpenAPI), django-filter, pytest-django, ruff.
- Auth: Django session cookie + CSRF for the browser, JWT (simplejwt) for services.
- Infra: Docker Compose for local dev. Vercel Services (Next.js + Django on one domain) with Neon Postgres in production. GitHub Actions for CI/CD.
- Planned: shadcn/ui and dark mode (v1.3).

See [docs/roadmap.md](docs/roadmap.md) for the roadmap and architecture and [docs/decisions.md](docs/decisions.md) for the decision log (ADRs).

## Origin and credit

This project started from the UI tutorial by **Lama Dev**:

- [safak/next-dashboard-ui](https://github.com/safak/next-dashboard-ui): the original fork (UI only).
- [safak/full-stack-school](https://github.com/safak/full-stack-school): the full tutorial (Next.js, Prisma, Clerk, Cloudinary), used as the reference for pages, forms, containers and the data model.

The tutorial repositories have no license file, so no license is granted here for that code. It is credited to Lama Dev and is not presented as original work. Prisma, Clerk and Cloudinary were removed; data access goes through our own API client and will be served by Django.

## Data model

Django apps under `backend/apps/` (an ERD comes in v1.0; design notes in ADR-011):

- `core`: `TimeStampedModel` (created/updated timestamps), `Sex` and `Weekday` enums.
- `accounts`: `User` (custom, with a `role`).
- `people`: `Parent`, `Teacher`, `Student`. Each profile shares its primary key with its `User`; name and email live on the user. `services.py` creates user + profile atomically.
- `academics`: `Grade`, `SchoolClass`, `Subject`, `Lesson` (weekly slot), `Exam`, `Assignment`, `Result` (exactly one of exam/assignment), `Attendance` (unique per student, lesson, date).
- `communication`: `Event`, `Announcement` (no class means school-wide).

The school week runs Sunday to Thursday.

## API

REST under `/api/`, documented at `/api/docs/` (Swagger) and `/api/schema/` (OpenAPI). Design notes: ADR-015.

- CRUD: `grades`, `subjects`, `classes`, `teachers`, `students`, `parents`, `lessons`, `exams`, `assignments`, `results`, `attendance`, `events`, `announcements`. Lists support `page`, `page_size` (max 100), `search`, `ordering` and filters such as `classId` or `teacherId`.
- Helpers: `attendance/bulk/` (a whole class in one request), `lookups/*` (form select options), `dashboard/*` (counts, gender counts, weekly attendance), `students/classmates/`, `students/<id>/attendance-rate/`.
- Auth: `auth/csrf|login|logout|me` (session) and `auth/token/*` (JWT).

Every request is scoped on the server: each model's `QuerySet.for_user(user)` returns only the rows that user may see, so a row out of scope is a 404. Writes are checked per role (admins write everything; teachers write exams, assignments, results and attendance for their own lessons only). Model validation runs before every save, so rule violations come back as a 400 keyed by field name. Deleting a person deactivates their account and keeps their history.

## CI/CD

All in GitHub Actions (`.github/workflows/`); Vercel's own Git deploys are off.

```
pull request ─► CI: lint, TS 7 types, build │ ruff, missing-migration check, check --deploy, pytest on Postgres
             └► Preview: Neon branch preview/pr-<n> (copy of prod) ─► migrate ─► vercel deploy ─► link on PR
                (branch deleted when the PR closes)
push to main ─► CI ─passes─► migrate Neon (production) ─► vercel deploy --prod ─► /api/health/ smoke test
```

Details and one-time secrets setup: [docs/deploy.md](docs/deploy.md#cicd-v03-github-actions). Decision: ADR-014.

## Repository layout

```
frontend/   Next.js app (UI, typed API client in src/lib/api)
backend/    Django + DRF API (config/ = project settings, apps/ = Django apps)
docs/       Decision log (ADRs), deploy guide
.github/    CI, production deploy, per-PR preview workflows
docker-compose.yml   Local Postgres + Django
vercel.json          Vercel Services config (frontend + Django backend); see docs/deploy.md
```

## Running locally

### Backend (Docker Compose)

```bash
cp backend/.env.example backend/.env
docker compose up --build
```

- API health: http://localhost:8000/api/health/
- Swagger UI: http://localhost:8000/api/docs/ (OpenAPI schema at `/api/schema/`)
- Django admin: http://localhost:8000/api/admin/

Run the tests inside the container: `docker compose exec backend pytest`. Lint: `docker compose exec backend ruff check .`.

Apply migrations and create the first admin (the `role` is set to `admin` automatically for superusers):

```bash
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py createsuperuser
```

> The custom `User` model now exists, so migrating is safe. If you migrated a database during PR 1 (before `accounts` existed), reset it once with `docker compose down -v`.

### Demo data

Fill the database with a small demo school (6 grades, 12 classes, 15 teachers, 25 parents, 50 students, a weekly timetable, exams, assignments, results, four weeks of attendance, events and announcements):

```bash
docker compose exec backend python manage.py seed_demo
```

One login per role is created (password `demo12345` locally; see below):

| Role | Username |
| --- | --- |
| admin | `admin1` (also a Django admin superuser) |
| teacher | `teacher1` |
| student | `student1` |
| parent | `parent1` (parent of `student1`) |

- Safe to run again: it only adds what is missing. Data is deterministic (random seed 42) and dates are relative to today.
- `DEMO_PASSWORD` sets the password of every demo user. Without it the default `demo12345` is used only when `DEBUG=True`; otherwise the command refuses to run.
- `--reset` deletes the demo rows (by their known usernames and names; your own data is left alone) and recreates them. It needs `DEBUG=True` or `--yes-really`, so it cannot hit a deployed database by accident.
- `--small` creates a tiny dataset (used by the tests).

### Authentication

Two ways in, both under `/api/auth/` (see Swagger for the exact shapes):

**Browser: session cookie + CSRF.** The browser only talks to one origin (Next.js proxies `/api/*`).

1. `GET /api/auth/csrf/` sets the `csrftoken` cookie (204).
2. `POST /api/auth/login/` with `{"username", "password"}` and the header `X-CSRFToken: <csrftoken cookie>` sets the httpOnly `sessionid` cookie and returns the current user. Bad credentials give 400; login is throttled (default `10/min`, env `LOGIN_THROTTLE_RATE`).
3. `GET /api/auth/me/` returns `{id, username, role, first_name, last_name, email}`. `POST /api/auth/logout/` returns 204. Not logged in gives 403 (session auth is first, so DRF has no `WWW-Authenticate` header to justify 401).
4. Every unsafe request (POST/PUT/PATCH/DELETE) must send `X-CSRFToken`. Django rotates the token on login, so re-read the cookie afterwards.

**Services (AI agent, future mobile): JWT.** `POST /api/auth/token/` returns `access` (10 min, contains a `role` claim) and `refresh` (1 day). `POST /api/auth/token/refresh/` rotates the refresh token and revokes the old one; `POST /api/auth/token/blacklist/` revokes one explicitly. Send `Authorization: Bearer <access>`.

### Frontend

Start the backend first (above), then:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000 and sign in with a demo login. In development Next.js proxies `/api/*` to `http://localhost:8000` (override with `DJANGO_DEV_URL`), so the browser sees one origin and the session cookie just works.

Other scripts (run in `frontend/`): `npm run typecheck` (TypeScript 7, `tsc --noEmit`), `npm run lint`, `npm run build`, `npm start`. Requires Node.js 20.9 or newer (Next.js 16).

Optional `frontend/.env.local`:

```
API_INTERNAL_URL=http://localhost:8000   # server-side API calls go straight to Django
NEXT_PUBLIC_DEMO_PASSWORD=demo12345      # shown under the sign-in form
```

### API client

All pages, containers and forms use `src/lib/api` (in `frontend/`) only. In the browser it calls `/api/...` on the same origin and sends the CSRF token on writes. In server components it calls the app's own origin and forwards the user's cookies, so server-rendered pages see exactly what that user is allowed to see.

Known stubs: photo upload is disabled ("coming soon") and the finance chart uses static sample data (fees arrive in v1.1).
