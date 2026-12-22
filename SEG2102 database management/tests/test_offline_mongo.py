"""Offline unit tests for MongoDB handlers in dbinjection.handlers."""
import unittest

import mongomock

from dbinjection import handlers as h


class BrokenCollection:
    """Stub collection that simulates driver/server exceptions."""

    def find_one(self, *args, **kwargs):
        raise RuntimeError("driver boom")

    def find(self, *args, **kwargs):
        raise RuntimeError("driver boom")

    def update_one(self, *args, **kwargs):
        raise RuntimeError("driver boom")


class TestOfflineMongoHandlers(unittest.TestCase):
    def setUp(self):
        client = mongomock.MongoClient()
        db = client["seg2102_test"]
        db.users.insert_many([
            {"uid": 0, "username": "admin", "password": "pass_000000", "email": "admin@lab.local", "role": "admin"},
            {"uid": 1, "username": "user_1", "password": "pass_000001", "email": "user_1@lab.local", "role": "user"},
            {"uid": 2, "username": "user_2", "password": "pass_000002", "email": "user_2@lab.local", "role": "user"},
        ])
        db.users_safe.insert_many([
            {"uid": 0, "username": "admin", "email": "admin@lab.local", "role": "admin"},
            {"uid": 1, "username": "user_1", "email": "user_1@lab.local", "role": "user"},
            {"uid": 2, "username": "user_2", "email": "user_2@lab.local", "role": "user"},
        ])
        db.products.insert_many([
            {"name": "Product 10", "category": "books", "price": 42.5, "description": "synthetic catalog item 10"},
            {"name": "Product 1", "category": "electronics", "price": 19.99, "description": "synthetic catalog item 1"},
            {"name": "Product 2", "category": "electronics", "price": 9.99, "description": "synthetic catalog item 2"},
            {"name": "Widget 1", "category": "home", "price": 5.0, "description": "synthetic catalog item 3"},
        ])
        self.users = db.users
        self.users_safe = db.users_safe
        self.products = db.products

    def test_existing_config_behaviors_and_expected_gaps(self):
        # --- config A ---
        r = h.mongo_login_a(self.users, "admin", {"$ne": ""})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["data"]["username"], "admin")

        r = h.mongo_lookup_a(self.users, {"$gt": 0})
        self.assertEqual(r["status"], "ok")
        self.assertEqual([d["uid"] for d in r["data"]], [1, 2])

        r = h.mongo_profile_update_a(self.users, 1, {"role": "admin"})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(self.users.find_one({"uid": 1})["role"], "admin")
        self.users.update_one({"uid": 1}, {"$set": {"role": "user"}})

        # --- config B ---
        self.assertEqual(h.mongo_login_b(self.users, "admin", {"$ne": ""})["status"], "blocked")
        self.assertEqual(h.mongo_lookup_b(self.users, {"$gt": 0})["status"], "blocked")
        self.assertEqual(h.mongo_profile_update_b(self.users, 1, {"role": "admin"})["status"], "blocked")
        self.assertEqual(h.mongo_login_b(self.users, "admin", "pass_000000")["status"], "ok")

        # --- config C: catches textbook operators, misses others (by design) ---
        self.assertEqual(h.mongo_login_c(self.users, "admin", {"$ne": ""})["status"], "blocked")
        self.assertEqual(h.mongo_login_c(self.users, "admin", {"$exists": True})["status"], "ok")
        self.assertEqual(h.mongo_lookup_c(self.users, {"$gt": 0})["status"], "blocked")
        self.assertEqual(h.mongo_lookup_c(self.users, {"$exists": True})["status"], "ok")

        h.mongo_profile_update_c(self.users, 1, {"role": "admin"})
        self.assertEqual(self.users.find_one({"uid": 1})["role"], "admin")

        # --- config D ---
        self.assertEqual(h.mongo_profile_update_d(self.users, 1, {"role": "admin"})["status"], "blocked")

    def test_consistent_legitimate_search_across_all_configs(self):
        expected_product_1 = [
            {"name": "Product 1", "category": "electronics", "price": 19.99},
            {"name": "Product 10", "category": "books", "price": 42.5},
        ]
        for cfg in ("a", "b", "c", "d"):
            fn = h.MONGO_REGISTRY[("search", cfg)]
            with self.subTest(cfg=cfg, case="keyword"):
                res = fn(self.products, {"keyword": "Product 1"})
                self.assertEqual(res, {"status": "ok", "data": expected_product_1})
            with self.subTest(cfg=cfg, case="case_insensitive"):
                res = fn(self.products, {"keyword": "product 1"})
                self.assertEqual(res, {"status": "ok", "data": expected_product_1})
            with self.subTest(cfg=cfg, case="keyword_and_category"):
                res = fn(self.products, {"keyword": "Product 1", "category": "electronics"})
                self.assertEqual(
                    res,
                    {"status": "ok", "data": [{"name": "Product 1", "category": "electronics", "price": 19.99}]},
                )
            with self.subTest(cfg=cfg, case="empty_filter"):
                res = fn(self.products, {})
                self.assertEqual(
                    [d["name"] for d in res["data"]],
                    ["Product 1", "Product 10", "Product 2", "Widget 1"],
                )

    def test_equivalent_legitimate_lookup_and_login_records(self):
        expected_user_1 = [{"uid": 1, "username": "user_1", "email": "user_1@lab.local", "role": "user"}]
        expected_login_admin = {"uid": 0, "username": "admin", "role": "admin"}

        for cfg in ("a", "b", "c", "d"):
            col = self.users_safe if cfg == "d" else self.users
            lookup_fn = h.MONGO_REGISTRY[("lookup", cfg)]
            with self.subTest(cfg=cfg, op="lookup"):
                self.assertEqual(lookup_fn(col, 1), {"status": "ok", "data": expected_user_1})

            login_fn = h.MONGO_REGISTRY[("login", cfg)]
            with self.subTest(cfg=cfg, op="login"):
                self.assertEqual(
                    login_fn(self.users, "admin", "pass_000000"),
                    {"status": "ok", "data": expected_login_admin},
                )
                self.assertEqual(
                    login_fn(self.users, "user_1", "wrong_pass"),
                    {"status": "auth_failed", "data": None},
                )

        # uid=0 (admin) and numeric string IDs remain valid in B/D
        self.assertEqual(h.mongo_lookup_b(self.users, 0)["data"][0]["username"], "admin")
        self.assertEqual(h.mongo_lookup_b(self.users, "1")["data"], expected_user_1)

    def test_search_injection_and_allow_listing(self):
        # A allows unescaped regex and operator injection via keyword
        self.assertEqual(len(h.mongo_search_a(self.products, {"keyword": {"$ne": ""}})["data"]), 4)
        self.assertEqual(len(h.mongo_search_a(self.products, {"keyword": "Product.*"})["data"]), 3)

        # C blocks $where and $ne, but $exists evades the blocklist (expected gap)
        self.assertEqual(
            h.mongo_search_c(self.products, {"$where": "sleep(1500) || true"})["status"], "blocked"
        )
        self.assertEqual(h.mongo_search_c(self.products, {"keyword": {"$ne": ""}})["status"], "blocked")
        self.assertEqual(h.mongo_search_c(self.products, {"keyword": {"$exists": True}})["status"], "ok")

        # B/D escape regex metacharacters and strictly enforce allowed keys/types
        for fn in (h.mongo_search_b, h.mongo_search_d):
            self.assertEqual(fn(self.products, {"keyword": "Product.*"}), {"status": "ok", "data": []})
            bad_filters = [
                None,
                "",
                [],
                "Product 1",
                {1: "Product 1"},
                {"$where": "sleep(1500) || true"},
                {"keyword": "Product 1", "$or": [{"name": "x"}]},
                {"keyword": "Product 1", "role": "admin"},
                {"name": "Product 1"},
                {"keyword": None},
                {"category": 123},
                {"keyword": "Product\x001"},
                {"category": "books\x00"},
            ]
            for payload in bad_filters:
                with self.subTest(fn=fn.__name__, payload=payload):
                    self.assertEqual(fn(self.products, payload)["status"], "blocked")

    def test_strict_type_and_field_validation_in_b_and_d(self):
        for bad_cred in ({"$ne": ""}, 123, True, None, "a\x00b"):
            for fn in (h.mongo_login_b, h.mongo_login_d):
                with self.subTest(fn=fn.__name__, bad_cred=bad_cred):
                    self.assertEqual(fn(self.users, "admin", bad_cred)["status"], "blocked")
                    self.assertEqual(fn(self.users, bad_cred, "pass_000000")["status"], "blocked")

        bad_ids = [True, False, 1.0, -1, "1_0", " 1 ", "+1", "١", "", 2_147_483_648, {"$gt": 0}]
        for bad_id in bad_ids:
            for fn in (h.mongo_lookup_b, h.mongo_lookup_d):
                with self.subTest(fn=fn.__name__, bad_id=bad_id):
                    self.assertEqual(fn(self.users, bad_id)["status"], "blocked")
            for fn in (h.mongo_profile_update_b, h.mongo_profile_update_d):
                with self.subTest(fn=fn.__name__, bad_id=bad_id):
                    self.assertEqual(fn(self.users, bad_id, {"email": "ok@lab.local"})["status"], "blocked")

        bad_updates = [
            None,
            [],
            "role=admin",
            {},
            {"role": "admin"},
            {"email": "ok@lab.local", "role": "admin"},
            {"email": "ok@lab.local", "$set": {"role": "admin"}},
            {123: "x"},
            {"email": {"$ne": ""}},
            {"email": None},
            {"email": "   "},
            {"email": "bad\x00@lab.local"},
        ]
        for bad_update in bad_updates:
            for fn in (h.mongo_profile_update_b, h.mongo_profile_update_d):
                with self.subTest(fn=fn.__name__, bad_update=bad_update):
                    self.assertEqual(fn(self.users, 1, bad_update)["status"], "blocked")

        res = h.mongo_profile_update_b(self.users, 1, {"email": "user1.updated@lab.local"})
        self.assertEqual(res, {"status": "ok", "data": {"matched": 1, "modified": 1}})
        self.assertEqual(self.users.find_one({"uid": 1})["email"], "user1.updated@lab.local")

    def test_consistent_exception_handling_all_mongo_handlers(self):
        broken = BrokenCollection()
        sample_args = {
            "login": ("admin", "pass_000000"),
            "search": ({"keyword": "Product 1"},),
            "lookup": (1,),
            "profile": (1, {"email": "user1.updated@lab.local"}),
        }
        for (op, cfg), fn in h.MONGO_REGISTRY.items():
            with self.subTest(op=op, cfg=cfg):
                res = fn(broken, *sample_args[op])
                self.assertEqual(res, {"status": "error", "data": "driver boom"})

        # Non-dict search input in A triggers driver error rather than crashing
        self.assertEqual(h.mongo_search_a(self.products, "not-a-dict")["status"], "error")


if __name__ == "__main__":
    unittest.main()