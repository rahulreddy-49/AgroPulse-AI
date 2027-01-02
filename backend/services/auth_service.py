"""
Authentication, password hashing, JWT access tokens, rotating refresh sessions,
workspace preferences, and security audit logging backed by `agropulse_app.db`.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from services.app_db import AppDatabase
from services.rbac import Permission, Role, has_permission, parse_role, permissions_for_role


ACCESS_TOKEN_TTL_SECONDS = int(os.getenv("AUTH_ACCESS_TOKEN_TTL_SECONDS", "900") or 900)  # 15 min
REFRESH_TOKEN_TTL_SECONDS = int(os.getenv("AUTH_REFRESH_TOKEN_TTL_SECONDS", str(7 * 86400)) or 7 * 86400)
JWT_ISSUER = "agropulse-ai"
JWT_AUDIENCE = "agropulse-users"

PLACEHOLDER_SECRETS = {
    "",
    "dev_secret",
    "change_this_to_a_strong_secret_key",
    "secret",
    "changeme",
    "<generate_production_secret_key>",
    "<generate_staging_secret_key>",
}

# Ephemeral per-process fallback used ONLY in non-strict development mode when SECRET_KEY is unset.
_DEV_EPHEMERAL_SECRET: Optional[bytes] = None

_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,253}\.[^@\s]{2,63}$")
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SAFE_LANGS = {"en", "hi", "te", "ta", "kn", "bn", "mr", "pa"}
_VALID_ACCOUNT_STATUSES = {"ACTIVE", "DEACTIVATED", "SUSPENDED"}
_VALID_AUDIT_OUTCOMES = {"SUCCESS", "DENIED", "FAILED"}
_SENSITIVE_METADATA_KEYS = ("password", "token", "secret", "api_key", "authorization", "cookie", "key")


def _escape_like(term: str) -> str:
    """Escape SQLite LIKE metacharacters so user search input behaves strictly as literal text."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_audit_iso_bound(raw: str, *, is_end: bool) -> datetime:
    """Parse ISO-8601 date or datetime strings into timezone-aware UTC datetimes."""
    text = raw.strip()
    if _DATE_ONLY_RE.match(text):
        try:
            year, month, day = (int(part) for part in text.split("-"))
            if is_end:
                return datetime(year, month, day, 23, 59, 59, 999999, tzinfo=timezone.utc)
            return datetime(year, month, day, 0, 0, 0, 0, tzinfo=timezone.utc)
        except ValueError as exc:
            raise ValueError(f"Invalid ISO date {raw!r}.") from exc

    normalized = f"{text[:-1]}+00:00" if text.endswith(("Z", "z")) else text
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp {raw!r}.") from exc

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt

ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST = 65536  # 64 MiB
ARGON2_PARALLELISM = 4
ARGON2_HASH_LEN = 32
ARGON2_SALT_LEN = 16

try:
    from argon2 import PasswordHasher as _Argon2Hasher, Type as _Argon2Type  # type: ignore
    from argon2.exceptions import VerifyMismatchError as _Argon2Mismatch  # type: ignore

    _ARGON2 = _Argon2Hasher(
        time_cost=ARGON2_TIME_COST,
        memory_cost=ARGON2_MEMORY_COST,
        parallelism=ARGON2_PARALLELISM,
        hash_len=ARGON2_HASH_LEN,
        salt_len=ARGON2_SALT_LEN,
        type=_Argon2Type.ID,
    )
except Exception:
    _ARGON2 = None
    _Argon2Type = None
    _Argon2Mismatch = Exception


def is_strict_security_env() -> bool:
    return os.getenv("ENV", "development").strip().lower() in {"production", "prod", "staging"}


def is_argon2_available() -> bool:
    return _ARGON2 is not None


def ensure_password_hasher_ready(*, strict: Optional[bool] = None) -> None:
    """Fail closed in staging/production when Argon2id (argon2-cffi) is unavailable."""
    enforce = is_strict_security_env() if strict is None else bool(strict)
    if enforce and _ARGON2 is None:
        raise RuntimeError(
            "Argon2id password hashing (argon2-cffi) is required when ENV is staging or production."
        )


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sanitize_metadata(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not meta:
        return {}
    clean: Dict[str, Any] = {}
    for k, v in meta.items():
        ks = str(k)
        if any(sens in ks.lower() for sens in _SENSITIVE_METADATA_KEYS):
            clean[ks] = "[REDACTED]"
        elif isinstance(v, (str, int, float, bool)) or v is None:
            clean[ks] = str(v)[:240] if isinstance(v, str) else v
        elif isinstance(v, list):
            clean[ks] = [str(item)[:120] for item in v[:10]]
        else:
            clean[ks] = str(v)[:200]
    return clean


def get_jwt_signing_key() -> bytes:
    raw = os.getenv("SECRET_KEY", "").strip()
    raw_env = os.getenv("ENV", "development").strip().lower()
    strict = raw_env in {"production", "prod", "staging"}

    if strict and (not raw or raw.lower() in PLACEHOLDER_SECRETS or len(raw) < 16):
        raise RuntimeError("Valid >=16-char SECRET_KEY is required when ENV is production or staging.")
    if raw and raw.lower() not in PLACEHOLDER_SECRETS and len(raw) >= 16:
        return raw.encode("utf-8")

    global _DEV_EPHEMERAL_SECRET
    if _DEV_EPHEMERAL_SECRET is None:
        _DEV_EPHEMERAL_SECRET = secrets.token_bytes(48)
    return _DEV_EPHEMERAL_SECRET


def validate_password_policy(password: str) -> str:
    if not isinstance(password, str) or "\x00" in password:
        raise ValueError("Invalid password input.")
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise ValueError("Password must contain at least one letter and one digit.")
    return password


def hash_password(password: str) -> str:
    validate_password_policy(password)
    if _ARGON2 is not None:
        return _ARGON2.hash(password)
    ensure_password_hasher_ready(strict=is_strict_security_env())
    salt = os.urandom(16)
    n_cost, r_cost, p_cost = 16384, 8, 1
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n_cost,
        r=r_cost,
        p=p_cost,
        maxmem=32 * 1024 * 1024,
        dklen=32,
    )
    return f"scrypt${n_cost}${r_cost}${p_cost}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def needs_password_rehash(stored_hash: str) -> bool:
    if _ARGON2 is None or not stored_hash:
        return False
    if stored_hash.startswith("scrypt$"):
        return True
    if stored_hash.startswith("$argon2"):
        try:
            return bool(_ARGON2.check_needs_rehash(stored_hash))
        except Exception:
            return False
    return False


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash or "\x00" in password:
        return False
    if stored_hash.startswith("$argon2") and _ARGON2 is not None:
        try:
            return bool(_ARGON2.verify(stored_hash, password))
        except Exception:
            return False
    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 6:
            return False
        try:
            n_cost = int(parts[1])
            r_cost = int(parts[2])
            p_cost = int(parts[3])
            salt = _b64url_decode(parts[4])
            expected = _b64url_decode(parts[5])
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=n_cost,
                r=r_cost,
                p=p_cost,
                maxmem=64 * 1024 * 1024,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected)
        except Exception:
            return False
    return False


def create_access_token(
    *,
    user_id: str,
    role: str,
    token_version: int,
    ttl_seconds: Optional[int] = None,
) -> Tuple[str, int]:
    now = int(time.time())
    ttl = int(ttl_seconds if ttl_seconds is not None else ACCESS_TOKEN_TTL_SECONDS)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "sub": user_id,
        "role": role,
        "ver": int(token_version),
        "iat": now,
        "nbf": now,
        "exp": now + ttl,
        "jti": uuid.uuid4().hex,
    }
    signing_input = f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode())}.{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode())}"
    sig = hmac.new(get_jwt_signing_key(), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}", ttl


def decode_access_token(token: str) -> dict:
    if not token or token.count(".") != 2:
        raise ValueError("Malformed authentication token.")
    hdr_b64, pay_b64, sig_b64 = token.split(".")
    signing_input = f"{hdr_b64}.{pay_b64}"
    expected_sig = hmac.new(get_jwt_signing_key(), signing_input.encode("ascii"), hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
        header = json.loads(_b64url_decode(hdr_b64))
        payload = json.loads(_b64url_decode(pay_b64))
    except Exception:
        raise ValueError("Malformed authentication token encoding.")

    if not hmac.compare_digest(actual_sig, expected_sig):
        raise ValueError("Invalid token signature.")
    if header.get("alg") != "HS256" or header.get("typ") != "JWT":
        raise ValueError("Unsupported token algorithm.")
    now = int(time.time())
    if payload.get("iss") != JWT_ISSUER or payload.get("aud") != JWT_AUDIENCE:
        raise ValueError("Invalid token issuer or audience.")
    if not payload.get("sub") or not isinstance(payload.get("sub"), str):
        raise ValueError("Missing token subject.")
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or exp <= now:
        raise ValueError("Authentication token expired.")
    nbf = payload.get("nbf")
    if isinstance(nbf, (int, float)) and nbf > now + 5:
        raise ValueError("Token not active yet.")
    parse_role(payload.get("role", ""))
    return payload


def _normalize_email(email: str) -> str:
    cleaned = str(email or "").strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Valid email address is required.")
    return cleaned


def _public_user_dict(row: Any) -> dict:
    role_str = str(row["role"])
    return {
        "id": row["id"],
        "email": row["email"],
        "display_name": row["display_name"],
        "role": role_str,
        "account_status": row["account_status"],
        "permissions": permissions_for_role(role_str),
        "consent_accepted_at": row["consent_accepted_at"],
        "last_login_at": row["last_login_at"],
        "created_at": row["created_at"],
    }


class AuthService:
    """Identity, session rotation, RBAC user management, preferences, and audit log service."""

    def __init__(self, app_db: Optional[AppDatabase] = None):
        self.db = app_db or AppDatabase()

    def _insert_audit_in_txn(
        self,
        conn,
        *,
        actor_user_id: Optional[str],
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str = "",
        outcome: str = "SUCCESS",
        metadata: Optional[Dict[str, Any]] = None,
        correlation_id: str = "",
    ) -> str:
        event_id = uuid.uuid4().hex
        now_iso = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        conn.execute(
            """
            INSERT INTO audit_logs (
                id, timestamp, actor_user_id, actor_role, action, resource_type,
                resource_id, outcome, metadata_json, correlation_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                now_iso,
                actor_user_id,
                actor_role or "ANONYMOUS",
                action,
                resource_type,
                resource_id,
                outcome,
                json.dumps(_sanitize_metadata(metadata), separators=(",", ":")),
                correlation_id or "",
            ),
        )
        return event_id

    def record_audit_event(
        self,
        *,
        actor_user_id: Optional[str],
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str = "",
        outcome: str = "SUCCESS",
        metadata: Optional[Dict[str, Any]] = None,
        correlation_id: str = "",
    ) -> str:
        with self.db._write_lock, self.db.connect(write=True) as conn:
            return self._insert_audit_in_txn(
                conn,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                metadata=metadata,
                correlation_id=correlation_id,
            )

    def register_farmer(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
        accept_consent: bool = True,
        correlation_id: str = "",
    ) -> dict:
        clean_email = _normalize_email(email)
        clean_name = str(display_name or "").strip()
        if len(clean_name) < 2 or len(clean_name) > 80:
            raise ValueError("Display name must be between 2 and 80 characters.")
        if not accept_consent:
            raise ValueError("Privacy and data usage consent is required to register.")

        pw_hash = hash_password(password)
        user_id = uuid.uuid4().hex
        now_iso = datetime.now(timezone.utc).isoformat()

        with self.db._write_lock, self.db.connect(write=True) as conn:
            existing = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
            if existing is not None:
                self._insert_audit_in_txn(
                    conn,
                    actor_user_id=None,
                    actor_role="ANONYMOUS",
                    action="AUTH_REGISTER",
                    resource_type="user",
                    resource_id="",
                    outcome="FAILED",
                    metadata={"reason": "duplicate_email"},
                    correlation_id=correlation_id,
                )
                raise FileExistsError("An account with this email already exists.")

            conn.execute(
                """
                INSERT INTO users (
                    id, email, display_name, password_hash, role, account_status,
                    token_version, consent_accepted_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', 1, ?, ?, ?)
                """,
                (user_id, clean_email, clean_name, pw_hash, Role.FARMER.value, now_iso, now_iso, now_iso),
            )
            conn.execute(
                """
                INSERT INTO user_workspace_preferences (user_id, updated_at)
                VALUES (?, ?)
                """,
                (user_id, now_iso),
            )
            self._insert_audit_in_txn(
                conn,
                actor_user_id=user_id,
                actor_role=Role.FARMER.value,
                action="AUTH_REGISTER",
                resource_type="user",
                resource_id=user_id,
                outcome="SUCCESS",
                metadata={"assigned_role": Role.FARMER.value},
                correlation_id=correlation_id,
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return _public_user_dict(row)

    def authenticate_and_create_session(
        self,
        *,
        email: str,
        password: str,
        user_agent: str = "",
        correlation_id: str = "",
    ) -> dict:
        clean_email = _normalize_email(email)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        with self.db._write_lock, self.db.connect(write=True) as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
            if row is None or not verify_password(password, row["password_hash"]):
                self._insert_audit_in_txn(
                    conn,
                    actor_user_id=row["id"] if row is not None else None,
                    actor_role=row["role"] if row is not None else "ANONYMOUS",
                    action="AUTH_LOGIN",
                    resource_type="session",
                    resource_id="",
                    outcome="FAILED",
                    metadata={"reason": "invalid_credentials"},
                    correlation_id=correlation_id,
                )
                raise PermissionError("Invalid email or password.")

            if row["account_status"] != "ACTIVE":
                self._insert_audit_in_txn(
                    conn,
                    actor_user_id=row["id"],
                    actor_role=row["role"],
                    action="AUTH_LOGIN",
                    resource_type="session",
                    resource_id=row["id"],
                    outcome="DENIED",
                    metadata={"reason": "account_inactive", "status": row["account_status"]},
                    correlation_id=correlation_id,
                )
                raise PermissionError("Account is inactive or suspended.")

            if needs_password_rehash(row["password_hash"]):
                rehashed = hash_password(password)
                conn.execute(
                    "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                    (rehashed, now_iso, row["id"]),
                )
                self._insert_audit_in_txn(
                    conn,
                    actor_user_id=row["id"],
                    actor_role=row["role"],
                    action="AUTH_PASSWORD_REHASH",
                    resource_type="user",
                    resource_id=row["id"],
                    outcome="SUCCESS",
                    metadata={"algorithm": "argon2id"},
                    correlation_id=correlation_id,
                )

            access_token, ttl = create_access_token(
                user_id=row["id"],
                role=row["role"],
                token_version=int(row["token_version"]),
            )
            refresh_token = secrets.token_urlsafe(48)
            csrf_token = secrets.token_urlsafe(24)
            session_id = uuid.uuid4().hex
            family_id = uuid.uuid4().hex
            exp_iso = (now + timedelta(seconds=REFRESH_TOKEN_TTL_SECONDS)).isoformat()

            conn.execute(
                """
                INSERT INTO user_sessions (
                    id, family_id, user_id, refresh_token_hash, csrf_token_hash,
                    expires_at, created_at, user_agent_summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    family_id,
                    row["id"],
                    _sha256_hex(refresh_token),
                    _sha256_hex(csrf_token),
                    exp_iso,
                    now_iso,
                    str(user_agent or "")[:120],
                ),
            )
            conn.execute(
                "UPDATE users SET last_login_at = ?, updated_at = ? WHERE id = ?",
                (now_iso, now_iso, row["id"]),
            )
            self._insert_audit_in_txn(
                conn,
                actor_user_id=row["id"],
                actor_role=row["role"],
                action="AUTH_LOGIN",
                resource_type="session",
                resource_id=session_id,
                outcome="SUCCESS",
                metadata={"family_id": family_id},
                correlation_id=correlation_id,
            )
            updated_row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
            return {
                "access_token": access_token,
                "token_type": "bearer",
                "expires_in": ttl,
                "refresh_token": refresh_token,
                "csrf_token": csrf_token,
                "user": _public_user_dict(updated_row),
            }

    def refresh_session(
        self,
        *,
        refresh_token: str,
        csrf_token: str = "",
        require_csrf: bool = True,
        user_agent: str = "",
        correlation_id: str = "",
    ) -> dict:
        if not refresh_token:
            raise PermissionError("Missing refresh session token.")
        r_hash = _sha256_hex(refresh_token)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        with self.db._write_lock, self.db.connect(write=True) as conn:
            sess = conn.execute(
                "SELECT * FROM user_sessions WHERE refresh_token_hash = ?",
                (r_hash,),
            ).fetchone()
            if sess is None:
                raise PermissionError("Invalid or unrecognized session.")

            if sess["revoked_at"] is not None or sess["replaced_by_session_id"] is not None:
                # Refresh-token replay detected: revoke entire family cleanly
                conn.execute(
                    "UPDATE user_sessions SET revoked_at = COALESCE(revoked_at, ?) WHERE family_id = ?",
                    (now_iso, sess["family_id"]),
                )
                self._insert_audit_in_txn(
                    conn,
                    actor_user_id=sess["user_id"],
                    actor_role="UNKNOWN",
                    action="AUTH_REFRESH_REPLAY",
                    resource_type="session",
                    resource_id=sess["family_id"],
                    outcome="DENIED",
                    metadata={"reason": "rotated_token_replayed"},
                    correlation_id=correlation_id,
                )
                raise PermissionError("Session revoked due to refresh token reuse.")

            exp_dt = datetime.fromisoformat(sess["expires_at"])
            if exp_dt <= now:
                conn.execute(
                    "UPDATE user_sessions SET revoked_at = ? WHERE id = ?",
                    (now_iso, sess["id"]),
                )
                raise PermissionError("Refresh session expired.")

            if require_csrf:
                if not csrf_token or not hmac.compare_digest(_sha256_hex(csrf_token), sess["csrf_token_hash"]):
                    raise PermissionError("CSRF verification failed.")

            user = conn.execute("SELECT * FROM users WHERE id = ?", (sess["user_id"],)).fetchone()
            if user is None or user["account_status"] != "ACTIVE":
                conn.execute(
                    "UPDATE user_sessions SET revoked_at = ? WHERE family_id = ?",
                    (now_iso, sess["family_id"]),
                )
                raise PermissionError("User account is inactive.")

            new_refresh = secrets.token_urlsafe(48)
            new_csrf = secrets.token_urlsafe(24)
            new_session_id = uuid.uuid4().hex
            new_exp = (now + timedelta(seconds=REFRESH_TOKEN_TTL_SECONDS)).isoformat()

            conn.execute(
                """
                UPDATE user_sessions
                SET revoked_at = ?, replaced_by_session_id = ?
                WHERE id = ?
                """,
                (now_iso, new_session_id, sess["id"]),
            )
            conn.execute(
                """
                INSERT INTO user_sessions (
                    id, family_id, user_id, refresh_token_hash, csrf_token_hash,
                    expires_at, created_at, user_agent_summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_session_id,
                    sess["family_id"],
                    user["id"],
                    _sha256_hex(new_refresh),
                    _sha256_hex(new_csrf),
                    new_exp,
                    now_iso,
                    str(user_agent or "")[:120],
                ),
            )
            access_token, ttl = create_access_token(
                user_id=user["id"],
                role=user["role"],
                token_version=int(user["token_version"]),
            )
            return {
                "access_token": access_token,
                "token_type": "bearer",
                "expires_in": ttl,
                "refresh_token": new_refresh,
                "csrf_token": new_csrf,
                "user": _public_user_dict(user),
            }

    def revoke_session(
        self,
        *,
        refresh_token: Optional[str] = None,
        csrf_token: str = "",
        require_csrf: bool = False,
        user_id: Optional[str] = None,
        correlation_id: str = "",
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db._write_lock, self.db.connect(write=True) as conn:
            actor_id = user_id
            actor_role = "ANONYMOUS"
            if refresh_token:
                sess = conn.execute(
                    "SELECT id, family_id, user_id, csrf_token_hash, revoked_at FROM user_sessions WHERE refresh_token_hash = ?",
                    (_sha256_hex(refresh_token),),
                ).fetchone()
                if require_csrf:
                    if sess is None:
                        raise PermissionError("Invalid or unrecognized session.")
                    if not csrf_token or not hmac.compare_digest(_sha256_hex(csrf_token), sess["csrf_token_hash"]):
                        raise PermissionError("CSRF verification failed.")
                if sess is not None:
                    actor_id = sess["user_id"]
                    conn.execute(
                        "UPDATE user_sessions SET revoked_at = COALESCE(revoked_at, ?) WHERE family_id = ?",
                        (now_iso, sess["family_id"]),
                    )
            elif require_csrf:
                raise PermissionError("Missing refresh session token.")
            elif user_id:
                conn.execute(
                    "UPDATE user_sessions SET revoked_at = COALESCE(revoked_at, ?) WHERE user_id = ?",
                    (now_iso, user_id),
                )
            if actor_id:
                conn.execute(
                    "UPDATE users SET token_version = token_version + 1, updated_at = ? WHERE id = ?",
                    (now_iso, actor_id),
                )
                urow = conn.execute("SELECT role FROM users WHERE id = ?", (actor_id,)).fetchone()
                if urow:
                    actor_role = urow["role"]
                self._insert_audit_in_txn(
                    conn,
                    actor_user_id=actor_id,
                    actor_role=actor_role,
                    action="AUTH_LOGOUT",
                    resource_type="session",
                    resource_id=actor_id,
                    outcome="SUCCESS",
                    correlation_id=correlation_id,
                )

    def get_active_user_from_token(self, token: str) -> dict:
        payload = decode_access_token(token)
        with self.db.connect(write=False) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (payload["sub"],)).fetchone()
            if row is None:
                raise PermissionError("User account not found.")
            if row["account_status"] != "ACTIVE":
                raise PermissionError("User account is inactive.")
            if int(row["token_version"]) != int(payload.get("ver", -1)):
                raise PermissionError("Session token has been invalidated.")
            return _public_user_dict(row)

    def change_password(
        self,
        *,
        user_id: str,
        current_password: str,
        new_password: str,
        correlation_id: str = "",
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db._write_lock, self.db.connect(write=True) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None or not verify_password(current_password, row["password_hash"]):
                self._insert_audit_in_txn(
                    conn,
                    actor_user_id=user_id,
                    actor_role=row["role"] if row else "ANONYMOUS",
                    action="AUTH_PASSWORD_CHANGE",
                    resource_type="user",
                    resource_id=user_id,
                    outcome="FAILED",
                    correlation_id=correlation_id,
                )
                raise PermissionError("Current password is incorrect.")

            new_hash = hash_password(new_password)
            conn.execute(
                """
                UPDATE users
                SET password_hash = ?, token_version = token_version + 1, updated_at = ?
                WHERE id = ?
                """,
                (new_hash, now_iso, user_id),
            )
            conn.execute(
                "UPDATE user_sessions SET revoked_at = COALESCE(revoked_at, ?) WHERE user_id = ?",
                (now_iso, user_id),
            )
            self._insert_audit_in_txn(
                conn,
                actor_user_id=user_id,
                actor_role=row["role"],
                action="AUTH_PASSWORD_CHANGE",
                resource_type="user",
                resource_id=user_id,
                outcome="SUCCESS",
                correlation_id=correlation_id,
            )

    def create_user_by_admin(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
        role: str,
        actor_id: str,
        actor_role: str,
        correlation_id: str = "",
    ) -> dict:
        clean_email = _normalize_email(email)
        resolved_role = parse_role(role)
        clean_name = str(display_name or "").strip()
        if len(clean_name) < 2 or len(clean_name) > 80:
            raise ValueError("Display name must be between 2 and 80 characters.")
        pw_hash = hash_password(password)
        user_id = uuid.uuid4().hex
        now_iso = datetime.now(timezone.utc).isoformat()

        with self.db._write_lock, self.db.connect(write=True) as conn:
            if conn.execute("SELECT 1 FROM users WHERE email = ?", (clean_email,)).fetchone():
                raise FileExistsError("An account with this email already exists.")
            conn.execute(
                """
                INSERT INTO users (
                    id, email, display_name, password_hash, role, account_status,
                    token_version, consent_accepted_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', 1, ?, ?, ?)
                """,
                (user_id, clean_email, clean_name, pw_hash, resolved_role.value, now_iso, now_iso, now_iso),
            )
            conn.execute(
                "INSERT INTO user_workspace_preferences (user_id, updated_at) VALUES (?, ?)",
                (user_id, now_iso),
            )
            self._insert_audit_in_txn(
                conn,
                actor_user_id=actor_id,
                actor_role=actor_role,
                action="ADMIN_USER_CREATE",
                resource_type="user",
                resource_id=user_id,
                outcome="SUCCESS",
                metadata={"role": resolved_role.value},
                correlation_id=correlation_id,
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return _public_user_dict(row)

    def bootstrap_admin(
        self,
        *,
        email: str,
        password: str,
        display_name: str = "Platform Administrator",
        allow_additional: bool = False,
    ) -> dict:
        """
        Deliberate non-automatic CLI provisioning for PLATFORM_ADMIN.
        Enforces a global single-admin bootstrap guard unless `allow_additional=True`
        is explicitly requested via privileged CLI flag.
        """
        clean_email = _normalize_email(email)
        with self.db.connect(write=False) as conn:
            existing = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
            if existing is not None:
                if existing["role"] != Role.PLATFORM_ADMIN.value:
                    self.record_audit_event(
                        actor_user_id="cli_bootstrap",
                        actor_role="CLI_ADMIN",
                        action="ADMIN_BOOTSTRAP",
                        resource_type="user",
                        resource_id=existing["id"],
                        outcome="DENIED",
                        metadata={"reason": "existing_non_admin_account"},
                        correlation_id="bootstrap",
                    )
                    raise PermissionError("Refusing to overwrite or promote an existing non-admin account.")
                return _public_user_dict(existing)

            existing_admin = conn.execute(
                "SELECT id FROM users WHERE role = ? LIMIT 1",
                (Role.PLATFORM_ADMIN.value,),
            ).fetchone()
            if existing_admin is not None and not allow_additional:
                self.record_audit_event(
                    actor_user_id="cli_bootstrap",
                    actor_role="CLI_ADMIN",
                    action="ADMIN_BOOTSTRAP",
                    resource_type="user",
                    resource_id="",
                    outcome="DENIED",
                    metadata={"reason": "platform_admin_already_exists"},
                    correlation_id="bootstrap",
                )
                raise PermissionError(
                    "A PLATFORM_ADMIN account already exists. Pass --allow-additional-admin deliberately to create another."
                )

        user = self.create_user_by_admin(
            email=clean_email,
            password=password,
            display_name=display_name,
            role=Role.PLATFORM_ADMIN.value,
            actor_id="cli_bootstrap",
            actor_role=Role.PLATFORM_ADMIN.value,
            correlation_id="bootstrap",
        )
        self.record_audit_event(
            actor_user_id="cli_bootstrap",
            actor_role=Role.PLATFORM_ADMIN.value,
            action="ADMIN_BOOTSTRAP",
            resource_type="user",
            resource_id=user["id"],
            outcome="SUCCESS",
            metadata={"role": Role.PLATFORM_ADMIN.value, "allow_additional": bool(allow_additional)},
            correlation_id="bootstrap",
        )
        return user

    def update_user_role(
        self,
        *,
        target_user_id: str,
        new_role: str,
        actor_id: str,
        actor_role: str,
        correlation_id: str = "",
    ) -> dict:
        resolved = parse_role(new_role)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db._write_lock, self.db.connect(write=True) as conn:
            target = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if target is None:
                raise LookupError("Target user not found.")
            if target["role"] == Role.PLATFORM_ADMIN.value and resolved != Role.PLATFORM_ADMIN:
                active_admins = conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'PLATFORM_ADMIN' AND account_status = 'ACTIVE' AND id != ?",
                    (target_user_id,),
                ).fetchone()[0]
                if active_admins == 0:
                    raise ValueError("Cannot demote the last active PLATFORM_ADMIN account.")
            old_role = target["role"]
            conn.execute(
                "UPDATE users SET role = ?, token_version = token_version + 1, updated_at = ? WHERE id = ?",
                (resolved.value, now_iso, target_user_id),
            )
            self._insert_audit_in_txn(
                conn,
                actor_user_id=actor_id,
                actor_role=actor_role,
                action="ADMIN_ROLE_CHANGE",
                resource_type="user",
                resource_id=target_user_id,
                outcome="SUCCESS",
                metadata={"previous_role": old_role, "new_role": resolved.value},
                correlation_id=correlation_id,
            )
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
            return _public_user_dict(updated)

    def update_user_status(
        self,
        *,
        target_user_id: str,
        new_status: str,
        actor_id: str,
        actor_role: str,
        correlation_id: str = "",
    ) -> dict:
        norm = str(new_status or "").strip().upper()
        if norm not in {"ACTIVE", "DEACTIVATED", "SUSPENDED"}:
            raise ValueError("Invalid account status.")
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db._write_lock, self.db.connect(write=True) as conn:
            target = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if target is None:
                raise LookupError("Target user not found.")
            if target["role"] == Role.PLATFORM_ADMIN.value and norm != "ACTIVE":
                active_admins = conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'PLATFORM_ADMIN' AND account_status = 'ACTIVE' AND id != ?",
                    (target_user_id,),
                ).fetchone()[0]
                if active_admins == 0:
                    raise ValueError("Cannot deactivate the last active PLATFORM_ADMIN account.")
            old_status = target["account_status"]
            conn.execute(
                "UPDATE users SET account_status = ?, token_version = token_version + 1, updated_at = ? WHERE id = ?",
                (norm, now_iso, target_user_id),
            )
            if norm != "ACTIVE":
                conn.execute(
                    "UPDATE user_sessions SET revoked_at = COALESCE(revoked_at, ?) WHERE user_id = ?",
                    (now_iso, target_user_id),
                )
            self._insert_audit_in_txn(
                conn,
                actor_user_id=actor_id,
                actor_role=actor_role,
                action="ADMIN_ACCOUNT_STATUS_CHANGE",
                resource_type="user",
                resource_id=target_user_id,
                outcome="SUCCESS",
                metadata={"previous_status": old_status, "new_status": norm},
                correlation_id=correlation_id,
            )
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
            return _public_user_dict(updated)

    def list_users(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        search: Optional[str] = None,
        role: Optional[str] = None,
        account_status: Optional[str] = None,
    ) -> dict:
        clauses: List[str] = []
        params: List[Any] = []

        if search and search.strip():
            term = search.strip()
            if len(term) > 120:
                raise ValueError("search query must not exceed 120 characters.")
            like_pattern = f"%{_escape_like(term.lower())}%"
            clauses.append(
                "(LOWER(email) LIKE ? ESCAPE '\\' OR LOWER(display_name) LIKE ? ESCAPE '\\' OR LOWER(id) LIKE ? ESCAPE '\\')"
            )
            params.extend([like_pattern, like_pattern, like_pattern])

        if role and role.strip():
            canonical_role = parse_role(role.strip()).value
            clauses.append("role = ?")
            params.append(canonical_role)

        if account_status and account_status.strip():
            norm_status = account_status.strip().upper()
            if norm_status not in _VALID_ACCOUNT_STATUSES:
                raise ValueError(
                    f"Invalid account_status {account_status!r}; expected one of ACTIVE, DEACTIVATED, SUSPENDED."
                )
            clauses.append("account_status = ?")
            params.append(norm_status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connect(write=False) as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM users {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM users {where_sql} ORDER BY created_at DESC, id ASC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
            return {"total": int(total), "limit": limit, "offset": offset, "items": [_public_user_dict(r) for r in rows]}

    def get_preferences(self, user_id: str) -> dict:
        with self.db.connect(write=False) as conn:
            row = conn.execute(
                "SELECT * FROM user_workspace_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                return {
                    "user_id": user_id,
                    "theme": "system",
                    "preferred_language": "en",
                    "default_country_iso2": "IN",
                    "default_state": "",
                    "default_district": "",
                    "default_market_id": "",
                    "dashboard_layout": "standard",
                    "updated_at": None,
                }
            return dict(row)

    def upsert_preferences(
        self,
        *,
        user_id: str,
        theme: Optional[str] = None,
        preferred_language: Optional[str] = None,
        default_country_iso2: Optional[str] = None,
        default_state: Optional[str] = None,
        default_district: Optional[str] = None,
        default_market_id: Optional[str] = None,
        dashboard_layout: Optional[str] = None,
        actor_role: str = "FARMER",
        correlation_id: str = "",
    ) -> dict:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db._write_lock, self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT * FROM user_workspace_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            current = dict(cur) if cur else {
                "theme": "system",
                "preferred_language": "en",
                "default_country_iso2": "IN",
                "default_state": "",
                "default_district": "",
                "default_market_id": "",
                "dashboard_layout": "standard",
            }
            next_theme = str(theme if theme is not None else current["theme"]).strip().lower()
            if next_theme not in {"system", "light", "dark"}:
                raise ValueError("theme must be one of 'system', 'light', 'dark'.")

            next_lang = str(preferred_language if preferred_language is not None else current["preferred_language"]).strip().lower()
            if next_lang not in _SAFE_LANGS:
                raise ValueError(f"Unsupported preferred_language {next_lang!r}.")

            next_layout = str(dashboard_layout if dashboard_layout is not None else current["dashboard_layout"]).strip().lower()
            if next_layout not in {"standard", "compact"}:
                raise ValueError("dashboard_layout must be 'standard' or 'compact'.")

            next_iso2 = str(default_country_iso2 if default_country_iso2 is not None else current["default_country_iso2"]).strip().upper()[:4]
            next_state = str(default_state if default_state is not None else current["default_state"]).strip()[:80]
            next_dist = str(default_district if default_district is not None else current["default_district"]).strip()[:80]
            next_mkt = str(default_market_id if default_market_id is not None else current["default_market_id"]).strip()[:80]

            conn.execute(
                """
                INSERT INTO user_workspace_preferences (
                    user_id, theme, preferred_language, default_country_iso2,
                    default_state, default_district, default_market_id, dashboard_layout, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    theme = excluded.theme,
                    preferred_language = excluded.preferred_language,
                    default_country_iso2 = excluded.default_country_iso2,
                    default_state = excluded.default_state,
                    default_district = excluded.default_district,
                    default_market_id = excluded.default_market_id,
                    dashboard_layout = excluded.dashboard_layout,
                    updated_at = excluded.updated_at
                """,
                (user_id, next_theme, next_lang, next_iso2, next_state, next_dist, next_mkt, next_layout, now_iso),
            )
            self._insert_audit_in_txn(
                conn,
                actor_user_id=user_id,
                actor_role=actor_role,
                action="WORKSPACE_PREFERENCES_UPDATE",
                resource_type="user_workspace_preferences",
                resource_id=user_id,
                outcome="SUCCESS",
                metadata={"theme": next_theme, "preferred_language": next_lang},
                correlation_id=correlation_id,
            )
            row = conn.execute(
                "SELECT * FROM user_workspace_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            return dict(row)

    def query_audit_logs(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        action: Optional[str] = None,
        outcome: Optional[str] = None,
        actor_user_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> dict:
        clauses: List[str] = []
        params: List[Any] = []

        if action and action.strip():
            clauses.append("action = ?")
            params.append(action.strip()[:100])

        if outcome and outcome.strip():
            norm_outcome = outcome.strip().upper()
            if norm_outcome not in _VALID_AUDIT_OUTCOMES:
                raise ValueError(
                    f"Invalid outcome {outcome!r}; expected one of SUCCESS, DENIED, FAILED."
                )
            clauses.append("outcome = ?")
            params.append(norm_outcome)

        if actor_user_id and actor_user_id.strip():
            clauses.append("actor_user_id = ?")
            params.append(actor_user_id.strip()[:100])

        if resource_type and resource_type.strip():
            clauses.append("resource_type = ?")
            params.append(resource_type.strip()[:80])

        from_dt: Optional[datetime] = None
        to_dt: Optional[datetime] = None
        if date_from and date_from.strip():
            from_dt = _parse_audit_iso_bound(date_from, is_end=False)
        if date_to and date_to.strip():
            to_dt = _parse_audit_iso_bound(date_to, is_end=True)
        if from_dt is not None and to_dt is not None and from_dt > to_dt:
            raise ValueError("Invalid date range: 'from' must not be later than 'to'.")

        if from_dt is not None:
            clauses.append("timestamp >= ?")
            params.append(from_dt.isoformat(timespec="microseconds"))
        if to_dt is not None:
            clauses.append("timestamp <= ?")
            params.append(to_dt.isoformat(timespec="microseconds"))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connect(write=False) as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM audit_logs {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM audit_logs {where_sql} ORDER BY timestamp DESC, id ASC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
            items = []
            for r in rows:
                d = dict(r)
                try:
                    d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
                except ValueError:
                    d["metadata"] = {}
                items.append(d)
            return {"total": int(total), "limit": limit, "offset": offset, "items": items}
