# School Management System

[![CI](https://github.com/Solimany04/School-Management-System/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Solimany04/School-Management-System/actions/workflows/ci.yml) [![Deploy production](https://github.com/Solimany04/School-Management-System/actions/workflows/deploy-production.yml/badge.svg)](https://github.com/Solimany04/School-Management-System/actions/workflows/deploy-production.yml)

**Live demo: https://school-tutorial-next-dashboard-ui.vercel.app** (API docs at [`/api/docs/`](https://school-tutorial-next-dashboard-ui.vercel.app/api/docs/))

Pick a role on the sign-in page to log in with one click, or use these logins (the password is shown on the sign-in page):

| Role | Username | Sees |
| --- | --- | --- |
| Admin | `admin1` | everything; can create, edit and delete every record |
| Teacher | `teacher1` | their classes and lessons; marks attendance, enters results |
| Student | `student1` | their own timetable, results and attendance |
| Parent | `parent1` | their children's timetable, results and attendance |

Change anything you like: the demo database is wiped and reseeded every night.

A role-based school management dashboard (admin, teacher, student, parent) covering teachers, students, parents, classes, subjects, lessons, exams, assignments, results, attendance, events and announcements.

The goal is a real, deployed system: a Django REST API that enforces every permission on the server (role-scoped querysets), behind a Next.js dashboard that talks to it through a typed API client.

## Stack

- Frontend: Next.js 16 (App Router, Turbopack), React 19, TypeScript 7 (native compiler), Tailwind CSS 4, recharts 3, react-big-calendar, react-hook-form + zod 4.
- Backend: Django 6.1 + Django REST Framework, PostgreSQL 17, drf-spectacular (OpenAPI), django-filter, pytest-django, ruff.
- Auth: Django session cookie + CSRF for the browser, JWT (simplejwt) for services.
- Infra: Docker Compose for local dev. Vercel Services (Next.js + Django on one domain) with Neon Postgres in production. GitHub Actions for CI/CD.
- Planned: shadcn/ui and dark mode (v1.3).

See [docs/roadmap.md](docs/roadmap.md) for the roadmap and architecture and [docs/decisions.md](docs/decisions.md) for the decision log (ADRs).

## Architecture

One Vercel project serves both apps on one domain, so the browser only ever talks to one origin and the Django session cookie works without any cross-site setup. GitHub Actions owns every deploy.

```mermaid
flowchart LR
  user([Browser<br/>admin / teacher / student / parent])

  subgraph vercel["Vercel project (Hobby, Services)"]
    router{{"vercel.json routing<br/>/api/* -> backend<br/>/* -> frontend"}}
    subgraph fe["frontend/ : Next.js 16"]
      proxy["proxy.ts<br/>no session -> /sign-in (UX only)"]
      rsc["Server components<br/>forward the visitor's cookies"]
      client["Typed API client<br/>src/lib/api"]
    end
    subgraph be["backend/ : Django + DRF (WSGI)"]
      auth["Auth: session cookie + CSRF,<br/>JWT for services"]
      views["ScopedModelViewSet<br/>RolePermission"]
      qs["QuerySet.for_user(user)<br/>row scoping"]
      models["Models + full_clean()<br/>DB constraints"]
    end
  end

  neon[("Neon Postgres<br/>pooled URL at runtime")]

  subgraph gh["GitHub Actions"]
    ci["CI: lint, tsc 7, build,<br/>ruff, pytest on Postgres"]
    prod["Deploy: migrate -><br/>vercel deploy --prod -> smoke test"]
    prev["Preview: Neon branch per PR"]
    reset["Nightly demo reset"]
  end

  user -->|HTTPS, one origin| router
  router --> fe
  router --> be
  rsc --> client
  client -->|/api + cookies| router
  auth --> views --> qs --> models --> neon
  ci -->|green on main| prod
  prod -->|direct URL: migrate| neon
  prod -->|deploy| vercel
  prev -->|branch preview/pr-n| neon
  reset -->|seed_demo --wipe| neon
```

## Backend highlights

- **Permissions on the server, per row.** Every model's `QuerySet.for_user(user)` returns only the rows that user may see; one base ViewSet applies it to every endpoint, so a record out of scope is a 404, not a 403 that leaks its existence. Frontend route guards are UX only.
- **Integrity in the database, not just forms.** Check and conditional unique constraints: a result has exactly one of exam or assignment, one result per student per exam, one attendance row per student, lesson and date, positive class capacity. Model validation (`full_clean()`) runs before every save, so a rule violation is a 400 keyed by field, never a 500.
- **Atomic writes.** A user and their profile are created in one transaction; bulk attendance for a whole class is one upsert in one transaction.
- **No N+1 queries.** Every list endpoint has a test that fetches it with one batch of data and then three, and fails if the query count grows (all four roles).
- **Tests and CI/CD.** 390+ pytest tests on real Postgres, including permission tests per role for every endpoint. Migrations run as a deploy step before the new code ships, never on a cold start. Each pull request gets its own Neon database branch and preview deploy.
- **Production settings.** Secure, httpOnly, SameSite cookies, HSTS, 8 hour sessions, JSON-only API with JSON 404/500, throttled login, `check --deploy` clean in CI, security headers on every page.

Decisions and trade-offs are recorded in [docs/decisions.md](docs/decisions.md).

## Origin and credit

This project started from the UI tutorial by **Lama Dev**:

- [safak/next-dashboard-ui](https://github.com/safak/next-dashboard-ui): the original fork (UI only).
- [safak/full-stack-school](https://github.com/safak/full-stack-school): the full tutorial (Next.js, Prisma, Clerk, Cloudinary), used as the reference for pages, forms, containers and the data model.

The tutorial repositories have no license file, so no license is granted here for that code. It is credited to Lama Dev and is not presented as original work. Prisma, Clerk and Cloudinary were removed; data access goes through our own API client and will be served by Django.

## Data model

```mermaid
erDiagram
  USER ||--o| TEACHER : "profile"
  USER ||--o| STUDENT : "profile"
  USER ||--o| PARENT : "profile"
  PARENT ||--|{ STUDENT : "has children"
  GRADE ||--o{ SCHOOL_CLASS : "groups"
  SCHOOL_CLASS ||--o{ STUDENT : "enrols (one class each)"
  TEACHER |o--o{ SCHOOL_CLASS : "supervises"
  TEACHER }o--o{ SUBJECT : "can teach"
  SUBJECT ||--o{ LESSON : ""
  SCHOOL_CLASS ||--o{ LESSON : "timetable"
  TEACHER ||--o{ LESSON : "teaches"
  LESSON ||--o{ EXAM : ""
  LESSON ||--o{ ASSIGNMENT : ""
  EXAM |o--o{ RESULT : ""
  ASSIGNMENT |o--o{ RESULT : ""
  STUDENT ||--o{ RESULT : ""
  STUDENT ||--o{ ATTENDANCE : ""
  LESSON ||--o{ ATTENDANCE : ""
  SCHOOL_CLASS |o--o{ EVENT : "null = whole school"
  SCHOOL_CLASS |o--o{ ANNOUNCEMENT : "null = whole school"

  USER {
    int id PK
    string username UK
    string email "UNIQUE if set"
    string role "admin|teacher|student|parent"
    bool is_active "people are deactivated, not deleted"
  }
  STUDENT {
    int user_id PK, FK
    int parent_id FK
    int school_class_id FK
    string sex
    date birthday
  }
  SCHOOL_CLASS {
    int id PK
    string name UK
    int capacity "CHECK > 0, enforced on enrol"
    int grade_id FK
    int supervisor_id FK
  }
  LESSON {
    int id PK
    string day "Sun..Thu"
    time start_time
    time end_time "CHECK > start, no overlap per class/teacher"
    int subject_id FK
    int school_class_id FK
    int teacher_id FK
  }
  RESULT {
    int id PK
    int score "0..100"
    int exam_id FK "exactly one of"
    int assignment_id FK "exam / assignment"
    int student_id FK "UNIQUE per exam / per assignment"
  }
  ATTENDANCE {
    int id PK
    date date
    bool present
    int student_id FK
    int lesson_id FK "UNIQUE(student, lesson, date)"
  }
```

Django apps under `backend/apps/` (design notes in ADR-011):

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
every night  ─► demo reset: seed_demo --wipe on production (visitor changes never last)
```

Details and one-time secrets setup: [docs/deploy.md](docs/deploy.md#cicd-v03-github-actions). Decision: ADR-014.

## Repository layout

```
frontend/   Next.js app (UI, typed API client in src/lib/api)
backend/    Django + DRF API (config/ = project settings, apps/ = Django apps)
docs/       Decision log (ADRs), deploy guide
.github/    CI, production deploy, per-PR preview, nightly demo reset workflows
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
- `--wipe` deletes **all** school data and every account except non-demo superusers, then reseeds. Meant for the public demo database only (the nightly demo reset uses it); same `DEBUG=True` / `--yes-really` guard.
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
NEXT_PUBLIC_DEMO_PASSWORD=demo12345      # shown under the sign-in form; enables the one-click role buttons
```

### API client

All pages, containers and forms use `src/lib/api` (in `frontend/`) only. In the browser it calls `/api/...` on the same origin and sends the CSRF token on writes. In server components it calls the app's own origin and forwards the user's cookies, so server-rendered pages see exactly what that user is allowed to see.

Known stubs: photo upload is disabled ("coming soon") and the finance chart uses static sample data (fees arrive in v1.1).
