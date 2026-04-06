# Cyprus Dashboard — deployment

## Monorepo layout

- `services/analytics` — FastAPI, pandas ETL, SQLite, Google Drive sync.
- `apps/web` — Next.js UI (Vercel).

## Python analytics API

1. Build and run with Docker (see `services/analytics/Dockerfile`) or `uvicorn app.main:app --host 0.0.0.0 --port 8000` from `services/analytics` with `PYTHONPATH=/path/to/services/analytics` or `pip install -e .` if you add a package.

2. Copy `services/analytics/.env.example` to `.env` and set:

   - `API_SECRET` — optional; if set, all routes require `Authorization: Bearer <token>`.
   - `LOCAL_XLSX_PATH` — absolute path to `Bazaraki MAR2026.xlsx` for local ingest, **or**
   - Google Drive: `GOOGLE_SERVICE_ACCOUNT_JSON` (JSON string **or** path to a key file), plus either `DRIVE_FILE_ID` **or** `DRIVE_FOLDER_ID` with `DRIVE_FILENAME`.

3. **Google Drive (service account)**

   - In Google Cloud: enable **Drive API**, create a **service account**, create a JSON key.
   - Share the target file or folder with the service account email (Viewer is enough).
   - Put the JSON in `GOOGLE_SERVICE_ACCOUNT_JSON` or mount it and pass the file path.

4. Ingest data: `POST /sync` (with Bearer token if `API_SECRET` is set). This downloads the workbook (or reads `LOCAL_XLSX_PATH`), cleans sheets, and fills SQLite.

5. Health: `GET /health` returns `synced_at` from metadata.

## Next.js on Vercel

1. Import the `apps/web` directory as the Vercel project root (or set **Root Directory** to `apps/web` in a monorepo).

2. Environment variables (see `apps/web/.env.example`):

   - `ANALYTICS_API_URL` — public HTTPS URL of the Python API.
   - `ANALYTICS_API_SECRET` — same value as Python `API_SECRET` if used.

3. Optional **Cron** (`vercel.json` schedules `GET /api/sync` daily):

   - Set `CRON_SECRET` in Vercel; Vercel Cron will send `Authorization: Bearer <CRON_SECRET>`.
   - The route forwards to the Python `POST /sync` using `ANALYTICS_API_SECRET`.

4. Local development: run the API on port 8000 and set `ANALYTICS_API_URL=http://localhost:8000` in `apps/web/.env.local` (Next.js reads this for server-side API routes).

---

## Vercel: step-by-step (this monorepo)

1. **Deploy the Python API first** (any host with HTTPS + persistent disk). Use [services/analytics/docker-compose.yml](services/analytics/docker-compose.yml) locally; in production mount a volume so `DATABASE_PATH` (default `/app/data/bazaraki.db` in Docker) survives restarts. Run `POST /sync` once credentials and file/Drive are set; confirm `GET /health` returns `synced_at`.

2. **Create a Vercel project** from your Git repo.

3. **Root Directory** → set to **`apps/web`** (required so Vercel finds `package.json` and Next.js).

4. **Environment Variables** (Production):

   - `ANALYTICS_API_URL` = `https://your-api.example.com` (no trailing slash)
   - `ANALYTICS_API_SECRET` = same string as `API_SECRET` on the API (if you use auth)

5. **Deploy**. Server-side routes under `apps/web/src/app/api/*` proxy to the API; the browser never sees `ANALYTICS_API_SECRET`.

6. **Cron (optional)** — [apps/web/vercel.json](apps/web/vercel.json) schedules `GET /api/sync` daily. Requires a Vercel plan that includes Cron Jobs. Set `CRON_SECRET` in the Vercel project; Vercel sends `Authorization: Bearer <CRON_SECRET>` to `/api/sync`, which forwards `POST /sync` to the API with `ANALYTICS_API_SECRET`. If you do not use Cron, trigger `/sync` on the API manually after each new xlsx upload. **Production:** always set `CRON_SECRET` when Cron is enabled so `/api/sync` is not publicly callable without that header.

7. **Smoke test**: open `/sales`, submit the form → **Analyze**. If you see `ANALYTICS_API_URL is not configured`, add env vars and **Redeploy**.
