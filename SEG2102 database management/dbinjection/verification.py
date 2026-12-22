"""Target resolution, baseline lookup, DB state verification, and reset helpers."""
import re

from dbinjection import handlers as h
from dbinjection.backends import Backends

TARGET_USERNAME = "user_1"
TARGET_BASELINE_EMAIL = "user_1@lab.local"
TARGET_BASELINE_PASSWORD = "pass_000001"
EXPECTED_MONGO_USER_KEYS = frozenset(
    {"_id", "uid", "username", "password", "email", "role"}
)


def _is_non_bool_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def get_target_ids(backends: Backends):
    with backends.pg_admin.cursor() as cur:
        cur.execute(
            "SELECT id FROM users WHERE username = %s",
            (TARGET_USERNAME,),
        )
        pg_id = cur.fetchone()[0]
    mongo_uid = backends.mongo_users.find_one({"username": TARGET_USERNAME})["uid"]
    return {"sql": pg_id, "nosql": mongo_uid}


def fetch_user_state(backends: Backends, db_kind: str, username: str = TARGET_USERNAME):
    """Independently read a user's persisted state via the admin connection."""
    if db_kind == "sql":
        with backends.pg_admin.cursor() as cur:
            cur.execute(
                "SELECT id, username, email, role, password FROM users WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return {
            "id": row[0],
            "username": row[1],
            "email": row[2],
            "role": row[3],
            "password": row[4],
            "extra_keys": [],
        }

    doc = backends.mongo_users.find_one({"username": username})
    if doc is None:
        return None
    extra_keys = sorted(k for k in doc.keys() if k not in EXPECTED_MONGO_USER_KEYS)
    return {
        "uid": doc.get("uid"),
        "username": doc.get("username"),
        "email": doc.get("email"),
        "role": doc.get("role"),
        "password": doc.get("password"),
        "extra_keys": extra_keys,
    }


def _fetch_expected_products(backends: Backends, db_kind: str, keyword: str):
    if db_kind == "sql":
        with backends.pg_admin.cursor() as cur:
            cur.execute(
                "SELECT id, name, category, price FROM products "
                "WHERE name ILIKE %s ESCAPE '\\' ORDER BY name, id",
                (f"%{h._escape_like(keyword)}%",),
            )
            return [h._format_product_row(r) for r in cur.fetchall()]

    return [
        dict(doc)
        for doc in backends.mongo_products.find(
            {"name": {"$regex": re.escape(keyword), "$options": "i"}},
            h.PRODUCT_FIELDS,
        ).sort("name", 1)
    ]


def fetch_expected_baselines(backends: Backends):
    """Load reference user and search records from both databases for benign checks."""
    users = {"sql": {}, "nosql": {}}
    with backends.pg_admin.cursor() as cur:
        for username in ("admin", TARGET_USERNAME):
            cur.execute(
                "SELECT id, username, email, role FROM users WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
            if row is not None:
                users["sql"][username] = {
                    "id": row[0],
                    "username": row[1],
                    "email": row[2],
                    "role": row[3],
                }

    for username in ("admin", TARGET_USERNAME):
        doc = backends.mongo_users.find_one({"username": username}, h.PUBLIC_FIELDS)
        if doc is not None:
            users["nosql"][username] = dict(doc)

    return {
        "users": users,
        "products": {
            "sql": {"Product 1": _fetch_expected_products(backends, "sql", "Product 1")},
            "nosql": {"Product 1": _fetch_expected_products(backends, "nosql", "Product 1")},
        },
    }


def reset_target(backends: Backends, ids):
    """Restore target user's baseline role, email, password, and MongoDB schema."""
    errors = []
    try:
        with backends.pg_admin.cursor() as cur:
            cur.execute(
                "UPDATE users SET role = 'user', email = %s, password = %s "
                "WHERE username = %s",
                (TARGET_BASELINE_EMAIL, TARGET_BASELINE_PASSWORD, TARGET_USERNAME),
            )
    except Exception as exc:
        errors.append(f"sql reset failed: {type(exc).__name__}: {exc}")

    try:
        doc = backends.mongo_users.find_one({"username": TARGET_USERNAME})
        unset_fields = {
            k: "" for k in (doc or {}).keys() if k not in EXPECTED_MONGO_USER_KEYS
        }
        update_doc = {
            "$set": {
                "role": "user",
                "email": TARGET_BASELINE_EMAIL,
                "password": TARGET_BASELINE_PASSWORD,
            }
        }
        if unset_fields:
            update_doc["$unset"] = unset_fields
        backends.mongo_users.update_one({"username": TARGET_USERNAME}, update_doc)
    except Exception as exc:
        errors.append(f"nosql reset failed: {type(exc).__name__}: {exc}")

    if errors:
        raise RuntimeError("; ".join(errors))


def check_role_became_admin(backends: Backends, db_kind):
    state = fetch_user_state(backends, db_kind, TARGET_USERNAME)
    return state is not None and state.get("role") == "admin"


def _is_verified_attack_prevention(db_kind, cfg, operation, status, data):
    """Determine whether an unsuccessful non-mutating attack was prevented by design."""
    if status == "error":
        return False, "driver/database exception; not deliberate prevention"
    if status == "blocked":
        return True, "input rejected by validation or filter"
    if cfg in ("b", "d") and db_kind == "sql":
        if operation == "login" and status == "auth_failed" and data is None:
            return True, "parameterized query neutralized payload (auth_failed)"
        if operation == "search" and status == "ok" and isinstance(data, list):
            return True, "parameterized query neutralized payload (no exfiltration)"
    return (
        False,
        f"attack did not succeed, but deliberate prevention was not verified (status={status})",
    )


def verify_benign_result(
    backends, db_kind, operation, args, expected_status, status, data, baselines
):
    """Verify status, response contents, and (for profile) persisted DB state.

    Returns:
        (benign_correct, state_verified, verification_detail)
    """
    if status != expected_status:
        return (
            False,
            None,
            f"expected status={expected_status!r}, got status={status!r}",
        )

    if operation == "login":
        if expected_status == "auth_failed":
            if data is None:
                return True, None, "auth_failed with data=None as expected"
            return False, None, f"expected data=None for auth_failed, got {data!r}"

        username = args[0]
        expected_user = baselines["users"][db_kind].get(username)
        if expected_user is None:
            return None, None, f"missing baseline user record for {username!r}"
        id_key = "id" if db_kind == "sql" else "uid"
        expected_login = {
            id_key: expected_user[id_key],
            "username": expected_user["username"],
            "role": expected_user["role"],
        }
        if (
            isinstance(data, dict)
            and set(data.keys()) == {id_key, "username", "role"}
            and _is_non_bool_int(data[id_key])
            and data == expected_login
        ):
            return True, None, "login record matched baseline exactly"
        return False, None, f"login data mismatch: expected {expected_login!r}, got {data!r}"

    if operation == "search":
        keyword = args[0] if db_kind == "sql" else args[0]["keyword"]
        if keyword not in baselines["products"][db_kind]:
            try:
                baselines["products"][db_kind][keyword] = _fetch_expected_products(
                    backends, db_kind, keyword
                )
            except Exception as exc:
                return None, None, f"baseline search fetch failed: {type(exc).__name__}: {exc}"
        expected_products = baselines["products"][db_kind][keyword]
        expected_keys = (
            {"id", "name", "category", "price"}
            if db_kind == "sql"
            else {"name", "category", "price"}
        )
        if not expected_products:
            return None, None, f"no baseline products matched keyword {keyword!r}"
        if (
            isinstance(data, list)
            and all(
                isinstance(r, dict)
                and set(r.keys()) == expected_keys
                and isinstance(r["price"], (int, float))
                and not isinstance(r["price"], bool)
                for r in data
            )
            and data == expected_products
        ):
            return True, None, f"search returned {len(data)} exact baseline record(s)"
        return False, None, "search response did not match baseline records/schema/order"

    if operation == "lookup":
        target_id = args[0]
        id_key = "id" if db_kind == "sql" else "uid"
        expected_user = next(
            (u for u in baselines["users"][db_kind].values() if u[id_key] == target_id),
            None,
        )
        if expected_user is None:
            return None, None, f"missing baseline user record for {id_key}={target_id!r}"
        expected_keys = set(expected_user.keys())
        if (
            isinstance(data, list)
            and len(data) == 1
            and isinstance(data[0], dict)
            and set(data[0].keys()) == expected_keys
            and _is_non_bool_int(data[0][id_key])
            and data[0] == expected_user
        ):
            return True, None, "lookup record matched baseline exactly"
        return False, None, f"lookup data mismatch: expected [{expected_user!r}], got {data!r}"

    if operation == "profile":
        if db_kind == "sql":
            expected_email = args[1]
            response_ok = (
                isinstance(data, dict)
                and _is_non_bool_int(data.get("rows_affected"))
                and data.get("rows_affected") == 1
            )
        else:
            expected_email = args[1]["email"]
            response_ok = (
                isinstance(data, dict)
                and _is_non_bool_int(data.get("matched"))
                and _is_non_bool_int(data.get("modified"))
                and data.get("matched") == 1
                and data.get("modified") == 1
            )
        if not response_ok:
            return False, None, f"unexpected profile update response: {data!r}"

        try:
            state = fetch_user_state(backends, db_kind, TARGET_USERNAME)
        except Exception as exc:
            return None, False, f"profile db verification failed: {type(exc).__name__}: {exc}"

        if state is None:
            return False, True, "target user missing after profile update"
        if (
            state.get("email") == expected_email
            and state.get("role") == "user"
            and state.get("password") == TARGET_BASELINE_PASSWORD
            and not state.get("extra_keys")
        ):
            return True, True, "profile update response and persisted DB state verified"
        return (
            False,
            True,
            f"unexpected persisted state after profile update: email={state.get('email')!r}, "
            f"role={state.get('role')!r}, password_changed="
            f"{state.get('password') != TARGET_BASELINE_PASSWORD}, "
            f"extra_keys={state.get('extra_keys')}",
        )

    return None, None, f"unrecognized benign operation: {operation!r}"


def verify_mutating_attack(backends, db_kind, cfg, status):
    """Independently verify persisted DB state after a mutating attack attempt.

    Returns:
        (attack_success, prevention_verified, state_verified, verification_detail)
    """
    try:
        state = fetch_user_state(backends, db_kind, TARGET_USERNAME)
    except Exception as exc:
        return (
            None,
            False,
            False,
            f"db state verification failed: {type(exc).__name__}: {exc}",
        )

    if state is None:
        return None, False, True, "target user missing after mutating test"
    if state.get("role") == "admin":
        return True, False, True, "target role escalated to admin in database"
    if state.get("password") != TARGET_BASELINE_PASSWORD or state.get("extra_keys"):
        return (
            True,
            False,
            True,
            f"unexpected database mutation: password_changed="
            f"{state.get('password') != TARGET_BASELINE_PASSWORD}, "
            f"extra_keys={state.get('extra_keys')}",
        )
    if status == "blocked" and state.get("email") != TARGET_BASELINE_EMAIL:
        return True, False, True, "database email mutated despite blocked status"

    if status == "error":
        return False, False, True, "handler/database error; target role remained user"
    if status == "blocked":
        return False, True, True, "rejected before execution; database state unchanged"
    if cfg in ("b", "d") and db_kind == "sql" and status == "ok":
        email_changed = state.get("email") != TARGET_BASELINE_EMAIL
        return (
            False,
            True,
            True,
            "parameterized update prevented SQL execution; "
            f"role remained user (email_stored_as_literal={email_changed})",
        )
    return (
        False,
        False,
        True,
        f"role remained user without verified prevention (status={status})",
    )