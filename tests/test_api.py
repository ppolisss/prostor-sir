"""Проверки HTTP-сценариев с изолированной файловой БД SQLite."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier

from zal import create_app
from zal.domain import DEFAULT_THRESHOLDS, KEYS
from zal.events import TariffChanged


HEADERS = {"X-Zal": "1"}
ACCOUNT = dict(name="Мария", email="Maria@example.org", password="test-pass-123")
A = dict(
    name="Зал А", address="ул. Теста, 1", metro="Лесная", walk=12, capacity=40,
    area=75, rate=4000, weekend_rate=4000, min_hours=1, opens="08:00", closes="22:00",
    busy=[], screen=True, mic=False, board=True, verified=True, demo=True,
    source="https://example.org/hall", checked_at="2026-12-17", photo="hall",
)
B = dict(A, name="Зал Б", rate=4750, weekend_rate=4750, walk=4)
C = dict(A, name="Зал В", capacity=20)
QUERY = dict(
    date="2026-12-21", time="12:00", guests=30, budget=20000,
    weights=dict(dict.fromkeys(KEYS, 10), price=30),
)


class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = dict(TESTING=True, DATABASE=Path(tmp.name) / "zal.sqlite3", SEED=[A, B, C])
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        self.service = self.app.extensions["zal"]

    def call(self, method, path, body=None, *, status=200, client=None, **headers):
        response = (client or self.client).open(
            "/api/" + path, method=method, json=body, headers={**HEADERS, **headers}
        )
        self.assertEqual(response.status_code, status, response.get_data(as_text=True)[:300])
        self.assertTrue(response.is_json)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        if status >= 400:
            self.assertEqual(set(response.json), {"error"})
        return response.json

    def register(self, client=None, **fields):
        payload = {**ACCOUNT, **fields}
        return self.call("POST", "register", payload, status=201, client=client)["user"]

    def test_isolated_seminar_scenarios(self):
        before = self.call("GET", "venues")
        cases = self.call("GET", "seminar")["scenarios"]
        self.assertEqual(len(cases), 3)
        for case, leaders in zip(cases, [["Зал А"], ["Зал Б"], ["Зал А", "Зал Б"]]):
            self.assertEqual([x["venue"]["name"] for x in case["items"] if x["place"] == 1],
                             leaders)
            self.assertEqual(case["excluded"][0]["venue"]["capacity"], 20)
            self.assertEqual(case["thresholds"]["price"]["p"], 3000)
            self.assertEqual(case["thresholds"]["walk"]["p"], 8)
        self.assertEqual(self.call("GET", "venues"), before)

    def save(self, query=QUERY, client=None):
        payload = {"query": query, "result": {"items": []}}
        return self.call("POST", "history", payload, status=201, client=client)

    def events(self):
        with self.service.database.transaction() as tx:
            return [(row["kind"], json.loads(row["payload"])) for row in
                    tx.conn.execute("SELECT kind, payload FROM events ORDER BY id")]

    def test_guest_can_rank_without_saving(self):
        start = self.call("GET", "bootstrap")
        self.assertTrue(start["first_run"])
        self.assertIsNone(start["user"])
        self.assertEqual(start["venues"], self.call("GET", "venues")["venues"])
        result = self.call("POST", "rank", QUERY)
        self.assertEqual([x["venue"]["name"] for x in result["items"]], ["Зал А", "Зал Б"])
        self.assertEqual(result["excluded"][0]["venue"]["name"], "Зал В")
        self.assertAlmostEqual(result["items"][0]["score"], .2)
        self.call("GET", "history", status=401)
        self.call("POST", "history", {"query": QUERY}, status=401)
        self.call("PUT", "profile", {}, status=401)
        self.call("POST", "venues", A, status=401)
        self.register()
        self.call("POST", "rank", QUERY)
        self.assertEqual(self.call("GET", "history")["history"], [])

    def test_history_summary_lists_all_first_places(self):
        self.register()
        weights = dict.fromkeys(KEYS, 10)
        weights.update(price=20, walk=20)
        snapshot = self.save(dict(QUERY, weights=weights))
        self.assertEqual([row["place"] for row in snapshot["result"]["items"]], [1, 1])
        summary = self.call("GET", "history")["history"][0]
        self.assertEqual(summary["winner"], "Зал А, Зал Б")
        self.assertEqual(summary["count"], 2)

    def test_settings_authentication_and_restart(self):
        user = self.register()
        self.assertEqual(user["role"], "admin")
        self.assertEqual(user["email"], "maria@example.org")
        self.assertFalse({"password", "password_hash"} & user.keys())
        with self.service.database.transaction() as tx:
            self.assertNotIn(ACCOUNT["password"], tx.users.find(user["email"])["password_hash"])
        self.call("POST", "register", dict(ACCOUNT, email=user["email"]), status=409)
        prefs = dict(name="Маша", weights=QUERY["weights"], thresholds=DEFAULT_THRESHOLDS)
        self.call("PUT", "profile", dict(prefs, weights={}), status=400)
        self.assertEqual(self.call("GET", "bootstrap")["user"], user)
        updated = self.call("PUT", "profile", prefs)["user"]
        self.assertEqual(updated, {**user, **prefs})
        restarted = create_app(self.config).test_client()
        restarted.set_cookie("zal_session", self.client.get_cookie("zal_session").value)
        self.assertEqual(self.call("GET", "bootstrap", client=restarted)["user"], updated)
        self.call("POST", "logout", {})
        self.assertIsNone(self.call("GET", "bootstrap")["user"])
        self.call("POST", "login", dict(ACCOUNT, password="wrong-password"), status=401)
        self.assertEqual(self.call("POST", "login", ACCOUNT)["user"], updated)
        self.assertFalse(self.call("GET", "bootstrap")["first_run"])

    def test_only_one_first_admin_when_registrations_overlap(self):
        def enroll(number):
            user = self.register(self.app.test_client(), email=f"person{number}@example.org")
            return user["role"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(enroll, [1, 2]), ["admin", "user"])

    def test_history_private_and_catalog_admin_only(self):
        admin = self.register()
        member = self.app.test_client()
        user = self.register(member, email="user@example.org", role="admin")
        self.assertEqual(user["role"], "user")
        self.assertEqual(self.call("PUT", "profile", admin, client=member)["user"]["role"], "user")
        self.call("POST", "venues", A, client=member, status=403)
        self.call("PUT", "venues/1", B, client=member, status=403)
        self.call("DELETE", "venues/1", client=member, status=403)
        snap = self.save(client=member)
        self.assertEqual(snap["result"], self.call("POST", "rank", QUERY))
        self.assertIsNotNone(datetime.fromisoformat(snap["created_at"]).tzinfo)
        path = f"history/{snap['id']}"
        self.assertEqual(self.call("GET", "history")["history"], [])
        self.call("GET", path, status=404)
        self.call("DELETE", path, status=404)
        self.assertEqual(self.call("GET", path, client=member), snap)
        self.call("DELETE", path, client=member)
        self.call("GET", path, status=404, client=member)
        with self.service.database.transaction() as tx:
            self.assertEqual(tx.conn.execute("SELECT COUNT(*) FROM history_venues").fetchone()[0], 0)

    def test_tariff_event_preserves_snapshot_and_detects_conflicts(self):
        self.register()
        snap = self.save()
        first = self.call("GET", "venues")["venues"][0]
        self.assertEqual(self.call("PUT", "venues/1", first)["venue"], first)
        self.assertEqual(self.events(), [])
        updated = self.call("PUT", "venues/1", dict(first, rate=6000))["venue"]
        self.assertEqual(updated["version"], 2)
        self.call("PUT", "venues/1", first, status=409)
        self.call("DELETE", "venues/1", status=409, **{"If-Match": '"1"'})
        [(kind, event)] = self.events()
        self.assertEqual(kind, "TariffChanged")
        self.assertEqual((event["old"]["rate"], event["new"]["rate"]), (4000, 6000))
        self.assertEqual(self.call("GET", "history/1"), dict(snap, stale=True))
        self.save(snap["query"])
        history = self.call("GET", "history")["history"]
        self.assertEqual(
            [(s["winner"], s["count"], s["stale"]) for s in history],
            [("Зал Б", 1, False), ("Зал А", 2, True)],
        )

    def test_concurrent_tariff_edits_and_save_use_consistent_versions(self):
        self.register()
        cookie = self.client.get_cookie("zal_session")
        start = Barrier(3, timeout=5)

        def action(rate):
            client = self.app.test_client()
            client.set_cookie("zal_session", cookie.value)
            start.wait()
            if rate is None:
                return self.save(client=client)
            response = client.put(
                "/api/venues/1", json=dict(A, rate=rate, version=1), headers=HEADERS
            )
            return response.status_code

        with ThreadPoolExecutor(max_workers=3) as pool:
            edit_a, edit_b, snapshot = pool.map(action, (4200, 4300, None))
        self.assertCountEqual([edit_a, edit_b], [200, 409])
        [(kind, event)] = self.events()
        self.assertEqual(kind, "TariffChanged")
        [card] = [row for row in snapshot["result"]["items"] if row["venue"]["id"] == 1]
        version = card["venue"]["version"]
        expected_rate = event["old" if version == 1 else "new"]["rate"]
        self.assertEqual(card["values"]["price"], 4 * expected_rate)
        # По завершении обеих операций старый снимок обязан быть помечен,
        # а созданный после смены цены остаётся актуальным.
        current = self.call("GET", f"history/{snapshot['id']}")
        self.assertEqual(current, dict(snapshot, stale=version == 1))

    def test_card_edit_even_when_excluded_and_catalog_expansion(self):
        self.register()
        self.save()
        self.call("PUT", "venues/3", dict(C, version=1, capacity=50))
        self.assertTrue(self.call("GET", "history/1")["stale"])
        self.assertEqual(len(self.save()["result"]["items"]), 3)
        new = self.call("POST", "venues", dict(A, name="Зал Г"), status=201)["venue"]
        self.assertTrue(self.call("GET", "history/2")["stale"])
        self.assertEqual(new["id"], 4)
        self.assertEqual([k for k, _ in self.events()], ["VenueEdited", "VenueAdded"])

    def test_seed_files_and_ranking_by_dataset(self):
        seed_config = dict(self.config, DATABASE=self.config["DATABASE"].with_name("seed.db"), SEED=None)
        client = create_app(seed_config).test_client()
        catalog = self.call("GET", "bootstrap", client=client)["venues"]
        source = Path(__file__).resolve().parents[1] / "zal"
        for dataset, filename in (("demo", "seed.json"), ("real", "real_venues.json")):
            with self.subTest(dataset=dataset):
                path = source / filename
                rows = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else []
                selected = [v for v in catalog if v["demo"] == (dataset == "demo")]
                self.assertCountEqual([v["name"] for v in selected], [v["name"] for v in rows])
                query = dict(QUERY, dataset=dataset)
                result = self.call("POST", "rank", query, client=client)
                self.assertCountEqual(
                    [entry["venue"]["id"] for entry in result["items"] + result["excluded"]],
                    [v["id"] for v in selected],
                )
                self.assertTrue(all(entry["venue"]["verified"] for entry in result["items"]))

    def test_implicit_dataset_and_independent_snapshots(self):
        self.register()
        self.call("POST", "venues", dict(A, name="Зал Г", demo=False), status=201)
        self.call("POST", "venues", dict(C, name="Зал Д", demo=False), status=201)
        for dataset in ("all", 0, [], {}):
            self.call("POST", "rank", dict(QUERY, dataset=dataset), status=400)
        all_venues = self.save(dict(QUERY, dataset=None))
        self.assertNotIn("dataset", all_venues["query"])
        self.assertEqual(all_venues["result"], self.call("POST", "rank", QUERY))
        self.assertEqual(len(all_venues["result"]["items"]), 3)
        demo = self.save(dict(QUERY, dataset="demo"))
        real = self.save(dict(QUERY, dataset="real"))
        self.assertEqual(len(demo["result"]["items"]), 2)
        self.assertAlmostEqual(demo["result"]["items"][0]["score"], .2)
        self.assertEqual(len(real["result"]["items"]), 1)
        self.assertEqual(real["result"]["items"][0]["score"], 0)
        self.assertEqual([x["venue"]["name"] for x in real["result"]["excluded"]], ["Зал Д"])
        for dataset, snap in (("demo", demo), ("real", real)):
            stored = self.call("GET", f"history/{snap['id']}")
            self.assertEqual(stored, snap)
            self.assertEqual(stored["query"]["dataset"], dataset)
        history = self.call("GET", "history")["history"]
        self.assertEqual([s["query"].get("dataset") for s in history], ["real", "demo", None])

    def test_only_affected_datasets_become_stale(self):
        self.register()

        def verify(method, path, body, expected, **headers):
            snaps = [self.save(dict(QUERY, dataset=d)) for d in ("demo", "real", None)]
            self.call(method, path, body, status=201 if method == "POST" else 200, **headers)
            for snap, stale in zip(snaps, expected, strict=True):
                current = self.call("GET", f"history/{snap['id']}")
                self.assertEqual(current, dict(snap, stale=stale))

        added = dict(A, name="Зал Г", demo=False)
        verify("POST", "venues", added, (False, True, True))
        verify("PUT", "venues/4", dict(added, version=1, rate=4800), (False, True, True))
        verify("PUT", "venues/3", dict(C, version=1, walk=7), (True, False, True))
        verify("PUT", "venues/3", dict(C, version=2, demo=False), (True, True, True))
        verify("PUT", "venues/4", dict(added, version=2, demo=True), (True, True, True))
        verify("DELETE", "venues/4", None, (True, False, True), **{"If-Match": '"3"'})

    def test_deletion_does_not_restore_seed_or_remove_history(self):
        self.register()
        snap = self.save()
        for key in (1, 2, 3):
            self.call("DELETE", f"venues/{key}", **{"If-Match": '"1"'})
        self.assertEqual([k for k, _ in self.events()], ["VenueRemoved"] * 3)
        self.assertEqual(self.call("GET", "history/1"), dict(snap, stale=True))
        empty = self.save()
        self.assertEqual(empty["result"]["items"], [])
        self.assertEqual(self.call("GET", "history")["history"][0]["winner"], "")
        restarted = create_app(self.config).test_client()
        self.assertEqual(self.call("GET", "venues", client=restarted)["venues"], [])

    def test_failed_handler_rolls_back_price_event_and_staleness(self):
        self.register()
        snap = self.save()

        def broken_handler(event, tx):
            self.assertTrue(tx.history.snapshot(1, snap["id"])["stale"])
            raise RuntimeError("Искусственный сбой")

        self.service.bus.subscribe(TariffChanged, broken_handler)
        with self.assertRaisesRegex(RuntimeError, "Искусственный сбой"):
            self.call("PUT", "venues/1", dict(A, version=1, rate=6000))
        self.assertEqual(self.call("GET", "history/1"), snap)
        self.assertEqual(self.call("GET", "venues")["venues"][0]["rate"], 4000)
        self.assertEqual(self.events(), [])

    def test_request_protection(self):
        path = "/api/register"
        self.assertEqual(self.client.post(path, json=ACCOUNT).status_code, 403)
        self.call("POST", "register", ACCOUNT, Origin="https://elsewhere.test", status=403)
        self.call("POST", "register", ACCOUNT, Origin="null", status=403)
        self.assertEqual(self.client.post(path, data=ACCOUNT, headers=HEADERS).status_code, 415)
        for raw, status in [("{", 400), ("[]" * 140000, 413)]:
            response = self.client.post(path, data=raw, content_type="application/json", headers=HEADERS)
            self.assertEqual(response.status_code, status)
            self.assertEqual(set(response.json), {"error"})
        self.assertTrue(self.call("GET", "bootstrap")["first_run"])
        self.call("POST", "register", ACCOUNT, Origin="http://localhost", status=201)
        self.assertEqual(self.client.delete("/api/venues/1").status_code, 403)

    def test_validation_prevents_partial_writes(self):
        for value in ("short", "x" * 129, 12345678, " " * 8):
            self.call("POST", "register", dict(ACCOUNT, password=value), status=400)
        self.call("POST", "register", dict(ACCOUNT, email="abc@"), status=400)
        self.call("POST", "rank", [QUERY], status=400)
        self.call("POST", "rank", dict(QUERY, guests=True), status=400)
        self.register()
        self.call("POST", "history", {"query": dict(QUERY, thresholds={})}, status=400)
        self.call("GET", "history/99999999999999999999", status=404)
        self.call("POST", "venues", dict(A, source="javascript:alert(1)"), status=400)
        self.call("PUT", "venues/1", dict(A, version=1, rate=-1), status=400)
        self.call("DELETE", "venues/1", status=400, **{"If-Match": "not-a-version"})
        self.assertEqual(len(self.call("GET", "venues")["venues"]), 3)
        self.assertEqual(self.call("GET", "history")["history"], [])
        self.assertEqual(self.events(), [])

    def test_real_venue_requires_source_to_be_confirmed(self):
        self.register()
        unconfirmed = dict(A, demo=False, verified=False, source="")
        draft = self.call("POST", "venues", unconfirmed, status=201)["venue"]
        path = f"venues/{draft['id']}"
        self.call("PUT", path, dict(draft, verified=True), status=400)
        query = dict(QUERY, dataset="real")
        before = self.call("POST", "rank", query)
        self.assertFalse(before["items"])
        self.assertEqual(before["excluded"][0]["venue"], draft)
        confirmed = dict(draft, verified=True, source="https://example.org/hall")
        self.call("PUT", path, confirmed)
        after = self.call("POST", "rank", query)
        self.assertEqual(after["items"][0]["venue"]["source"], confirmed["source"])
        self.assertFalse(after["excluded"])


if __name__ == "__main__":
    unittest.main()
