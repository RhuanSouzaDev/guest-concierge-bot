"""Testes da validação de assinatura: válida, inválida, ausente, sem app secret."""

import hashlib
import hmac

from app.core.security import is_valid_signature

BODY = b'{"entry": []}'
SECRET = "segredo-teste"
GOOD = "sha256=" + hmac.new(SECRET.encode(), BODY, hashlib.sha256).hexdigest()


def test_assinatura_valida():
    assert is_valid_signature(BODY, GOOD, SECRET)


def test_assinatura_de_outro_corpo():
    assert not is_valid_signature(b'{"entry": [1]}', GOOD, SECRET)


def test_assinatura_ausente_ou_mal_formada():
    assert not is_valid_signature(BODY, None, SECRET)
    assert not is_valid_signature(BODY, GOOD.removeprefix("sha256="), SECRET)


def test_sem_app_secret_recusa_tudo():
    assert not is_valid_signature(BODY, GOOD, "")
