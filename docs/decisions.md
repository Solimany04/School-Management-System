# Decision Log (ADR)

Architecture decision records for the School Management System. Newest decisions are appended at the end.

## ADR-001: Repo reset

- Date: 2026-12-08
- Status: Accepted
- Context: The repository started as a fork of `safak/next-dashboard-ui` (Lama Dev tutorial, UI only). It contained half-finished shadcn/ui and dark mode work that diverges from the planned roadmap. The full tutorial (`safak/full-stack-school`) has a richer frontend but is tied to Prisma, Clerk and Cloudinary.
- Decision: The repo is already detached from the fork network. Revert the shadcn and dark mode commits, import the tutorial frontend without Prisma, Clerk or Cloudinary, and replace data access with a typed API client (`src/lib/api/`) backed by mocks until the Django API exists.
- Consequences: Clean base for the Django backend. Tutorial code is reference material and is credited to Lama Dev in the README (the tutorial has no license).

## ADR-002: Defer shadcn/ui and dark mode to v1.3

- Date: 2026-12-08
- Status: Accepted
- Context: A partial shadcn/ui and next-themes integration existed but was incomplete and not a priority against backend depth.
- Decision: Remove the shadcn layer and dark mode now. Re-adopt shadcn/ui as the component layer, with dark mode, in v1.3.
- Consequences: The UI uses plain Tailwind for now. Less dependency surface in v0.1.

## ADR-003: npm as the only package manager

- Date: 2026-12-08
- Status: Accepted
- Context: The repo carried both `package-lock.json` and `pnpm-lock.yaml`, which can drift apart.
- Decision: Use npm only. Delete `pnpm-lock.yaml` and keep `package-lock.json`.
- Consequences: One lockfile, simpler CI.

## ADR-004: Tutorial Docker files not imported

- Date: 2026-12-08
- Status: Accepted
- Context: The tutorial ships a Dockerfile and docker-compose for its Next.js + Postgres setup, which does not match our Django backend.
- Decision: Do not import them. Docker for Django (and Postgres) is built from scratch in v0.2.
- Consequences: No Docker in v0.1; the frontend runs with `npm run dev`.

## ADR-005: `main` becomes the default target branch

- Date: 2026-12-08
- Status: Accepted
- Context: The repository only had a `starter` branch as its base.
- Decision: Create `main` from `starter` and use it as the default target branch for pull requests.
- Consequences: Work lands on `main` via PRs; releases are tagged from `main`.

## ADR-006: Upgrade the frontend stack to latest majors

- Date: 2026-12-08
- Status: Accepted
- Context: The tutorial pinned Next.js 14.2.5, React 18 and TypeScript 5. the roadmap asks for the latest Next.js and TypeScript 7 in v0.1. Upgrading the other libraries now, before backend work starts, is cheaper than later.
- Decision: Upgrade everything to the latest stable major in one PR, one commit per library: Next.js 16 + React 19, TypeScript 7, ESLint 9 flat config, Tailwind CSS 4, zod 4 (+ @hookform/resolvers 7), recharts 3, react-toastify 11.
- Consequences:
  - Next.js 16: `params`, `searchParams` and `cookies()` are async, so pages and the mock session await them. `next lint` is gone; `npm run lint` runs the ESLint CLI.
  - Tailwind 4: config moved into CSS (`@theme` in `globals.css`); `tailwind.config.ts` deleted.
  - zod 4: forms use `useForm<z.input, unknown, z.output>` because `z.coerce` fields have an `unknown` input type.
  - ESLint stays on 9: ESLint 10 is not yet accepted by the React, import and jsx-a11y plugins bundled in `eslint-config-next`.
  - `@typescript-eslint/no-explicit-any` is a warning, not an error, until the tutorial's `data?: any` props get real types in v0.4.

## ADR-007: TypeScript 7 owns type checking; TS 6 only for ESLint

- Date: 2026-12-08
- Status: Accepted
- Context: TypeScript 7 is the native (Go) compiler. Tools that use the old TypeScript JS API may not work with it. `next build`'s type check works with TS 7 (verified: it fails on a deliberate type error). `typescript-eslint` 8.75 (used by `eslint-config-next`) refuses TS 7 (peer `typescript <6.1`).
- Decision: `typescript@^7` is the project TypeScript (`npm run typecheck`, `next build`, editor). The TS 6 API shim is installed as the alias `typescript6` (`npm:@typescript/typescript6`). `eslint.config.mjs` redirects only ESLint's `require("typescript")` to it. An npm `overrides` entry satisfies `eslint-config-next`'s optional `typescript` peer so `npm ci` works without `--legacy-peer-deps`.
- Consequences: One TypeScript version is responsible for correctness. Remove the redirect, the alias and the override once typescript-eslint supports TS 7.

## ADR-008: Monorepo layout: frontend/ and backend/

- Date: 2026-12-08
- Status: Accepted
- Context: v0.2 adds the Django backend. Vercel Services deploys several services from one repository, each from its own root directory. Keeping the Next.js app at the repository root would mix its config files with Django's.
- Decision: The owner decided on 2026-12-08 to move the frontend now: all Next.js files live in `frontend/` (moved with `git mv`, so history follows), Django lives in `backend/`. README, `docs/`, `docker-compose.yml`, `vercel.json` and `.gitignore` stay at the root. In development, `frontend/next.config.mjs` proxies `/api/*` to Django so the browser sees one origin.
- Consequences: Each side has its own dependencies, lockfile and tooling; commands run from `frontend/` or `backend/`. Open PRs touching old root paths need a rebase. CI (v0.3) runs per folder.

## ADR-009: Deploy with Vercel Services (Beta)

- Date: 2026-12-08
- Status: Accepted
- Context: One origin for the Next.js frontend and the Django API keeps session cookies simple (no cross-site setup). Vercel Services (Beta) runs several services, each with a root directory, in one Vercel project and routes paths between them (`/api/*` to Django, the rest to Next.js).
- Decision: Use Vercel Services. The root `vercel.json` defines the `frontend` service (root `frontend/`); the backend service is added in a later v0.2 PR. It is available on Hobby at no cost, so the budget rule is respected (no Vercel Pro, no new paid provider).
- Consequences: Services is Beta, so configuration or behaviour may change or break. Fallback: two separate Vercel projects (frontend and backend) with the frontend rewriting `/api/*` to the backend, which keeps the single-origin cookie setup. Record any Beta-related breakage here.

## ADR-010: Custom User with role field; hybrid session + JWT auth

- Date: 2026-12-08
- Status: Accepted (the `User.role` field was replaced by memberships in v1.1, ADR-017)
- Context: Four roles (admin, teacher, student, parent) need server-side authorization, and the browser and non-browser clients authenticate differently. The user model must be custom before the first migration.
- Decision:
  - `accounts.User(AbstractUser)` with `role` (`TextChoices`, indexed) and `updated_at`. Primary keys are integers (`BigAutoField`) everywhere, by owner decision. There is no default role: `create_user` requires one, and `create_superuser` forces `admin`, so a forgotten role fails loudly instead of silently granting access. Profile models (Teacher, Student, ...) link one-to-one to `User` and arrive in PR 3.
  - Browser: Django session cookie plus CSRF. `login` is wrapped in `csrf_protect` because DRF only enforces CSRF for already authenticated users. Login is throttled with `ScopedRateThrottle` (rate from env).
  - Services: `djangorestframework-simplejwt` 5.5.1 (access 10 min, refresh 1 day, rotation with blacklist, `role` claim). Authentication classes are `[SessionAuthentication, JWTAuthentication]`.
  - Role helpers `IsAdmin`, `IsTeacher`, `IsStudent`, `IsParent` and `HasRole(*roles)` in `apps/accounts/permissions.py`.
- Consequences:
  - Unauthenticated requests get 403, not 401, because the first authentication class (session) sends no `WWW-Authenticate` header. The frontend must treat both as "not logged in". Putting JWT first would give 401 but change the browser behaviour.
  - The blacklist app adds two tables and a DB write per refresh.
  - simplejwt 5.5.1 does not list Django 6 in its classifiers but requires only `django>=4.2`; the test suite passes on Django 6.1.

## ADR-011: Domain model: ported from the tutorial with integrity rules

- Date: 2026-12-08
- Status: Accepted (owner approved all five data-model choices, 2026-12-08)
- Context: The tutorial's Prisma schema has separate identity columns per profile, a redundant `Student.grade`, and a `Result` that can have both or neither of exam/assignment. Django apps: `core` (base model, enums), `accounts`, `people` (Parent, Teacher, Student), `academics` (Grade, SchoolClass, Subject, Lesson, Exam, Assignment, Result, Attendance), `communication` (Event, Announcement).
- Decision:
  - Identity on `User` only (`first_name` = name, `last_name` = surname, `email`). Profiles hold only profile data. There is no Admin table: `role=admin` covers it. A conditional unique constraint makes `User.email` unique when it is not blank (the tutorial had unique emails).
  - Profile primary key is the user: `user = OneToOneField(User, primary_key=True)`, so profile id equals user id. A profile's `clean()` rejects a user whose role does not match the profile type.
  - `Student.grade` is dropped; `Student.grade` is a property reading `school_class.grade`, so it can never disagree with the class.
  - `Lesson.start_time`/`end_time` are `TimeField` plus a `day`: a lesson is a weekly timetable slot, not a dated event. Dated things (exams, assignments, events) use `DateTimeField`.
  - The school week is Sunday to Thursday (owner, 2026-12-10). `Weekday` lists those five days in order; `core.models.week_start()` and `school_weekday()` map calendar dates onto it. Migration `academics.0003` moved existing Friday lessons to Sunday.
  - `Result` has a CheckConstraint `result_exactly_one_source` (exactly one of exam/assignment), a score range 0..100, and conditional unique constraints (student, exam) and (student, assignment). `Attendance` is unique per (student, lesson, date).
  - `created_at`/`updated_at` on every domain model via the abstract `TimeStampedModel`. Integer (BigAutoField) primary keys.
  - Where validation lives: (1) DB constraints for rules about one row or a unique key (checks, uniqueness): they hold even for raw SQL, bulk operations and future code paths. (2) `Model.clean()` (run by `full_clean()`) for rules that need other rows or related objects: lesson overlap per class/teacher, class capacity, attendance/result student belongs to the lesson's class, role matches profile. `save()` does not call `clean()`, so serializers and services must call `full_clean()`. (3) Services (`apps/people/services.py`) for multi-row workflows: user + profile creation in one `transaction.atomic()`, and `select_for_update()` on the class row before the capacity count so concurrent requests cannot both take the last seat.
  - Deletion: people are never hard-deleted in normal use; deactivate the `User` (`is_active=False`). Other rows use hard delete with explicit `on_delete`: `PROTECT` where history matters (a class/parent with students, a subject or teacher with lessons, a grade with classes), `CASCADE` for dependants (lesson to exams/attendance, exam to results), `SET_NULL` for a class supervisor. Revisit soft delete in v1.1 together with the audit log.
- Consequences:
  - Overlap and capacity are application-level checks: a direct `save()` skips them, and the overlap check has a small race window under concurrent writes (a Postgres exclusion constraint would close it; deferred). Capacity is race-safe only through the service.
  - Removing the `Student.grade` column means the API's `gradeId` is computed (`class.grade_id`) when serializers arrive in v0.4.
  - The API maps `first_name`/`last_name` to the frontend's `name`/`surname`, and profile/user ids are the same integer (the frontend types currently use string ids for people).

## ADR-012: Deploy Django on Vercel Services with Neon

- Date: 2026-12-08
- Status: Accepted
- Context: v0.2 PR 5 puts the Django API live next to the frontend (ADR-009), on free tiers only (roadmap budget rule).
- Decision:
  - `vercel.json` adds service `backend` (`root: backend/`, `entrypoint: config.wsgi:application`) and the rewrite `/api/(.*)` to it above the frontend catch-all. Per the Services routing docs the service receives the original path (`/api/health/`, not `/health/`), which matches our URLconf, which already lives under `api/`. There is deliberately no `backend/pyproject.toml`: when one exists without a `[project]` dependency list, Vercel installs nothing from `requirements.txt` (first preview failed with `No module named 'django'`). pytest and ruff config live in `pytest.ini` and `ruff.toml` instead.
  - WSGI, not ASGI: Vercel prefers ASGI when `ASGI_APPLICATION` is set, so that setting was removed (we have no async code or Channels). `config/asgi.py` stays for later WebSockets work (v1.2).
  - Python 3.13 via `backend/.python-version` (supported: 3.12 default, 3.13, 3.14).
  - Build: no build command. Vercel runs `collectstatic` itself when `STATIC_ROOT` is set. `STORAGES` uses WhiteNoise `CompressedManifestStaticFilesStorage` outside DEBUG (a documented supported backend).
  - Hosts: `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` from env plus `VERCEL_URL`, `VERCEL_BRANCH_URL`, `VERCEL_PROJECT_PRODUCTION_URL` (domain only, no scheme) so production and preview URLs work with no manual edits. A custom domain is added through env.
  - Database: Neon pooled `DATABASE_URL` at runtime with `DB_POOLER=True`: `CONN_MAX_AGE=0`, `DISABLE_SERVER_SIDE_CURSORS=True` (Django docs: required under transaction pooling) and psycopg `prepare_threshold=None` (no server-side prepared statements across pooled connections). `sslmode=require` comes from Neon's string (`DB_SSLMODE` forces it otherwise).
  - Migrations are never run on deploy or cold start. They run from a developer machine with `backend/scripts/manage_remote.sh migrate` against Neon's direct `DATABASE_URL_UNPOOLED`; CI takes over in v0.3. `seed_demo` runs the same way.
  - Logging goes to stdout via the root logger.
- Deployment-change flags (roadmap): none. Everything fits Vercel Hobby and Neon free: no Redis, no always-on worker, no job over 300 s, no paid service. Watch Neon free compute hours (the database auto-suspends when idle) and record any quota surprise here.
- Consequences:
  - Services is Beta (ADR-009); fallback is two Vercel projects with a frontend rewrite to the backend.
  - Open question to verify on the first deploy: static files. Vercel says it serves collected files from its CDN at `STATIC_URL`; whether `/api/static/*` reaches the CDN or the `/api/(.*)` rewrite sends it to the function is untested. Either way WhiteNoise serves them if `staticfiles/` is in the function bundle. If admin/Swagger CSS 404s, adjust (e.g. `WHITENOISE_USE_FINDERS`) and record it here.
  - Entrypoint format (`module:variable`) for a WSGI Django service is inferred from the docs examples (they show ASGI `main:app`); if the build rejects it, remove the `entrypoint` from `vercel.json` and rely on detection through `manage.py` and `WSGI_APPLICATION`.
  - Cold-start and warm timings are measured by hand (docs/deploy.md) and recorded there.
  - Resolved on the first deploy (2026-12-08): static files under `/api/static/` are served (admin CSS 200). The `module:variable` entrypoint was accepted. `/_next/image` returns 404 under Services, so the frontend uses `images.unoptimized` (PR #8).

## ADR-013: Multi-tenancy (multi-school SaaS)

- Date: 2026-12-08
- Status: Implemented in v1.1 as a shared schema with a `school` foreign key (moved forward from v2.1). See ADR-017. The text below is the original note: user email and phone stayed globally unique, because one login can belong to several schools.
- Context: The owner plans to make the system multi-tenant, so that several schools share one deployment with isolated data. Today every table holds one implicit school.
- Options to weigh when it is designed:
  - **Shared schema with a `school` foreign key** on every tenant-owned model, plus a tenant-scoped manager or queryset and middleware that resolves the tenant from the subdomain or the user. This is the simplest option, works with Neon's pooled connections, and fits the existing role-scoped querysets. The risk is a missed filter leaking data, mitigated by a base `TenantModel`, scoped managers, tests per tenant, and optionally Postgres row-level security.
  - **Schema per tenant** (django-tenants). This gives strong isolation, but it relies on `search_path` per connection, which conflicts with PgBouncer transaction pooling on Neon's pooled URL, and migrations run once per tenant.
  - **Database per tenant** (a Neon project or branch each). This gives the strongest isolation, but it is heavy to operate and limited by free-tier quotas.
  - Leaning: shared schema with a `school` foreign key.
- Consequences now (cheap to respect, saves a painful migration later):
  - New uniqueness rules should be written so they can become per-school. Examples: class name, subject name, user email and phone are globally unique today; under tenancy they become unique per school.
  - Keep data access going through querysets and services that can gain a tenant filter in one place (the role-scoped querysets planned for v0.4).
  - The demo seed should be able to create a second school.
  - Per-school settings (owner, 2026-12-10): each school's admin chooses from the dashboard what students may see about their classmates. Until tenancy exists the fixed default is name, surname and photo only (`apps/people/visibility.py`, used by `GET /api/students/classmates/`). Private fields (address, birthday, blood type, phone, parent) can never be exposed by a setting. The tenancy work moves this default into a per-school settings model.
  - Target schools are primary and secondary (owner, 2026-12-10). A student belongs to one class and attends only that class's lessons, and results and attendance enforce it. University-style credit hours, where a student takes courses with other classes, are out of scope. Supporting them would need an enrollment model (student ↔ lesson or course) in place of the class link.
- Scope: a portfolio demo with sample schools; commercial use is out of scope (owner, 2026-12-08).

## ADR-014: CI/CD with GitHub Actions; Actions owns all deploys

- Date: 2026-12-10
- Status: Accepted (owner chose "GitHub Actions deploys" over keeping Vercel's Git integration, 2026-12-09)
- Context: Through v0.2 Vercel's Git integration deployed every push without running tests, and migrations were a manual step that was easy to forget. The roadmap's v0.3 asks for lint, type check and tests in CI, deploys on push to `main`, a preview per PR with its own Neon branch, and migrations as a controlled deploy step.
- Decision:
  - **CI** (`ci.yml`, every PR and push to `main`): the frontend job runs `npm ci`, ESLint, TS 7 `tsc --noEmit` and `next build`. The backend job runs ruff (lint + format check), `makemigrations --check`, `check --deploy --fail-level WARNING` with `DEBUG=False`, and pytest against a Postgres 17 service container (our integrity rules are Postgres constraints, so not SQLite). `security.W021` (HSTS preload) is silenced in settings because preload needs a domain we own.
  - **Production** (`deploy-production.yml`): triggered by `workflow_run` when CI succeeds on a push to `main`, and it checks out `workflow_run.head_sha` (the exact commit CI tested). Order: `migrate` against Neon's direct URL, then `vercel deploy --prod`, then a `/api/health/` smoke test. Migrations follow expand/contract: additive first, destructive changes only in a later release, so the old code tolerates the new schema during the gap. `concurrency` queues deploys and never cancels one mid-migration. `NEON_DIRECT_URL` is a secret of the GitHub environment `production`, readable only by jobs that declare it.
  - **Previews** (`preview.yml`): for each same-repo PR, `neondatabase/create-branch-action` creates or reuses the branch `preview/pr-<n>` from production (copy-on-write, expires after 14 days as a safety net). It migrates the branch, then runs `vercel deploy --env DATABASE_URL=<branch pooled URL> --env DB_POOLER=True` and upserts a PR comment with the link. When the PR closes, the branch is deleted. Fork PRs are skipped because they get no secrets.
  - `vercel.json` has `git.deploymentEnabled: false`, so Vercel never deploys by itself.
  - Remote build (`vercel deploy`, not `vercel build` + `--prebuilt`): prebuilt output for Services (Beta) with a Python service is undocumented, and the remote build is the one already proven in v0.2.
- Deployment-change flags (roadmap): none. GitHub Actions is free for this public repo, and Neon free allows 10 branches per project, with idle computes suspended.
- Consequences:
  - Production changes only when CI is green. A missing secret fails the run before anything ships (seen on the first run: an empty `NEON_DIRECT_URL` stopped migrate and production stayed on the last good deploy).
  - Every deploy builds twice: once in CI (`next build`) and once on Vercel. That's acceptable for the minutes involved.
  - The smoke test hits the production domain, so if promotion failed it would still see the previous deploy answering 200. A future `/api/health/` returning the git SHA would close that gap.
  - Preview data starts as a copy of production (demo data only, no real people). Revisit masking (`create-branch-action` supports masking rules) if real data ever lands in production.
  - Tags and GitHub releases stay manual (the owner publishes them).

## ADR-015: REST API design for full CRUD (v0.4)

- Date: 2026-12-10
- Status: Accepted (owner approved the v0.4 plan, 2026-12-10)
- Context: v0.4 exposes all 14 entities over REST and moves the frontend off mocks. Every permission has to hold on the server, and the frontend expects camelCase JSON, numeric ids and the filters/search/pagination its list pages already use. Multi-tenancy (ADR-013) is coming, so row scoping must live in one place a school filter can join later.
- Decision:
  - **Scoping in the model layer.** Every model's manager is a `ScopedQuerySet` with `for_user(user)` that returns only the rows that user may see (admin: all; teacher: their classes/lessons; student: own class and own rows; parent: their children's). The default is `none()`, so a new model is closed until it opts in. A base `ScopedModelViewSet` always reads through `for_user`, so a row out of scope is a 404 (its existence isn't leaked), not a 403. The tenant filter will be added in `for_user`.
  - **Role permissions per ViewSet.** `RolePermission` reads `read_roles` and `write_roles` (default: every role reads, admin writes). Teachers can also write exams, assignments, results and attendance, but only for lessons they teach (`check_own_lesson`, plus a `can_write_object` hook for updates and deletes). Lessons and the timetable stay admin-only.
  - **Model validation is the single source of truth.** `CleanModelSerializer` runs `full_clean()` before saving, so the v0.2 integrity rules (lesson overlap, class capacity, result has exactly one of exam/assignment, score 0–100, student in the lesson's class, unique attendance) return a 400 keyed by API field name instead of a 500 from the database. DRF's auto unique validators are off where they mishandle conditional constraints (`Result`). A `ProtectedError` on delete becomes 409 Conflict.
  - **Explicit camelCase.** Serializers declare fields with `source=` (for example `classId = PrimaryKeyRelatedField(source="school_class")`) instead of a global camelCase renderer. The contract is visible in code and in the OpenAPI schema.
  - **People are deactivated, not deleted.** `DELETE /api/teachers|students|parents/<id>/` sets `is_active=False` in a transaction. Inactive people drop out of lists and stop counting toward class capacity, while results and attendance history stay intact. User and profile are created and updated together in `services.py` (`transaction.atomic`; a class move locks the target class).
  - **Read helpers for the UI.** `/api/lookups/*` gives small unpaginated option lists for form selects (scoped like everything else). `/api/dashboard/*` gives aggregates (role counts, gender counts, weekly attendance Sun–Thu). `/api/students/classmates/` gives a student a minimal card for each classmate (name, surname and photo; the allowed fields are in `apps/people/visibility.py`, per-school settings later under ADR-013).
  - **Bulk attendance.** `POST /api/attendance/bulk/` marks a whole class for one lesson and date in one transaction, as an upsert per student (re-submitting corrects marks). Every student must be an active member of the lesson's class; one bad row rejects the batch. The dashboard's create-attendance form is a class roster built on it.
  - **Lists**: page-number pagination (`page`, `page_size`, max 100), `search`, `ordering`, and django-filter filters named like the UI's query params (`classId`, `teacherId`, `studentId`, …).
  - **Frontend**: one typed client (`frontend/src/lib/api`). In the browser it calls same-origin `/api` with the CSRF token. In server components it forwards the visitor's cookies, so a server-rendered page sees exactly what that user may see. `src/proxy.ts` sends visitors without a session to `/sign-in` (UX only; the API is the guard). The mocks were removed (owner's choice) and local dev runs against Django.
- Deployment-change flags (roadmap): none.
- Consequences:
  - 332 backend tests, including a read/write matrix per role for every endpoint.
  - A forgotten `for_user` override fails closed (empty lists), not open.
  - Explicit serializer fields mean more code per entity, but renaming a model field can't silently change the API.
  - Deactivated usernames stay taken. Reactivation is a later admin feature.

## ADR-016: v1.0 production readiness and a self-healing public demo

- Date: 2026-12-10
- Status: Accepted (owner approved the v1.0 plan and chose the nightly reset, 2026-12-10)
- Context: v1.0 is the first version shown to interviewers. Most production settings (HSTS, secure cookies, `check --deploy` in CI, WhiteNoise, pooled DB) landed in v0.2 and v0.3. What was left: HTML error pages and the browsable API leaking into a JSON API, two-week sessions, no guard against N+1 queries, and a public demo whose logins can delete everything.
- Decision:
  - **JSON everywhere under `/api/`.** `handler404` / `handler500` answer `{"detail": ...}` like DRF does; the Django admin keeps its HTML pages. The browsable API renderer is DEBUG only.
  - **Sessions last one school day** (`SESSION_COOKIE_AGE` = 8 hours, overridable), because school computers are shared.
  - **One version number.** `config.__version__` feeds the OpenAPI docs and `/api/health/`, so a deploy can be checked against the release it was meant to ship (narrows the gap noted in ADR-014).
  - **Security headers on Next.js pages**: `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, a `Permissions-Policy` that denies camera, microphone and location; no `X-Powered-By`. A Content-Security-Policy is left for later: inline styles from the chart and calendar libraries would need nonces or `unsafe-inline`.
  - **N+1 guards as tests.** For every list and dashboard endpoint and every role, the test counts queries with one batch of data, adds two more, and asserts the count is unchanged (`django_assert_num_queries`). It does not hard-code numbers, so new fields don't break it; only a per-row query does.
  - **Self-healing demo.** `seed_demo --wipe` deletes all school data and every account except non-demo superusers, then reseeds in one transaction. `demo-reset.yml` runs it against production every night (01:00 UTC) and on demand, in the same concurrency group as the production deploy so it never overlaps a migration. Chosen over read-only demo accounts (interviewers couldn't try CRUD) and no protection.
  - **Demo UX**: one-click role logins on the sign-in page, a "Sample data" label on the finance chart until fees exist (v1.1), a 404 page and a dashboard error boundary.
- Deployment-change flags (roadmap): none. Scheduled Actions are free for a public repo; the reset is a few seconds of Neon compute per night.
- Consequences:
  - Anything a visitor does lasts at most a day. The production database must only ever hold demo data; once real schools arrive (ADR-013), the reset moves to a separate demo deployment.
  - GitHub pauses scheduled workflows after 60 days without commits; it has to be re-enabled from the Actions tab.
  - `admin1` is a Django superuser, so a visitor can open `/api/admin/` and change any account there, including the owner's. The nightly wipe repairs demo accounts but not a changed owner account. Open question for v1.1: make the demo admin a non-superuser.
  - Closed in v1.1 (ADR-017): `admin1` is now the manager of Demo School A, and no demo account is staff or superuser, so none can open Django admin. The seed also removes the rights an earlier seed gave `admin1`.

## ADR-017: Multi-school tenancy as built (v1.1)

- Date: 2026-12-13
- Status: Accepted (owner approved the v1.1 plan, 2026-12-13). Implements ADR-013.
- Context: Several schools share one deployment and must never see each other's data. One person can work or have children in more than one school, with a different role in each.
- Decision:
  - **Shared schema.** `School` and `SchoolSettings` (one row per school). Every school-owned model inherits `TenantModel`, which adds a `school` foreign key (`PROTECT`). `Teacher` and `Parent` profiles stay global; they belong to a school through a membership. A `Student` has a `school` column too.
  - **Integrity.** `TenantModel.clean()` rejects a foreign key that points into another school. Grade level, subject name and class name are unique per school. Username, email and phone stay globally unique.
  - **Roles are rows.** `Role` has a `portal` (staff, guardian, student) and a `reach` (which rows it may read). A check constraint caps guardians at `own_children` and students at `self`, and keeps staff off both. Each school gets four default roles that cannot be deleted: manager, teacher, guardian, student.
  - **Membership** (user, school, role) replaces `User.role`. The old values were copied by a data migration before the column was dropped. The API still reports `admin`, `teacher`, `student` or `parent`, derived from the active membership.
  - **Request context.** User plus active membership. The chosen id lives in the session (`membership_id`) or in a JWT claim. It is only a hint: every request checks that the membership is active and the school is not suspended. `POST /api/auth/act-as/` switches school for a session; a JWT client asks for a new token with `membershipId`.
  - **Scoping.** `for_user(ctx)` filters by school first, then by reach. Writable relation fields are limited to the caller's school, so another school's id gets the same answer as an id that never existed.
  - **Deactivate means end the membership.** "Deleting" a person removes them from this school only. The account is switched off when no active membership is left.
  - **Platform admin** is a flag on the user, not a membership (ADR-018).
  - **Isolation is tested as a matrix.** Every list endpoint is collected from the URL config and called by each kind of user against a second full school. Detail reads, writes with foreign ids and relation fields are tested too.
- Waits for v1.2: stage, grade and class reach with `MembershipScope` (these roles see nothing today), permission codes and a role editor, profiles on the membership, phone or email login methods, and the school and family picker UI.
- Consequences:
  - A missed filter would leak data. The base queryset returns nothing by default and the matrix covers new list endpoints automatically. Postgres row-level security was not added.
  - A shared teacher's or parent's name and phone are one record, so an edit in one school shows in the other.
  - The web app has no school switcher yet. A user with two schools lands in the first one.

## ADR-018: Audit log and permission requests

- Date: 2026-12-13
- Status: Accepted (owner approved the v1.1 plan, 2026-12-13)
- Context: With several schools, we need to know who changed what. Some actions affect more than one school, so one manager must not do them alone.
- Decision:
  - **Append-only audit log.** `AuditLog` stores school, actor, membership used, action, target, before and after, IP and request id. The model and queryset refuse update and delete, and a Postgres trigger refuses them for raw SQL too. The one exception: the actor and membership links may be set to NULL (`SET_NULL` when a user is deleted); `actor_label` keeps the name.
  - **Automatic recording.** The CRUD base viewset records every create, update and delete in the same transaction as the change. Bulk attendance, settings changes, platform actions, permission request steps and auth events (login, failed login, logout, act-as, token) are recorded too. Fields whose names contain password, token or secret are dropped.
  - **Request id.** Middleware gives every request an id, returns it as `X-Request-ID` and stores it on the log row.
  - **Reading.** A manager reads their school's log (`/api/audit-log/`). The platform admin reads all of it (`/api/platform/audit-log/`).
  - **Platform admin.** `User.is_platform_admin`, with its own API under `/api/platform/` (list, create, edit and suspend schools; decide requests). It has no membership, so school endpoints refuse it.
  - **Permission requests.** A manager files a request (action type, target, reason). The platform admin approves or rejects (a rejection needs a note), then executes. The row is locked while it changes state, so it cannot run twice. Action types live in a code registry. v1.1 has one: reset the password of a user who belongs to more than one school. The temporary password is shown once in the execute response and stored nowhere.
  - **Read-only platform demo.** `platform1` is a public login, so it may only read the platform API and does not see IP addresses (`User.is_demo_readonly`). The project coordinator chose this on the owner's behalf; it is one flag, set by the seed, and easy to flip.
- Consequences:
  - The log only grows, including on the public demo, where the nightly reset keeps it. A retention rule is needed before real use.
  - Changes made in Django admin or by management commands are not recorded automatically.
  - Demo managers (`admin1`, `admin2`) are public logins and can read their school's log, including visitors' IP addresses. Only the platform demo hides them. To fix.
  - ADR-011 planned to revisit soft delete with the audit log. v1.1 did not add it: people are deactivated per school, and other deletes keep their old values in the log.

## ADR-019: Working week, school hours and classmate visibility are per school

- Date: 2026-12-13
- Status: Accepted (owner, 2026-12-11)
- Context: International schools work other days and hours than the Sunday to Thursday week, and each school decides what students see about classmates.
- Decision: `SchoolSettings` holds `working_days`, `day_starts_at`, `day_ends_at` and `classmate_fields`. Sunday to Thursday, 07:30 to 15:00, is only the default. A lesson must fall on a working day and inside school hours. Classmate fields come from a fixed allow-list in code (name, surname, photo, email), so no setting can expose a phone, address or birthday. The manager changes them with `PATCH /api/school/settings/`, and each change is audit-logged. The lesson form and timetable read the week from `GET /api/school/`.
- Consequences: Changing the week never rewrites saved lessons. An old lesson outside it still shows, and must be moved the next time it is edited. This replaces the fixed school week in ADR-011.
