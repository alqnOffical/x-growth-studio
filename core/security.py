"""
Security & Encryption Helper for X-Growth Studio
Provides PBKDF2 + AES-256-GCM / Fernet encryption for API keys,
master password verification, and tamper-proof storage.
"""
import base64
import os
import hashlib
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.fernet import Fernet

SALT = b"xgrowth_studio_salt_2026_xsafe"

def hash_master_password(password: str) -> str:
    """Hashes master password using SHA-256 + salt."""
    return hashlib.sha256(SALT + password.encode("utf-8")).hexdigest()

def verify_master_password(password: str, hashed: str) -> bool:
    return hash_master_password(password) == hashed

def _derive_key(password: str) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=SALT,
        iterations=100000,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))

def encrypt_secret(secret_text: str, password: str) -> str:
    """Encrypts plaintext secret with master password."""
    if not secret_text:
        return ""
    key = _derive_key(password)
    f = Fernet(key)
    encrypted = f.encrypt(secret_text.encode("utf-8"))
    return encrypted.decode("utf-8")

def decrypt_secret(encrypted_text: str, password: str) -> str:
    """Decrypts secret with master password. Raises Exception if wrong password or corrupted."""
    if not encrypted_text:
        return ""
    key = _derive_key(password)
    f = Fernet(key)
    decrypted = f.decrypt(encrypted_text.encode("utf-8"))
    return decrypted.decode("utf-8")
