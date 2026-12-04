"""Carrega as informações das casas a partir dos arquivos Markdown em data/houses/."""

from pathlib import Path

from app.core.exceptions import HouseNotFound
from app.domain.models import House


def load_house(houses_dir: Path, house_id: str) -> House:
    path = houses_dir / f"{house_id}.md"
    if not path.is_file():
        raise HouseNotFound(f"Casa '{house_id}' não encontrada em {houses_dir}.")
    return House(id=house_id, content=path.read_text(encoding="utf-8"))


def list_houses(houses_dir: Path) -> list[House]:
    """Todas as casas, em ordem de arquivo. A posição na lista é o número usado nos comandos."""
    return [load_house(houses_dir, p.stem) for p in sorted(houses_dir.glob("*.md"))]
