"""El contrato de efectos (`contrato/`), que Proun comparte con Zootropo.

Tres cosas: que el motor cumpla cada caso de `casos.json` (el mismo
intérprete existirá del lado de Zootropo), que el schema y el motor acepten
y rechacen lo mismo en las orillas de cada rango, y que el orden y las claves
de `finish.apply` sean las del schema. Si `jsonschema` está instalado,
además valida los casos y las muestras contra el schema con un validador de
verdad; si no, esa parte se salta (no es dependencia del proyecto).
"""

import inspect
import json
import random
import unittest
from pathlib import Path

from PIL import Image, ImageStat

from proun.errors import SpecError
from proun.ops import finish

try:
    import jsonschema
except ImportError:  # pragma: no cover, depende del entorno
    jsonschema = None

CONTRATO = Path(__file__).resolve().parent.parent / "contrato"
SCHEMA = json.loads((CONTRATO / "efectos.schema.json").read_text(encoding="utf-8"))
CASOS = json.loads((CONTRATO / "casos.json").read_text(encoding="utf-8"))
# Color principal con el que se resuelven los "auto"; el contrato no lo fija.
PRINCIPAL = (59, 167, 255)


def aplicar(im, spec):
    return finish.apply(im, PRINCIPAL, spec, random.Random(0))


def rgb(texto):
    texto = texto.lstrip("#")
    return tuple(int(texto[i:i + 2], 16) for i in (0, 2, 4))


# Entradas -----------------------------------------------------------------

def entrada(e):
    """Las entradas se describen, no se guardan: así cualquier lenguaje las
    reconstruye igual píxel por píxel."""
    ancho, alto = e["ancho"], e["alto"]
    if e["tipo"] == "degradado":
        # De negro a blanco de izquierda a derecha: gris(x) = round(255 x / (ancho - 1)).
        fila = Image.new("L", (ancho, 1))
        fila.putdata([round(255 * x / (ancho - 1)) for x in range(ancho)])
        im = fila.resize((ancho, alto), Image.Resampling.NEAREST).convert("RGB")
    elif e["tipo"] == "rect":
        im = Image.new("RGB", (ancho, alto), rgb(e["fondo"]))
        if "caja" in e:
            im.paste(rgb(e["color"]), tuple(e["caja"]))
    elif e["tipo"] == "rayas":
        # Una columna de `color` cada `paso` píxeles, empezando en x = 0.
        im = Image.new("RGB", (ancho, alto), rgb(e["fondo"]))
        for x in range(0, ancho, e["paso"]):
            im.paste(rgb(e["color"]), (x, 0, x + 1, alto))
    else:
        raise ValueError(f"entrada desconocida: {e['tipo']}")
    im = im.convert("RGBA")
    im.putalpha(e.get("alfa", 255))
    return im


# Propiedades esperadas ------------------------------------------------------

def luma(im):
    """Luminancia ITU-R 601, la de `convert("L")`."""
    return im.convert("RGB").convert("L")


def revisar(prueba, original, salida, espera):
    colores = lambda: {c[:3] for _, c in salida.getcolors(salida.width * salida.height)}
    if "colores" in espera:
        prueba.assertEqual(colores(), {rgb(c) for c in espera["colores"]})
    elif "contiene" in espera:
        prueba.assertLessEqual({rgb(c) for c in espera["contiene"]}, colores())
    elif "canales_en" in espera:
        tolerancia = espera.get("tolerancia", 0)
        for color in colores():
            for v in color:
                prueba.assertTrue(any(abs(v - n) <= tolerancia for n in espera["canales_en"]), color)
    elif "canal" in espera:
        indice = "rgb".index(espera["canal"])
        prueba.assertEqual(salida.getpixel(tuple(espera["en"]))[indice], espera["valor"])
    elif "pixel" in espera:
        obtenido = salida.getpixel(tuple(espera["pixel"]))[:3]
        for a, b in zip(obtenido, rgb(espera["rgb"])):
            prueba.assertLessEqual(abs(a - b), espera.get("tolerancia", 0), obtenido)
    elif "luma" in espera:
        bajo, alto = espera["entre"]
        prueba.assertTrue(bajo <= luma(salida).getpixel(tuple(espera["luma"])) <= alto)
    elif "luma_media" in espera:
        media = ImageStat.Stat(luma(salida).crop(tuple(espera["luma_media"]))).mean[0]
        prueba.assertAlmostEqual(media, espera["valor"], delta=espera["tolerancia"])
    elif "desviacion_luma" in espera:
        bajo, alto = espera["entre"]
        desviacion = ImageStat.Stat(luma(salida).crop(tuple(espera["desviacion_luma"]))).stddev[0]
        prueba.assertTrue(bajo <= desviacion <= alto, desviacion)
    elif "fraccion_oscura" in espera:
        zona = luma(salida).crop(tuple(espera["fraccion_oscura"]))
        fraccion = sum(zona.histogram()[:128]) / (zona.width * zona.height)
        prueba.assertAlmostEqual(fraccion, espera["valor"], delta=espera["tolerancia"])
    elif "mas_oscura" in espera:
        gris = luma(salida)
        media = lambda caja: ImageStat.Stat(gris.crop(tuple(caja))).mean[0]
        prueba.assertLess(media(espera["mas_oscura"]), media(espera["que"]))
    elif "igual" in espera:
        prueba.assertEqual(salida.crop(tuple(espera["igual"])).tobytes(),
                           salida.crop(tuple(espera["a"])).tobytes())
    elif "igual_a_entrada" in espera:
        prueba.assertEqual(salida.tobytes(), original.tobytes())
    elif "alfa" in espera:
        prueba.assertEqual(salida.getchannel("A").getextrema(), tuple(espera["alfa"]))
    else:
        prueba.fail(f"propiedad desconocida: {espera}")


class Casos(unittest.TestCase):
    def test_cada_caso(self):
        for caso in CASOS["casos"]:
            with self.subTest(caso["nombre"]):
                if caso.get("invalido"):
                    with self.assertRaises(SpecError):
                        aplicar(entrada({"tipo": "degradado", "ancho": 40, "alto": 30}), caso["finish"])
                    continue
                original = entrada(caso["entrada"])
                salida = aplicar(original, caso["finish"])
                self.assertEqual((salida.mode, salida.size), ("RGBA", original.size))
                for espera in caso["espera"]:
                    revisar(self, original, salida, espera)

    def test_misma_version_que_el_schema(self):
        self.assertEqual(CASOS["version"], SCHEMA["x-version"])

    @unittest.skipIf(jsonschema is None, "sin jsonschema")
    def test_el_schema_dice_lo_mismo_que_los_casos(self):
        validador = jsonschema.Draft202012Validator(SCHEMA)
        for caso in CASOS["casos"]:
            with self.subTest(caso["nombre"]):
                self.assertEqual(validador.is_valid(caso["finish"]), not caso.get("invalido", False))


# Schema contra motor ------------------------------------------------------

def resolver(ref):
    nodo = SCHEMA
    for parte in ref.removeprefix("#/").split("/"):
        nodo = nodo[parte]
    return nodo


def muestras(sub):
    """Valores que el schema acepta y que rechaza para `sub`, tomados en las
    orillas de sus rangos. Donde el rechazo no es obvio (uniones), solo
    aceptados."""
    if sub.get("$ref") == "#/$defs/color":
        return ["#141210", "abc", [1, 2, 3]], ["#12345", [1, 2], "rojo"]
    if "$ref" in sub:
        return muestras(resolver(sub["$ref"]))
    if sub.get("type") == "array":
        # Por ahora la única lista es la matriz de `kernel`: 9 o 25 números.
        identidad = [0] * 4 + [1] + [0] * 4
        return ([identidad, [0] * 12 + [1] + [0] * 12],
                [[1] * 4, [1] * 16, identidad[:-1] + ["1"], identidad[:-1] + [2000], "1"])
    if "anyOf" in sub:
        return [v for rama in sub["anyOf"] for v in muestras(rama)[0]], []
    if "const" in sub:
        return [sub["const"]], []
    if "enum" in sub:
        return list(sub["enum"]), ["no-existe", -1]
    tipo = sub["type"]
    if tipo == "boolean":
        return [True, False], ["si", 1]
    if tipo == "string":
        return [" .", "x" * 64], ["a", "x" * 65, "ab\n", 5]
    entero = tipo == "integer"
    alto = sub["maximum"]
    paso = 1 if entero else (alto - sub.get("minimum", sub.get("exclusiveMinimum"))) / 100
    if "exclusiveMinimum" in sub:
        bajo, rechazo_bajo = sub["exclusiveMinimum"] + paso, sub["exclusiveMinimum"]
    else:
        bajo, rechazo_bajo = sub["minimum"], sub["minimum"] - paso
    aceptados = [bajo, alto, (bajo + alto) // 2 if entero else (bajo + alto) / 2]
    rechazados = [rechazo_bajo, alto + paso, "1"] + ([bajo + 0.5] if entero else [])
    return aceptados, rechazados


def es_objeto(sub):
    return resolver(sub["$ref"]).get("type") == "object" if "$ref" in sub else False


def instancias(clave, sub):
    """Specs de `finish` (aceptadas, rechazadas) para una clave de primer nivel."""
    aceptadas, rechazadas = [], []
    ramas = sub["anyOf"] if "anyOf" in sub else [sub]
    for rama in ramas:
        if es_objeto(rama):
            objeto = resolver(rama["$ref"])
            for propiedad, esquema in objeto["properties"].items():
                si, no = muestras(esquema)
                aceptadas += [{clave: {propiedad: v}} for v in si]
                rechazadas += [{clave: {propiedad: v}} for v in no]
            rechazadas.append({clave: {"no_existe": 1}})
        else:
            si, no = muestras(rama)
            aceptadas += [{clave: v} for v in si]
            rechazadas += [{clave: v} for v in no]
    return aceptadas, rechazadas


class SchemaContraMotor(unittest.TestCase):
    def setUp(self):
        self.im = entrada({"tipo": "degradado", "ancho": 40, "alto": 30})
        self.validador = jsonschema.Draft202012Validator(SCHEMA) if jsonschema else None

    def test_aceptan_y_rechazan_lo_mismo(self):
        for clave, sub in SCHEMA["properties"].items():
            aceptadas, rechazadas = instancias(clave, sub)
            for spec in aceptadas:
                with self.subTest(acepta=spec):
                    aplicar(self.im, spec)
                    if self.validador:
                        self.assertTrue(self.validador.is_valid(spec))
            for spec in rechazadas:
                with self.subTest(rechaza=spec):
                    with self.assertRaises(SpecError):
                        aplicar(self.im, spec)
                    if self.validador:
                        self.assertFalse(self.validador.is_valid(spec))

    def test_clave_desconocida(self):
        with self.assertRaises(SpecError):
            aplicar(self.im, {"no_existe": 1})

    def test_los_valores_por_defecto_son_los_del_motor(self):
        """Declarar el valor por defecto da lo mismo que no declararlo. Va con
        otra propiedad de ancla, porque un objeto vacío no aplica el efecto.
        La imagen es grande para que una fracción del lado mayor distinta
        no redondee a los mismos píxeles."""
        im = entrada({"tipo": "degradado", "ancho": 600, "alto": 400})
        for nombre, objeto in SCHEMA["$defs"].items():
            if objeto.get("type") != "object":
                continue
            propiedades = objeto["properties"]
            for propiedad, esquema in propiedades.items():
                ancla = next((p for p in propiedades if p != propiedad and "default" in propiedades[p]), None)
                if "default" not in esquema or ancla is None:
                    continue
                base = {ancla: propiedades[ancla]["default"]}
                with self.subTest(efecto=nombre, propiedad=propiedad):
                    self.assertEqual(
                        aplicar(im, {nombre: {**base, propiedad: esquema["default"]}}).tobytes(),
                        aplicar(im, {nombre: base}).tobytes())

    def test_mismas_claves_y_mismo_orden(self):
        """`x-orden` es el orden en que `finish.apply` mira cada clave: se lee
        del código, donde aparece cada una por primera vez entre comillas."""
        orden = SCHEMA["x-orden"]
        self.assertEqual(set(orden), set(SCHEMA["properties"]))
        self.assertEqual(set(orden), finish._KEYS)
        fuente = inspect.getsource(finish.apply)
        self.assertEqual(sorted(orden, key=lambda clave: fuente.index(f'"{clave}"')), orden)

    @unittest.skipIf(jsonschema is None, "sin jsonschema")
    def test_el_schema_es_valido(self):
        jsonschema.Draft202012Validator.check_schema(SCHEMA)


if __name__ == "__main__":
    unittest.main()
