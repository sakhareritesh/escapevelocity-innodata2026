from supabase import create_client, Client
from app.config import settings

_client: Client | None = None


def get_db() -> Client:
    """Return a singleton Supabase client (thread-safe for reads; FastAPI
    runs sync handlers in a threadpool, and the Supabase client uses httpx
    which is safe for concurrent usage)."""
    global _client
    if _client is None:
        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_KEY:
            raise RuntimeError(
                "Supabase is not configured. Set SUPABASE_URL and "
                "SUPABASE_SERVICE_KEY in .env to use the web UI."
            )
        _client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
    return _client
