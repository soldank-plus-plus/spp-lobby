import os
import re
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent

REFERENCE = re.compile(r"\$\{([^}:]+)(?::-([^}]*))?\}")


def load_local_env() -> None:
    """Fills env vars that aren't set yet from .env, then from .env.example, so a fresh checkout runs as is"""
    # A bare KEY line has no value, so it's skipped instead of hiding the same key from the other file
    values = {
        name: raw
        for path in (ROOT / ".env.example", ROOT / ".env")
        for name, raw in dotenv_values(path, interpolate=False).items()
        if raw is not None
    }

    # References resolve after both files are merged, so either file can point to a var set in the other
    def resolve(name: str, seen: frozenset[str]) -> str:
        if name in os.environ:
            return os.environ[name]
        if name not in values or name in seen:
            return ""
        return REFERENCE.sub(lambda m: resolve(m[1], seen | {name}) or (m[2] or ""), values[name])

    # Vars already set by the shell or by docker always win, so this never overrides production settings
    for name in values:
        if name not in os.environ:
            os.environ[name] = resolve(name, frozenset())
