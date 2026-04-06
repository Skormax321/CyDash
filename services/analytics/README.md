# Analytics API (FastAPI)

## Run with Docker Compose (persistent SQLite)

1. Copy `.env.example` to `.env` and set at least one data source:

   - **Google Drive:** `GOOGLE_SERVICE_ACCOUNT_JSON`, `DRIVE_FILE_ID` (or `DRIVE_FOLDER_ID` + `DRIVE_FILENAME`), and optionally `API_SECRET`.
   - **Local file:** mount or copy `Bazaraki MAR2026.xlsx` into the container and set `LOCAL_XLSX_PATH` to the path **inside** the container (e.g. `/app/data/Bazaraki MAR2026.xlsx` if you bind-mount it to `/app/data/`).

2. Start:

   ```bash
   docker compose up --build -d
   ```

3. Ingest data (required before the UI can analyze):

   ```bash
   # If API_SECRET is set in .env:
   curl -sS -X POST -H "Authorization: Bearer YOUR_API_SECRET" http://localhost:8000/sync

   # If API_SECRET is empty:
   curl -sS -X POST http://localhost:8000/sync
   ```

4. Check:

   ```bash
   curl -sS http://localhost:8000/health
   ```

SQLite lives in the named volume `analytics_data` at `/app/data/bazaraki.db` (see `DATABASE_PATH` in the Dockerfile).

## Production (public HTTPS)

Expose port 8000 behind a reverse proxy with TLS (Railway, Fly.io, Render, etc.). Set the same environment variables as in `.env.example`. Point the Vercel frontend at this URL via `ANALYTICS_API_URL` and share `API_SECRET` with Vercel as `ANALYTICS_API_SECRET`.
