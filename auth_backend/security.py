"""Password hashing and opaque session tokens. No third-party crypto package needed."""
import hashlib
import hmac
import secrets
import re

# OWASP's scrypt alternative: N=2**15, r=8, p=3 (32 MiB).
N, R, P = 2**15, 8, 3
PREFIX = f"scrypt${N}${R}${P}$"
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")
SESSION_SECONDS = 12 * 60 * 60


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P,
                          dklen=32, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return PREFIX + salt.hex() + "$" + _derive(password, salt).hex()


def verify_password(password: str, stored_hash: str) -> bool:
    # Only accept the known work factor, not potentially unsafe parameters from storage.
    try:
        if not stored_hash.startswith(PREFIX):
            return False
        salt_hex, digest_hex = stored_hash[len(PREFIX):].split("$")
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(digest_hex)
        if len(salt) != 16 or len(expected) != 32:
            return False
        return hmac.compare_digest(_derive(password, salt), expected)
    except (ValueError, TypeError, AttributeError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str | None) -> bytes | None:
    if not token or not TOKEN_PATTERN.fullmatch(token):
        return None
    return hashlib.sha256(token.encode("ascii")).digest()
