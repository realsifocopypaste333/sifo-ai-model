"""SQLite persistence and federation adapters."""

from .federation import FederationError, SQLiteGitFederation
from .model_store import ModelStoreError, SQLiteModelStore

__all__ = [
    "FederationError",
    "ModelStoreError",
    "SQLiteGitFederation",
    "SQLiteModelStore",
]
