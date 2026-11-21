from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import analysis, cli, pipelines, repositories
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: warm up Supabase client and ensure storage buckets exist.
    from app.db import get_db
    from app.services.repo_service import ensure_storage_buckets

    get_db()
    try:
        ensure_storage_buckets()
    except Exception:
        pass  # non-fatal — buckets may already exist
    yield
    # Shutdown: nothing to tear down for now.


app = FastAPI(
    title="EscapeVelocity",
    description="Autonomous Coding Task Factory — turn any repo into validated coding tasks.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────

app.include_router(repositories.router, prefix="/api/v1", tags=["repositories"])
app.include_router(analysis.router, prefix="/api/v1", tags=["analysis"])
app.include_router(cli.router, prefix="/api/v1", tags=["cli"])
app.include_router(pipelines.router, prefix="/api/v1", tags=["pipelines"])


# ── Health check ──────────────────────────────────────────────────

@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok", "service": "escapevelocity", "version": "1.0.0"}
