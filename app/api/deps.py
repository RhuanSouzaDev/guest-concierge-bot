"""Dependências injetadas nas rotas (Depends). Os objetos são criados uma vez em main.py."""

from fastapi import Request

from app.core.config import Settings
from app.services.guest_support import GuestSupport


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_support(request: Request) -> GuestSupport:
    return request.app.state.support
