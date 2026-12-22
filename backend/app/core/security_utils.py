"""Security helpers for credential sealing, webhook HMAC checks, and PII masking."""

import base64
import hashlib
import hmac
import json
import secrets
from typing import Any

from app.core.config import settings


def _derive_key() -> bytes:
    source = settings.CREDENTIAL_ENCRYPTION_KEY or settings.JWT_SECRET_KEY
    return hashlib.sha256(f"dajis-v2-cred:{source}".encode("utf-8")).digest()


def _xor_keystream(data: bytes, key: bytes, nonce: bytes) -> bytes:
    """Deterministic CTR-like SHA-256 keystream (stdlib only, no extra dep)."""
    out = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hashlib.sha256(key + nonce + counter.to_bytes(8, "big")).digest()
        chunk_len = min(len(block), len(data) - offset)
        for i in range(chunk_len):
            out[offset + i] = data[offset + i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(out)


def seal_credentials(payload: dict[str, Any]) -> tuple[str, str]:
    """
    Encrypt a credentials dict using authenticated SHA-256 CTR + HMAC-SHA256.
    Returns (sealed_token, masked_hint).
    """
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    key = _derive_key()
    nonce = secrets.token_bytes(16)
    ciphertext = _xor_keystream(raw, key, nonce)
    mac = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    token = "v2:" + base64.urlsafe_b64encode(nonce + mac + ciphertext).decode("ascii")

    hints: list[str] = []
    for k, v in payload.items():
        if v is None:
            continue
        s = str(v)
        if len(s) <= 4:
            hints.append(f"{k}=****")
        else:
            hints.append(f"{k}=…{s[-4:]}")
    return token, ", ".join(hints[:3]) or "configured"


def unseal_credentials(token: str | None) -> dict[str, Any]:
    """Decrypt and authenticate a sealed credentials blob."""
    if not token or not token.startswith("v2:"):
        return {}
    blob = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    if len(blob) < 48:
        raise ValueError("Invalid sealed credential payload.")
    nonce, mac, ciphertext = blob[:16], blob[16:48], blob[48:]
    key = _derive_key()
    expected = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expected):
        raise ValueError("Credential integrity check failed.")
    raw = _xor_keystream(ciphertext, key, nonce)
    return json.loads(raw.decode("utf-8"))


def verify_webhook_signature(body: bytes, secret: str, signature_header: str | None) -> bool:
    """Constant-time HMAC-SHA256 webhook signature verification."""
    if not secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:].strip()
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), provided.lower())


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"{local[0]}*@{domain}"
    return f"{local[:2]}{'*' * min(len(local) - 2, 5)}@{domain}"


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 4:
        return "****"
    return f"{'*' * max(0, len(digits) - 4)}{digits[-4:]}"
