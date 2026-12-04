"""Exceções do projeto."""


class AIProviderError(Exception):
    """Falha ao gerar resposta no provedor de IA (rede, timeout, chave, resposta vazia)."""


class WhatsAppError(Exception):
    """Falha ao enviar mensagem pela WhatsApp Cloud API."""


class HouseNotFound(Exception):
    """Arquivo de informações da casa não existe em data/houses/."""
