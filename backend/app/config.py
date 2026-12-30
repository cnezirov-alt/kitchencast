from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ".env"), extra="ignore")

    db_dsn: str = "localhost:1522/FREEPDB1"
    db_user: str = "KITCHENAPP"
    db_password: str = "KitchenApp123"
    jwt_secret: str = "change-me-local-demo-secret"
    jwt_hours: int = 12
    cors_origins: str = "http://localhost:3002,http://127.0.0.1:3002"
    sql_dir: Path = ROOT / "database"
    data_dir: Path = ROOT / "data"
    model_dir: Path = ROOT / "backend" / "models"
    cookie_name: str = "kc_session"
    cookie_secure: bool = False

    business_date: date = date(2025, 1, 2)
    kaggle_file: str = "restaurant_sales_data.csv"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def kaggle_path(self) -> Path:
        return self.data_dir / self.kaggle_file


@lru_cache
def get_settings() -> Settings:
    return Settings()
