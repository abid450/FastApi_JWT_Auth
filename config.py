from pydantic import Field, PostgresDsn, RedisDsn, AmqpDsn, EmailStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ---------- App ----------
    APP_NAME: str = "FastAPI JWT Auth"
    ENV: str = Field(default="production", description="dev / staging / production")
    DEBUG: bool = False

    # ---------- JWT ----------
    SECRET_KEY: str = Field(..., min_length=32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ---------- PostgreSQL ----------
    POSTGRES_HOST: str = Field(...)
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = Field(...)
    POSTGRES_PASSWORD: str = Field(...)
    POSTGRES_DB: str = Field(...)
    DATABASE_URL: str | None = None 

    # ---------- Redis ----------
    REDIS_HOST: str = Field(...)
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_USERNAME: str | None = None
    REDIS_PASSWORD: str = Field(...)
    REDIS_URL: str | None = None

    # ---------- RabbitMQ (Celery broker) ----------
    RABBITMQ_HOST: str = Field(...)
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = Field(...)
    RABBITMQ_PASSWORD: str = Field(...)
    RABBITMQ_VHOST: str = "/"
    CELERY_BROKER_URL: str | None = None
    CELERY_RESULT_BACKEND: str | None = None  

    # ---------- SMTP ----------
    SMTP_HOST: str = Field(...)
    SMTP_PORT: int = 587
    SMTP_USER: str = Field(...)
    SMTP_PASSWORD: str = Field(...)
    SMTP_FROM: EmailStr = Field(...)
    SMTP_USE_TLS: bool = True

    # ---------- OTP ----------
    OTP_TTL_SECONDS: int = 600
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RESEND_COOLDOWN: int = 60

    # ---------- CORS ----------
    CORS_ORIGINS: list[str] = ["http://localhost:5500"]

    def model_post_init(self, __context) -> None:
        if not self.DATABASE_URL:
            self.DATABASE_URL = (
                f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
                f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
            )
            
        if not self.REDIS_URL:
            auth = ""
            if self.REDIS_USERNAME and self.REDIS_PASSWORD:
                auth = f"{self.REDIS_USERNAME}:{self.REDIS_PASSWORD}@"
            elif self.REDIS_PASSWORD:
                auth = f":{self.REDIS_PASSWORD}@"
            self.REDIS_URL = f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        if not self.CELERY_BROKER_URL:
            self.CELERY_BROKER_URL = (
                f"amqp://{self.RABBITMQ_USER}:{self.RABBITMQ_PASSWORD}"
                f"@{self.RABBITMQ_HOST}:{self.RABBITMQ_PORT}/{self.RABBITMQ_VHOST}"
            )
        if not self.CELERY_RESULT_BACKEND:
            self.CELERY_RESULT_BACKEND = self.REDIS_URL


settings = Settings()