# File: pripack/app/db.py
# Version: v1.6.2
"""Compatibility layer for older imports.

Older code might import `pripack.app.db` expecting engine/session attributes.
This module proxies to `pripack.app.db.session`.
"""
from __future__ import annotations
from .db.session import engine, SessionLocal  # re-export for compatibility

__all__ = ["engine", "SessionLocal"]
