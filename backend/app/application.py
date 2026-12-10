import hashlib
import hmac
import secrets

from .domain import validate_pdf
from .ports import FileStore


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f"{salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    return hmac.compare_digest(hash_password(password, encoded.split('$')[0]), encoded)


def store_pdf(store: FileStore, key: str, data: bytes) -> None:
    validate_pdf(data)
    store.put(key, data)
