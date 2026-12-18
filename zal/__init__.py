"""Точка сборки локального веб-приложения."""

import json
from pathlib import Path

from flask import Flask

from .application import Service
from .events import catalog_bus
from .storage import Database
from .web import install_routes


_PACKAGE = Path(__file__).resolve().parent


def _read_catalog():
    for filename in ("seed.json", "real_venues.json"):
        path = _PACKAGE / filename
        if filename == "real_venues.json" and not path.exists():
            continue
        yield from json.loads(path.read_text(encoding="utf-8-sig"))


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=str(_PACKAGE.parent / "data" / "zal.sqlite3"),
        SEED=None,
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
        SESSION_COOKIE_NAME="zal_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=256 * 1024,
    )
    if config is not None:
        app.config.update(config)
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    database = Database(app.config["DATABASE"])
    seed = app.config["SEED"]
    secret = database.initialize(_read_catalog if seed is None else lambda: seed)
    app.secret_key = app.secret_key or secret
    service = Service(database, catalog_bus())
    app.extensions["zal"] = service
    install_routes(app, service)
    return app
