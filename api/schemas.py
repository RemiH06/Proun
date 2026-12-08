"""Formas de request/response de la API.

Traducen HTTP a los dicts que ya acepta `proun.spec.build`; no revalidan nada
que el motor ya valide, eso lo sigue haciendo `spec.build` y sus mensajes de
error en español llegan tal cual al cliente (ver `main.py`).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LayerSpec(BaseModel):
    """Una capa (imagen, figura o texto) con sus propios ajustes.

    Exactamente una de `src`/`shape`/`text` identifica el tipo de capa,
    igual que en el motor (`proun.spec._sources` lo valida). El resto de
    las claves opcionales son las mismas que ya acepta una capa del motor
    (`proun.spec.LAYER_KEYS`); se mandan tal cual, sin reinterpretarlas acá.
    """

    src: str | None = None
    shape: str | dict | None = None
    outline: dict | None = None
    text: str | dict | None = None
    crop: dict | None = None
    resize: dict | None = None
    stain: dict | None = None
    finish: dict | None = None
    rotate: dict | None = None
    opacity: float | None = None
    blend: str | None = None
    color: str | None = None
    # Recoloreado propio de la capa, en vez del modo global del lote. El
    # editor lo usa para pintar cada cara de una figura iso con su color.
    recolor: dict | None = None
    repeat: dict | None = None
    mosaic: dict | None = None
    position: list[float] | None = None
    z: float | None = None


class PreviewRequest(BaseModel):
    # Tope: cada capa preparada se queda en memoria (y en la caché de
    # geometría), así que miles de capas tumbaban el contenedor.
    layers: list[LayerSpec] = Field(max_length=64)
    layout_mode: str = "scatter"
    color: str = "#3ba7ff"
    recolor_mode: str = "duotone"
    seed: int = 100_000
    background: dict | str | None = None
    finish: dict | None = None
    # Dimensiones del canvas (mismo aspecto que va a exportarse). La vista
    # previa reusa este valor, solo que achicado, para que el encuadre real
    # se vea desde el primer momento: ver
    # `routes_render._resolucion_de_vista_previa`.
    resolution: str = "1920x1080"


class ExportRequest(PreviewRequest):
    format: str = "png"
    output: str = "wallpapers"
    # Nombre del wallpaper: si viene vacío, api/routes_render.py arma uno
    # tipo wp_<color>_<semilla>. Da nombre a su carpeta y a sus archivos
    # (imagen, spec, recoloreados) dentro de wallpapers/<resolución>/.
    name: str | None = None


class SourceImage(BaseModel):
    path: str
    name: str


class SourceListResponse(BaseModel):
    path: str
    count: int
    images: list[SourceImage]


class RecolorGeometry(BaseModel):
    """Ajustes de geometría opcionales antes de recolorear: rotar/voltear
    (múltiplos de 90, como en una capa del editor) y encajar en otra
    resolución (recorta el sobrante, no deforma). Los comparten preview,
    export y export-all."""

    angle: int = 0
    flip_h: bool = False
    flip_v: bool = False
    resolution: str | None = None
    # Acabado (`proun.ops.finish`, efectos incluidos) aplicado después de
    # recolorear, igual que en el editor.
    finish: dict | None = None


class RecolorRequest(RecolorGeometry):
    """Repinta un wallpaper YA exportado (`path`) con un colormap o como
    negativo (`mode`), sin reconstruirlo desde sus capas: ver
    `recolorear.py`."""

    path: str
    mode: str = "colormap"
    # En "colormap" falta = inferno; en "kmeans" falta = cada clase con su
    # color medio, con nombre = clases pintadas con ese degradado.
    name: str | None = None
    stops: list[str] | None = None
    # Solo "kmeans": cuántas clases y el tamaño del filtro de mayoría.
    colors: int | None = None
    smooth: int | None = None
    # Solo "channels": {"c": [ganancia, desplazamiento], ...} o r/g/b.
    channels: dict | None = None


class RecolorAllRequest(RecolorGeometry):
    """Genera todas las variantes (los colormaps con nombre más el
    negativo) de un wallpaper YA exportado y las guarda junto al
    original, en su misma carpeta."""

    path: str
