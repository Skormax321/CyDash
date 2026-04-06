from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_secret: str = ""
    database_path: Path = Path(__file__).resolve().parent.parent / "data" / "bazaraki.db"
    local_xlsx_path: str = ""
    etl_version: str = "1"

    google_service_account_json: str = ""
    drive_file_id: str = ""
    drive_folder_id: str = ""
    drive_filename: str = "Bazaraki MAR2026.xlsx"

    cors_origins: str = "*"


@lru_cache
def get_settings() -> Settings:
    return Settings()
