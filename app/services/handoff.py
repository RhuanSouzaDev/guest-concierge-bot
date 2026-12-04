"""Regras do encaminhamento para a anfitriã."""

HANDOFF_MARKER = "[ENCAMINHAR]"
RESUME_COMMAND = "#retomar"


def parse_reply(text: str) -> tuple[str, bool]:
    """Separa a resposta da IA em (texto para o hóspede, precisa encaminhar?)."""
    if HANDOFF_MARKER not in text:
        return text.strip(), False
    return text.replace(HANDOFF_MARKER, "").strip(), True


def host_notice(guest_phone: str, guest_text: str) -> str:
    return (
        f"🔔 Hóspede +{guest_phone} precisa de você.\n"
        f'Última mensagem: "{guest_text}"\n'
        f"O bot está pausado nessa conversa. Para reativar, envie: {RESUME_COMMAND} {guest_phone}"
    )


def parse_resume_command(text: str) -> str | None:
    """'#retomar +55 11 99999-8888' -> '5511999998888'; None se não for o comando."""
    command, _, arg = text.strip().partition(" ")
    if command.lower() != RESUME_COMMAND:
        return None
    phone = "".join(c for c in arg if c.isdigit())
    return phone or None
