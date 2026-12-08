"""Subida de imágenes a la carpeta del usuario (`usuarios/<id>/imagenes/`).

Una imagen por petición, con el archivo crudo en el cuerpo de un `PUT`
(sin multipart: no hace falta `python-multipart` en el servidor y el
navegador manda varios en paralelo con `fetch`). Lo que se guarda nunca es
el archivo que llegó: Pillow lo abre, lo endereza según su EXIF y lo vuelve
a codificar sin metadatos. Así no llegan al disco ni el GPS de una foto ni
nada que no sea de verdad una imagen, aunque su extensión diga otra cosa.
"""

from __future__ import annotations

import io
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from proun.geometry import MAX_PIXELES

from .paths import raiz_del_usuario, revisar_cuota, uso
from .routes_render import _slug

router = APIRouter()

MAX_BYTES = 25 * 1024 * 1024
# Formato de Pillow -> extensión con la que se guarda. GIF, TIFF, BMP y AVIF
# no entran: animaciones, capas o códecs que no hace falta abrirle al público.
FORMATOS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def recodificar(datos: bytes) -> tuple[bytes, str]:
    """Bytes ya limpios y su extensión. Levanta HTTPException 415 (no es
    una imagen permitida) o 413 (demasiados píxeles)."""
    try:
        imagen = Image.open(io.BytesIO(datos))
    except Image.DecompressionBombError:
        raise HTTPException(413, f"la imagen pasa de {MAX_PIXELES // 1_000_000} MP")
    except (UnidentifiedImageError, OSError):
        raise HTTPException(415, "el archivo no es una imagen JPEG, PNG o WebP")
    if imagen.format not in FORMATOS:
        raise HTTPException(415, f"formato {imagen.format} no permitido: solo JPEG, PNG o WebP")
    if getattr(imagen, "n_frames", 1) > 1:
        raise HTTPException(415, "las imágenes animadas no se aceptan")
    # Antes de `load()`: `open` solo leyó la cabecera, así que un archivo
    # chico que se descomprime a miles de millones de píxeles se frena aquí.
    ancho, alto = imagen.size
    if ancho * alto > MAX_PIXELES:
        raise HTTPException(413, f"la imagen pasa de {MAX_PIXELES // 1_000_000} MP ({ancho}x{alto})")
    formato = imagen.format
    try:
        # Sin esto, al tirar el EXIF una foto vertical de celular queda acostada.
        imagen = ImageOps.exif_transpose(imagen)
    except (OSError, SyntaxError, ValueError):
        raise HTTPException(415, "la imagen está dañada")
    if formato == "JPEG" and imagen.mode not in ("RGB", "L", "CMYK"):
        imagen = imagen.convert("RGB")
    salida = io.BytesIO()
    # Sin `exif` ni `pnginfo`: Pillow solo escribe metadatos si se los pasan.
    # El perfil ICC sí se conserva, es color, no datos personales.
    opciones = {"icc_profile": imagen.info.get("icc_profile")}
    if formato == "JPEG":
        opciones["quality"] = 95
    elif formato == "WEBP":
        opciones["lossless"] = imagen.info.get("lossless", False)
        opciones["quality"] = 95
    imagen.save(salida, format=formato, **opciones)
    return salida.getvalue(), FORMATOS[formato]


def _guardar(carpeta: Path, base: str, extension: str, datos: bytes) -> Path:
    """`xb` crea el archivo solo si no existe: dos subidas con el mismo
    nombre al mismo tiempo no se pisan, la segunda toma el siguiente sufijo."""
    carpeta.mkdir(parents=True, exist_ok=True)
    for n in range(1, 1000):
        destino = carpeta / f"{base if n == 1 else f'{base}_{n}'}{extension}"
        try:
            archivo = open(destino, "xb")
        except FileExistsError:
            continue
        # Ya es nuestro: si la escritura falla, no queda un archivo a medias.
        try:
            with archivo:
                archivo.write(datos)
        except BaseException:
            destino.unlink(missing_ok=True)
            raise
        return destino
    raise HTTPException(409, f"ya hay demasiadas imágenes llamadas {base}")


@router.put("/imagenes", status_code=201)
async def subir(request: Request, nombre: str = Query(..., max_length=255),
                album: str = Query("", max_length=60)) -> dict:
    largo = request.headers.get("content-length", "")
    if largo.isdigit() and int(largo) > MAX_BYTES:
        raise HTTPException(413, f"el archivo pasa de {MAX_BYTES // 1024 // 1024} MB")
    # Se lee por trozos con el tope en mano: un cuerpo sin Content-Length
    # (por chunks) no puede llenar la memoria.
    datos = bytearray()
    async for trozo in request.stream():
        datos += trozo
        if len(datos) > MAX_BYTES:
            raise HTTPException(413, f"el archivo pasa de {MAX_BYTES // 1024 // 1024} MB")
    if not datos:
        raise HTTPException(400, "el archivo llegó vacío")

    # Decodificar y codificar es CPU: fuera del bucle de eventos. El hilo
    # recibe una copia del contexto, así que sabe de qué usuario es.
    limpios, extension = await run_in_threadpool(recodificar, bytes(datos))
    carpeta = raiz_del_usuario() / "imagenes"
    if album:
        if not (album := _slug(album)):
            raise HTTPException(400, "el nombre del álbum no tiene letras ni números")
        carpeta /= album
    base = _slug(Path(nombre).stem) or "imagen"
    revisar_cuota(carpeta, len(limpios))
    destino = await run_in_threadpool(_guardar, carpeta, base, extension, limpios)
    return {"path": str(destino), "name": destino.name, "bytes": len(limpios)}


@router.get("/cuota")
def cuota() -> dict:
    usado, tope = uso()
    return {"usado": usado, "tope": tope}
