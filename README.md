# School Management System

A role-based school management dashboard (admin, teacher, student, parent) covering teachers, students, parents, classes, subjects, lessons, exams, assignments, results, attendance, events and announcements.

The goal is a real, deployed system with a hand-written Django backend. The frontend currently runs against a typed API client backed by mock data, so the UI can be developed and demoed before the backend exists.

## Stack

Current (v0.1):

- Next.js 16 (App Router, Turbopack), React 19, TypeScript 7 (native compiler)
- Tailwind CSS 4, recharts 3, react-big-calendar, react-calendar
- react-hook-form + zod 4, react-toastify 11
- ESLint 9 (flat config, `eslint-config-next`)
- Typed API client in `src/lib/api/` with an in-memory mock backend

Planned:

- Django + Django REST Framework, PostgreSQL, drf-spectacular (OpenAPI), django-filter, pytest-django
- Hybrid auth: Django session cookie for the browser, JWT for services
- Docker Compose for local development; deployment on Vercel + Neon
- shadcn/ui and dark mode (v1.3)

See [CLAUDE.md](CLAUDE.md) for the full roadmap and [docs/decisions.md](docs/decisions.md) for the decision log (ADRs).

## Origin and credit

This project started from the UI tutorial by **Lama Dev**:

- [safak/next-dashboard-ui](https://github.com/safak/next-dashboard-ui): the original fork (UI only).
- [safak/full-stack-school](https://github.com/safak/full-stack-school): the full tutorial (Next.js, Prisma, Clerk, Cloudinary), used as the reference for pages, forms, containers and the data model.

The tutorial repositories have no license file, so no license is granted here for that code. It is credited to Lama Dev and is not presented as original work. Prisma, Clerk and Cloudinary were removed; data access goes through our own API client and will be served by Django.

## Running locally

```bash
npm install
npm run dev
```

Open http://localhost:3000. By default the app runs against mocks.

Other scripts: `npm run typecheck` (TypeScript 7, `tsc --noEmit`), `npm run lint`, `npm run build`, `npm start`.

Requires Node.js 20.9 or newer (Next.js 16).

### Choosing a role

The mock session defaults to an admin. Pick another role in `.env.local` and restart the dev server (the value is inlined at build time):

```
NEXT_PUBLIC_MOCK_ROLE=teacher   # admin | teacher | student | parent
```

You can also sign in at `/sign-in` with `admin1`, `teacher1`, `student1` or `parent1` and any password. The mock stores this in a `mock_user` cookie, which takes precedence over the env var.

### API client

All pages, containers and forms use `src/lib/api` only. `USE_MOCKS` defaults to true; set `NEXT_PUBLIC_USE_MOCKS=false` to call the Django API under `/api` once it exists. Mock data lives in server memory and resets on restart.

Known stubs: photo upload is disabled ("coming soon"), passwords are ignored by the mock, and the finance chart uses static sample data.
