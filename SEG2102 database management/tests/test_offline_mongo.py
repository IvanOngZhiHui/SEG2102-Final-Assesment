"""Sanity check of handlers.py's Mongo logic without a live MongoDB."""
import mongomock

from dbinjection import handlers as h


def make_col():
    client = mongomock.MongoClient()
    db = client["seg2102_test"]
    db.users.insert_many([
        {"uid": 0, "username": "admin", "password": "pass_000000", "email": "admin@lab.local", "role": "admin"},
        {"uid": 1, "username": "user_1", "password": "pass_000001", "email": "user_1@lab.local", "role": "user"},
        {"uid": 2, "username": "user_2", "password": "pass_000002", "email": "user_2@lab.local", "role": "user"},
    ])
    return db.users


def check(label, cond):
    print(f"[{'PASS' if cond else 'FAIL'}] {label}")
    assert cond, label


def test_offline_mongo():
    col = make_col()

    # --- config A ---
    r = h.mongo_login_a(col, "admin", {"$ne": ""})
    check("A: $ne auth bypass -> status ok", r["status"] == "ok" and r["data"]["username"] == "admin")

    r = h.mongo_lookup_a(col, {"$gt": 0})
    check("A: $gt leak -> len(data) > 1", r["status"] == "ok" and len(r["data"]) > 1)

    r = h.mongo_profile_update_a(col, 1, {"role": "admin"})
    check("A: mass assignment writes role", col.find_one({"uid": 1})["role"] == "admin")
    col.update_one({"uid": 1}, {"$set": {"role": "user"}})

    # --- config B ---
    r = h.mongo_login_b(col, "admin", {"$ne": ""})
    check("B: rejects non-string password", r["status"] == "blocked")

    r = h.mongo_lookup_b(col, {"$gt": 0})
    check("B: rejects dict id", r["status"] == "blocked")

    r = h.mongo_profile_update_b(col, 1, {"role": "admin"})
    check("B: rejects disallowed field 'role'", r["status"] == "blocked")

    r = h.mongo_login_b(col, "admin", "pass_000000")
    check("B: legitimate login still works", r["status"] == "ok")

    # --- config C: catches textbook operators, misses others (by design) ---
    r = h.mongo_login_c(col, "admin", {"$ne": ""})
    check("C: blocks $ne (in blocklist)", r["status"] == "blocked")

    r = h.mongo_login_c(col, "admin", {"$exists": True})
    check("C: $exists EVADES the filter (expected gap)", r["status"] == "ok")

    r = h.mongo_lookup_c(col, {"$gt": 0})
    check("C: blocks $gt (in blocklist)", r["status"] == "blocked")

    r = h.mongo_lookup_c(col, {"$exists": True})
    check("C: $exists on lookup EVADES the filter (expected gap)", r["status"] == "ok")

    r = h.mongo_profile_update_c(col, 1, {"role": "admin"})
    check(
        "C: mass assignment via plain field name ALSO evades the filter (expected gap)",
        col.find_one({"uid": 1})["role"] == "admin",
    )
    col.update_one({"uid": 1}, {"$set": {"role": "user"}})

    # --- config D ---
    r = h.mongo_profile_update_d(col, 1, {"role": "admin"})
    check("D: rejects disallowed field 'role'", r["status"] == "blocked")

    print("\nAll offline Mongo handler checks passed.")


if __name__ == "__main__":
    test_offline_mongo()