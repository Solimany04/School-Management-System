# School Management System

[![CI](https://github.com/Solimany04/School-Management-System/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Solimany04/School-Management-System/actions/workflows/ci.yml) [![Deploy production](https://github.com/Solimany04/School-Management-System/actions/workflows/deploy-production.yml/badge.svg)](https://github.com/Solimany04/School-Management-System/actions/workflows/deploy-production.yml)

Live demo: https://school-tutorial-next-dashboard-ui.vercel.app (API docs at `/api/docs/`)

A role-based school management dashboard (admin, teacher, student, parent) covering teachers, students, parents, classes, subjects, lessons, exams, assignments, results, attendance, events and announcements.

The goal is a real, deployed system with a hand-written Django backend. The frontend currently runs against a typed API client backed by mock data, so the UI can be developed and demoed before the backend exists.

## Stack

- Frontend: Next.js 16 (App Router, Turbopack), React 19, TypeScript 7 (native compiler), Tailwind CSS 4, recharts 3, react-big-calendar, react-hook-form + zod 4. The typed API client in `frontend/src/lib/api/` still runs on mocks until v0.4.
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
frontend/   Next.js app (UI, typed API client with mocks)
backend/    Django + DRF API (config/ = project settings, apps/ = Django apps)
docs/       Decision log (ADRs), deploy guide
.github/    CI, production deploy, per-PR preview workflows
docker-compose.yml   Local Postgres + Django
vercel.json          Vercel Services config (frontend + Django backend); see docs/deploy.md
```

## Running locally

### Frontend only (mocks, no backend needed)

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000. By default the app runs against mocks.

Other scripts (run in `frontend/`): `npm run typecheck` (TypeScript 7, `tsc --noEmit`), `npm run lint`, `npm run build`, `npm start`.

Requires Node.js 20.9 or newer (Next.js 16).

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

The same logins as the frontend mocks are created (password `demo12345` locally; see below):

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

### Frontend talking to Django

With the backend running, start the frontend with mocks off. In development Next.js proxies `/api/*` to `http://localhost:8000` (override with `DJANGO_DEV_URL`), so the browser sees one origin:

```bash
cd frontend
NEXT_PUBLIC_USE_MOCKS=false npm run dev
```

### Choosing a role

The mock session defaults to an admin. Pick another role in `frontend/.env.local` and restart the dev server (the value is inlined at build time):

```
NEXT_PUBLIC_MOCK_ROLE=teacher   # admin | teacher | student | parent
```

You can also sign in at `/sign-in` with `admin1`, `teacher1`, `student1` or `parent1` and any password. The mock stores this in a `mock_user` cookie, which takes precedence over the env var.

### API client

All pages, containers and forms use `src/lib/api` (in `frontend/`) only. `USE_MOCKS` defaults to true; set `NEXT_PUBLIC_USE_MOCKS=false` to call the Django API under `/api` once it exists. Mock data lives in server memory and resets on restart.

Known stubs: photo upload is disabled ("coming soon"), passwords are ignored by the mock, and the finance chart uses static sample data.
