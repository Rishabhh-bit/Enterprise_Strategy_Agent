from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://esa_app:esa_app@localhost:5432/esa"
    redis_url: str = "redis://localhost:6379/0"
    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "esa-files"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"

    esa_llm_provider: str = "stub"
    esa_llm_api_key: str = ""
    esa_model_router: str = ""
    esa_model_analyst: str = ""
    esa_model_strategy: str = ""
    esa_model_research: str = ""
    esa_embedding_model: str = ""

    esa_jwt_secret: str = "dev-insecure-secret-change-in-prod"
    esa_env: str = "dev"
    esa_cors_origins: str = "http://localhost:5173"

    embedding_dim: int = 1024

    def allowed_cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.esa_cors_origins.split(",") if o.strip()]
        if self.esa_env == "test" and "http://localhost:5174" not in origins:
            origins.append("http://localhost:5174")
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
