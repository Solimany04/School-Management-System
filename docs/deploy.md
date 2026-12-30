# Deploying to Vercel + Neon

One Vercel project, two services (see ADR-009 and ADR-012): the Next.js `frontend/` and the Django `backend/`, on one domain. `/api/*` goes to Django, everything else to Next.js. Database: Neon free Postgres.

`vercel.json` (repo root) is the source of truth for the service layout. Nothing here needs a paid plan.

## One-time setup

### 1. Create the Vercel project
1. Vercel dashboard > Add New > Project > import the GitHub repo. Hobby plan.
2. Leave **Root Directory** empty (the repository root) so Vercel reads the root `vercel.json`. Because `vercel.json` defines `services`, the per-service roots (`frontend/`, `backend/`) come from the file, not from the dashboard. If the preset picker forces a choice, pick "Other" and do not set build/install commands in the dashboard (top-level build keys are not valid in services mode; they live inside each service).
3. Settings > Environment Variables: tick **Enable access to System Environment Variables** (Django reads `VERCEL_URL`, `VERCEL_BRANCH_URL`, `VERCEL_PROJECT_PRODUCTION_URL`).
4. Do not deploy yet if you want the database ready first (step 2), but a first deploy before the DB exists is harmless; `/api/health/` will just answer 503.

### 2. Add Neon
1. Project > Storage (or Marketplace) > Neon > Add, **Free plan**. Connect it to this project for Production and Preview.
2. Vercel adds these variables (Neon docs): `DATABASE_URL` = pooled (PgBouncer) string, `DATABASE_URL_UNPOOLED` = direct string, plus `PG*`/`POSTGRES_*`.
3. Django reads `DATABASE_URL` automatically (the pooled one). Keep the `?sslmode=require` Neon puts in the string.
4. Copy `DATABASE_URL_UNPOOLED` from the Neon/Vercel dashboard for the migration step. Do not paste it into any file in the repo.

### 3. Set environment variables (Settings > Environment Variables)

| Name | Value | Why |
| --- | --- | --- |
| `SECRET_KEY` | long random string: `python -c "import secrets;print(secrets.token_urlsafe(60))"` | signs sessions/tokens; required |
| `DEBUG` | `False` | production mode (also the default) |
| `DB_POOLER` | `True` | `DATABASE_URL` is the pooled string: disables server-side cursors and prepared statements |
| `DEMO_PASSWORD` | a password you choose (12+ chars) | needed by `seed_demo` (demo logins are public on a portfolio site: do not reuse a real password) |
| `ALLOWED_HOSTS` | only if you add a custom domain, e.g. `school.example.com` | `*.vercel.app` hosts are added automatically |
| `CSRF_TRUSTED_ORIGINS` | only for a custom domain: `https://school.example.com` | same |
| `SECURE_HSTS_SECONDS` | optional; default 3600. Raise (e.g. 31536000) when the domain is final | HSTS |

Optional frontend variable: `NEXT_PUBLIC_DEMO_PASSWORD` (the demo password shown under the sign-in form; set it to the same value as `DEMO_PASSWORD` for a public demo). Since v0.4 the frontend talks only to the real API; there are no mocks.

### 4. First deploy
Push the branch / merge to `main` (or use the dashboard Deploy button). Vercel builds both services; for Django it detects `backend/manage.py`, installs `requirements.txt`, and runs `collectstatic` automatically. There is no migration step in the build (on purpose).

### 5. Migrate and seed (from your machine, against Neon's direct URL)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # once
pip install -r requirements.txt
export NEON_DIRECT_URL='<DATABASE_URL_UNPOOLED value>'
./scripts/manage_remote.sh migrate
DEMO_PASSWORD='<same value as in Vercel>' ./scripts/manage_remote.sh seed_demo --yes-really
./scripts/manage_remote.sh showmigrations | grep '\[ \]' || echo "all applied"
```
The helper refuses a `-pooler` URL, sets `DEBUG=False` and `sslmode=require`. Equivalent without the helper: `DATABASE_URL=<unpooled> DEBUG=False SECRET_KEY=x python manage.py migrate`.
**On Windows (PowerShell), with Docker Desktop**, you don't need a local Python. One-time setup: `Copy-Item backend\.env.example backend\.env` and `docker compose build backend` (Compose needs the env file to exist even though these commands override its values). Then:
```powershell
$env:NEON_DIRECT_URL = '<DATABASE_URL_UNPOOLED value>'
docker compose run --rm --no-deps -e DEBUG=False -e SECRET_KEY=one-off-admin-command -e DATABASE_URL=$env:NEON_DIRECT_URL backend python manage.py migrate
docker compose run --rm --no-deps -e DEBUG=False -e SECRET_KEY=one-off-admin-command -e DATABASE_URL=$env:NEON_DIRECT_URL -e DEMO_PASSWORD=<same value as in Vercel> backend python manage.py seed_demo --yes-really
```
This calls `manage.py` directly instead of `manage_remote.sh`. (Before `.gitattributes` forced LF on `*.sh`, a Windows checkout gave the script CRLF line endings and bash failed with `set: pipefail: invalid option name`.) Never paste the connection string into chats or issues; if it leaks, reset the `neondb_owner` password in the Neon console.
`--no-deps` skips the local Postgres container. The connection string stays in your shell, never in a file.

Since v0.3 the production pipeline runs `migrate` before every deploy (see **CI/CD** below), so the manual commands above are only for the first setup, `seed_demo`, and emergencies. `seed_demo` is safe to re-run; changing `DEMO_PASSWORD` and re-running updates the demo logins.

### 6. Verify
1. `https://<your-domain>/api/health/` returns `{"status":"ok","version":"<app version>"}` (503 `db_unavailable` = check `DATABASE_URL`).
2. `https://<your-domain>/api/docs/` shows Swagger UI.
3. `https://<your-domain>/api/admin/login/` renders with CSS (checks static files under `/api/static/`).
4. Log in as `admin1` (Django admin at `/api/admin/`, or Swagger: `GET /api/auth/csrf/`, then `POST /api/auth/login/` with the `X-CSRFToken` header). Then `GET /api/auth/me/` returns role `admin`.
5. Sign in at `/sign-in` as `admin1`; the dashboard shows the seeded school.

Preview deployments get their own `*.vercel.app` URL, which Django trusts through `VERCEL_URL`. They share the same Neon database unless you add per-preview branches (v0.3). Vercel Deployment Protection may put a login wall in front of preview URLs; that is a Vercel setting, not Django.

## CI/CD (v0.3, GitHub Actions)

- `.github/workflows/ci.yml` runs on every PR and push to `main`: frontend lint, TS 7 type check, build; backend ruff, missing-migration check, `check --deploy`, pytest on Postgres 17.
- `.github/workflows/deploy-production.yml` runs when CI passes on `main`: `migrate` against Neon's direct URL, then `vercel deploy --prod`, then a `/api/health/` smoke test. Actions > Deploy production > **Run workflow** re-deploys by hand.
- `.github/workflows/preview.yml` runs on every PR from this repo: creates (or reuses) Neon branch `preview/pr-<n>` from production, migrates it, runs `vercel deploy` with `DATABASE_URL` overridden to the branch's pooled URL, and comments the link on the PR. Closing the PR deletes the branch; Neon also expires it after 14 days as a safety net (the next push recreates it).
- `vercel.json` sets `git.deploymentEnabled: false`, so Vercel never deploys on its own; these two workflows are the only way anything ships.
- `.github/workflows/demo-reset.yml` (v1.0) runs every night at 01:00 UTC (03:00 Cairo) and by hand (Actions > Demo reset > **Run workflow**): `seed_demo --wipe --yes-really` against production. It deletes the two demo schools' data and accounts, then reseeds, in one transaction. It keeps non-demo superusers, platform admins, people who also belong to another school, and the audit log. Shares the `deploy-production` concurrency group, so it never overlaps a migration. GitHub pauses scheduled workflows after 60 days without commits; re-enable it from the Actions tab.
- If the Neon integration in Vercel has its own "create a branch per preview" option turned on, turn it off: the workflow owns preview branches.

### One-time setup (GitHub repo > Settings)
1. **Secrets and variables > Actions > Repository secrets**:
   - `VERCEL_TOKEN`: create at vercel.com > Account Settings > Tokens (scope: your Hobby account; set an expiry and note it).
   - `VERCEL_PROJECT_ID`: Vercel > project > Settings > General > Project ID (`prj_...`).
   - `VERCEL_ORG_ID`: Vercel > Account Settings > General > your ID (`team_...`). The pair also appears in `.vercel/project.json` after `vercel link`.
2. **Environments > New environment** `production`. Under *Environment secrets* add `NEON_DIRECT_URL` = the `DATABASE_URL_UNPOOLED` value (the host without `-pooler`), and `DEMO_PASSWORD` = the same value as in Vercel (used by the nightly demo reset). Optional: *Deployment branches and tags* > Selected branches > `main`.
3. For previews: repository secret `NEON_API_KEY` (Neon console > Account settings > API keys) and repository **variable** `NEON_PROJECT_ID` (Neon > project > Settings > General, e.g. `cool-name-123456`).
4. Optional: repository variable `PRODUCTION_URL` if the site moves to a custom domain (the smoke test uses it).

## Measuring cold start and warm requests
Run after at least 15 minutes idle (first run = cold), then again immediately (warm):
```bash
URL=https://<your-domain>/api/health/
for i in 1 2 3; do
  curl -s -o /dev/null -w "total=%{time_total}s connect=%{time_connect}s ttfb=%{time_starttransfer}s http=%{http_code}\n" $URL
done
```
Cross-check in Vercel > project > Logs / Observability (filter the `backend` service): duration and the cold-start flag for each invocation. `/api/health/` opens a DB connection, so it includes Neon's own wake-up (the free compute suspends after ~5 minutes idle, adding about a second). To separate the two, also time `GET /api/schema/` (no DB).

| Date | Case | Endpoint | total (s) | ttfb (s) | Vercel duration | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-08 | first call after deploy | /api/health/ | ~1.8 |  |  | measured from a browser in Cairo |
| 2026-12-08 | warm (5 calls) | /api/health/ | 0.84-0.87 |  |  | new DB connection per request (`CONN_MAX_AGE=0`) |
| 2026-12-08 | warm | /api/schema/ | 0.20 |  |  | no DB: the gap to /api/health/ is the DB connect |
| 2026-12-08 | token + me | /api/auth/token/ + /api/auth/me/ | 2.8-5.0 |  |  | password hashing + several DB round trips |

**Finding (2026-12-08):** responses carry `x-vercel-id: fra1::iad1::...`: the edge is Frankfurt but the function runs in **iad1 (Washington)**, while Neon is in **eu-central-1 (Frankfurt)**. Every DB round trip crosses the Atlantic, and each request opens a fresh TLS connection. Fix: Vercel > Settings > Functions > Function Region = `fra1` (Frankfurt) to sit next to Neon, then re-measure. A later experiment: `CONN_MAX_AGE` > 0 with `CONN_HEALTH_CHECKS`, since Fluid compute reuses instances.

## Limits (free tiers)
- Vercel Hobby: personal, non-commercial; function max duration 300 s; no local disk; Python cold starts. Services is Beta. Quotas reset monthly.
- Neon free: compute-hours per month, small storage, auto-suspend when idle. The demo is used around interviews, so this is fine; if the compute-hour quota runs out the database pauses until the window resets.
- Django bundle limit 500 MB uncompressed (we are far below).

## Troubleshooting
- `DisallowedHost`: the request's host is not in `ALLOWED_HOSTS`. Custom domain? Add it to `ALLOWED_HOSTS`. System variables not enabled? Do step 1.3.
- 403 CSRF on login from a custom domain: add `https://domain` to `CSRF_TRUSTED_ORIGINS`.
- Static files 404 under `/api/static/`: see ADR-012 consequences (Vercel serves `STATIC_URL` from the CDN; WhiteNoise is the fallback inside the function).
- Redirect loop: `SECURE_SSL_REDIRECT` relies on `X-Forwarded-Proto`; set `SECURE_SSL_REDIRECT=False` temporarily to confirm, then investigate.
- Local check of production settings: `DEBUG=False SECRET_KEY=... ALLOWED_HOSTS=localhost python manage.py check --deploy`.

## Sources
- https://vercel.com/docs/services, /docs/services/config-reference, /docs/services/routing
- https://vercel.com/docs/frameworks/full-stack/django, /docs/functions/runtimes/python
- https://vercel.com/docs/environment-variables/system-environment-variables
- https://neon.com/docs/guides/vercel-managed-integration
