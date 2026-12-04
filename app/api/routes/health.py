"""GET /health -> usado pela hospedagem para saber se o app está no ar."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
