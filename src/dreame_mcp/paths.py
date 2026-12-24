"""Where the settings file and the bundled protocol code live.

A checkout keeps its `.env` in the repo. An installed copy (the Windows app or
the Claude Desktop bundle) must not write next to its own code: the app unpacks
to a temporary folder at every start and an update replaces the bundle.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent

#: Where the packages carry the needed Tasshack files (scripts/stage_tasshack.py):
#: at the root of the Claude Desktop bundle, and beside this package in the Windows app.
BUNDLED_REFS = [_ROOT / "tasshack_ref", Path(__file__).resolve().parent / "tasshack_ref"]


def user_dir() -> Path:
    """Folder for the settings of an installed copy, the same for app and bundle."""
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "dreame-mcp"


def env_file() -> Path:
    """The `.env` that holds the login: the repo's in a checkout, else the user's own."""
    repo_env = _ROOT / ".env"
    if not getattr(sys, "frozen", False) and (repo_env.is_file() or (_ROOT / ".git").exists()):
        return repo_env
    return user_dir() / ".env"
