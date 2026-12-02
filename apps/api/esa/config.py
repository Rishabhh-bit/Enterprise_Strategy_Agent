from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "dev-insecure-secret-change-in-prod"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://esa_app:esa_app@localhost:5432/esa"
    redis_url: str = "redis://localhost:6379/0"
    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "esa-files"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"

    esa_llm_provider: str = "openai_compatible"
    esa_llm_api_key: str = ""
    esa_llm_base_url: str = "https://api.openai.com/v1"
    esa_model_router: str = ""
    esa_model_analyst: str = ""
    esa_model_strategy: str = ""
    esa_model_research: str = ""
    esa_embedding_model: str = ""

    esa_jwt_secret: str = DEFAULT_JWT_SECRET
    esa_env: Literal["dev", "test", "prod"] = "dev"
    esa_cookie_secure: bool = True
    esa_cors_origins: str = "http://localhost:5173"

    esa_billing_enabled: bool = False
    esa_use_arq_ingest: bool = False
    esa_use_arq_runs: bool = False
    esa_e2e_auto_verify: bool = False
    esa_clamav_enabled: bool = False
    esa_clamav_host: str = "localhost"
    esa_clamav_port: int = 3310
    esa_email_provider: str = "console"
    esa_email_from: str = "noreply@esa.local"
    esa_resend_api_key: str = ""
    esa_smtp_host: str = ""
    esa_smtp_port: int = 587
    esa_smtp_user: str = ""
    esa_smtp_password: str = ""
    esa_app_base_url: str = "http://localhost:5173"
    esa_turnstile_secret: str = ""
    esa_turnstile_site_key: str = ""
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_pro: str = ""
    stripe_price_enterprise: str = ""
    esa_sentry_dsn: str = ""

    embedding_dim: int = 1024

    def allowed_cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.esa_cors_origins.split(",") if o.strip()]
        if self.esa_env == "test" and "http://localhost:5174" not in origins:
            origins.append("http://localhost:5174")
        return origins

    @model_validator(mode="after")
    def validate_prod_settings(self) -> "Settings":
        if self.esa_env != "test" and (
            self.esa_llm_provider not in ("anthropic", "openai_compatible")
            or not self.esa_llm_api_key
        ):
            raise ValueError(
                "Non-test environment requires ESA_LLM_PROVIDER ('anthropic' or "
                "'openai_compatible') and ESA_LLM_API_KEY."
            )

        if self.esa_env != "prod":
            return self

        if (
            self.esa_jwt_secret == DEFAULT_JWT_SECRET
            or len(self.esa_jwt_secret.encode("utf-8")) < 32
        ):
            raise ValueError(
                "ESA_ENV=prod requires ESA_JWT_SECRET to be at least 32 bytes and not the default."
            )
        if self.s3_access_key == "minioadmin" or self.s3_secret_key == "minioadmin":
            raise ValueError(
                "ESA_ENV=prod refuses default MinIO credentials (S3_ACCESS_KEY / S3_SECRET_KEY)."
            )
        if not self.esa_llm_provider or self.esa_llm_provider == "stub" or not self.esa_llm_api_key:
            raise ValueError(
                "ESA_ENV=prod requires a real ESA_LLM_PROVIDER (not 'stub') and ESA_LLM_API_KEY."
            )
        if not self.esa_cookie_secure:
            raise ValueError("ESA_ENV=prod requires ESA_COOKIE_SECURE=true.")
        origins = [o.strip() for o in self.esa_cors_origins.split(",") if o.strip()]
        if not origins or any(o == "*" for o in origins):
            raise ValueError(
                "ESA_ENV=prod requires ESA_CORS_ORIGINS to be an explicit allow-list without '*'."
            )
        if self.esa_billing_enabled and (
            not self.stripe_secret_key or not self.stripe_webhook_secret
        ):
            raise ValueError(
                "ESA_ENV=prod with ESA_BILLING_ENABLED=true requires "
                "STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
