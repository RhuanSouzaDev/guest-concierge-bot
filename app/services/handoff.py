"""Regras do encaminhamento para a anfitriã e marcadores que a IA escreve na resposta."""

HANDOFF_MARKER = "[ENCAMINHAR]"
CHOOSE_MARKER = "[ESCOLHER_CASA]"
RESUME_COMMAND = "#retomar"


def parse_reply(text: str) -> tuple[str, bool]:
    """Separa a resposta da IA em (texto para o hóspede, precisa encaminhar?)."""
    if HANDOFF_MARKER not in text:
        return text.strip(), False
    return text.replace(HANDOFF_MARKER, "").strip(), True


def host_notice(guest_phone: str, guest_text: str, who: str = "") -> str:
    """`who`: "Maria (Casa Ubatuba)", para a anfitriã saber de quem se trata."""
    guest = f"{who} +{guest_phone}" if who else f"Hóspede +{guest_phone}"
    return (
        f"🔔 {guest} precisa de você.\n"
        f'Última mensagem: "{guest_text}"\n'
        f"O bot está pausado nessa conversa. Para reativar, envie: {RESUME_COMMAND} {guest_phone}"
    )


def parse_phone(text: str) -> str | None:
    """'+55 11 99999-8888' -> '5511999998888'. Sem DDI (10 ou 11 dígitos), assume Brasil."""
    digits = "".join(c for c in text if c.isdigit())
    if len(digits) in (10, 11):
        digits = f"55{digits}"
    return digits if 12 <= len(digits) <= 15 else None


def parse_resume_command(text: str) -> str | None:
    """'#retomar +55 11 99999-8888' -> '5511999998888'; None se não for o comando."""
    command, _, arg = text.strip().partition(" ")
    if command.lower() != RESUME_COMMAND:
        return None
    return parse_phone(arg)
