"""Подбор зала для четырёхчасового мероприятия. Модель не зависит от БД и HTTP."""

import re
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from itertools import combinations
from urllib.parse import urlsplit


KEYS = ("price", "capacity", "area", "walk", "reserve", "screen", "mic", "board")
DEFAULT_WEIGHTS = dict(zip(KEYS, (25, 15, 10, 15, 5, 15, 10, 5)))
DEFAULT_THRESHOLDS = {
    "price": {"q": 0, "p": 3000},
    "capacity": {"q": 0, "p": 30},
    "area": {"q": 0, "p": 50},
    "walk": {"q": 0, "p": 8},
    "reserve": {"q": 0, "p": 60},
}
_EQUIPMENT = ("screen", "mic", "board")
_MINIMIZE = {"price", "walk"}
_HOURS = 4
_NUMBERS = {
    "walk": ("Путь от метро в минутах", 0, 1440),
    "capacity": ("Вместимость зала", 1, 1_000_000),
    "area": ("Площадь зала", 1, 1_000_000),
    "rate": ("Тариф по будням", 0, 100_000_000),
    "weekend_rate": ("Тариф в выходные", 0, 100_000_000),
    "min_hours": ("Минимальный срок аренды", 1, 24),
}


class DomainError(ValueError):
    """Ошибка ввода, которую можно показать организатору или администратору."""


def _integer(value, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise DomainError(f"{name} — целое число от {minimum} до {maximum}.")
    return value


def _text(value, label: str, limit: int, *, optional: bool = False) -> str:
    if not isinstance(value, str) or (not optional and not value.strip()):
        raise DomainError(f"Заполните поле «{label}».")
    value = value.strip()
    if len(value) > limit or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value):
        raise DomainError(f"Проверьте поле «{label}». Допустимо до {limit} символов.")
    return value


def _date(value) -> date:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise DomainError("Укажите существующую дату в формате ГГГГ-ММ-ДД.")


def _minutes(value, *, end: bool = False) -> int:
    if end and value == "24:00":
        return 1440
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise DomainError("Укажите время в формате ЧЧ:ММ.")
    return int(value[:2]) * 60 + int(value[3:])


@dataclass(frozen=True)
class _Interval:
    """Минуты по местному времени зала. Конец интервала не входит в него."""

    start: int
    end: int

    def __post_init__(self):
        if self.end > 1440:
            raise DomainError("Четырёхчасовое мероприятие должно закончиться не позже 24:00.")
        if self.start >= self.end:
            raise DomainError("Начало интервала должно быть раньше окончания.")

    def overlaps(self, other: "_Interval") -> bool:
        return self.start < other.end and other.start < self.end

    def contains(self, other: "_Interval") -> bool:
        return self.start <= other.start and other.end <= self.end


def _event(time: str) -> _Interval:
    start = _minutes(time)
    return _Interval(start, start + _HOURS * 60)


def _opening(venue: dict) -> _Interval:
    return _Interval(_minutes(venue.get("opens")), _minutes(venue.get("closes"), end=True))


def _booking(slot: dict) -> _Interval:
    if not isinstance(slot, dict):
        raise DomainError("Проверьте данные о занятых интервалах.")
    _date(slot.get("date"))
    return _Interval(_minutes(slot.get("start")), _minutes(slot.get("end"), end=True))


def validate_preferences(weights: dict, thresholds: dict) -> dict:
    """Вернуть копию предпочтений. В профиле сохраняется исходная шкала весов."""
    if not isinstance(weights, dict) or set(weights) != set(KEYS):
        raise DomainError("Задайте веса всех восьми критериев.")
    for value in weights.values():
        if type(value) not in (int, float) or not 0 <= value <= 1_000_000:
            raise DomainError("Веса должны быть числами от 0 до 1 000 000.")
    if not any(weights.values()):
        raise DomainError("Хотя бы один вес должен быть больше нуля.")
    if not isinstance(thresholds, dict) or thresholds.keys() != DEFAULT_THRESHOLDS.keys():
        raise DomainError("Укажите пороги для пяти числовых критериев.")
    checked = {}
    for key, pair in thresholds.items():
        if not isinstance(pair, dict) or pair.keys() != {"q", "p"}:
            raise DomainError("Укажите оба порога q и p.")
        q = _integer(pair["q"], "Порог безразличия q", 0, 10_000_000_000)
        p = _integer(pair["p"], "Порог строгого предпочтения p", 1, 10_000_000_000)
        if q >= p:
            raise DomainError("Порог безразличия q должен быть меньше порога p.")
        checked[key] = {"q": q, "p": p}
    return {"weights": dict(weights), "thresholds": checked}


def validate_query(query: dict) -> dict:
    """Проверить параметры четырёхчасового мероприятия и настройки ранжирования."""
    if not isinstance(query, dict):
        raise DomainError("Укажите параметры мероприятия.")
    _date(query.get("date"))
    _event(query.get("time"))
    guests = _integer(query.get("guests"), "Число участников", 1, 1_000_000)
    budget = _integer(query.get("budget"), "Бюджет", 0, 10_000_000_000)
    dataset = query.get("dataset")
    if dataset not in (None, "demo", "real"):
        raise DomainError("Выберите учебные или реальные данные.")
    preferences = validate_preferences(
        query.get("weights", DEFAULT_WEIGHTS), query.get("thresholds", DEFAULT_THRESHOLDS)
    )
    checked = {
        "date": query["date"], "time": query["time"], "guests": guests, "budget": budget,
        **preferences,
    }
    if dataset is not None:
        checked["dataset"] = dataset
    return checked


def _source(value, *, required: bool) -> str:
    url = _text(value, "Ссылка на источник", 2048, optional=not required)
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        if (parts.scheme in ("https", "http") and parts.hostname and not parts.username
                and not parts.password and parts.port != 0 and not re.search(r"[\\\s]", url)):
            return url
    except ValueError:
        pass
    raise DomainError("Укажите ссылку на источник, начинающуюся с https:// или http://.")


def _properties(venue: dict, verified: bool) -> dict:
    """В непроверенной карточке можно явно оставить значения неизвестными."""
    values = {}
    for key, (label, lower, upper) in _NUMBERS.items():
        value = venue.get(key)
        if value is not None or verified:
            _integer(value, label, lower, upper)
        values[key] = value
    for key in _EQUIPMENT:
        value = venue.get(key)
        if not isinstance(value, bool) and (verified or value is not None):
            raise DomainError("Уточните, какое оборудование входит в стоимость аренды.")
        values[key] = value
    return values


def validate_venue(v: dict) -> dict:
    """Вернуть только атрибуты карточки. Идентификатор назначает хранилище."""
    if not isinstance(v, dict):
        raise DomainError("Проверьте данные зала.")
    verified = v.get("verified")
    if not isinstance(verified, bool) or not isinstance(v.get("demo"), bool):
        raise DomainError("Укажите статус проверки зала и признак учебных данных.")
    checked_at = v.get("checked_at")
    if verified or checked_at != "":
        _date(checked_at)
    photo = v.get("photo")
    if not isinstance(photo, str) or not re.fullmatch(r"[a-z0-9_-]{0,30}", photo):
        raise DomainError("Выберите изображение зала из каталога.")
    if verified or (v.get("opens") != "" and v.get("closes") != ""):
        _opening(v)
    else:
        # В черновике допускается неизвестное время открытия или закрытия.
        for field in ("opens", "closes"):
            if v.get(field) != "":
                _minutes(v.get(field), end=field == "closes")
    if not isinstance(v.get("busy"), list):
        raise DomainError("Укажите список занятых интервалов.")
    busy = []
    for slot in v["busy"]:
        _booking(slot)
        busy.append({key: slot[key] for key in ("date", "start", "end")})
    return {
        "name": _text(v.get("name"), "Название зала", 120),
        "address": _text(v.get("address"), "Адрес", 250),
        "metro": _text(v.get("metro"), "Метро", 100, optional=not verified),
        **_properties(v, verified),
        "opens": v["opens"], "closes": v["closes"], "busy": busy,
        "verified": verified, "source": _source(v.get("source"), required=verified and not v["demo"]),
        "checked_at": checked_at, "photo": photo, "demo": v["demo"],
        "description": _text(v.get("description", ""), "Описание", 2000, optional=True),
    }


def _evaluate(venue: dict, query: dict, event: _Interval, weekend: bool) -> tuple[dict, list[str]]:
    """Сначала проверить обязательные условия, затем построить строку матрицы решений."""
    if venue.get("verified") is not True:
        return {}, ["Сведения о зале не подтверждены."]
    if not isinstance(venue.get("busy"), list):
        return {}, ["Нет данных о занятых интервалах."]
    try:
        # В старой базе подтверждённая площадка могла не иметь ссылки.
        if venue.get("demo") is False:
            _source(venue.get("source"), required=True)
        _properties(venue, verified=True)
        opening = _opening(venue)
        bookings = [(_booking(slot), slot["date"]) for slot in venue["busy"]]
    except DomainError as exc:
        return {}, [f"Неполные или ошибочные сведения. {exc}"]
    # Минимальный срок влияет на оплату. Для мероприятия нужен сам интервал в 4 часа.
    rate = venue["weekend_rate" if weekend else "rate"]
    price = rate * max(venue["min_hours"], _HOURS)
    reasons = []
    if not opening.contains(event):
        reasons.append(f"Часы работы зала {venue['opens']}–{venue['closes']}.")
    if any(day == query["date"] and slot.overlaps(event) for slot, day in bookings):
        reasons.append("Зал занят в выбранное время.")
    if venue["capacity"] < query["guests"]:
        reasons.append(f"Недостаточно мест ({venue['capacity']} из {query['guests']}).")
    if price > query["budget"]:
        excess = f"{price - query['budget']:,}".replace(",", " ")
        reasons.append(f"Стоимость выше бюджета на {excess} ₽.")
    if reasons:
        return {}, reasons
    return {
        "price": price, "capacity": venue["capacity"], "area": venue["area"],
        "walk": venue["walk"], "reserve": opening.end - event.end,
        **{key: int(venue[key]) for key in _EQUIPMENT},
    }, []


def _sir_column(values: list[int], q: int, p: int) -> tuple[list[Fraction], list[Fraction]]:
    """Индексы превосходства и уступки по одному критерию, где больше значит лучше.

    Для каждой пары только одна из двух направленных степеней может быть
    положительной. Знаменатель p − q един для столбца. Суммируем числители
    точно, чтобы место в рейтинге не зависело от порядка пар и округления.
    """
    spread = p - q
    superiority = [0] * len(values)
    inferiority = [0] * len(values)
    for i, j in combinations(range(len(values)), 2):
        delta = values[i] - values[j]
        if abs(delta) <= q:
            continue
        better, worse = (i, j) if delta > 0 else (j, i)
        amount = min(abs(delta) - q, spread)
        superiority[better] += amount
        inferiority[worse] += amount
    return (
        [Fraction(n, spread) for n in superiority],
        [Fraction(n, spread) for n in inferiority],
    )


def rank(venues: list[dict], query: dict) -> dict:
    """Полное ранжирование SIR по чистому потоку, гл. 4, § 4.2, формула (4.30)."""
    query = validate_query(query)
    event = _event(query["time"])
    weekend = _date(query["date"]).weekday() >= 5
    weights = {key: Fraction(str(query["weights"][key])) for key in KEYS}
    total = sum(weights.values())
    weights = {key: value / total for key, value in weights.items()}

    items, excluded = [], []
    dataset = query.get("dataset")
    for venue in venues:
        if dataset is not None and venue.get("demo") != (dataset == "demo"):
            continue
        row, reasons = _evaluate(venue, query, event, weekend)
        if reasons:
            excluded.append({"venue": venue, "reasons": reasons})
        else:
            items.append({"venue": venue, "values": row, "superiority": {}, "inferiority": {}})

    # Формулы (4.3)–(4.5). Для бинарных признаков только 1 против 0 даёт 1.
    s_flow = [Fraction()] * len(items)
    i_flow = [Fraction()] * len(items)
    for key in KEYS:
        sign = -1 if key in _MINIMIZE else 1
        column = [sign * item["values"][key] for item in items]
        thresholds = query["thresholds"].get(key, {"q": 0, "p": 1})
        s, inferior = _sir_column(column, **thresholds)
        for i, item in enumerate(items):
            item["superiority"][key] = float(s[i])
            item["inferiority"][key] = float(inferior[i])
            # Потоки SIR (4.10) и (4.11). Веса применяются один раз.
            s_flow[i] += weights[key] * s[i]
            i_flow[i] += weights[key] * inferior[i]

    scores = [s - i for s, i in zip(s_flow, i_flow)]
    order = sorted(range(len(items)), key=scores.__getitem__, reverse=True)
    previous = None
    for position, i in enumerate(order, 1):
        if scores[i] != previous:
            place = position
        previous = scores[i]
        items[i].update(
            place=place, s_flow=float(s_flow[i]), i_flow=float(i_flow[i]), score=float(scores[i])
        )
    return {
        "items": [items[i] for i in order],
        "excluded": excluded,
        "weights": {key: float(value) for key, value in weights.items()},
        "thresholds": query["thresholds"],
    }
