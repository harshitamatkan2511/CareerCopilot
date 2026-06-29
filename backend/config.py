from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    anthropic_api_key: str = ""
    anthropic_base_url: str = "http://localhost:6655/anthropic"
    adzuna_app_id: str = ""
    adzuna_api_key: str = ""
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24
    database_url: str = "sqlite+aiosqlite:///./careercopilot.db"
    chromadb_path: str = "./chroma_store"
    gmail_mcp_credentials: str = "./mcp/gmail_credentials.json"
    scheduler_interval_hours: int = 4

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
