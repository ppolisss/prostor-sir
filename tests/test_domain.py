"""Проверка отбора залов и расчёта SIR на примерах с известным ответом."""

import unittest
from copy import deepcopy

from zal.domain import (
    DEFAULT_THRESHOLDS,
    DEFAULT_WEIGHTS,
    KEYS,
    DomainError,
    rank,
    validate_preferences,
    validate_query,
    validate_venue,
)


DAY = "2026-12-17"  # Четверг. Фиксированная дата не зависит от момента запуска.


def request(**changes):
    return {"date": DAY, "time": "10:00", "guests": 30, "budget": 20_000, **changes}


def hall(name="А", **changes):
    return {
        "name": name, "address": "Учебная ул., 1", "metro": "Петроградская",
        "walk": 12, "capacity": 30, "area": 70, "rate": 4000, "weekend_rate": 4500,
        "min_hours": 1, "opens": "09:00", "closes": "18:00", "busy": [],
        "screen": True, "mic": False, "board": True, "verified": True,
        "demo": True, "checked_at": DAY, "photo": "", "source": "",
        **changes,
    }


def booking(start, end, date=DAY):
    return {"date": date, "start": start, "end": end}


class SeminarExample(unittest.TestCase):
    """Контрольная заявка из раздела 5 постановки задачи."""

    def test_change_priorities_and_split_first_place(self):
        venues = [hall("Малый", capacity=20, rate=1), hall("А"), hall("Б", rate=4750, walk=4)]
        for price, walk, expected in (
            (0.3, 0.1, [("А", 1, 0.2), ("Б", 2, -0.2)]),
            (0.1, 0.3, [("Б", 1, 0.2), ("А", 2, -0.2)]),
            (0.2, 0.2, [("А", 1, 0.0), ("Б", 1, 0.0)]),
        ):
            with self.subTest(price=price, walk=walk):
                weights = dict.fromkeys(KEYS, 0.1)
                weights.update(price=price, walk=walk)
                result = rank(venues, request(weights=weights))
                self.assertEqual(len(result["excluded"]), 1)
                self.assertEqual(result["excluded"][0]["venue"]["name"], "Малый")
                self.assertIn("20 из 30", result["excluded"][0]["reasons"][0])
                actual = [(r["venue"]["name"], r["place"], r["score"]) for r in result["items"]]
                self.assertEqual(actual, expected)


class SirTest(unittest.TestCase):
    def test_decision_matrix_and_weighted_flows(self):
        # По цене А выигрывает у Б наполовину и у В полностью.
        # По вместимости все предпочтения направлены в обратную сторону.
        venues = [hall(), hall("Б", capacity=45, rate=4375), hall("В", capacity=60, rate=4750)]
        weights = dict.fromkeys(KEYS, 0)
        weights.update(price=3, capacity=1)
        result = rank(venues, request(weights=weights))
        a, b, c = result["items"]
        self.assertEqual(a["values"], {
            "price": 16_000, "capacity": 30, "area": 70, "walk": 12, "reserve": 240,
            "screen": 1, "mic": 0, "board": 1,
        })
        self.assertEqual(result["weights"]["price"], 0.75)
        self.assertEqual(result["weights"]["capacity"], 0.25)
        self.assertEqual(a["superiority"], {**dict.fromkeys(KEYS, 0), "price": 1.5})
        self.assertEqual(a["inferiority"], {**dict.fromkeys(KEYS, 0), "capacity": 1.5})
        self.assertEqual(c["superiority"], a["inferiority"])
        self.assertEqual(c["inferiority"], a["superiority"])
        self.assertEqual(b["superiority"]["price"], 0.5)
        self.assertEqual(b["inferiority"]["price"], 0.5)
        self.assertEqual(
            [(r["s_flow"], r["i_flow"], r["score"]) for r in (a, b, c)],
            [(1.125, 0.375, 0.75), (0.5, 0.5, 0.0), (0.375, 1.125, -0.75)],
        )

    def test_preferred_direction_for_all_eight_criteria(self):
        better = hall("Лучший", walk=4, capacity=60, area=120, closes="19:00", mic=True)
        worse = hall("Другой", rate=4750, screen=False, board=False)
        first, second = rank([worse, better], request())["items"]
        self.assertEqual(first["superiority"], dict.fromkeys(KEYS, 1))
        self.assertEqual(first["inferiority"], dict.fromkeys(KEYS, 0))
        self.assertEqual(first["score"], 1)
        self.assertEqual(second["score"], -1)

    def test_linear_preference_at_and_between_thresholds(self):
        thresholds = {**DEFAULT_THRESHOLDS, "walk": {"q": 2, "p": 6}}
        for delta, strength in ((0, 0), (1, 0), (2, 0), (3, 0.25), (4, 0.5), (6, 1), (12, 1)):
            with self.subTest(delta=delta):
                first, second = rank(
                    [hall(), hall("Б", walk=12+delta)], request(thresholds=thresholds)
                )["items"]
                self.assertEqual(first["superiority"]["walk"], strength)
                self.assertEqual(second["inferiority"]["walk"], strength)
                self.assertEqual(first["inferiority"]["walk"], 0)
                self.assertEqual(second["superiority"]["walk"], 0)

    def test_equal_binaries_never_give_preference(self):
        for attribute in ("screen", "mic", "board"):
            for a, b in ((False, False), (False, True), (True, False), (True, True)):
                with self.subTest(attribute=attribute, a=a, b=b):
                    venues = [hall("А", **{attribute: a}), hall("Б", **{attribute: b})]
                    rows = rank(venues, request())["items"]
                    first_input = next(row for row in rows if row["venue"]["name"] == "А")
                    self.assertEqual(first_input["superiority"][attribute], int(a and not b))
                    self.assertEqual(first_input["inferiority"][attribute], int(b and not a))

    def test_decimal_tie_is_exact_with_different_decompositions(self):
        weights = dict.fromkeys(KEYS, 0)
        weights.update(price=0.3, capacity=0.1, area=0.2)
        a, b = hall(), hall("Б", rate=4750, capacity=60, area=120)
        rows = rank([a, b], request(weights=weights))["items"]
        self.assertEqual([(r["score"], r["place"]) for r in rows], [(0, 1), (0, 1)])

    def test_ties_and_reordering_do_not_change_scores(self):
        venues = [hall("А"), hall("Б"), hall("В", rate=5000)]
        before = deepcopy(venues)
        rows = rank(venues, request())["items"]
        self.assertEqual([r["place"] for r in rows], [1, 1, 3])
        self.assertEqual(venues, before)
        again = rank(venues[::-1], request())["items"]
        self.assertCountEqual(rows, again)
        self.assertAlmostEqual(sum(r["score"] for r in rows), 0)

    def test_single_candidate_has_zero_flows(self):
        result = rank([hall(), hall("Б", checked_at="", verified=False)], request())
        self.assertEqual(len(result["items"]), 1)
        row = result["items"][0]
        self.assertEqual((row["place"], row["s_flow"], row["i_flow"], row["score"]), (1, 0, 0, 0))
        self.assertEqual(row["superiority"], dict.fromkeys(KEYS, 0))


class EligibilityTest(unittest.TestCase):
    def test_cost_for_weekend_and_minimum_billing_hours(self):
        friday, saturday, sunday = "2026-12-18", "2026-12-19", "2026-12-20"
        # Пять оплачиваемых часов, зал нужен с 10 до 14.
        venue = hall(min_hours=5, closes="14:00")
        for date, expected in ((friday, 20_000), (saturday, 22_500), (sunday, 22_500)):
            with self.subTest(date=date):
                query = request(date=date, budget=expected)
                values = rank([venue], query)["items"][0]["values"]
                self.assertEqual(values["price"], expected)
                self.assertEqual(values["reserve"], 0)
                self.assertEqual(rank([venue], request(date=date, budget=expected-1))["items"], [])

    def test_slot_boundaries_and_dates(self):
        free = [booking("09:00", "10:00"), booking("14:00", "15:00"),
                booking("10:00", "14:00", "2026-12-18")]
        self.assertEqual(len(rank([hall(busy=free)], request())["items"]), 1)
        for slot in (booking("09:30", "10:01"), booking("13:59", "14:30"),
                     booking("09:00", "15:00"), booking("11:00", "11:30")):
            with self.subTest(slot=slot):
                self.assertFalse(rank([hall(busy=[slot])], request())["items"])

    def test_opening_hours_and_midnight(self):
        for venue in (hall(opens="10:01"), hall(closes="13:59")):
            self.assertFalse(rank([venue], request())["items"])
        result = rank([hall(opens="20:00", closes="24:00")], request(time="20:00"))
        self.assertEqual(result["items"][0]["values"]["reserve"], 0)

    def test_explanation_includes_each_hard_constraint(self):
        venue = hall(capacity=29, opens="11:00", rate=5500, busy=[booking("12:00", "13:00")])
        result = rank([venue], request())
        self.assertEqual(result["items"], [])
        reasons = result["excluded"][0]["reasons"]
        self.assertEqual(len(reasons), 4)
        self.assertIn("2 000", " ".join(reasons))
        self.assertEqual(rank([], request())["items"], [])

    def test_missing_and_false_are_distinct(self):
        venues = [hall("Нет данных", mic=None), hall("Без микрофона", mic=False),
                  hall("Не проверен", verified=False), hall("Неизвестный тариф", rate=None)]
        result = rank(venues, request())
        self.assertEqual(len(result["excluded"]), 3)
        self.assertEqual(result["items"][0]["venue"]["name"], "Без микрофона")

    def test_zero_price_and_zero_walk_are_valid(self):
        result = rank([hall(rate=0, walk=0)], request(budget=0))
        values = result["items"][0]["values"]
        self.assertEqual((values["price"], values["walk"]), (0, 0))


class ValidationTest(unittest.TestCase):
    def test_settings_are_copied_without_normalization(self):
        weights = dict.fromkeys(KEYS, 5)
        thresholds = deepcopy(DEFAULT_THRESHOLDS)
        checked = validate_preferences(weights, thresholds)
        weights["board"] = 0
        thresholds["area"]["p"] = 17
        self.assertEqual(checked["weights"]["board"], 5)
        self.assertEqual(checked["thresholds"]["area"]["p"], DEFAULT_THRESHOLDS["area"]["p"])
        self.assertEqual(validate_query(request())["weights"], DEFAULT_WEIGHTS)

    def test_invalid_weights_are_rejected(self):
        for weights in [None, [], {}, dict.fromkeys(KEYS, 0), {**DEFAULT_WEIGHTS, "extra": 1}]:
            with self.subTest(weights=weights), self.assertRaises(DomainError):
                validate_preferences(weights, DEFAULT_THRESHOLDS)
        for w in (-1, True, None, "20", float("nan"), float("inf")):
            with self.subTest(w=w), self.assertRaises(DomainError):
                validate_query(request(weights={**DEFAULT_WEIGHTS, "price": w}))

    def test_invalid_thresholds_are_rejected(self):
        for pair in (None, {}, {"q": 0}, {"q": -1, "p": 1}, {"q": 3, "p": 3},
                     {"q": 5, "p": 2}, {"q": 0, "p": False}):
            with self.subTest(pair=pair), self.assertRaises(DomainError):
                validate_preferences(DEFAULT_WEIGHTS, {**DEFAULT_THRESHOLDS, "price": pair})
        with self.assertRaises(DomainError):
            validate_query(request(thresholds={**DEFAULT_THRESHOLDS, "mic": {"q": 0, "p": 1}}))

    def test_invalid_request(self):
        for invalid in (None, {}, request(time="20:01"), request(time="24:00"), request(time="9:00"),
                        request(date="2026-02-29"), request(guests=0), request(guests=True),
                        request(budget=-1), request(budget="20000")):
            with self.subTest(invalid=invalid), self.assertRaises(DomainError):
                rank([], invalid)

    def test_unverified_card_accepts_unknown_fields(self):
        draft = hall(verified=False, metro="", checked_at="", opens="", closes="", walk=None,
                     mic=None, area=None, board=None, weekend_rate=None, photo="")
        saved = validate_venue(draft)
        self.assertIsNone(saved["mic"])
        self.assertEqual(saved["opens"], "")
        self.assertEqual(saved["photo"], "")
        self.assertFalse(rank([saved], request())["items"])
        self.assertEqual(validate_venue(hall(verified=False, opens=""))["closes"], "18:00")
        self.assertEqual(validate_venue(hall(verified=False, closes=""))["opens"], "09:00")
        with self.assertRaises(DomainError):
            validate_venue({**draft, "opens": "25:00"})

    def test_invalid_or_incomplete_verified_card(self):
        self.assertEqual(validate_venue(hall())["photo"], "")
        for changes in ({"opens": ""}, {"closes": ""}, {"metro": ""}, {"checked_at": ""},
                        {"rate": None}, {"board": 1}, {"board": None}, {"min_hours": 0},
                        {"photo": "../index"}, {"source": "javascript:alert(1)"},
                        {"closes": "09:00"}, {"busy": [booking("12:00", "11:00")]}):
            with self.subTest(changes=changes), self.assertRaises(DomainError):
                validate_venue(hall(**changes))
