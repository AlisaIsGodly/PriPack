# File: pripack/app/core/settings.py
# Version: v1.6.2
"""Application settings (expandable for future use)."""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    cors_allow_all: bool = True


settings = Settings()
