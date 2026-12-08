"""Resolución de las rutas que manda el frontend, dentro de la carpeta del
usuario que hizo la petición.

Cada usuario tiene su carpeta, `usuarios/<id>/`, con sus imágenes
(`imagenes/`) y sus wallpapers (`wallpapers/`). Toda ruta que llega del
cliente (carpeta a listar, `src` de una capa, fuente de un texto, carpeta
de salida, wallpaper a recolorear, miniatura) tiene que caer ahí adentro:
una ruta de otro usuario, o de cualquier otro lado del disco, es un 400.
Una ruta relativa (`"wallpapers"`) se ancla a esa carpeta, no al
directorio de trabajo del proceso. Al revés, toda ruta que sale hacia el
cliente va relativa a esa carpeta (`relativa`): el navegador no ve dónde
vive la app en el servidor (`/app/usuarios/<id>/...`) ni el id del usuario.

Quién es el usuario lo decide el middleware de `api/main.py` antes de
llegar a la ruta (`USUARIO`, ver `id_de_correo`): con Access, sale del
correo del token; sin Access (modo local), es `local`. El `ContextVar`
viaja solo al hilo donde corre cada ruta síncrona, así que nada más abajo
tiene que recibir al usuario como parámetro. Sin usuario no hay raíz: se
levanta error en vez de caer a una carpeta compartida.

La carpeta base es `usuarios/` en la raíz del proyecto, o la que diga
`PROUN_USUARIOS`.
"""

from __future__ import annotations

import hashlib
import os
from contextvars import ContextVar
from pathlib import Path

from proun.errors import SpecError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
USUARIO_LOCAL = "local"
USUARIO: ContextVar[str | None] = ContextVar("proun_usuario", default=None)


def id_de_correo(correo: str) -> str:
    """16 hex del SHA-256 del correo normalizado: el correo no queda en
    rutas ni en los JSON exportados, y el nombre de carpeta siempre es
    seguro. 64 bits sobran para una lista de Access de pocas cuentas."""
    return hashlib.sha256(correo.strip().lower().encode()).hexdigest()[:16]


def carpeta_de_usuarios() -> Path:
    """Se lee en cada llamada (no al importar) para que las pruebas la ajusten."""
    base = Path(os.environ.get("PROUN_USUARIOS") or PROJECT_ROOT / "usuarios").expanduser()
    return (base if base.is_absolute() else PROJECT_ROOT / base).resolve()


def raiz_del_usuario() -> Path:
    usuario = USUARIO.get()
    if not usuario:
        raise RuntimeError("petición sin usuario: no hay carpeta a la cual resolver rutas")
    raiz = carpeta_de_usuarios() / usuario
    for sub in ("imagenes", "wallpapers"):
        (raiz / sub).mkdir(parents=True, exist_ok=True)
    return raiz


def resolve_sources_path(path: str) -> str:
    raiz = raiz_del_usuario()
    ruta = Path(path).expanduser()
    ruta = ruta if ruta.is_absolute() else raiz / ruta
    # `resolve()` deshace `..` y enlaces simbólicos antes de comparar: si no,
    # "imagenes/../../otro/foto.png" o un enlace adentro se saldrían.
    if not ruta.resolve().is_relative_to(raiz):
        raise SpecError(f"la ruta está fuera de las carpetas permitidas: {path}")
    return str(ruta)


def relativa(ruta) -> str:
    """La ruta como la ve el usuario: relativa a su carpeta y con `/`, la
    misma forma que `resolve_sources_path` vuelve a anclar."""
    return Path(ruta).resolve().relative_to(raiz_del_usuario()).as_posix()


def sin_rutas_del_servidor(texto: str) -> str:
    """Quita de un mensaje de error el prefijo absoluto de la carpeta del
    usuario (queda la ruta relativa, como la conoce el cliente) y, por si
    acaso, el de la carpeta de usuarios. Los mensajes del motor citan la
    ruta ya resuelta, por ejemplo "no existe la imagen: /app/usuarios/..."."""
    base = carpeta_de_usuarios()
    usuario = USUARIO.get()
    prefijos = ([str(base / usuario) + os.sep] if usuario else []) + [str(base) + os.sep, str(base)]
    for prefijo in prefijos:
        texto = texto.replace(prefijo, "")
    return texto


class CuotaLlena(SpecError):
    """La carpeta del usuario no tiene lugar: 507 en vez de 400 (api/main.py)."""


def uso() -> tuple[int, int | None]:
    """Bytes que ocupa la carpeta del usuario y su tope (`PROUN_CUOTA_MB`,
    `None` sin cuota). No se usa el espacio libre del disco: dentro del WSL
    de Pixilate, `df` reporta el disco virtual entero, no lo que de verdad
    queda en C:."""
    raiz = raiz_del_usuario()
    usado = sum(f.stat().st_size for f in raiz.rglob("*") if f.is_file())
    cuota = os.environ.get("PROUN_CUOTA_MB")
    return usado, int(cuota) * 1024 * 1024 if cuota else None


def revisar_cuota(destino, extra: int = 0) -> None:
    """Rechaza escribir en `destino` si la carpeta del usuario, con `extra`
    bytes más, pasaría su cuota. Para un export no se sabe el tamaño antes
    de renderizar (`extra` 0): se frena cuando ya está por encima."""
    if not Path(destino).resolve().is_relative_to(raiz_del_usuario()):
        raise SpecError(f"la ruta está fuera de las carpetas permitidas: {destino}")
    usado, tope = uso()
    if tope is not None and usado + extra > tope:
        raise CuotaLlena(f"tu carpeta ya ocupa {usado // 1024 // 1024} de {tope // 1024 // 1024} MB: "
                         "borra imágenes o wallpapers viejos")
