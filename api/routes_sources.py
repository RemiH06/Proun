"""Rutas para explorar carpetas de imágenes: listado y miniaturas."""

from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi import APIRouter, Query
from fastapi.responses import Response

from proun import loading

from proun.errors import SpecError

from .paths import relativa, resolve_sources_path
from .schemas import SourceListResponse

router = APIRouter()


@router.get("/sources/used")
def used_sources() -> dict:
    return {"paths": usadas_en(Path(resolve_sources_path("wallpapers")))}


def usadas_en(carpeta: Path) -> list[str]:
    """Imágenes (`src` de cada capa) que aparecen en los JSON que el GUI dejó
    junto a sus wallpapers, en la misma forma relativa que da `/sources`. Un
    JSON roto no tira el listado entero: se salta. Un `src` relativo se lee
    desde la carpeta del JSON, como lo hace la CLI; los absolutos son de
    antes de que la API dejara de darlos. Lo que cae fuera de la carpeta del
    usuario no cuenta."""
    if not carpeta.is_dir():
        return []
    usadas: set[str] = set()
    for archivo in carpeta.rglob("*.json"):
        try:
            spec = json.loads(archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        capas = spec.get("sources", []) if isinstance(spec, dict) else []
        for capa in capas if isinstance(capas, list) else []:
            src = capa.get("src") if isinstance(capa, dict) else None
            if isinstance(src, str):
                try:
                    usadas.add(relativa(resolve_sources_path(str(archivo.parent / src))))
                except SpecError:
                    continue
    return sorted(usadas)


@router.get("/sources", response_model=SourceListResponse)
def list_sources(path: str = Query(...)) -> dict:
    resuelta = resolve_sources_path(path)
    encontradas = loading.expand([resuelta])
    return {
        # Relativas a la carpeta del usuario: el cliente las manda de vuelta
        # tal cual (capas, miniaturas, borrar) y `resolve_sources_path` las
        # ancla de nuevo.
        "path": relativa(resuelta),
        "count": len(encontradas),
        "images": [{"path": relativa(p), "name": p.name} for p in encontradas],
    }


@router.get("/sources/thumbnail")
def thumbnail(path: str = Query(...), size: int = Query(160, ge=16, le=512)) -> Response:
    imagen = loading.thumbnail(resolve_sources_path(path), size)
    buffer = io.BytesIO()
    imagen.save(buffer, format="PNG")
    return Response(content=buffer.getvalue(), media_type="image/png")
