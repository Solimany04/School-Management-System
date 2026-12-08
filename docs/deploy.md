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

Leave `NEXT_PUBLIC_USE_MOCKS` **unset**. It defaults to mocks on (`frontend/src/lib/api/client.ts`), and the frontend is not wired to the real API until v0.4, so the live site keeps showing mock data. The backend is reachable and testable directly at `/api/...`.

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
**On Windows (PowerShell), with Docker Desktop**, you don't need a local Python. This runs the helper inside the backend image:
```powershell
$env:NEON_DIRECT_URL = '<DATABASE_URL_UNPOOLED value>'
docker compose run --rm --no-deps -e NEON_DIRECT_URL backend bash scripts/manage_remote.sh migrate
docker compose run --rm --no-deps -e NEON_DIRECT_URL -e DEMO_PASSWORD='<same value as in Vercel>' backend bash scripts/manage_remote.sh seed_demo --yes-really
```
`--no-deps` skips the local Postgres container. The connection string stays in your shell, never in a file.

Re-run `migrate` after every deploy that adds migrations (before or right after the deploy; additive migrations are safe in either order). CI will take over this step in v0.3. `seed_demo` is safe to re-run; changing `DEMO_PASSWORD` and re-running updates the demo logins.

### 6. Verify
1. `https://<your-domain>/api/health/` returns `{"status":"ok"}` (503 `db_unavailable` = check `DATABASE_URL`).
2. `https://<your-domain>/api/docs/` shows Swagger UI.
3. `https://<your-domain>/api/admin/login/` renders with CSS (checks static files under `/api/static/`).
4. Log in as `admin1` (Django admin at `/api/admin/`, or Swagger: `GET /api/auth/csrf/`, then `POST /api/auth/login/` with the `X-CSRFToken` header). Then `GET /api/auth/me/` returns role `admin`.
5. The site's own pages load (mock data). Login through the Next.js UI is not wired until v0.4.

Preview deployments get their own `*.vercel.app` URL, which Django trusts through `VERCEL_URL`. They share the same Neon database unless you add per-preview branches (v0.3). Vercel Deployment Protection may put a login wall in front of preview URLs; that is a Vercel setting, not Django.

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
|  | cold (Neon asleep) | /api/health/ |  |  |  |  |
|  | cold function, Neon awake | /api/health/ |  |  |  |  |
|  | warm | /api/health/ |  |  |  |  |
|  | warm | /api/schema/ |  |  |  |  |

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
