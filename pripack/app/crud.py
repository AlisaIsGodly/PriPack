# File: pripack/app/crud.py
# Version: v1.6.2
"""Lightweight CRUD helpers (placeholder for future DB features).

Currently PriPack doesn’t require persistent DB entities. This module exists to:
- keep a stable import path (backward-compat with earlier versions),
- demonstrate where DB-backed features (e.g., saved builds history) would live.
"""
from __future__ import annotations
from contextlib import contextmanager
from typing import Iterator
from .db.session import SessionLocal


@contextmanager
def get_session() -> Iterator:
    """Context manager yielding a SQLAlchemy session and ensuring cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
