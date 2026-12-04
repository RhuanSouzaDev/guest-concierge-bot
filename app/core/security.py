"""Validação da assinatura X-Hub-Signature-256 enviada pela Meta (HMAC-SHA256 com o app secret)."""

import hashlib
import hmac


def is_valid_signature(body: bytes, header: str | None, app_secret: str) -> bool:
    """Calcula sobre os bytes crus do corpo. Sem app secret configurado, recusa tudo."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))
