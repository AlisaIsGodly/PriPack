# File: pripack/app/db/session.py
# Version: v1.6.2
"""Minimal SQLAlchemy session bootstrap (placeholder for future DB features)."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

engine = create_engine("sqlite:///pripack.db", future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
