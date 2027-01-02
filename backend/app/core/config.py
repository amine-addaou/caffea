"""Centralized typed configuration with production security validation."""

from __future__ import annotations

import re
from decimal import Decimal
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_URL_CREDENTIALS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+:[^/\s@]+)@")

AppEnvironment = Literal["development", "test", "preview", "staging", "production"]
SupportedLocale = Literal["fr", "en", "ar", "ary"]
AIPromptVersion = Literal["v1.0", "v1.1"]

SUPPORTED_LOCALES: tuple[SupportedLocale, ...] = ("fr", "en", "ar", "ary")
RTL_LOCALES: frozenset[str] = frozenset({"ar", "ary"})


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    app_env: AppEnvironment = "development"
    app_name: str = "AI CAFE INTELLIGENCE"
    app_version: str = "0.1.0"
    project_author: str = "Amine ADDAOU"

    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"

    # Error monitoring stays off while this is empty.
    sentry_dsn: SecretStr = Field(default=SecretStr(""))

    # Database URLs (runtime MUST use non-superuser app_runtime role with NOBYPASSRLS)
    database_url: str = "postgresql+asyncpg://app_runtime:CHANGE_ME_APP_RUNTIME_PASSWORD@127.0.0.1:5432/ai_cafe_intelligence"
    app_runtime_database_url: str | None = None
    database_migration_url: str = "postgresql+asyncpg://db_migrator:CHANGE_ME_MIGRATOR_PASSWORD@127.0.0.1:5432/ai_cafe_intelligence"
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_pool_timeout_seconds: int = Field(default=30, ge=5, le=120)
    db_echo: bool = False

    # Valkey / Redis compatible URL
    valkey_url: str = "redis://127.0.0.1:6379/0"

    # Security & sessions
    secret_key: SecretStr = Field(default=SecretStr("CHANGE_ME_MIN_64_CHAR_RANDOM_SECRET"))
    session_cookie_name: str = "aci_session"
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_ttl_minutes: int = Field(default=480, ge=15, le=43200)
    step_up_ttl_minutes: int = Field(default=5, ge=1, le=30)
    max_request_body_bytes: int = Field(default=2 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)

    # Private binaries. The local backend keeps existing development installations usable.
    private_storage_backend: Literal["local", "r2", "s3"] = "local"
    r2_account_id: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{32}$")
    r2_bucket_name: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")
    r2_access_key_id: SecretStr | None = None
    r2_secret_access_key: SecretStr | None = None
    r2_signed_url_ttl_seconds: int = Field(default=300, ge=300, le=600)
    s3_endpoint_url: str = ""
    s3_region: str = "us-east-1"
    s3_bucket_name: str = ""
    s3_access_key_id: SecretStr = Field(default=SecretStr(""))
    s3_secret_access_key: SecretStr = Field(default=SecretStr(""))

    # Perimeter allowlists
    backend_cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    allowed_hosts: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"]
    )

    # Localization defaults
    default_locale: SupportedLocale = "fr"
    default_currency: str = Field(default="MAD", min_length=3, max_length=3)
    default_timezone: str = "Africa/Casablanca"

    # Transactional email delivery (optional — supports Resend HTTPS API or standard SMTP).
    # SMTP_* variables are the canonical names; Flask-Mail style MAIL_* names are accepted
    # as aliases (MAIL_SERVER, MAIL_PORT, MAIL_USE_TLS, MAIL_USERNAME, MAIL_PASSWORD,
    # MAIL_DEFAULT_SENDER) so existing provider credentials work without renaming.
    public_app_url: str = "https://caffea-ma.vercel.app"
    email_provider: Literal["auto", "disabled", "resend", "smtp"] = "auto"
    email_from: str = Field(
        default="CAFFÉA <onboarding@resend.dev>",
        validation_alias=AliasChoices("EMAIL_FROM", "MAIL_DEFAULT_SENDER"),
    )
    resend_api_key: SecretStr | None = None
    smtp_host: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SMTP_HOST", "MAIL_SERVER"),
    )
    smtp_port: int = Field(
        default=587,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("SMTP_PORT", "MAIL_PORT"),
    )
    smtp_username: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SMTP_USERNAME", "MAIL_USERNAME"),
    )
    smtp_password: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("SMTP_PASSWORD", "MAIL_PASSWORD"),
    )
    smtp_use_tls: bool = Field(
        default=True,
        validation_alias=AliasChoices("SMTP_USE_TLS", "MAIL_USE_TLS"),
    )
    email_timeout_seconds: float = Field(default=10.0, ge=1.0, le=30.0)
    email_reply_to: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMAIL_REPLY_TO", "MAIL_REPLY_TO"),
    )

    telegram_bot_token: SecretStr | None = None
    telegram_bot_username: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_]{5,32}$")
    telegram_webhook_secret: SecretStr | None = None
    whatsapp_graph_version: str = Field(default="v27.0", pattern=r"^v[0-9]+\.[0-9]+$")
    whatsapp_business_account_id: str | None = Field(default=None, pattern=r"^[0-9]{1,32}$")
    whatsapp_phone_number_id: str | None = Field(default=None, pattern=r"^[0-9]{1,32}$")
    whatsapp_access_token: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_CLOUD_API_TOKEN"),
    )
    whatsapp_app_secret: SecretStr | None = None
    whatsapp_verify_token: SecretStr | None = None
    whatsapp_daily_report_template: str | None = Field(
        default=None, pattern=r"^[a-z0-9_]{1,512}$"
    )
    whatsapp_critical_stock_template: str | None = Field(
        default=None, pattern=r"^[a-z0-9_]{1,512}$"
    )
    whatsapp_purchase_approval_template: str | None = Field(
        default=None, pattern=r"^[a-z0-9_]{1,512}$"
    )

    # Provider-independent AI Gateway (zero external keys required in deterministic_local mode)
    ai_gateway_provider: Literal["deterministic_local", "openai_compatible", "gemini"] = (
        "deterministic_local"
    )
    ai_gateway_model: str = "aci-grounded-v1"
    ai_gateway_complex_model: str | None = None
    ai_gateway_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("AI_GATEWAY_API_KEY", "OPENROUTER_API_KEY"),
    )
    gemini_api_key: SecretStr | None = None
    assistant_gemini_api_key: SecretStr | None = None
    ai_gateway_base_url: str | None = None
    ai_prompt_version: AIPromptVersion = "v1.1"
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_input_usd_per_million: Decimal = Field(default=Decimal("0.30"), ge=0)
    gemini_output_usd_per_million: Decimal = Field(default=Decimal("2.50"), ge=0)
    ai_request_timeout_seconds: float = Field(default=20.0, ge=1.0, le=60.0)

    # 24/7 Scheduled Automation Runner Secret (Vercel Schedules / QStash Authorization: Bearer)
    cron_secret: SecretStr | None = None

    # Commercial payment provider credentials (optional & unconfigured by default)
    billing_webhook_secret: SecretStr | None = None
    cmi_merchant_id: str | None = None
    payzone_merchant_id: str | None = None
    stripe_secret_key: SecretStr | None = None

    @field_validator("default_currency")
    @classmethod
    def _uppercase_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("backend_cors_origins")
    @classmethod
    def _reject_wildcard_cors_in_strict_modes(cls, origins: list[str]) -> list[str]:
        return [origin.rstrip("/") for origin in origins if origin.strip()]

    @model_validator(mode="after")
    def _enforce_production_security_invariants(self) -> Settings:
        if self.private_storage_backend == "r2" and not self.r2_is_configured:
            raise ValueError("The R2 storage backend requires the account, bucket and credentials.")
        if self.private_storage_backend == "s3" and not self.s3_is_configured:
            raise ValueError(
                "The S3 storage backend requires a valid endpoint, region, bucket and credentials."
            )
        if self.app_env in ("staging", "production"):
            raw_secret = self.secret_key.get_secret_value()
            if "CHANGE_ME" in raw_secret or len(raw_secret) < 32:
                raise ValueError(
                    "SECRET_KEY must be a cryptographically strong value "
                    "(>= 32 chars) in staging/production."
                )
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in staging/production.")
            if "*" in self.backend_cors_origins:
                raise ValueError("Wildcard CORS origins are forbidden in staging/production.")
            effective_db_url = self.app_runtime_database_url or self.database_url
            if "CHANGE_ME" in effective_db_url:
                raise ValueError("DATABASE_URL contains placeholder credentials.")
            if "CHANGE_ME" in self.valkey_url:
                raise ValueError("VALKEY_URL contains placeholder credentials.")
            if self.cron_secret is not None:
                raw_cron = self.cron_secret.get_secret_value()
                if "CHANGE_ME" in raw_cron or len(raw_cron) < 32:
                    raise ValueError(
                        "CRON_SECRET must be at least 32 characters without placeholders."
                    )
        return self

    def __repr__(self) -> str:
        raw = super().__repr__()
        return _URL_CREDENTIALS_RE.sub(r"\1[REDACTED]@", raw)

    @property
    def r2_is_configured(self) -> bool:
        return bool(
            self.r2_account_id
            and self.r2_bucket_name
            and self.r2_access_key_id
            and self.r2_access_key_id.get_secret_value().strip()
            and self.r2_secret_access_key
            and self.r2_secret_access_key.get_secret_value().strip()
        )

    @property
    def s3_is_configured(self) -> bool:
        try:
            endpoint = urlsplit(self.s3_endpoint_url)
            port = endpoint.port
        except ValueError:
            return False
        secure_endpoint = endpoint.scheme == "https" or (
            endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
        )
        return bool(
            secure_endpoint
            and endpoint.hostname
            and port != 0
            and endpoint.username is None
            and endpoint.password is None
            and endpoint.path in {"", "/"}
            and not any(char.isspace() or char in "?#\\" for char in self.s3_endpoint_url)
            and self.s3_region.strip()
            and re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", self.s3_bucket_name)
            and self.s3_access_key_id.get_secret_value().strip()
            and self.s3_secret_access_key.get_secret_value().strip()
        )

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def expose_openapi(self) -> bool:
        return self.app_env in ("development", "test")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
