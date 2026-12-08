"""Rutas para volver a colorear un wallpaper YA exportado, sin reconstruirlo
desde sus capas originales: reusan `recolorear.recolorear` tal cual, la
misma función que usa el script de línea de comandos. También pueden
rotar/voltear y encajar en otra resolución antes de recolorear (comparten
`_preparar`), y `/recolor/export-all` genera de una todas las variantes
(todos los colormaps más el negativo), guardándolas junto al original.
"""

from __future__ import annotations

import io
import random
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import Response
from PIL import Image

import recolorear
from proun import loading
from proun.errors import SpecError
from proun.ops import finish as finish_op
from proun.ops import resize as resize_op
from proun.ops import rotate
from proun.ops.recolor import COLORMAPS

from .paths import relativa, resolve_sources_path, revisar_cuota
from .routes_render import _slug, dimensiones
from .schemas import RecolorAllRequest, RecolorGeometry, RecolorRequest

router = APIRouter()

# Lado mayor de la vista previa de esta pestaña. Más grande que la del
# editor (480) porque aquí la imagen ocupa casi todo el panel, pero un 4K
# ya no se repinta entero en cada ajuste. Lo que trabaja por píxel
# (mediana, bordes, tramado, `smooth` del k-means) se ve más grueso en la
# vista previa que en el export; lo que se mide en fracción del lado mayor
# (semitono, desfase, tilt-shift) se ve igual.
VISTA_PREVIA_LADO = 1024

# Nombre de cada efecto en el sufijo del archivo; el resto del acabado
# (viñeta, grano...) cuenta junto como "acabado".
_EFECTOS = {"shift": "desfase", "tilt_shift": "tiltshift", "median": "mediana",
            "kuwahara": "kuwahara", "kernel": "convolucion", "edges": "bordes",
            "dither": "tramado", "halftone": "semitono", "ascii": "ascii"}


def _flip_mode(flip_h: bool, flip_v: bool) -> str:
    if flip_h and flip_v:
        return "both"
    if flip_h:
        return "horizontal"
    if flip_v:
        return "vertical"
    return "none"


def _preparar(body: RecolorGeometry, ruta: str) -> Image.Image:
    """Carga la imagen y le aplica rotar/voltear y encajar en otra
    resolución, si se pidió: lo comparten preview, export y export-all."""
    if body.angle not in rotate.QUARTERS:
        raise SpecError(f"angle debe ser uno de {rotate.QUARTERS}, llegó {body.angle!r}")
    imagen = loading.load(ruta)
    if body.angle or body.flip_h or body.flip_v:
        imagen = rotate.apply(imagen, body.angle, _flip_mode(body.flip_h, body.flip_v))
    if body.resolution:
        ancho, alto = dimensiones(body.resolution)
        imagen = resize_op.apply(imagen, {"size": [ancho, alto], "mode": "fill"}, (ancho, alto))
    return imagen


def _acabar(body: RecolorGeometry, imagen: Image.Image) -> Image.Image:
    """Aplica `finish` después de recolorear. Semilla fija: el grano tiene
    que salir igual en la vista previa y en el export."""
    return finish_op.apply(imagen, recolorear._SIN_USAR, body.finish, random.Random(0))


def _sufijo_acabado(body: RecolorGeometry) -> str:
    if not body.finish:
        return ""
    nombres = sorted({_EFECTOS.get(clave, "acabado") for clave in body.finish})
    return "_" + "_".join(nombres)


def _repintar(body: RecolorRequest, lado_mayor: int | None = None) -> Image.Image:
    ruta = resolve_sources_path(body.path)
    imagen = _preparar(body, ruta)
    if lado_mayor:
        imagen.thumbnail((lado_mayor, lado_mayor), Image.Resampling.LANCZOS)
    return _acabar(body, recolorear.recolorear(
        imagen, mode=body.mode, name=body.name, stops=body.stops,
        colors=body.colors, smooth=body.smooth, channels=body.channels))


@router.post("/recolor/preview")
def preview(body: RecolorRequest) -> Response:
    imagen = _repintar(body, VISTA_PREVIA_LADO)
    buffer = io.BytesIO()
    # Compresión mínima: es una imagen que se tira en el siguiente ajuste, y
    # el nivel por defecto se llevaba casi un segundo en 1080p.
    imagen.convert("RGB").save(buffer, format="PNG", compress_level=1)
    return Response(content=buffer.getvalue(), media_type="image/png")


@router.post("/recolor/export")
def export(body: RecolorRequest) -> Response:
    imagen = _repintar(body)
    origen = Path(resolve_sources_path(body.path))
    revisar_cuota(origen)
    # Saneado: en duotone/tint/screen/hue el sufijo lleva `name` tal cual
    # llegó, y no debe poder elegir un nombre arbitrario en la carpeta.
    sufijo = _slug(recolorear.sufijo(body.mode, body.name, body.stops, body.colors)
                   + _sufijo_acabado(body))
    destino = origen.with_stem(f"{origen.stem}_{sufijo}")
    imagen.convert("RGB").save(destino)
    return Response(
        content=destino.read_bytes(),
        media_type="image/png",
        headers={"X-Export-Path": relativa(destino)},
    )


@router.post("/recolor/export-all")
def export_all(body: RecolorAllRequest) -> dict:
    """Genera los colormaps con nombre más el negativo y los guarda todos
    junto al original, en su misma carpeta: para tener listas todas las
    variantes de un wallpaper sin exportarlas una por una."""
    ruta = resolve_sources_path(body.path)
    revisar_cuota(ruta)
    imagen = _preparar(body, ruta)
    origen = Path(ruta)

    guardadas = []
    extra = _sufijo_acabado(body)
    variantes = [(nombre, {"mode": "colormap", "name": nombre}) for nombre in COLORMAPS]
    variantes.append(("invertido", {"mode": "invert"}))
    for sufijo, ajustes in variantes:
        salida = _acabar(body, recolorear.recolorear(imagen, **ajustes))
        destino = origen.with_stem(f"{origen.stem}_{sufijo}{extra}")
        salida.convert("RGB").save(destino)
        guardadas.append(relativa(destino))

    return {"folder": relativa(origen.parent), "paths": guardadas}
