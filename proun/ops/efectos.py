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
    "kuwahara": 0.004 o {"radius": 0.004}
        filtro de Kuwahara: cada píxel toma el color medio del cuadrante
        (de los cuatro que lo tienen en una esquina) con menos varianza.
        Aplana texturas en manchas y deja los bordes nítidos: se ve pintado.
    "kernel": "sharpen" o {"name": "sharpen", "amount": 1} o
              {"matrix": [9 o 25 números], "scale": 1, "offset": 0}
        convolución de 3x3 o 5x5 por canal, con una matriz con nombre
        (`KERNELS`) o propia. `scale` divide (por defecto, la suma de la
        matriz, o 1 si suma 0) y `offset` se suma después. `amount` mezcla
        con la imagen de entrada. Va en píxeles, como `median` y `edges`.
    "dither": 2 o {"levels": 2, "color": false, "mode": "floyd"}
        tramado a `levels` grises, o a `levels` niveles por canal con
        `color`. `mode` "floyd" difunde el error (Floyd-Steinberg, grano
        orgánico); "bayer" compara contra una matriz de 8x8 repetida
        (trama ordenada, la cuadrícula de las consolas viejas).
    "ascii": {"cell": 0.01, "chars": " .:-=+*#%@", "color": false,
              "ink": "#141210", "paper": "#f2efe8"}
        la imagen como texto: una letra por celda, más densa donde hay más
        tinta. Con papel claro la tinta es lo oscuro; con papel oscuro, lo
        claro. Con `color` cada letra toma el color medio de su celda.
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

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageMath, ImageOps

from .. import colors
from ..errors import SpecError
from .recolor import separar
from .text import DEFAULT_FONTS

FORMAS = ("circle", "square", "diamond", "line")
_ANGULOS_CMYK = {"c": 15, "m": 75, "y": 0, "k": 45}
_TINTA, _PAPEL = "#141210", "#f2efe8"
_CARACTERES = " .:-=+*#%@"
TRAMADOS = ("floyd", "bayer")
KERNELS = {
    "sharpen": (0, -1, 0, -1, 5, -1, 0, -1, 0),
    "emboss": (-2, -1, 0, -1, 1, 1, 0, 1, 2),
    "outline": (-1, -1, -1, -1, 8, -1, -1, -1, -1),
}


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
    # Con el borde repetido afuera, la orilla también se filtra (Pillow la
    # deja tal cual), como pide el contrato.
    trazo = ImageOps.grayscale(_con_orilla(base, 1)).filter(ImageFilter.FIND_EDGES)
    trazo = trazo.crop((1, 1, 1 + base.width, 1 + base.height))
    trazo = trazo.point([max(0, 255 - v * 4) for v in range(256)])
    return _con_alfa(im, Image.blend(base, ImageChops.multiply(base, trazo.convert("RGB")), fuerza))


def kuwahara(im: Image.Image, spec) -> Image.Image:
    spec = _objeto(spec, "kuwahara", "radius", {"radius"})
    fraccion = numero(spec.get("radius", 0.004), "finish.kuwahara.radius", 0.001, 0.02)
    # Radio par: cada cuadrante es una ventana de (radio + 1) de lado con el
    # píxel en una esquina, y su centro cae a medio radio, en un píxel entero.
    medio = max(1, round(fraccion * max(im.size) / 2))
    base = im.convert("RGB")
    gris = ImageOps.grayscale(base)
    # La varianza de cada ventana es E[g^2] - E[g]^2. Pillow solo promedia
    # en 8 bits, así que g^2 va partido en byte alto y bajo: el error que
    # queda (unas decenas de niveles^2) no cambia cuál cuadrante gana donde
    # importa, en los bordes.
    alto = gris.point([v * v // 256 for v in range(256)])
    bajo = gris.point([v * v % 256 for v in range(256)])
    caja = ImageFilter.BoxBlur(medio)
    momentos = Image.merge("RGB", (gris, alto, bajo)).filter(caja)
    colores = base.filter(caja)

    mejor_varianza = mejor_color = None
    for dx in (-medio, medio):
        for dy in (-medio, medio):
            media, cuadrado_alto, cuadrado_bajo = _mover(momentos, dx, dy).split()
            varianza = ImageMath.lambda_eval(
                lambda a: a["h"] * 256.0 + a["l"] - a["m"] * a["m"],
                h=cuadrado_alto.convert("F"), l=cuadrado_bajo.convert("F"), m=media.convert("F"))
            color = _mover(colores, dx, dy)
            if mejor_varianza is None:
                mejor_varianza, mejor_color = varianza, color
                continue
            gana = ImageMath.lambda_eval(lambda a: (a["v"] < a["w"]) * 255, v=varianza, w=mejor_varianza)
            mejor_color = Image.composite(color, mejor_color, gana.convert("L"))
            mejor_varianza = ImageMath.lambda_eval(lambda a: a["min"](a["v"], a["w"]), v=varianza,
                                                   w=mejor_varianza)
    return _con_alfa(im, mejor_color)


def kernel(im: Image.Image, spec) -> Image.Image:
    if isinstance(spec, str):
        spec = {"name": spec}
    if not isinstance(spec, dict):
        raise SpecError(f"finish.kernel debe ser un nombre o un objeto, llegó {spec!r}")
    desconocidas = set(spec) - {"name", "matrix", "scale", "offset", "amount"}
    if desconocidas:
        raise SpecError(f"claves desconocidas en finish.kernel: {sorted(desconocidas)}")
    if "name" in spec and "matrix" in spec:
        raise SpecError("finish.kernel lleva name o matrix, no los dos")
    if "matrix" in spec:
        matriz = spec["matrix"]
        if not isinstance(matriz, list) or len(matriz) not in (9, 25):
            raise SpecError(f"finish.kernel.matrix debe ser una lista de 9 o 25 números, llegó {matriz!r}")
        matriz = [numero(v, "finish.kernel.matrix", -1000, 1000) for v in matriz]
    else:
        nombre = spec.get("name", "sharpen")
        if nombre not in KERNELS:
            raise SpecError(f"finish.kernel.name debe ser uno de {sorted(KERNELS)}, llegó {nombre!r}")
        matriz = list(KERNELS[nombre])
    escala = numero(spec["scale"], "finish.kernel.scale", 0.001, 10000) if "scale" in spec else (sum(matriz) or 1)
    desplazamiento = numero(spec.get("offset", 0), "finish.kernel.offset", -255, 255)
    cantidad = numero(spec.get("amount", 1), "finish.kernel.amount", 0, 1)
    lado = 3 if len(matriz) == 9 else 5
    base = im.convert("RGB")
    # Pillow deja sin filtrar la orilla que la matriz no alcanza a cubrir;
    # con el borde repetido afuera, la orilla se filtra como el resto.
    margen = lado // 2
    filtrada = (_con_orilla(base, margen)
                .filter(ImageFilter.Kernel((lado, lado), matriz, escala, desplazamiento))
                .crop((margen, margen, margen + base.width, margen + base.height)))
    return _con_alfa(im, Image.blend(base, filtrada, cantidad))


def _con_orilla(im: Image.Image, margen: int) -> Image.Image:
    """`im` con `margen` píxeles más por lado, repitiendo la fila o columna
    del borde (las esquinas repiten el píxel de la esquina)."""
    ancho, alto = im.size
    lienzo = Image.new(im.mode, (ancho + 2 * margen, alto + 2 * margen))
    lienzo.paste(im, (margen, margen))
    for caja, destino, tamano in (
        ((0, 0, ancho, 1), (margen, 0), (ancho, margen)),
        ((0, alto - 1, ancho, alto), (margen, margen + alto), (ancho, margen)),
        ((0, 0, 1, alto), (0, margen), (margen, alto)),
        ((ancho - 1, 0, ancho, alto), (margen + ancho, margen), (margen, alto)),
        ((0, 0, 1, 1), (0, 0), (margen, margen)),
        ((ancho - 1, 0, ancho, 1), (margen + ancho, 0), (margen, margen)),
        ((0, alto - 1, 1, alto), (0, margen + alto), (margen, margen)),
        ((ancho - 1, alto - 1, ancho, alto), (margen + ancho, margen + alto), (margen, margen)),
    ):
        lienzo.paste(im.crop(caja).resize(tamano, Image.Resampling.NEAREST), destino)
    return lienzo


def tramado(im: Image.Image, spec) -> Image.Image:
    spec = _objeto(spec, "dither", "levels", {"levels", "color", "mode"})
    modo = spec.get("mode", "floyd")
    if modo not in TRAMADOS:
        raise SpecError(f"finish.dither.mode debe ser uno de {TRAMADOS}, llegó {modo!r}")
    color = spec.get("color", False)
    if not isinstance(color, bool):
        raise SpecError(f"finish.dither.color debe ser true o false, llegó {color!r}")
    # En color son niveles por canal: 6 al cubo ya son 216 de los 256
    # lugares de una paleta.
    tope = 6 if color else 16
    niveles = spec.get("levels", 2)
    if isinstance(niveles, bool) or not isinstance(niveles, int) or not 2 <= niveles <= tope:
        raise SpecError(f"finish.dither.levels debe ser un entero entre 2 y {tope}, llegó {niveles!r}")
    if modo == "bayer":
        return _con_alfa(im, _bayer(im.convert("RGB") if color else ImageOps.grayscale(im), niveles)
                         .convert("RGB"))
    pasos = [round(i * 255 / (niveles - 1)) for i in range(niveles)]
    tonos = [(r, g, b) for r in pasos for g in pasos for b in pasos] if color else [(v, v, v) for v in pasos]
    paleta = Image.new("P", (1, 1))
    paleta.putpalette([c for tono in tonos for c in tono])
    salida = im.convert("RGB").quantize(palette=paleta, dither=Image.Dither.FLOYDSTEINBERG)
    return _con_alfa(im, salida.convert("RGB"))


def _matriz_bayer(lado: int = 8) -> list[list[int]]:
    """Matriz de Bayer de `lado` x `lado` (potencia de 2), armada por
    duplicación: cada paso reparte los umbrales para que vecinos cercanos
    caigan lejos en el orden."""
    matriz = [[0]]
    while len(matriz) < lado:
        matriz = ([[4 * v for v in fila] + [4 * v + 2 for v in fila] for fila in matriz]
                  + [[4 * v + 3 for v in fila] + [4 * v + 1 for v in fila] for fila in matriz])
    return matriz


def _bayer(im: Image.Image, niveles: int) -> Image.Image:
    """Tramado ordenado por canal: cada píxel sube al siguiente nivel si su
    resto supera el umbral de su lugar en la matriz."""
    matriz = _matriz_bayer()
    lado = len(matriz)
    celda = Image.new("F", (lado, lado))
    celda.putdata([(v + 0.5) / (lado * lado) for fila in matriz for v in fila])
    umbral = _embaldosar(celda, *im.size)
    escala = 255.0 / (niveles - 1)
    canales = [
        ImageMath.lambda_eval(
            lambda a: a["int"](a["v"] / escala + a["t"]) * escala, v=canal.convert("F"), t=umbral,
        ).convert("L")
        for canal in im.split()
    ]
    return Image.merge(im.mode, canales)


def texto(im: Image.Image, spec) -> Image.Image:
    spec = _objeto(spec, "ascii", "cell", {"cell", "chars", "color", "ink", "paper"})
    alto = max(6, round(numero(spec.get("cell", 0.01), "finish.ascii.cell", 0.004, 0.2) * max(im.size)))
    # Las letras son más altas que anchas; Big Shoulders es condensada.
    ancho = max(3, round(alto * 0.55))
    caracteres = spec.get("chars", _CARACTERES)
    if not isinstance(caracteres, str) or not 2 <= len(caracteres) <= 64 or not caracteres.isprintable():
        raise SpecError("finish.ascii.chars debe ser un texto de 2 a 64 caracteres visibles, "
                        f"del más claro al más denso; llegó {caracteres!r}")
    color = spec.get("color", False)
    if not isinstance(color, bool):
        raise SpecError(f"finish.ascii.color debe ser true o false, llegó {color!r}")
    if color and "ink" in spec:
        raise SpecError("finish.ascii con color pinta cada letra con su celda: sin ink")
    tinta = colors.parse(spec.get("ink", _TINTA))
    papel = colors.parse(spec.get("paper", _PAPEL))

    base = im.convert("RGB")
    columnas, filas = math.ceil(im.width / ancho), math.ceil(im.height / alto)
    rejilla = base.resize((columnas, filas), Image.Resampling.BOX)
    # Papel claro: la tinta es lo oscuro de la imagen. Papel oscuro, al revés.
    claro = 0.299 * papel[0] + 0.587 * papel[1] + 0.114 * papel[2] >= 128
    fuente = ImageFont.truetype(str(DEFAULT_FONTS["bold"]), alto)
    glifos = []
    for caracter in caracteres:
        glifo = Image.new("L", (ancho, alto))
        ImageDraw.Draw(glifo).text((ancho / 2, alto / 2), caracter, fill=255, font=fuente, anchor="mm")
        glifos.append(glifo)

    lienzo = (columnas * ancho, filas * alto)
    mascara = Image.new("L", lienzo)
    ultimo = len(caracteres) - 1
    # Una letra ya dibujada por celda y `paste`: decenas de miles de
    # llamadas a `text` costarían segundos.
    for i, valor in enumerate(ImageOps.grayscale(rejilla).tobytes()):
        indice = round((255 - valor if claro else valor) * ultimo / 255)
        if indice:
            mascara.paste(glifos[indice], ((i % columnas) * ancho, (i // columnas) * alto))
    caja = (0, 0, *im.size)
    letras = (rejilla.resize(lienzo, Image.Resampling.NEAREST).crop(caja) if color
              else Image.new("RGB", im.size, tinta))
    return _con_alfa(im, Image.composite(letras, Image.new("RGB", im.size, papel), mascara.crop(caja)))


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


def _embaldosar(tile: Image.Image, ancho: int, alto: int | None = None) -> Image.Image:
    """Repite `tile` hasta cubrir `ancho` x `alto` (cuadrado si falta el
    alto), duplicando en cada paso: unas pocas copias en vez de una por
    celda."""
    alto = alto or ancho
    lienzo = tile
    while lienzo.width < ancho or lienzo.height < alto:
        doble = Image.new(tile.mode, (lienzo.width * 2, lienzo.height * 2))
        for x in (0, lienzo.width):
            for y in (0, lienzo.height):
                doble.paste(lienzo, (x, y))
        lienzo = doble
    return lienzo.crop((0, 0, ancho, alto))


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
