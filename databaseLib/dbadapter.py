"""Reads dbsettings.env and routes every database request to the chosen database.

To add a database: write its class (see base.py) and list it in BACKENDS.
"""
import os
from importlib import import_module
from pathlib import Path

SETTINGS_FILE = Path(__file__).resolve().parent / "dbsettings.env"

# DB_TYPE -> (file in this folder, class). Only the chosen file is imported,
# so drivers for the other databases don't need to be installed.
BACKENDS = {
    "sqlite": ("sqlite", "SQLiteDatabase"),
    "postgres": ("postgres", "PostgresDatabase"),
    "mongo": ("mongo", "MongoDatabase"),
}
DEFAULTS = {"DB_TYPE": "sqlite", "DB_PATH": "app.db"}


class DBConfigError(Exception):
    """dbsettings.env asks for something that can't be used."""


def read_settings(path=SETTINGS_FILE):
    """Defaults, then the file, then environment variables of the same name."""
    settings = dict(DEFAULTS)
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, eq, value = line.partition("=")
            if eq and not key.lstrip().startswith("#"):
                settings[key.strip()] = value.strip().strip("\"'")
    for key in (*DEFAULTS, "POSTGRES_URL", "MONGO_URL"):
        if os.environ.get(key):
            settings[key] = os.environ[key]
    return settings


class DBAdapter:
    def __init__(self, settings=None):
        settings = read_settings() if settings is None else {**DEFAULTS, **settings}
        db_type = settings["DB_TYPE"].lower()
        if db_type not in BACKENDS:
            raise DBConfigError(f"Unknown DB_TYPE '{db_type}' in dbsettings.env. Use one of: {', '.join(BACKENDS)}.")
        module, class_name = BACKENDS[db_type]
        try:
            self.backend = getattr(import_module(f".{module}", __package__), class_name)(settings)
        except NotImplementedError as e:
            raise DBConfigError(str(e)) from None
        except ImportError as e:  # the database's driver is not installed
            raise DBConfigError(f"The {db_type} driver is missing ({e}). Install it with pip, see requirements.txt.") from None

    def __getattr__(self, name):
        # Called for anything not defined here: pass it to the chosen database.
        if name == "backend":
            raise AttributeError(name)
        return getattr(self.backend, name)
