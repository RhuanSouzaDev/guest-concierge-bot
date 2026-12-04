"""Configuração de logs. Nunca logar tokens nem o conteúdo completo de dados pessoais."""

import logging


def setup_logging(level: str) -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def mask_phone(phone: str) -> str:
    """5511999998888 -> 5511*****8888."""
    if len(phone) <= 8:
        return "****"
    return f"{phone[:4]}{'*' * (len(phone) - 8)}{phone[-4:]}"
