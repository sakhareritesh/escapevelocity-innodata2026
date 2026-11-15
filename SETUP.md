# EscapeVelocity — Setup Guide

## Prerequisites

- Python 3.12+ (3.14 tested)
- Node.js 20+
- Git
- Docker Desktop (for Phase 5 sandbox)

## Step 1: Supabase Setup

1. Go to [supabase.com](https://supabase.com) and create a free project
2. Once the project is ready, go to **SQL Editor** in the dashboard
3. Paste the contents of `supabase/migrations/001_initial_schema.sql` and click **Run**
4. Go to **Storage** in the sidebar and create two buckets:
   - `snapshots` (set to **public** for simplicity)
   - `artifacts` (set to **public** for simplicity)
5. Go to **Settings → API** and copy:
   - **Project URL** → `SUPABASE_URL`
   - **service_role key** (under "Project API keys") → `SUPABASE_SERVICE_KEY`
   - **anon key** → `NEXT_PUBLIC_SUPABASE_ANON_KEY`

## Step 2: Environment File

```bash
cp .env.example .env
```

Edit `.env` and fill in your Supabase credentials:

```env
SUPABASE_URL=https://YOUR-PROJECT.supabase.co
SUPABASE_SERVICE_KEY=eyJ...your-service-role-key...
NEXT_PUBLIC_SUPABASE_URL=https://YOUR-PROJECT.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=eyJ...your-anon-key...
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Copy the `.env` to the backend directory as well:

```bash
cp .env backend/.env
```

## Step 3: Backend

```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify: Open http://localhost:8000/health — should show:
```json
{"status":"ok","service":"escapevelocity","version":"1.0.0"}
```

API docs: http://localhost:8000/docs

## Step 4: Frontend

```bash
cd frontend
npm install
npm run dev
```

Verify: Open http://localhost:3000 — should show the dashboard.

## Step 5: Test the Flow

1. Go to http://localhost:3000/repositories
2. Click "Add Repository"
3. Enter a public GitHub repo URL (e.g., `https://github.com/pallets/flask`)
4. Click "Register Repository"
5. Once registered, click "Snapshot" to create a snapshot at HEAD
6. Wait 30-60 seconds for clone + archive + upload
7. The snapshot should appear with commit hash, file count, and size

## With Docker Compose (Alternative)

```bash
# From project root
docker-compose up --build
```

This starts:
- Backend on :8000
- Frontend on :3000
- Redis on :6379

You still need Supabase running (it's a cloud service, not in Docker).
