from typing import Any

import pytest
from esa.config import Settings
from pydantic import ValidationError


def _valid_prod_kwargs() -> dict[str, Any]:
    return {
        "esa_env": "prod",
        "esa_jwt_secret": "a" * 32,
        "s3_access_key": "prod-s3-key",
        "s3_secret_key": "prod-s3-secret",
        "esa_llm_provider": "openai_compatible",
        "esa_llm_api_key": "sk-prod-key",
        "esa_cookie_secure": True,
        "esa_cors_origins": "https://app.esa.example",
        "esa_billing_enabled": False,
    }


def test_prod_valid_config_boots() -> None:
    s = Settings(**_valid_prod_kwargs())
    assert s.esa_env == "prod"


@pytest.mark.parametrize(
    ("overrides", "expected_substr"),
    [
        ({"esa_jwt_secret": "dev-insecure-secret-change-in-prod"}, "ESA_JWT_SECRET"),
        ({"esa_jwt_secret": "short-secret"}, "32 bytes"),
        ({"s3_access_key": "minioadmin"}, "S3_ACCESS_KEY"),
        ({"s3_secret_key": "minioadmin"}, "S3_SECRET_KEY"),
        ({"esa_llm_provider": "stub"}, "ESA_LLM_PROVIDER"),
        ({"esa_llm_api_key": ""}, "ESA_LLM_API_KEY"),
        ({"esa_cookie_secure": False}, "ESA_COOKIE_SECURE"),
        ({"esa_cors_origins": "*"}, "ESA_CORS_ORIGINS"),
        ({"esa_cors_origins": ""}, "ESA_CORS_ORIGINS"),
        ({"esa_billing_enabled": True, "stripe_secret_key": ""}, "STRIPE_SECRET_KEY"),
    ],
)
def test_prod_boot_guards_reject_insecure_settings(
    overrides: dict[str, Any], expected_substr: str
) -> None:
    kwargs = _valid_prod_kwargs()
    kwargs.update(overrides)
    with pytest.raises(ValidationError) as exc_info:
        Settings(**kwargs)
    assert expected_substr in str(exc_info.value)
