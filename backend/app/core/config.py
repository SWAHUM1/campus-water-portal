from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_ignore_empty=True,
    )

    app_name: str = "Campus Water Portal API"
    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    algorithm: str = "HS256"

    database_url: str
    database_echo: bool = False

    cors_origins: str = "http://localhost:5173"
    trusted_proxy_ips: str = ""
    web_concurrency: int = Field(default=1, ge=1)
    rate_limit_backend: str = "memory"
    redis_url: str | None = None
    app_secret_key: str | None = None
    jwt_issuer: str = "campus-water-portal"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    allow_self_registration: bool = True
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    login_max_failures: int = 5
    login_failure_window_seconds: int = 60
    register_max_requests: int = 5
    register_window_seconds: int = 3600
    refresh_max_requests: int = 30
    refresh_window_seconds: int = 3600
    health_log_max_requests: int = 30
    health_log_window_seconds: int = 3600
    ai_max_requests: int = 20
    ai_window_seconds: int = 60
    export_max_requests: int = 5
    export_window_seconds: int = 3600

    storage_backend: str = "minio"
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket: str = "campus-water-photos"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = False
    max_upload_mb: int = 10
    signed_url_expire_seconds: int = 300
    max_image_pixels: int = 40_000_000
    photo_max_dimension: int = 2048
    privacy_blur_enabled: bool = True

    photo_classifier_onnx_path: str | None = None
    photo_blockage_onnx_path: str | None = None
    risk_model_path: str | None = None
    ai_confidence_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    duplicate_photo_hamming_threshold: int = Field(default=8, ge=0, le=64)
    duplicate_asset_distance_m: float = Field(default=10.0, gt=0, le=500)
    hotspot_eps_m: float = Field(default=40.0, ge=5, le=500)
    hotspot_min_samples: int = Field(default=3, ge=2, le=50)

    open_meteo_base_url: str = "https://api.open-meteo.com/v1"
    weather_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    weather_max_attempts: int = Field(default=3, ge=1, le=5)
    weather_past_days: int = Field(default=7, ge=1, le=92)
    weather_forecast_days: int = Field(default=3, ge=1, le=16)
    weather_stale_hours: int = Field(default=24, ge=1, le=720)
    campus_default_lat: float | None = None
    campus_default_lon: float | None = None

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_to: str | None = None
    smtp_use_tls: bool = True
    smtp_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    notification_email_max_attempts: int = Field(default=3, ge=1, le=10)

    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    scheduler_enabled: bool = False
    scheduler_timezone: str = "UTC"
    scheduler_risk_hour: int = Field(default=1, ge=0, le=23)
    scheduler_weather_hour: int = Field(default=2, ge=0, le=23)
    scheduler_overdue_hour: int = Field(default=8, ge=0, le=23)
    scheduler_corrections_weekday: int = Field(default=0, ge=0, le=6)
    scheduler_corrections_hour: int = Field(default=3, ge=0, le=23)

    export_dir: str = "exports"
    export_max_rows: int = Field(default=10_000, ge=1, le=50_000)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def trusted_proxy_list(self) -> list[str]:
        return [item.strip() for item in self.trusted_proxy_ips.split(",") if item.strip()]

    @property
    def rate_limit_is_shared(self) -> bool:
        return self.rate_limit_backend == "redis" and bool(self.redis_url)

    @property
    def jwt_secret_key(self) -> str:
        secret = self.app_secret_key
        if not secret:
            raise RuntimeError("APP_SECRET_KEY must be set to sign access tokens")
        if self.is_production and (secret == "dev-only-change-me" or len(secret) < 32):
            raise RuntimeError("APP_SECRET_KEY must be a strong non-default value in production")
        return secret

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def photo_classifier_available(self) -> bool:
        return bool(
            self.photo_classifier_onnx_path and Path(self.photo_classifier_onnx_path).is_file()
        )

    @property
    def photo_blockage_available(self) -> bool:
        return bool(self.photo_blockage_onnx_path and Path(self.photo_blockage_onnx_path).is_file())

    @property
    def risk_model_available(self) -> bool:
        return bool(self.risk_model_path and Path(self.risk_model_path).is_file())

    @property
    def storage_configured(self) -> bool:
        return bool(self.s3_endpoint_url and self.s3_access_key and self.s3_secret_key)

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_to)


@lru_cache
def get_settings() -> Settings:
    return Settings()
