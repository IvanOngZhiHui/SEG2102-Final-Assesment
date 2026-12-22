"""Centralized, local-only database configuration driven by environment variables."""
import ipaddress
import os
import re
import shlex
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(os.getenv("RESULTS_DIR", "").strip() or str(BASE_DIR / "results"))

CONFIGS = ("a", "b", "c", "d")

DEFAULT_PG_HOST = "127.0.0.1"
DEFAULT_PG_PORT = 5432
DEFAULT_PG_DB = "dbinjection_lab"
DEFAULT_PG_ADMIN_USER = "lab_admin"
DEFAULT_PG_FULL_USER = "lab_full"
DEFAULT_PG_HARDENED_USER = "lab_hardened"
DEFAULT_PG_CONNECT_TIMEOUT_S = 5
DEFAULT_PG_STATEMENT_TIMEOUT_MS = 5000
DEFAULT_PG_LOCK_TIMEOUT_MS = 2000

DEFAULT_MONGO_HOST = "127.0.0.1"
DEFAULT_MONGO_PORT = 27017
DEFAULT_MONGO_DB = "dbinjection_lab"
DEFAULT_MONGO_AUTH_SOURCE = "admin"
DEFAULT_MONGO_SERVER_SELECTION_TIMEOUT_MS = 5000
DEFAULT_MONGO_CONNECT_TIMEOUT_MS = 5000
DEFAULT_MONGO_SOCKET_TIMEOUT_MS = 10000
DEFAULT_MONGO_MAX_TIME_MS = 5000

_ALLOWED_PG_SSLMODES = frozenset(
    {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
)
_FORBIDDEN_PG_QUERY_KEYS = frozenset({"host", "hostaddr", "service", "servicefile"})
_MONGO_TIMEOUT_QUERY_KEYS = (
    "serverSelectionTimeoutMS",
    "connectTimeoutMS",
    "socketTimeoutMS",
)
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_FORBIDDEN_HOST_CHAR_RE = re.compile(r"[\s/\\?#@%,]")
_POSITIVE_INT_RE = re.compile(r"^[0-9]+$")


def _get_str(name: str, default: str = "") -> str:
    raw = os.getenv(name)
    return default if raw is None else raw


def _get_stripped(name: str, default: str = "") -> str:
    raw = os.getenv(name)
    if raw is None:
        return default
    stripped = raw.strip()
    return stripped if stripped else default


def _parse_positive_int(value: str | int, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a positive integer, got bool {value!r}")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        stripped = value.strip()
        if not _POSITIVE_INT_RE.fullmatch(stripped):
            raise ValueError(f"{label} must be a positive integer, got {value!r}")
        parsed = int(stripped)
    else:
        raise ValueError(f"{label} must be a positive integer, got {value!r}")
    if parsed < 1:
        raise ValueError(f"{label} must be >= 1, got {parsed}")
    return parsed


def _get_positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return _parse_positive_int(default, name)
    return _parse_positive_int(raw, name)


def validate_port(value: str | int, label: str = "port") -> int:
    port = _parse_positive_int(value, label)
    if port > 65535:
        raise ValueError(f"{label} must be in 1..65535, got {port}")
    return port


def _validate_no_control_chars(value: str, label: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if _CONTROL_CHAR_RE.search(value):
        raise ValueError(f"{label} must not contain control characters")
    if not allow_empty and not value:
        raise ValueError(f"{label} must not be empty")
    return value


def validate_local_host(host: str, label: str = "host") -> str:
    """Restrict database hosts to loopback addresses for local-only testing."""
    if not isinstance(host, str):
        raise ValueError(f"{label} must be a string")
    candidate = host.strip()
    if not candidate:
        raise ValueError(f"{label} must not be empty")
    if _CONTROL_CHAR_RE.search(candidate) or _FORBIDDEN_HOST_CHAR_RE.search(candidate):
        raise ValueError(f"{label} contains invalid characters: {host!r}")

    if candidate.startswith("[") or candidate.endswith("]"):
        if not (candidate.startswith("[") and candidate.endswith("]")):
            raise ValueError(f"{label} has unmatched IPv6 brackets: {host!r}")
        unbracketed = candidate[1:-1]
        try:
            ip = ipaddress.ip_address(unbracketed)
        except ValueError as exc:
            raise ValueError(f"{label} is not a valid IPv6 literal: {host!r}") from exc
        if ip.version != 6 or not ip.is_loopback:
            raise ValueError(
                f"Non-local {label} rejected ({host!r}); this lab is restricted to loopback hosts "
                "(localhost, 127.0.0.1, ::1)."
            )
        return str(ip)

    lowered = candidate.lower()
    if lowered == "localhost":
        return "localhost"

    try:
        ip = ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise ValueError(
            f"Non-local {label} rejected ({host!r}); this lab is restricted to loopback hosts "
            "(localhost, 127.0.0.1, ::1)."
        ) from exc

    if not ip.is_loopback:
        raise ValueError(
            f"Non-local {label} rejected ({host!r}); this lab is restricted to loopback hosts "
            "(localhost, 127.0.0.1, ::1)."
        )
    return str(ip)


def _format_uri_host(host: str) -> str:
    return f"[{host}]" if ":" in host else host


def _split_hostport_entry(entry: str, label: str) -> tuple[str, int | None]:
    if not entry:
        raise ValueError(f"{label} contains an empty host entry")
    if entry.startswith("["):
        end = entry.find("]")
        if end == -1:
            raise ValueError(f"{label} has unmatched IPv6 bracket in {entry!r}")
        host_part = entry[: end + 1]
        rest = entry[end + 1 :]
        if not rest:
            return host_part, None
        if not rest.startswith(":"):
            raise ValueError(f"{label} has invalid port syntax in {entry!r}")
        return host_part, validate_port(rest[1:], f"{label} port")
    if ":" in entry:
        host_part, port_part = entry.rsplit(":", 1)
        if ":" in host_part:
            raise ValueError(f"{label} IPv6 host must be bracketed: {entry!r}")
        return host_part, validate_port(port_part, f"{label} port")
    return entry, None


def _validate_netloc_local_hosts(netloc: str, label: str) -> None:
    if not netloc:
        raise ValueError(f"{label} must specify a local loopback host")
    # Split on the last '@' to prevent userinfo-style host smuggling.
    host_list_part = netloc.rsplit("@", 1)[-1]
    if not host_list_part:
        raise ValueError(f"{label} must specify a local loopback host")
    for raw_entry in host_list_part.split(","):
        host_part, _ = _split_hostport_entry(raw_entry, label)
        validate_local_host(host_part, label)


def _parse_pg_options_tokens(options: str) -> list[str]:
    if not options or not options.strip():
        return []
    return shlex.split(options)


def _extract_pg_option_kv(tokens: list[str]) -> list[tuple[str, str]]:
    """Return (option_name, option_value) pairs found in libpq options tokens."""
    pairs = []
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "-c" and idx + 1 < len(tokens):
            item = tokens[idx + 1]
            if "=" in item:
                k, v = item.split("=", 1)
                pairs.append((k.strip().lower(), v.strip()))
            idx += 2
            continue
        if tok.startswith("-c") and len(tok) > 2:
            item = tok[2:]
            if "=" in item:
                k, v = item.split("=", 1)
                pairs.append((k.strip().lower(), v.strip()))
        elif tok.startswith("--") and "=" in tok:
            k, v = tok[2:].split("=", 1)
            pairs.append((k.strip().lower(), v.strip()))
        idx += 1
    return pairs


def _strip_pg_timeout_options(tokens: list[str]) -> list[str]:
    """Remove existing statement_timeout/lock_timeout flags before enforcing configured ones."""
    kept = []
    timeout_keys = {"statement_timeout", "lock_timeout"}
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "-c" and idx + 1 < len(tokens):
            item = tokens[idx + 1]
            key = item.split("=", 1)[0].strip().lower() if "=" in item else ""
            if key in timeout_keys:
                idx += 2
                continue
            kept.extend([tok, item])
            idx += 2
            continue
        if tok.startswith("-c") and len(tok) > 2 and "=" in tok[2:]:
            key = tok[2:].split("=", 1)[0].strip().lower()
            if key in timeout_keys:
                idx += 1
                continue
        elif tok.startswith("--") and "=" in tok:
            key = tok[2:].split("=", 1)[0].strip().lower()
            if key in timeout_keys:
                idx += 1
                continue
        kept.append(tok)
        idx += 1
    return kept


def build_pg_options(
    statement_timeout_ms: int | None = None,
    lock_timeout_ms: int | None = None,
    existing_options: str = "",
) -> str:
    """Build libpq options string enforcing positive statement_timeout and lock_timeout."""
    stmt_ms = _parse_positive_int(
        PG_STATEMENT_TIMEOUT_MS if statement_timeout_ms is None else statement_timeout_ms,
        "PG_STATEMENT_TIMEOUT_MS",
    )
    lock_ms = _parse_positive_int(
        PG_LOCK_TIMEOUT_MS if lock_timeout_ms is None else lock_timeout_ms,
        "PG_LOCK_TIMEOUT_MS",
    )
    tokens = _strip_pg_timeout_options(_parse_pg_options_tokens(existing_options))
    tokens.extend(
        ["-c", f"statement_timeout={stmt_ms}", "-c", f"lock_timeout={lock_ms}"]
    )
    return " ".join(shlex.quote(tok) for tok in tokens)


def build_pg_dsn(
    *,
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str = "",
    connect_timeout_s: int = DEFAULT_PG_CONNECT_TIMEOUT_S,
    sslmode: str | None = None,
) -> str:
    """Safely construct a local-only PostgreSQL URI with percent-encoded components."""
    safe_host = _format_uri_host(validate_local_host(host, "PG_HOST"))
    safe_port = validate_port(port, "PG_PORT")
    safe_db = quote(_validate_no_control_chars(dbname, "PG_DB"), safe="")
    safe_user = quote(_validate_no_control_chars(user, "PG_USER"), safe="")
    _validate_no_control_chars(password, "PG_PASSWORD", allow_empty=True)
    safe_timeout = _parse_positive_int(connect_timeout_s, "PG_CONNECT_TIMEOUT_S")

    auth = f"{safe_user}:{quote(password, safe='')}" if password else safe_user
    params = {"connect_timeout": str(safe_timeout)}
    if sslmode:
        mode = sslmode.strip().lower()
        if mode not in _ALLOWED_PG_SSLMODES:
            raise ValueError(
                f"Invalid PG_SSLMODE {sslmode!r}; expected one of {sorted(_ALLOWED_PG_SSLMODES)}"
            )
        params["sslmode"] = mode
    query = urlencode(params, quote_via=quote)
    return f"postgresql://{auth}@{safe_host}:{safe_port}/{safe_db}?{query}"


"""Centralized, local-only database configuration driven by environment variables."""
import ipaddress
import os
import re
import shlex
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(os.getenv("RESULTS_DIR", "").strip() or str(BASE_DIR / "results"))

CONFIGS = ("a", "b", "c", "d")

DEFAULT_PG_HOST = "127.0.0.1"
DEFAULT_PG_PORT = 5432
DEFAULT_PG_DB = "dbinjection_lab"
DEFAULT_PG_ADMIN_USER = "lab_admin"
DEFAULT_PG_FULL_USER = "lab_full"
DEFAULT_PG_HARDENED_USER = "lab_hardened"
DEFAULT_PG_CONNECT_TIMEOUT_S = 5
DEFAULT_PG_STATEMENT_TIMEOUT_MS = 5000
DEFAULT_PG_LOCK_TIMEOUT_MS = 2000

DEFAULT_MONGO_HOST = "127.0.0.1"
DEFAULT_MONGO_PORT = 27017
DEFAULT_MONGO_DB = "dbinjection_lab"
DEFAULT_MONGO_AUTH_SOURCE = "admin"
DEFAULT_MONGO_SERVER_SELECTION_TIMEOUT_MS = 5000
DEFAULT_MONGO_CONNECT_TIMEOUT_MS = 5000
DEFAULT_MONGO_SOCKET_TIMEOUT_MS = 10000
DEFAULT_MONGO_MAX_TIME_MS = 5000

_ALLOWED_PG_SSLMODES = frozenset(
    {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
)
_FORBIDDEN_PG_QUERY_KEYS = frozenset({"host", "hostaddr", "service", "servicefile"})
_MONGO_TIMEOUT_QUERY_KEYS = (
    "serverSelectionTimeoutMS",
    "connectTimeoutMS",
    "socketTimeoutMS",
)
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_FORBIDDEN_HOST_CHAR_RE = re.compile(r"[\s/\\?#@%,]")
_POSITIVE_INT_RE = re.compile(r"^[0-9]+$")


def _get_str(name: str, default: str = "") -> str:
    raw = os.getenv(name)
    return default if raw is None else raw


def _get_stripped(name: str, default: str = "") -> str:
    raw = os.getenv(name)
    if raw is None:
        return default
    stripped = raw.strip()
    return stripped if stripped else default


def _parse_positive_int(value: str | int, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a positive integer, got bool {value!r}")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        stripped = value.strip()
        if not _POSITIVE_INT_RE.fullmatch(stripped):
            raise ValueError(f"{label} must be a positive integer, got {value!r}")
        parsed = int(stripped)
    else:
        raise ValueError(f"{label} must be a positive integer, got {value!r}")
    if parsed < 1:
        raise ValueError(f"{label} must be >= 1, got {parsed}")
    return parsed


def _get_positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return _parse_positive_int(default, name)
    return _parse_positive_int(raw, name)


def validate_port(value: str | int, label: str = "port") -> int:
    port = _parse_positive_int(value, label)
    if port > 65535:
        raise ValueError(f"{label} must be in 1..65535, got {port}")
    return port


def _validate_no_control_chars(value: str, label: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if _CONTROL_CHAR_RE.search(value):
        raise ValueError(f"{label} must not contain control characters")
    if not allow_empty and not value:
        raise ValueError(f"{label} must not be empty")
    return value


def validate_local_host(host: str, label: str = "host") -> str:
    """Restrict database hosts to loopback addresses for local-only testing."""
    if not isinstance(host, str):
        raise ValueError(f"{label} must be a string")
    candidate = host.strip()
    if not candidate:
        raise ValueError(f"{label} must not be empty")
    if _CONTROL_CHAR_RE.search(candidate) or _FORBIDDEN_HOST_CHAR_RE.search(candidate):
        raise ValueError(f"{label} contains invalid characters: {host!r}")

    if candidate.startswith("[") or candidate.endswith("]"):
        if not (candidate.startswith("[") and candidate.endswith("]")):
            raise ValueError(f"{label} has unmatched IPv6 brackets: {host!r}")
        unbracketed = candidate[1:-1]
        try:
            ip = ipaddress.ip_address(unbracketed)
        except ValueError as exc:
            raise ValueError(f"{label} is not a valid IPv6 literal: {host!r}") from exc
        if ip.version != 6 or not ip.is_loopback:
            raise ValueError(
                f"Non-local {label} rejected ({host!r}); this lab is restricted to loopback hosts "
                "(localhost, 127.0.0.1, ::1)."
            )
        return str(ip)

    lowered = candidate.lower()
    if lowered == "localhost":
        return "localhost"

    try:
        ip = ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise ValueError(
            f"Non-local {label} rejected ({host!r}); this lab is restricted to loopback hosts "
            "(localhost, 127.0.0.1, ::1)."
        ) from exc

    if not ip.is_loopback:
        raise ValueError(
            f"Non-local {label} rejected ({host!r}); this lab is restricted to loopback hosts "
            "(localhost, 127.0.0.1, ::1)."
        )
    return str(ip)


def _format_uri_host(host: str) -> str:
    return f"[{host}]" if ":" in host else host


def _split_hostport_entry(entry: str, label: str) -> tuple[str, int | None]:
    if not entry:
        raise ValueError(f"{label} contains an empty host entry")
    if entry.startswith("["):
        end = entry.find("]")
        if end == -1:
            raise ValueError(f"{label} has unmatched IPv6 bracket in {entry!r}")
        host_part = entry[: end + 1]
        rest = entry[end + 1 :]
        if not rest:
            return host_part, None
        if not rest.startswith(":"):
            raise ValueError(f"{label} has invalid port syntax in {entry!r}")
        return host_part, validate_port(rest[1:], f"{label} port")
    if ":" in entry:
        host_part, port_part = entry.rsplit(":", 1)
        if ":" in host_part:
            raise ValueError(f"{label} IPv6 host must be bracketed: {entry!r}")
        return host_part, validate_port(port_part, f"{label} port")
    return entry, None


def _validate_netloc_local_hosts(netloc: str, label: str) -> None:
    if not netloc:
        raise ValueError(f"{label} must specify a local loopback host")
    # Split on the last '@' to prevent userinfo-style host smuggling.
    host_list_part = netloc.rsplit("@", 1)[-1]
    if not host_list_part:
        raise ValueError(f"{label} must specify a local loopback host")
    for raw_entry in host_list_part.split(","):
        host_part, _ = _split_hostport_entry(raw_entry, label)
        validate_local_host(host_part, label)


def _parse_pg_options_tokens(options: str) -> list[str]:
    if not options or not options.strip():
        return []
    return shlex.split(options)


def _extract_pg_option_kv(tokens: list[str]) -> list[tuple[str, str]]:
    """Return (option_name, option_value) pairs found in libpq options tokens."""
    pairs = []
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "-c" and idx + 1 < len(tokens):
            item = tokens[idx + 1]
            if "=" in item:
                k, v = item.split("=", 1)
                pairs.append((k.strip().lower(), v.strip()))
            idx += 2
            continue
        if tok.startswith("-c") and len(tok) > 2:
            item = tok[2:]
            if "=" in item:
                k, v = item.split("=", 1)
                pairs.append((k.strip().lower(), v.strip()))
        elif tok.startswith("--") and "=" in tok:
            k, v = tok[2:].split("=", 1)
            pairs.append((k.strip().lower(), v.strip()))
        idx += 1
    return pairs


def _strip_pg_timeout_options(tokens: list[str]) -> list[str]:
    """Remove existing statement_timeout/lock_timeout flags before enforcing configured ones."""
    kept = []
    timeout_keys = {"statement_timeout", "lock_timeout"}
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "-c" and idx + 1 < len(tokens):
            item = tokens[idx + 1]
            key = item.split("=", 1)[0].strip().lower() if "=" in item else ""
            if key in timeout_keys:
                idx += 2
                continue
            kept.extend([tok, item])
            idx += 2
            continue
        if tok.startswith("-c") and len(tok) > 2 and "=" in tok[2:]:
            key = tok[2:].split("=", 1)[0].strip().lower()
            if key in timeout_keys:
                idx += 1
                continue
        elif tok.startswith("--") and "=" in tok:
            key = tok[2:].split("=", 1)[0].strip().lower()
            if key in timeout_keys:
                idx += 1
                continue
        kept.append(tok)
        idx += 1
    return kept


def build_pg_options(
    statement_timeout_ms: int | None = None,
    lock_timeout_ms: int | None = None,
    existing_options: str = "",
) -> str:
    """Build libpq options string enforcing positive statement_timeout and lock_timeout."""
    stmt_ms = _parse_positive_int(
        PG_STATEMENT_TIMEOUT_MS if statement_timeout_ms is None else statement_timeout_ms,
        "PG_STATEMENT_TIMEOUT_MS",
    )
    lock_ms = _parse_positive_int(
        PG_LOCK_TIMEOUT_MS if lock_timeout_ms is None else lock_timeout_ms,
        "PG_LOCK_TIMEOUT_MS",
    )
    tokens = _strip_pg_timeout_options(_parse_pg_options_tokens(existing_options))
    tokens.extend(
        ["-c", f"statement_timeout={stmt_ms}", "-c", f"lock_timeout={lock_ms}"]
    )
    return " ".join(shlex.quote(tok) for tok in tokens)


def build_pg_dsn(
    *,
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str = "",
    connect_timeout_s: int = DEFAULT_PG_CONNECT_TIMEOUT_S,
    sslmode: str | None = None,
) -> str:
    """Safely construct a local-only PostgreSQL URI with percent-encoded components."""
    safe_host = _format_uri_host(validate_local_host(host, "PG_HOST"))
    safe_port = validate_port(port, "PG_PORT")
    safe_db = quote(_validate_no_control_chars(dbname, "PG_DB"), safe="")
    safe_user = quote(_validate_no_control_chars(user, "PG_USER"), safe="")
    _validate_no_control_chars(password, "PG_PASSWORD", allow_empty=True)
    safe_timeout = _parse_positive_int(connect_timeout_s, "PG_CONNECT_TIMEOUT_S")

    auth = f"{safe_user}:{quote(password, safe='')}" if password else safe_user
    params = {"connect_timeout": str(safe_timeout)}
    if sslmode:
        mode = sslmode.strip().lower()
        if mode not in _ALLOWED_PG_SSLMODES:
            raise ValueError(
                f"Invalid PG_SSLMODE {sslmode!r}; expected one of {sorted(_ALLOWED_PG_SSLMODES)}"
            )
        params["sslmode"] = mode
    query = urlencode(params, quote_via=quote)
    return f"postgresql://{auth}@{safe_host}:{safe_port}/{safe_db}?{query}"


def validate_pg_dsn(dsn: str, label: str = "PG_DSN") -> str:
    """Validate that a PostgreSQL DSN is a local-only URI with safe timeout settings."""
    _validate_no_control_chars(dsn, label)
    parsed = urlsplit(dsn)
    if parsed.scheme not in ("postgresql", "postgres"):
        raise ValueError(f"{label} must use postgresql:// or postgres:// URI scheme")
    if parsed.fragment:
        raise ValueError(
            f"{label} contains an unencoded '#' fragment; encode passwords safely or use component env vars"
        )
    _validate_netloc_local_hosts(parsed.netloc, label)
    if not parsed.path.lstrip("/"):
        raise ValueError(f"{label} must include a database name")

    for key, val in parse_qsl(parsed.query, keep_blank_values=True):
        low_key = key.lower()
        if low_key in _FORBIDDEN_PG_QUERY_KEYS:
            raise ValueError(
                f"{label} must not use query parameter {key!r} (could redirect off localhost)"
            )
        if low_key == "sslmode" and val.strip().lower() not in _ALLOWED_PG_SSLMODES:
            raise ValueError(f"{label} has invalid sslmode {val!r}")
        if low_key == "connect_timeout":
            _parse_positive_int(val, f"{label} connect_timeout")
        if low_key == "options":
            for opt_key, opt_val in _extract_pg_option_kv(_parse_pg_options_tokens(val)):
                if opt_key in ("statement_timeout", "lock_timeout"):
                    _parse_positive_int(opt_val, f"{label} options.{opt_key}")
    return dsn


def build_mongo_uri(
    *,
    host: str,
    port: int,
    dbname: str,
    user: str = "",
    password: str = "",
    auth_source: str = DEFAULT_MONGO_AUTH_SOURCE,
    server_selection_timeout_ms: int = DEFAULT_MONGO_SERVER_SELECTION_TIMEOUT_MS,
    connect_timeout_ms: int = DEFAULT_MONGO_CONNECT_TIMEOUT_MS,
    socket_timeout_ms: int = DEFAULT_MONGO_SOCKET_TIMEOUT_MS,
) -> str:
    """Safely construct a local-only MongoDB URI with percent-encoded components."""
    safe_host = _format_uri_host(validate_local_host(host, "MONGO_HOST"))
    safe_port = validate_port(port, "MONGO_PORT")
    safe_db = quote(_validate_no_control_chars(dbname, "MONGO_DB"), safe="")
    _validate_no_control_chars(user, "MONGO_USER", allow_empty=True)
    _validate_no_control_chars(password, "MONGO_PASSWORD", allow_empty=True)
    if bool(user) != bool(password):
        raise ValueError(
            "Both MONGO_USER and MONGO_PASSWORD must be set together (or both left empty)."
        )

    sel_ms = _parse_positive_int(
        server_selection_timeout_ms, "MONGO_SERVER_SELECTION_TIMEOUT_MS"
    )
    conn_ms = _parse_positive_int(connect_timeout_ms, "MONGO_CONNECT_TIMEOUT_MS")
    sock_ms = _parse_positive_int(socket_timeout_ms, "MONGO_SOCKET_TIMEOUT_MS")

    auth = ""
    params: dict[str, str] = {}
    if user and password:
        auth = f"{quote(user, safe='')}:{quote(password, safe='')}@"
        params["authSource"] = _validate_no_control_chars(
            auth_source, "MONGO_AUTH_SOURCE"
        )
    params["serverSelectionTimeoutMS"] = str(sel_ms)
    params["connectTimeoutMS"] = str(conn_ms)
    params["socketTimeoutMS"] = str(sock_ms)
    query = urlencode(params, quote_via=quote)
    return f"mongodb://{auth}{safe_host}:{safe_port}/{safe_db}?{query}"


def validate_mongo_uri(uri: str, label: str = "MONGO_URI") -> str:
    """Validate that a MongoDB URI is local-only and does not disable timeouts."""
    _validate_no_control_chars(uri, label)
    parsed = urlsplit(uri)
    if parsed.scheme != "mongodb":
        raise ValueError(
            f"{label} must use mongodb:// scheme (mongodb+srv:// is disallowed for local-only testing)"
        )
    if parsed.fragment:
        raise ValueError(
            f"{label} contains an unencoded '#' fragment; encode passwords safely or use component env vars"
        )
    _validate_netloc_local_hosts(parsed.netloc, label)

    timeout_map = {k.lower(): k for k in _MONGO_TIMEOUT_QUERY_KEYS}
    for key, val in parse_qsl(parsed.query, keep_blank_values=True):
        canonical = timeout_map.get(key.lower())
        if canonical is not None:
            _parse_positive_int(val, f"{label} {canonical}")
    return uri


def build_pg_connect_kwargs(dsn: str | None = None) -> dict:
    """Return psycopg.connect keyword arguments enforcing autocommit and timeouts."""
    existing_options = ""
    if dsn:
        parsed = urlsplit(dsn)
        option_vals = [
            val
            for key, val in parse_qsl(parsed.query, keep_blank_values=True)
            if key.lower() == "options"
        ]
        existing_options = " ".join(option_vals)
    return {
        "autocommit": True,
        "connect_timeout": PG_CONNECT_TIMEOUT_S,
        "options": build_pg_options(existing_options=existing_options),
    }


def build_mongo_client_kwargs() -> dict:
    """Return MongoClient keyword arguments enforcing connection and socket timeouts."""
    return {
        "serverSelectionTimeoutMS": MONGO_SERVER_SELECTION_TIMEOUT_MS,
        "connectTimeoutMS": MONGO_CONNECT_TIMEOUT_MS,
        "socketTimeoutMS": MONGO_SOCKET_TIMEOUT_MS,
    }


# PostgreSQL configuration
PG_HOST = validate_local_host(_get_stripped("PG_HOST", DEFAULT_PG_HOST), "PG_HOST")
PG_PORT = validate_port(_get_stripped("PG_PORT", str(DEFAULT_PG_PORT)), "PG_PORT")
PG_DB = _validate_no_control_chars(_get_stripped("PG_DB", DEFAULT_PG_DB), "PG_DB")
PG_SSLMODE = _get_stripped("PG_SSLMODE", "") or None

PG_ADMIN_USER = _validate_no_control_chars(
    _get_stripped("PG_ADMIN_USER", DEFAULT_PG_ADMIN_USER), "PG_ADMIN_USER"
)
PG_ADMIN_PASSWORD = _validate_no_control_chars(
    _get_str("PG_ADMIN_PASSWORD", ""), "PG_ADMIN_PASSWORD", allow_empty=True
)
PG_FULL_USER = _validate_no_control_chars(
    _get_stripped("PG_FULL_USER", DEFAULT_PG_FULL_USER), "PG_FULL_USER"
)
PG_FULL_PASSWORD = _validate_no_control_chars(
    _get_str("PG_FULL_PASSWORD", ""), "PG_FULL_PASSWORD", allow_empty=True
)
PG_HARDENED_USER = _validate_no_control_chars(
    _get_stripped("PG_HARDENED_USER", DEFAULT_PG_HARDENED_USER), "PG_HARDENED_USER"
)
PG_HARDENED_PASSWORD = _validate_no_control_chars(
    _get_str("PG_HARDENED_PASSWORD", ""), "PG_HARDENED_PASSWORD", allow_empty=True
)

PG_CONNECT_TIMEOUT_S = _get_positive_int(
    "PG_CONNECT_TIMEOUT_S", DEFAULT_PG_CONNECT_TIMEOUT_S
)
PG_STATEMENT_TIMEOUT_MS = _get_positive_int(
    "PG_STATEMENT_TIMEOUT_MS", DEFAULT_PG_STATEMENT_TIMEOUT_MS
)
PG_LOCK_TIMEOUT_MS = _get_positive_int(
    "PG_LOCK_TIMEOUT_MS", DEFAULT_PG_LOCK_TIMEOUT_MS
)
PG_OPTIONS = build_pg_options(PG_STATEMENT_TIMEOUT_MS, PG_LOCK_TIMEOUT_MS)

_pg_dsn_admin_override = _get_stripped("PG_DSN_ADMIN", "")
_pg_dsn_full_override = _get_stripped("PG_DSN_FULL", "")
_pg_dsn_hardened_override = _get_stripped("PG_DSN_HARDENED", "")

PG_DSN_ADMIN = validate_pg_dsn(
    _pg_dsn_admin_override
    if _pg_dsn_admin_override
    else build_pg_dsn(
        host=PG_HOST,
        port=PG_PORT,
        dbname=PG_DB,
        user=PG_ADMIN_USER,
        password=PG_ADMIN_PASSWORD,
        connect_timeout_s=PG_CONNECT_TIMEOUT_S,
        sslmode=PG_SSLMODE,
    ),
    "PG_DSN_ADMIN",
)
PG_DSN_FULL = validate_pg_dsn(
    _pg_dsn_full_override
    if _pg_dsn_full_override
    else build_pg_dsn(
        host=PG_HOST,
        port=PG_PORT,
        dbname=PG_DB,
        user=PG_FULL_USER,
        password=PG_FULL_PASSWORD,
        connect_timeout_s=PG_CONNECT_TIMEOUT_S,
        sslmode=PG_SSLMODE,
    ),
    "PG_DSN_FULL",
)
PG_DSN_HARDENED = validate_pg_dsn(
    _pg_dsn_hardened_override
    if _pg_dsn_hardened_override
    else build_pg_dsn(
        host=PG_HOST,
        port=PG_PORT,
        dbname=PG_DB,
        user=PG_HARDENED_USER,
        password=PG_HARDENED_PASSWORD,
        connect_timeout_s=PG_CONNECT_TIMEOUT_S,
        sslmode=PG_SSLMODE,
    ),
    "PG_DSN_HARDENED",
)

# MongoDB configuration
MONGO_HOST = validate_local_host(
    _get_stripped("MONGO_HOST", DEFAULT_MONGO_HOST), "MONGO_HOST"
)
MONGO_PORT = validate_port(
    _get_stripped("MONGO_PORT", str(DEFAULT_MONGO_PORT)), "MONGO_PORT"
)
MONGO_DB = _validate_no_control_chars(
    _get_stripped("MONGO_DB", DEFAULT_MONGO_DB), "MONGO_DB"
)
MONGO_USER = _validate_no_control_chars(
    _get_stripped("MONGO_USER", ""), "MONGO_USER", allow_empty=True
)
MONGO_PASSWORD = _validate_no_control_chars(
    _get_str("MONGO_PASSWORD", ""), "MONGO_PASSWORD", allow_empty=True
)
MONGO_AUTH_SOURCE = _validate_no_control_chars(
    _get_stripped("MONGO_AUTH_SOURCE", DEFAULT_MONGO_AUTH_SOURCE), "MONGO_AUTH_SOURCE"
)

MONGO_SERVER_SELECTION_TIMEOUT_MS = _get_positive_int(
    "MONGO_SERVER_SELECTION_TIMEOUT_MS", DEFAULT_MONGO_SERVER_SELECTION_TIMEOUT_MS
)
MONGO_CONNECT_TIMEOUT_MS = _get_positive_int(
    "MONGO_CONNECT_TIMEOUT_MS", DEFAULT_MONGO_CONNECT_TIMEOUT_MS
)
MONGO_SOCKET_TIMEOUT_MS = _get_positive_int(
    "MONGO_SOCKET_TIMEOUT_MS", DEFAULT_MONGO_SOCKET_TIMEOUT_MS
)
MONGO_MAX_TIME_MS = _get_positive_int("MONGO_MAX_TIME_MS", DEFAULT_MONGO_MAX_TIME_MS)

_mongo_uri_override = _get_stripped("MONGO_URI", "")
MONGO_URI = validate_mongo_uri(
    _mongo_uri_override
    if _mongo_uri_override
    else build_mongo_uri(
        host=MONGO_HOST,
        port=MONGO_PORT,
        dbname=MONGO_DB,
        user=MONGO_USER,
        password=MONGO_PASSWORD,
        auth_source=MONGO_AUTH_SOURCE,
        server_selection_timeout_ms=MONGO_SERVER_SELECTION_TIMEOUT_MS,
        connect_timeout_ms=MONGO_CONNECT_TIMEOUT_MS,
        socket_timeout_ms=MONGO_SOCKET_TIMEOUT_MS,
    ),
    "MONGO_URI",
)