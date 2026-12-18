"""HTTP-адаптер. Клиент передаёт только параметры, вычисления выполняет сервер."""

import re
import sqlite3

from flask import Flask, request, session
from werkzeug.exceptions import HTTPException

from .application import RequestError, Service
from .domain import DomainError
from .seminar import seminar


def _body():
    try:
        data = request.get_json()
    except RecursionError:
        raise DomainError("Слишком глубокая вложенность JSON.") from None
    if not isinstance(data, dict):
        raise DomainError("Тело запроса должно быть объектом JSON.")
    return data


def _version(data=None):
    header = request.headers.get("If-Match")
    if header is None:
        return data.get("version") if data else None
    match = re.fullmatch(r'"([0-9]{1,18})"', header)
    if not match:
        raise DomainError("Проверьте версию карточки.")
    return int(match[1])


def _signed_in(user):
    session.clear()
    session["uid"] = user["id"]
    return {"user": user}


def install_routes(app: Flask, service: Service):
    @app.before_request
    def check_request():
        # У SQLite знаковые 64-битные идентификаторы.
        if any(isinstance(v, int) and not 0 < v < 2**63 for v in (request.view_args or {}).values()):
            raise RequestError(404, "Запись не найдена.")
        if request.method not in {"POST", "DELETE", "PUT", "PATCH"}:
            return
        origin = request.headers.get("Origin")
        # Клиент того же сайта добавляет X-Zal. Межсайтовые запросы с таким
        # заголовком требуют preflight, а CORS для приложения не разрешён.
        if request.headers.get("X-Zal") != "1" or (
            origin is not None and origin != request.host_url.rstrip("/")
        ):
            raise RequestError(403, "Источник запроса не подтверждён.")
        if request.method in {"POST", "PUT", "PATCH"} and request.mimetype != "application/json":
            raise RequestError(415, "Требуется формат application/json.")

    @app.after_request
    def secure_response(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        return response

    @app.errorhandler(DomainError)
    def invalid(error):
        return {"error": str(error)}, 400

    @app.errorhandler(RequestError)
    def rejected(error):
        return {"error": str(error)}, error.status

    @app.errorhandler(sqlite3.OperationalError)
    def database_error(error):
        app.logger.exception("Ошибка SQLite")
        return {"error": "База данных недоступна. Повторите запрос позже."}, 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        messages = {
            400: "Некорректный запрос.",
            404: "Страница не найдена.",
            405: "Метод не поддерживается.",
            413: "Слишком большой объём данных.",
            415: "Требуется формат application/json.",
        }
        response = error.get_response()
        response.set_data(app.json.dumps({"error": messages.get(error.code, "Ошибка сервера.")}))
        response.content_type = "application/json"
        return response

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/bootstrap")
    def bootstrap():
        return service.bootstrap(session.get("uid"))

    @app.post("/api/register")
    def register():
        return _signed_in(service.register(_body())), 201

    @app.post("/api/login")
    def login():
        return _signed_in(service.login(_body()))

    @app.post("/api/logout")
    def logout():
        session.clear()
        return {"user": None}

    @app.put("/api/profile")
    def profile():
        return {"user": service.profile(session.get("uid"), _body())}

    @app.get("/api/venues")
    def venues():
        return {"venues": service.venues()}

    @app.post("/api/venues")
    def add_venue():
        return {"venue": service.add_venue(session.get("uid"), _body())}, 201

    @app.put("/api/venues/<int:venue_id>")
    def edit_venue(venue_id):
        data = _body()
        return {"venue": service.edit_venue(session.get("uid"), venue_id, data, _version(data))}

    @app.delete("/api/venues/<int:venue_id>")
    def remove_venue(venue_id):
        service.remove_venue(session.get("uid"), venue_id, _version())
        return {"ok": True}

    @app.post("/api/rank")
    def rank():
        return service.calculate(_body())

    @app.get("/api/seminar")
    def example():
        return seminar()

    @app.get("/api/history")
    def history():
        return {"history": service.history(session.get("uid"))}

    @app.post("/api/history")
    def save():
        return service.save(session.get("uid"), _body()), 201

    @app.get("/api/history/<int:key>")
    def snapshot(key):
        return service.snapshot(session.get("uid"), key)

    @app.delete("/api/history/<int:key>")
    def forget(key):
        service.forget(session.get("uid"), key)
        return {"ok": True}
