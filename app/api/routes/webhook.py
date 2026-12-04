"""Webhook do WhatsApp.

GET  /webhook  -> verificação da Meta (hub.mode, hub.verify_token, hub.challenge).
POST /webhook  -> valida assinatura, converte o payload e agenda o atendimento em background.
Responde 200 rápido: a Meta reenvia a mensagem se a resposta demorar.
"""
