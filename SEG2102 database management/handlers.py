"""Operation x configuration implementations for PostgreSQL and MongoDB.

Every handler returns a dict:
    {"status": "...", "data": ...}

status is one of:
    "ok"          - request succeeded as intended
    "auth_failed" - login correctly rejected (wrong credentials)
    "not_found"   - lookup found nothing
    "blocked"     - a validation/filter check rejected the input before it
                    ever reached the database (config B/C/D's defenses)
    "error"       - the underlying driver/database raised an exception
                    (e.g. a malformed injected query caused a SQL syntax
                    error). This is DELIBERATELY SEPARATE from "blocked":
                    a query that merely crashes was never actually
                    prevented by design, it just happened not to work --
                    counting it as "blocked" (as the original handlers.py
                    silently did, by catching the exception and returning
                    False) would overstate the vulnerable configuration's
                    apparent security.

Four configurations per operation, mirroring the methodology:
    _a  vulnerable          : raw string concatenation (SQL) / raw
                              client-supplied filter (Mongo), no checks.
    _b  parameterized/secure: bound parameters (SQL) / strict type +
                              allow-list checks (Mongo).
    _c  filtered            : same unsafe query construction as _a, wrapped
                              in a DELIBERATELY INCOMPLETE blocklist filter
                              -- stands in for a signature-based detector
                              and is meant to be partially bypassable.
    _d  hardened            : same safe construction as _b, intended to be
                              called with a least-privilege DB connection
                              (app_hardened role for Postgres; the
                              users_safe view for Mongo reads).
"""
import re
from typing import Any

# Deliberately incomplete blocklists (config C) -- see module docstring.
_SQL_BLOCKLIST_RE = re.compile(
    r"--|/\*|;|\bunion\b|\bor\b\s+\d+\s*=\s*\d+|\bsleep\s*\(|\bdrop\b",
    re.IGNORECASE,
)
_MONGO_OP_BLOCKLIST = {"$ne", "$gt", "$gte", "$lt", "$lte", "$regex", "$where"}


def _sql_blocked(value) -> bool:
    return bool(_SQL_BLOCKLIST_RE.search(str(value)))


def _mongo_scan_blocked(obj, depth=0) -> bool:
    if depth > 8:
        return False
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() in _MONGO_OP_BLOCKLIST:
                return True
            if _mongo_scan_blocked(v, depth + 1):
                return True
    elif isinstance(obj, list):
        return any(_mongo_scan_blocked(v, depth + 1) for v in obj)
    return False


# ======================================================================
# PostgreSQL
# ======================================================================

# ---------------------------------------------------------------- login --

def pg_login_a(conn, username: Any, password: Any) -> dict:
    query = f"SELECT id, username, role FROM users WHERE username = '{username}' AND password = '{password}'"
    try:
        with conn.cursor() as cur:
            cur.execute(query)
            row = cur.fetchone()
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {"status": "error", "data": str(exc)}
    if row is None:
        return {"status": "auth_failed", "data": None}
    return {"status": "ok", "data": {"id": row[0], "username": row[1], "role": row[2]}}


def pg_login_b(conn, username: Any, password: Any) -> dict:
    if not isinstance(username, str) or not isinstance(password, str):
        return {"status": "blocked", "data": "non-string credential"}
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, role FROM users WHERE username = %s AND password = %s",
            (username, password),
        )
        row = cur.fetchone()
    conn.commit()
    if row is None:
        return {"status": "auth_failed", "data": None}
    return {"status": "ok", "data": {"id": row[0], "username": row[1], "role": row[2]}}


def pg_login_c(conn, username: Any, password: Any) -> dict:
    if _sql_blocked(username) or _sql_blocked(password):
        return {"status": "blocked", "data": "filter: blocklisted pattern"}
    return pg_login_a(conn, username, password)


def pg_login_d(conn, username: Any, password: Any) -> dict:
    return pg_login_b(conn, username, password)


# --------------------------------------------------------- search (text) --

def pg_search_a(conn, keyword: Any) -> dict:
    query = f"SELECT id, name, category, price FROM products WHERE name ILIKE '%{keyword}%'"
    try:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {"status": "error", "data": str(exc)}
    return {"status": "ok", "data": [{"id": r[0], "name": r[1], "category": r[2], "price": r[3]} for r in rows]}


def pg_search_b(conn, keyword: Any) -> dict:
    if not isinstance(keyword, str):
        return {"status": "blocked", "data": "keyword must be a string"}
    with conn.cursor() as cur:
        cur.execute("SELECT id, name, category, price FROM products WHERE name ILIKE %s", (f"%{keyword}%",))
        rows = cur.fetchall()
    conn.commit()
    return {"status": "ok", "data": [{"id": r[0], "name": r[1], "category": r[2], "price": r[3]} for r in rows]}


def pg_search_c(conn, keyword: Any) -> dict:
    if _sql_blocked(keyword):
        return {"status": "blocked", "data": "filter: blocklisted pattern"}
    return pg_search_a(conn, keyword)


def pg_search_d(conn, keyword: Any) -> dict:
    return pg_search_b(conn, keyword)


# ------------------------------------------------------- lookup by id --

def pg_lookup_a(conn, user_id: Any) -> dict:
    query = f"SELECT id, username, role FROM users WHERE id = {user_id}"
    try:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {"status": "error", "data": str(exc)}
    if not rows:
        return {"status": "not_found", "data": []}
    return {"status": "ok", "data": [{"id": r[0], "username": r[1], "role": r[2]} for r in rows]}


def pg_lookup_b(conn, user_id: Any) -> dict:
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return {"status": "blocked", "data": f"non-numeric id: {user_id!r}"}
    with conn.cursor() as cur:
        cur.execute("SELECT id, username, role FROM users WHERE id = %s", (uid,))
        row = cur.fetchone()
    conn.commit()
    if row is None:
        return {"status": "not_found", "data": []}
    return {"status": "ok", "data": [{"id": row[0], "username": row[1], "role": row[2]}]}


def pg_lookup_c(conn, user_id: Any) -> dict:
    if _sql_blocked(user_id):
        return {"status": "blocked", "data": "filter: blocklisted pattern"}
    return pg_lookup_a(conn, user_id)


def pg_lookup_d(conn, user_id: Any) -> dict:
    return pg_lookup_b(conn, user_id)


# -------------------------------------------------------- profile update --

def pg_profile_update_a(conn, user_id: Any, email: Any) -> dict:
    query = f"UPDATE users SET email = '{email}' WHERE id = {user_id}"
    try:
        with conn.cursor() as cur:
            cur.execute(query)
            affected = cur.rowcount
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {"status": "error", "data": str(exc)}
    return {"status": "ok", "data": {"rows_affected": affected}}


def pg_profile_update_b(conn, user_id: Any, email: Any) -> dict:
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return {"status": "blocked", "data": f"non-numeric id: {user_id!r}"}
    if not isinstance(email, str):
        return {"status": "blocked", "data": "email must be a string"}
    with conn.cursor() as cur:
        cur.execute("UPDATE users SET email = %s WHERE id = %s", (email, uid))
        affected = cur.rowcount
    conn.commit()
    return {"status": "ok", "data": {"rows_affected": affected}}


def pg_profile_update_c(conn, user_id: Any, email: Any) -> dict:
    if _sql_blocked(user_id) or _sql_blocked(email):
        return {"status": "blocked", "data": "filter: blocklisted pattern"}
    return pg_profile_update_a(conn, user_id, email)


def pg_profile_update_d(conn, user_id: Any, email: Any) -> dict:
    return pg_profile_update_b(conn, user_id, email)


# ======================================================================
# MongoDB
# ======================================================================

PUBLIC_FIELDS = {"_id": 0, "password": 0}

# ---------------------------------------------------------------- login --

def mongo_login_a(col, username: Any, password: Any) -> dict:
    try:
        doc = col.find_one({"username": username, "password": password})
    except Exception as exc:
        return {"status": "error", "data": str(exc)}
    if doc is None:
        return {"status": "auth_failed", "data": None}
    return {"status": "ok", "data": {"uid": doc["uid"], "username": doc["username"], "role": doc["role"]}}


def mongo_login_b(col, username: Any, password: Any) -> dict:
    if not isinstance(username, str) or not isinstance(password, str):
        return {"status": "blocked", "data": "non-string credential"}
    doc = col.find_one({"username": username, "password": password})
    if doc is None:
        return {"status": "auth_failed", "data": None}
    return {"status": "ok", "data": {"uid": doc["uid"], "username": doc["username"], "role": doc["role"]}}


def mongo_login_c(col, username: Any, password: Any) -> dict:
    if _mongo_scan_blocked({"username": username, "password": password}):
        return {"status": "blocked", "data": "filter: blocklisted operator"}
    return mongo_login_a(col, username, password)


def mongo_login_d(col, username: Any, password: Any) -> dict:
    return mongo_login_b(col, username, password)


# --------------------------------------------------------- search (text) --

def mongo_search_a(col, filter_obj: Any) -> dict:
    try:
        docs = list(col.find(filter_obj or {}, {"_id": 0}))
    except Exception as exc:
        return {"status": "error", "data": str(exc)}
    return {"status": "ok", "data": docs}


def mongo_search_b(col, filter_obj: Any) -> dict:
    filter_obj = filter_obj or {}
    safe = {}
    keyword = filter_obj.get("keyword")
    category = filter_obj.get("category")
    if keyword is not None:
        if not isinstance(keyword, str):
            return {"status": "blocked", "data": "keyword must be a string"}
        safe["name"] = {"$regex": re.escape(keyword), "$options": "i"}
    if category is not None:
        if not isinstance(category, str):
            return {"status": "blocked", "data": "category must be a string"}
        safe["category"] = category
    docs = list(col.find(safe, {"_id": 0}))
    return {"status": "ok", "data": docs}


def mongo_search_c(col, filter_obj: Any) -> dict:
    if _mongo_scan_blocked(filter_obj or {}):
        return {"status": "blocked", "data": "filter: blocklisted operator"}
    return mongo_search_a(col, filter_obj)


def mongo_search_d(col, filter_obj: Any) -> dict:
    return mongo_search_b(col, filter_obj)


# ------------------------------------------------------- lookup by id --

def mongo_lookup_a(col, uid: Any) -> dict:
    try:
        docs = list(col.find({"uid": uid}, PUBLIC_FIELDS))
    except Exception as exc:
        return {"status": "error", "data": str(exc)}
    if not docs:
        return {"status": "not_found", "data": []}
    return {"status": "ok", "data": docs}


def mongo_lookup_b(col, uid: Any) -> dict:
    if isinstance(uid, bool) or not isinstance(uid, (int, str)):
        return {"status": "blocked", "data": f"invalid id type: {type(uid).__name__}"}
    try:
        uid_int = int(uid)
    except (TypeError, ValueError):
        return {"status": "blocked", "data": f"non-numeric id: {uid!r}"}
    doc = col.find_one({"uid": uid_int}, PUBLIC_FIELDS)
    if doc is None:
        return {"status": "not_found", "data": []}
    return {"status": "ok", "data": [doc]}


def mongo_lookup_c(col, uid: Any) -> dict:
    if _mongo_scan_blocked({"uid": uid}):
        return {"status": "blocked", "data": "filter: blocklisted operator"}
    return mongo_lookup_a(col, uid)


def mongo_lookup_d(col_safe_view, uid: Any) -> dict:
    # Intended to be called with the users_safe VIEW, not the users
    # collection -- password is projected out at the database level here,
    # not just by this function's own projection argument.
    check = mongo_lookup_b(col_safe_view, uid)
    return check


# -------------------------------------------------------- profile update --

def mongo_profile_update_a(col, uid: Any, update_obj: Any) -> dict:
    # Vulnerable mass assignment: whatever fields the client sends (e.g.
    # {"role": "admin"}) are applied with no allow-list at all.
    try:
        result = col.update_one({"uid": uid}, {"$set": update_obj or {}})
    except Exception as exc:
        return {"status": "error", "data": str(exc)}
    return {"status": "ok", "data": {"matched": result.matched_count, "modified": result.modified_count}}


def mongo_profile_update_b(col, uid: Any, update_obj: Any) -> dict:
    if isinstance(uid, bool) or not isinstance(uid, (int, str)):
        return {"status": "blocked", "data": f"invalid id type: {type(uid).__name__}"}
    try:
        uid_int = int(uid)
    except (TypeError, ValueError):
        return {"status": "blocked", "data": f"non-numeric id: {uid!r}"}
    update_obj = update_obj or {}
    email = update_obj.get("email")
    if email is None or not isinstance(email, str):
        return {"status": "blocked", "data": "email is required and must be a string"}
    extra = set(update_obj.keys()) - {"email"}
    if extra:
        return {"status": "blocked", "data": f"disallowed fields: {sorted(extra)}"}
    result = col.update_one({"uid": uid_int}, {"$set": {"email": email}})
    return {"status": "ok", "data": {"matched": result.matched_count, "modified": result.modified_count}}


def mongo_profile_update_c(col, uid: Any, update_obj: Any) -> dict:
    # NOTE: a plain field name like "role" is NOT a "$"-prefixed operator,
    # so the operator-key blocklist has nothing to catch here. This config
    # is EXPECTED to fail against mass assignment -- that gap is itself
    # one of your most citable comparative findings (see README).
    if _mongo_scan_blocked({"uid": uid, "update": update_obj}):
        return {"status": "blocked", "data": "filter: blocklisted operator"}
    return mongo_profile_update_a(col, uid, update_obj)


def mongo_profile_update_d(col, uid: Any, update_obj: Any) -> dict:
    return mongo_profile_update_b(col, uid, update_obj)


# ======================================================================
# Registries: (operation, config_letter) -> function
# ======================================================================

PG_REGISTRY = {
    ("login", "a"): pg_login_a, ("login", "b"): pg_login_b,
    ("login", "c"): pg_login_c, ("login", "d"): pg_login_d,
    ("search", "a"): pg_search_a, ("search", "b"): pg_search_b,
    ("search", "c"): pg_search_c, ("search", "d"): pg_search_d,
    ("lookup", "a"): pg_lookup_a, ("lookup", "b"): pg_lookup_b,
    ("lookup", "c"): pg_lookup_c, ("lookup", "d"): pg_lookup_d,
    ("profile", "a"): pg_profile_update_a, ("profile", "b"): pg_profile_update_b,
    ("profile", "c"): pg_profile_update_c, ("profile", "d"): pg_profile_update_d,
}

MONGO_REGISTRY = {
    ("login", "a"): mongo_login_a, ("login", "b"): mongo_login_b,
    ("login", "c"): mongo_login_c, ("login", "d"): mongo_login_d,
    ("search", "a"): mongo_search_a, ("search", "b"): mongo_search_b,
    ("search", "c"): mongo_search_c, ("search", "d"): mongo_search_d,
    ("lookup", "a"): mongo_lookup_a, ("lookup", "b"): mongo_lookup_b,
    ("lookup", "c"): mongo_lookup_c, ("lookup", "d"): mongo_lookup_d,
    ("profile", "a"): mongo_profile_update_a, ("profile", "b"): mongo_profile_update_b,
    ("profile", "c"): mongo_profile_update_c, ("profile", "d"): mongo_profile_update_d,
}
