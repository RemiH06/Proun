"""Efectos de imagen del acabado (`finish`), aparte de los de `finish.py`.

Formas aceptadas, todas como claves de `finish`:
    "shift": 0.004 o {"amount": 0.004, "angle": 0}
        desfase por canal (aberración cromática): el rojo se mueve hacia
        `angle` y el azul al revés, el verde se queda.
    "tilt_shift": {"focus": 0.5, "band": 0.2, "blur": 0.008}
        franja horizontal nítida en `focus` (0 arriba, 1 abajo), de alto
        `band`, y desenfoque creciente fuera de ella: efecto de maqueta.
    "median": 5
        filtro focal de mediana de NxN (3, 5 o 7), como el de ArcGIS: aplana
        texturas sin borrar bordes. El 7 ya tarda ~3 s en 1080p; más grande
        no vale la espera.
    "edges": 0.6
        filtro focal de bordes: dibuja los contornos en oscuro encima.
    "dither": 2 o {"levels": 2, "color": false}
        tramado Floyd-Steinberg a `levels` grises, o a `levels` niveles por
        canal con `color`.
    "halftone": {"cell": 0.008, "angle": 45, "mode": "gray", "shape": "circle",
                 "ink": "#141210", "paper": "#f2efe8"}
        semitono de imprenta. En "gray" una sola tinta; en "cmyk" cuatro
        planchas, cada una con su ángulo de trama (c 15, m 75, y 0, k 45,
        más `angle`) y negro real. `shape` es la forma del punto: circle,
        square, diamond o line. Con celdas grandes se vuelve una cuadrícula
        de figuras que crecen con lo oscuro de la imagen.

Las medidas de distancia (`amount`, `blur`, `cell`) son fracción del lado
mayor de la imagen, no píxeles: así la vista previa achicada se ve igual
que el export. Todos conservan el alfa de lo que reciben.
"""

from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageFilter, ImageOps

from .. import colors
from ..errors import SpecError
from .recolor import separar

FORMAS = ("circle", "square", "diamond", "line")
_ANGULOS_CMYK = {"c": 15, "m": 75, "y": 0, "k": 45}
_TINTA, _PAPEL = "#141210", "#f2efe8"


def desfase(im: Image.Image, spec) -> Image.Image:
    spec = _objeto(spec, "shift", "amount", {"amount", "angle"})
    cantidad = numero(spec.get("amount", 0.004), "finish.shift.amount", 0, 0.05)
    angulo = math.radians(numero(spec.get("angle", 0), "finish.shift.angle", -360, 360))
    paso = cantidad * max(im.size)
    dx, dy = round(math.cos(angulo) * paso), round(math.sin(angulo) * paso)
    if not dx and not dy:
        return im
    r, g, b, a = im.convert("RGBA").split()
    return Image.merge("RGBA", (_mover(r, dx, dy), g, _mover(b, -dx, -dy), a))


def _mover(canal: Image.Image, dx: int, dy: int) -> Image.Image:
    """Mueve un canal sin dar la vuelta (`ImageChops.offset` la da y pegaría
    el borde opuesto): la franja que queda sin cubrir conserva el canal sin
    mover, así que en la orilla no hay aberración, pero tampoco basura."""
    salida = canal.copy()
    ancho, alto = canal.size
    caja = (max(0, -dx), max(0, -dy), min(ancho, ancho - dx), min(alto, alto - dy))
    if caja[0] < caja[2] and caja[1] < caja[3]:
        salida.paste(canal.crop(caja), (max(0, dx), max(0, dy)))
    return salida


def tilt_shift(im: Image.Image, spec) -> Image.Image:
    spec = _objeto(spec, "tilt_shift", "blur", {"focus", "band", "blur"})
    foco = numero(spec.get("focus", 0.5), "finish.tilt_shift.focus", 0, 1)
    franja = numero(spec.get("band", 0.2), "finish.tilt_shift.band", 0, 1)
    radio = numero(spec.get("blur", 0.008), "finish.tilt_shift.blur", 0, 0.03) * max(im.size)
    if radio < 0.5:
        return im
    ancho, alto = im.size
    # La nitidez se pierde en lineal a lo largo de un cuarto del alto a
    # partir del borde de la franja.
    columna = Image.new("L", (1, alto))
    columna.putdata([
        round(255 * min(1.0, max(0.0, abs(y / max(1, alto - 1) - foco) - franja / 2) / 0.25))
        for y in range(alto)
    ])
    mascara = columna.resize(im.size, Image.Resampling.NEAREST)
    return Image.composite(im.filter(ImageFilter.GaussianBlur(radio)), im, mascara)


def mediana(im: Image.Image, spec) -> Image.Image:
    lado = spec
    if isinstance(lado, bool) or not isinstance(lado, int) or lado not in (3, 5, 7):
        raise SpecError(f"finish.median debe ser 3, 5 o 7, llegó {spec!r}")
    return _con_alfa(im, im.convert("RGB").filter(ImageFilter.MedianFilter(lado)))


def bordes(im: Image.Image, spec) -> Image.Image:
    fuerza = numero(spec, "finish.edges", 0, 1)
    base = im.convert("RGB")
    # FIND_EDGES da bordes tenues: se amplifican y se invierten para que
    # queden como trazo oscuro, y se multiplican sobre la imagen.
    trazo = ImageOps.grayscale(base).filter(ImageFilter.FIND_EDGES)
    trazo = trazo.point([max(0, 255 - v * 4) for v in range(256)])
    return _con_alfa(im, Image.blend(base, ImageChops.multiply(base, trazo.convert("RGB")), fuerza))


def tramado(im: Image.Image, spec) -> Image.Image:
    spec = _objeto(spec, "dither", "levels", {"levels", "color"})
    color = spec.get("color", False)
    if not isinstance(color, bool):
        raise SpecError(f"finish.dither.color debe ser true o false, llegó {color!r}")
    # En color son niveles por canal: 6 al cubo ya son 216 de los 256
    # lugares de una paleta.
    tope = 6 if color else 16
    niveles = spec.get("levels", 2)
    if isinstance(niveles, bool) or not isinstance(niveles, int) or not 2 <= niveles <= tope:
        raise SpecError(f"finish.dither.levels debe ser un entero entre 2 y {tope}, llegó {niveles!r}")
    pasos = [round(i * 255 / (niveles - 1)) for i in range(niveles)]
    tonos = [(r, g, b) for r in pasos for g in pasos for b in pasos] if color else [(v, v, v) for v in pasos]
    paleta = Image.new("P", (1, 1))
    paleta.putpalette([c for tono in tonos for c in tono])
    salida = im.convert("RGB").quantize(palette=paleta, dither=Image.Dither.FLOYDSTEINBERG)
    return _con_alfa(im, salida.convert("RGB"))


def semitono(im: Image.Image, spec) -> Image.Image:
    spec = _objeto(spec, "halftone", "cell", {"cell", "angle", "mode", "shape", "ink", "paper"})
    celda = max(3, round(numero(spec.get("cell", 0.008), "finish.halftone.cell", 0.002, 0.1)
                         * max(im.size)))
    modo = spec.get("mode", "gray")
    if modo not in ("gray", "cmyk"):
        raise SpecError(f'finish.halftone.mode debe ser "gray" o "cmyk", llegó {modo!r}')
    forma = spec.get("shape", "circle")
    if forma not in FORMAS:
        raise SpecError(f"finish.halftone.shape debe ser una de {FORMAS}, llegó {forma!r}")
    base = im.convert("RGB")
    umbral = _umbral(celda, forma)

    if modo == "gray":
        angulo = numero(spec.get("angle", 45), "finish.halftone.angle", -360, 360)
        tinta = colors.parse(spec.get("ink", _TINTA))
        papel = colors.parse(spec.get("paper", _PAPEL))
        puntos = _puntos(ImageOps.invert(ImageOps.grayscale(base)), umbral, angulo, celda)
        return _con_alfa(im, ImageOps.colorize(puntos, black=papel, white=tinta))

    if "ink" in spec or "paper" in spec:
        raise SpecError('finish.halftone en "cmyk" imprime con sus cuatro tintas: sin ink ni paper')
    giro = numero(spec.get("angle", 0), "finish.halftone.angle", -360, 360)
    planchas = {nombre: _puntos(p.convert("L"), umbral, _ANGULOS_CMYK[nombre] + giro, celda)
                for nombre, p in separar(base).items()}
    # Con puntos binarios, la vuelta de `recolor._cmyk` se simplifica: un
    # canal queda en blanco solo si no le cae ni su tinta ni negro.
    canales = (ImageOps.invert(ImageChops.lighter(planchas[t], planchas["k"])) for t in "cmy")
    return _con_alfa(im, Image.merge("RGB", tuple(canales)))


def _umbral(celda: int, forma: str) -> Image.Image:
    """Una celda de la trama: cada píxel lleva el umbral de tinta a partir
    del cual se pinta. Se ordenan por la distancia al centro según `forma`,
    así el punto crece desde el centro y el área tintada es proporcional a
    la tinta (una tinta de 50% pinta la mitad de la celda)."""
    def distancia(i, j):
        dx, dy = (i + 0.5) / celda * 2 - 1, (j + 0.5) / celda * 2 - 1
        if forma == "square":
            return max(abs(dx), abs(dy))
        if forma == "diamond":
            return abs(dx) + abs(dy)
        if forma == "line":
            return abs(dy)
        return math.hypot(dx, dy)

    lugares = sorted(((distancia(i, j), j * celda + i) for j in range(celda) for i in range(celda)))
    valores = [0] * (celda * celda)
    for puesto, (_, indice) in enumerate(lugares):
        valores[indice] = puesto * 255 // len(lugares)
    tile = Image.new("L", (celda, celda))
    tile.putdata(valores)
    return tile


def _puntos(tinta: Image.Image, umbral: Image.Image, angulo: float, celda: int) -> Image.Image:
    """Plancha binaria (255 = punto): tinta contra la trama girada."""
    ancho, alto = tinta.size
    lado = math.ceil(math.hypot(ancho, alto)) + celda
    trama = _embaldosar(umbral, lado).rotate(angulo, resample=Image.Resampling.NEAREST)
    izquierda, arriba = (lado - ancho) // 2, (lado - alto) // 2
    trama = trama.crop((izquierda, arriba, izquierda + ancho, arriba + alto))
    # Promediar la tinta en media celda da puntos redondos en vez de
    # deshilachados donde la imagen tiene detalle fino.
    tinta = tinta.filter(ImageFilter.BoxBlur(celda / 2))
    return ImageChops.subtract(tinta, trama).point([0] + [255] * 255)


def _embaldosar(tile: Image.Image, lado: int) -> Image.Image:
    """Repite `tile` hasta cubrir un cuadrado de `lado`, duplicando en cada
    paso: unas pocas copias en vez de una por celda."""
    lienzo = tile
    while lienzo.width < lado or lienzo.height < lado:
        doble = Image.new("L", (lienzo.width * 2, lienzo.height * 2))
        for x in (0, lienzo.width):
            for y in (0, lienzo.height):
                doble.paste(lienzo, (x, y))
        lienzo = doble
    return lienzo.crop((0, 0, lado, lado))


def _con_alfa(original: Image.Image, rgb: Image.Image) -> Image.Image:
    salida = rgb.convert("RGBA")
    salida.putalpha(original.getchannel("A") if original.mode == "RGBA" else 255)
    return salida


def _objeto(spec, nombre: str, corta: str, claves: set) -> dict:
    """Acepta el número suelto como atajo de `corta` o el objeto completo."""
    if isinstance(spec, (int, float)) and not isinstance(spec, bool):
        return {corta: spec}
    if not isinstance(spec, dict):
        raise SpecError(f"finish.{nombre} debe ser un número o un objeto, llegó {spec!r}")
    desconocidas = set(spec) - claves
    if desconocidas:
        raise SpecError(f"claves desconocidas en finish.{nombre}: {sorted(desconocidas)}")
    return spec


def numero(value, name, low, high) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise SpecError(f"{name} debe estar entre {low} y {high}, llegó {value!r}")
    return float(value)
