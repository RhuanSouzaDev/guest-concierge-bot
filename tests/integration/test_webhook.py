"""Webhook com TestClient: verificação GET, assinatura e conversão do payload."""

import hashlib
import hmac
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import health, webhook
from app.integrations.whatsapp.schemas import parse_webhook
from tests.conftest import GUEST, HOST

SECRET = "segredo-teste"


def _payload(messages=(), echoes=()) -> dict:
    value = {"messages": list(messages), "message_echoes": list(echoes)}
    return {"entry": [{"changes": [{"field": "messages", "value": value}]}]}


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def client(settings, support, guest_stay):
    settings.whatsapp_verify_token = "token-verificacao"
    settings.whatsapp_app_secret = SECRET
    app = FastAPI()
    app.include_router(health.router)
    app.include_router(webhook.router)
    app.state.settings = settings
    app.state.support = support
    return TestClient(app)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_verificacao_da_meta(client):
    params = {
        "hub.mode": "subscribe",
        "hub.verify_token": "token-verificacao",
        "hub.challenge": "42",
    }
    assert client.get("/webhook", params=params).text == "42"
    params["hub.verify_token"] = "errado"
    assert client.get("/webhook", params=params).status_code == 403


def test_post_assinado_chega_ao_atendimento(client, sent):
    body = json.dumps(
        _payload([{"from": GUEST, "id": "wamid.1", "type": "text", "text": {"body": "Oi"}}])
    ).encode()

    response = client.post("/webhook", content=body, headers={"X-Hub-Signature-256": _sign(body)})

    assert response.status_code == 200
    assert sent and sent[0][0] == GUEST  # background task roda antes do TestClient devolver


def test_post_sem_assinatura_valida_e_recusado(client, sent):
    body = json.dumps(_payload()).encode()
    response = client.post("/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=0"})
    assert response.status_code == 401 and sent == []


# ---------- conversão do payload ----------


def test_converte_tipos_de_mensagem():
    events = parse_webhook(
        _payload(
            [
                {"from": GUEST, "id": "1", "type": "text", "text": {"body": "Oi"}},
                {
                    "from": HOST,
                    "id": "2",
                    "type": "interactive",
                    "interactive": {"list_reply": {"id": "cad:x", "title": "Casa"}},
                },
                {
                    "from": HOST,
                    "id": "3",
                    "type": "contacts",
                    "contacts": [
                        {
                            "name": {"formatted_name": "Maria Silva"},
                            "phones": [{"phone": "+55 11 98888-7777", "wa_id": GUEST}],
                        }
                    ],
                },
                {"from": GUEST, "id": "4", "type": "audio", "audio": {}},
            ],
            echoes=[{"from": "x", "to": GUEST, "id": "5", "type": "text", "text": {"body": "Oi!"}}],
        )
    )
    assert [(e.kind, e.phone) for e in events] == [
        ("text", GUEST),
        ("choice", HOST),
        ("contact", HOST),
        ("media", GUEST),
        ("echo", GUEST),
    ]
    assert events[1].choice_id == "cad:x"
    assert events[2].contacts == ((GUEST, "Maria Silva"),)
    assert events[3].text == "um áudio"


def test_ignora_grupo_sem_telefone_e_status():
    payload = _payload(
        [
            {"from": GUEST, "id": "1", "type": "text", "group_id": "g1", "text": {"body": "Oi"}},
            {"from_user_id": "BR.123", "id": "2", "type": "text", "text": {"body": "Oi"}},
            {"from": GUEST, "id": "3", "type": "reaction", "reaction": {}},
        ]
    )
    payload["entry"][0]["changes"][0]["value"]["statuses"] = [{"id": "x", "status": "read"}]
    assert parse_webhook(payload) == []
