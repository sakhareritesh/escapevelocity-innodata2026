from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Supabase
    SUPABASE_URL: str
    SUPABASE_SERVICE_KEY: str

    # Redis (for ARQ task queue)
    REDIS_URL: str = "redis://localhost:6379/0"

    # LLM
    ANTHROPIC_API_KEY: str = ""

    # App
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:3000"

    # Sandbox
    SANDBOX_TIMEOUT: int = 120
    SANDBOX_MEMORY_LIMIT: str = "512m"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
