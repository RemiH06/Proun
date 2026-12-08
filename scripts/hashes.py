"""Pone (o renueva) los `--hash` de un requirements con versiones fijas,
para instalarlo con `pip install --require-hashes`. Cada versión lleva los
sha256 de todos los archivos que PyPI publica para ella, así el mismo
archivo sirve en Linux (la imagen), Windows y macOS. Corre desde la raíz:

    python -m scripts.hashes requirements-servidor.txt

Para cambiar una versión: edita la línea `paquete==versión` (los hashes
viejos de esa línea se tiran solos) y vuelve a correrlo.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from collections.abc import Callable


def hashes_de_pypi(nombre: str, version: str) -> list[str]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{nombre}/{version}/json", timeout=30) as r:
        datos = json.load(r)
    return [u["digests"]["sha256"] for u in datos["urls"]]


def con_hashes(texto: str, consultar: Callable[[str, str], list[str]]) -> str:
    """El mismo requirements con los hashes que diga `consultar` para cada
    `nombre==versión`. Comentarios y líneas vacías se quedan; los hashes que
    ya hubiera se reemplazan."""
    salida = []
    for linea in texto.splitlines():
        limpia = linea.strip().removesuffix("\\").strip()
        if limpia.startswith("--hash="):
            continue
        if not limpia or limpia.startswith("#"):
            salida.append(linea)
            continue
        if limpia.count("==") != 1 or any(c in limpia for c in ";[ "):
            raise ValueError(f"solo se admiten líneas paquete==versión, llegó {limpia!r}")
        nombre, version = limpia.split("==")
        hashes = sorted(set(consultar(nombre, version)))
        if not hashes:
            raise ValueError(f"{nombre}=={version} no tiene archivos publicados")
        salida.append(f"{limpia} \\")
        salida += [f"    --hash=sha256:{h}" + (" \\" if i < len(hashes) - 1 else "")
                   for i, h in enumerate(hashes)]
    return "\n".join(salida) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="hashes", description=__doc__.splitlines()[0])
    p.add_argument("archivo", help="requirements con todas las versiones fijas (==)")
    args = p.parse_args(argv)
    with open(args.archivo, encoding="utf-8") as f:
        texto = f.read()
    nuevo = con_hashes(texto, hashes_de_pypi)
    with open(args.archivo, "w", encoding="utf-8", newline="\n") as f:
        f.write(nuevo)
    print(f"hashes al día en {args.archivo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
