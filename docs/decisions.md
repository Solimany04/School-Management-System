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
