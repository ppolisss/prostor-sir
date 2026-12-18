"""Контрольный пример из постановки. Не зависит от правок каталога."""

from .domain import KEYS, rank, validate_venue


def seminar():
    day = "2026-12-17"
    halls = []
    for name, capacity, rate, walk in (
        ("Зал А", 30, 4000, 12),
        ("Зал Б", 30, 4750, 4),
        ("Малый зал", 20, 2000, 2),
    ):
        hall = validate_venue({
            "name": name, "address": "Учебная ул., 1", "metro": "Петроградская",
            "capacity": capacity, "walk": walk, "rate": rate, "weekend_rate": rate,
            "min_hours": 1, "area": 70, "opens": "09:00", "closes": "18:00",
            "screen": True, "mic": False, "board": True, "busy": [],
            "verified": True, "demo": True, "checked_at": day, "photo": "", "source": "",
        })
        halls.append(hall)

    queries = []
    for price, walk in ((0.3, 0.1), (0.1, 0.3), (0.2, 0.2)):
        weights = dict.fromkeys(KEYS, 0.1)
        weights.update(price=price, walk=walk)
        queries.append(rank(halls, {
            "date": day, "time": "10:00", "guests": 30, "budget": 20_000, "weights": weights,
        }))
    return {"scenarios": queries}
