from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")
    
    APP_NAME: str = "petrocv-platform"
    DEBUG: bool = True
    SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "petrocv_dev"
    POSTGRES_USER: str = "petrocv_user"
    POSTGRES_PASSWORD: str
    
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/1"

    # --- Inference (локальный контейнер в Docker Compose) ---
    # Адрес inference-сервиса. Внутри Docker Compose это просто имя сервиса "inference".
    INFERENCE_HOST: str = "inference"
    INFERENCE_PORT: int = 8905

    # --- Remote inference (GPU-сервер через SSH-туннель, на будущее / fallback) ---
    REMOTE_INFERENCE_HOST: str = "localhost"
    REMOTE_INFERENCE_PORT: int = 8905
    
    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

settings = Settings()