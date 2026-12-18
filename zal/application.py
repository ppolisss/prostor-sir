"""Сценарии организатора и администратора. Уровень HTTP остаётся снаружи."""

import re
from datetime import datetime, timedelta, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from .domain import (
    DEFAULT_THRESHOLDS, DEFAULT_WEIGHTS, DomainError, rank,
    validate_preferences, validate_query, validate_venue,
)
from .events import EventBus, VenueAdded, VenueRemoved
from .storage import Database, UnitOfWork


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80:
        raise DomainError("Имя должно содержать от 1 до 80 символов.")
    if not value.strip().isprintable():
        raise DomainError("Удалите из имени управляющие символы.")
    return value.strip()


def _credentials(data):
    email = data.get("email")
    if not isinstance(email, str):
        raise DomainError("Укажите адрес электронной почты.")
    email = email.strip().casefold()
    if (len(email) > 254 or not email.isprintable()
            or not re.fullmatch(r"[^@\s]+@[^.@\s]+(?:\.[^.@\s]+)+", email)):
        raise DomainError("Проверьте адрес электронной почты.")
    password = data.get("password")
    if (not isinstance(password, str) or not 8 <= len(password) <= 128
            or not password.strip() or re.search(r"[\ud800-\udfff]", password)):
        raise DomainError("Пароль должен содержать от 8 до 128 символов.")
    return email, password


def _authorize(tx: UnitOfWork, user_id, *, admin=False):
    user = tx.users.profile(user_id)
    if not user:
        raise RequestError(401, "Войдите в аккаунт.")
    if admin and user["role"] != "admin":
        raise RequestError(403, "Только администратор может изменять каталог.")
    return user


def _current_card(tx, venue_id, version):
    card = tx.venues.get(venue_id)
    if card is None:
        raise RequestError(404, "Зал не найден.")
    if version is not None and (type(version) is not int or card.version != version):
        raise RequestError(409, "Карточка уже изменилась. Обновите каталог и повторите действие.")
    return card


class Service:
    def __init__(self, database: Database, bus: EventBus):
        self.database = database
        self.bus = bus

    def bootstrap(self, user_id):
        today = datetime.now(timezone(timedelta(hours=3))).date().isoformat()
        with self.database.transaction() as tx:
            return dict(
                user=tx.users.profile(user_id), venues=tx.venues.all(),
                first_run=tx.users.empty(), today=today,
                weights=DEFAULT_WEIGHTS, thresholds=DEFAULT_THRESHOLDS,
            )

    def register(self, data):
        name = _name(data.get("name"))
        email, password = _credentials(data)
        password_hash = generate_password_hash(password)
        prefs = validate_preferences(DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)
        # Проверяем первенство под блокировкой записи, даже при одновременной регистрации.
        with self.database.transaction(write=True) as tx:
            if tx.users.find(email):
                raise RequestError(409, "Этот адрес уже зарегистрирован.")
            role = "admin" if tx.users.empty() else "user"
            user_id = tx.users.insert(name, email, password_hash, role, prefs)
            return tx.users.profile(user_id)

    def login(self, data):
        email, password = _credentials(data)
        with self.database.transaction() as tx:
            user = tx.users.find(email)
            if not user or not check_password_hash(user["password_hash"], password):
                raise RequestError(401, "Неверная почта или пароль.")
            return tx.users.profile(user["id"])

    def profile(self, user_id, data):
        with self.database.transaction(write=True) as tx:
            _authorize(tx, user_id)
            name = _name(data.get("name"))
            prefs = validate_preferences(data.get("weights"), data.get("thresholds"))
            tx.users.change(user_id, name, prefs)
            return tx.users.profile(user_id)

    def venues(self):
        with self.database.transaction() as tx:
            return tx.venues.all()

    def _notify(self, tx, actor, event):
        # Обработчики, журнал и новая карточка фиксируются или откатываются вместе.
        tx.record(actor, event)
        self.bus.publish(event, tx)

    def add_venue(self, actor, data):
        with self.database.transaction(write=True) as tx:
            _authorize(tx, actor, admin=True)
            card = tx.venues.insert(validate_venue(data))
            self._notify(tx, actor, VenueAdded(card.id, card.version, entered_dataset=card.dataset))
            return card.public()

    def edit_venue(self, actor, venue_id, data, version):
        with self.database.transaction(write=True) as tx:
            _authorize(tx, actor, admin=True)
            current = _current_card(tx, venue_id, version)
            card, event = current.revise(validate_venue(data))
            if event:
                tx.venues.update(card)
                self._notify(tx, actor, event)
            return card.public()

    def remove_venue(self, actor, venue_id, version):
        with self.database.transaction(write=True) as tx:
            _authorize(tx, actor, admin=True)
            current = _current_card(tx, venue_id, version)
            tx.venues.remove(venue_id)
            self._notify(tx, actor, VenueRemoved(venue_id, current.version + 1))

    def calculate(self, data):
        return rank(self.venues(), data)

    def save(self, owner, data):
        # Никогда не доверяем присланному рейтингу. Читаем текущие цены здесь,
        # чтобы изменение тарифа не могло пройти между расчётом и сохранением.
        with self.database.transaction(write=True) as tx:
            _authorize(tx, owner)
            query = validate_query(data.get("query"))
            result = rank(tx.venues.all(), query)
            return tx.history.save(owner, query, result)

    def history(self, owner):
        with self.database.transaction() as tx:
            _authorize(tx, owner)
            return tx.history.list_for(owner)

    def snapshot(self, owner, key):
        with self.database.transaction() as tx:
            _authorize(tx, owner)
            item = tx.history.snapshot(owner, key)
            if item is None:
                raise RequestError(404, "Расчёт не найден.")
            return item

    def forget(self, owner, key):
        with self.database.transaction(write=True) as tx:
            _authorize(tx, owner)
            if not tx.history.remove(owner, key):
                raise RequestError(404, "Расчёт не найден.")
