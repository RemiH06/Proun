"""Pruebas de proun.ops.efectos (shift, tilt_shift, median, kuwahara,
kernel, edges, dither, halftone, ascii) a través de `finish.apply`, que es
por donde entran. Lo que comparte con Zootropo va además en
`contrato/casos.json` (tests/test_contrato.py)."""

import unittest

from PIL import Image, ImageDraw, ImageStat

from proun.errors import SpecError
from proun.ops import finish
from proun.ops.recolor import separar

AZUL = (59, 167, 255)


def degradado(w=200, h=120):
    """De negro a blanco de izquierda a derecha, opaco."""
    gris = Image.linear_gradient("L").rotate(90).resize((w, h))
    return Image.merge("RGBA", (gris, gris, gris, Image.new("L", (w, h), 255)))


def aplicar(im, spec):
    return finish.apply(im, AZUL, spec)


class Desfase(unittest.TestCase):
    def test_mueve_rojo_y_azul_en_sentidos_opuestos(self):
        im = Image.new("RGBA", (100, 20), (0, 0, 0, 255))
        im.putpixel((50, 10), (255, 255, 255, 255))
        salida = aplicar(im, {"shift": 0.05})  # 5 px a la derecha
        self.assertEqual(salida.getpixel((55, 10))[0], 255)
        self.assertEqual(salida.getpixel((45, 10))[2], 255)
        self.assertEqual(salida.getpixel((50, 10))[1], 255)
        self.assertEqual(salida.getpixel((50, 10))[0], 0)

    def test_no_da_la_vuelta_por_el_borde(self):
        im = Image.new("RGBA", (100, 20), (0, 0, 0, 255))
        ImageDraw.Draw(im).rectangle((95, 0, 99, 19), fill=(255, 0, 0, 255))
        salida = aplicar(im, {"shift": {"amount": 0.05, "angle": 0}})
        self.assertEqual(salida.getpixel((2, 10))[0], 0)

    def test_angulo_vertical(self):
        im = Image.new("RGBA", (20, 100), (0, 0, 0, 255))
        im.putpixel((10, 50), (255, 0, 0, 255))
        salida = aplicar(im, {"shift": {"amount": 0.05, "angle": 90}})
        self.assertEqual(salida.getpixel((10, 55))[0], 255)

    def test_fuera_de_rango(self):
        with self.assertRaises(SpecError):
            aplicar(degradado(), {"shift": 0.5})
        with self.assertRaises(SpecError):
            aplicar(degradado(), {"shift": {"amount": 0.01, "sesgo": 1}})


class TiltShift(unittest.TestCase):
    def rayas(self):
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 255))
        dibujo = ImageDraw.Draw(im)
        for x in range(0, 200, 4):
            dibujo.line((x, 0, x, 199), fill=(255, 255, 255, 255))
        return im

    def test_franja_nitida_y_orillas_borrosas(self):
        im = self.rayas()
        salida = aplicar(im, {"tilt_shift": {"focus": 0.5, "band": 0.2, "blur": 0.02}})
        self.assertEqual(salida.getpixel((1, 100)), im.getpixel((1, 100)))
        # Arriba del todo ya está desenfocado: las rayas se vuelven gris.
        self.assertTrue(30 < salida.getpixel((1, 0))[0] < 225)

    def test_sin_desenfoque_no_toca_nada(self):
        im = self.rayas()
        self.assertEqual(aplicar(im, {"tilt_shift": {"blur": 0}}).tobytes(), im.tobytes())


class Focales(unittest.TestCase):
    def test_mediana_quita_un_pixel_suelto(self):
        im = Image.new("RGBA", (30, 30), (100, 100, 100, 255))
        im.putpixel((15, 15), (255, 0, 0, 255))
        self.assertEqual(aplicar(im, {"median": 3}).getpixel((15, 15)), (100, 100, 100, 255))

    def test_mediana_solo_impares_chicos(self):
        for malo in (2, 9, 3.0, True):
            with self.assertRaises(SpecError, msg=malo):
                aplicar(degradado(), {"median": malo})

    def test_bordes_oscurecen_el_contorno_y_dejan_lo_liso(self):
        im = Image.new("RGBA", (60, 60), (200, 200, 200, 255))
        ImageDraw.Draw(im).rectangle((20, 20, 39, 39), fill=(250, 250, 250, 255))
        salida = aplicar(im, {"edges": 1})
        self.assertLess(salida.getpixel((20, 30))[0], 100)
        self.assertEqual(salida.getpixel((5, 5))[:3], (200, 200, 200))


class Kuwahara(unittest.TestCase):
    def test_mancha_las_rayas_en_un_tono_parejo(self):
        im = Image.new("RGBA", (300, 300), (40, 40, 40, 255))
        dibujo = ImageDraw.Draw(im)
        for x in range(0, 300, 2):
            dibujo.line((x, 0, x, 299), fill=(200, 200, 200, 255))
        salida = aplicar(im, {"kuwahara": {"radius": 0.02}}).convert("L")
        # Antes la desviación es de 80; la ventana de 7 sobre rayas de 2 px
        # todavía alterna 4 y 3 rayas claras, de ahí lo que queda.
        self.assertLess(ImageStat.Stat(salida.crop((20, 20, 280, 280))).stddev[0], 15)

    def test_radio_chico_queda_en_dos_pixeles(self):
        """En una imagen chica el radio mínimo sigue siendo una ventana de 3x3:
        un punto suelto cae en los cuatro cuadrantes y se diluye a 255/9."""
        im = Image.new("RGBA", (20, 20), (0, 0, 0, 255))
        im.putpixel((10, 10), (255, 255, 255, 255))
        self.assertEqual(aplicar(im, {"kuwahara": 0.001}).getpixel((10, 10))[:3], (28, 28, 28))


class Kernel(unittest.TestCase):
    def test_la_orilla_tambien_se_filtra(self):
        im = Image.new("RGBA", (10, 10), (64, 64, 64, 255))
        salida = aplicar(im, {"kernel": {"matrix": [0] * 12 + [2] + [0] * 12, "scale": 1}})
        self.assertEqual(salida.getcolors(), [(100, (128, 128, 128, 255))])

    def test_orilla_repite_el_borde(self):
        from proun.ops.efectos import _con_orilla
        im = Image.new("L", (3, 2))
        im.putdata([1, 2, 3, 4, 5, 6])
        con = _con_orilla(im, 2)
        self.assertEqual(con.size, (7, 6))
        self.assertEqual([con.getpixel((x, 0)) for x in range(7)], [1, 1, 1, 2, 3, 3, 3])
        self.assertEqual([con.getpixel((6, y)) for y in range(6)], [3, 3, 3, 6, 6, 6])

    def test_amount_mezcla(self):
        im = Image.new("RGBA", (10, 10), (100, 100, 100, 255))
        salida = aplicar(im, {"kernel": {"matrix": [0] * 4 + [2] + [0] * 4, "scale": 1, "amount": 0.5}})
        self.assertEqual(salida.getpixel((5, 5))[:3], (150, 150, 150))

    def test_validacion(self):
        for malo in ({"matrix": [1] * 9, "name": "emboss"}, {"matrix": [1] * 8}, {"matrix": "x"},
                     {"scale": 0}, {"offset": 300}, {"amount": 2}, {"tamano": 3}, 5):
            with self.assertRaises(SpecError, msg=malo):
                aplicar(degradado(), {"kernel": malo})


class Orillas(unittest.TestCase):
    def test_bordes_sin_contorno_falso_en_la_orilla(self):
        """Una imagen lisa no tiene bordes, tampoco en su primera columna."""
        im = Image.new("RGBA", (10, 10), (90, 120, 150, 255))
        self.assertEqual(aplicar(im, {"edges": 1}).getcolors(), [(100, (90, 120, 150, 255))])

    def test_bordes_ve_un_contorno_que_toca_la_orilla(self):
        im = Image.new("RGBA", (10, 10), (250, 250, 250, 255))
        ImageDraw.Draw(im).rectangle((0, 0, 9, 4), fill=(200, 200, 200, 255))
        self.assertLess(aplicar(im, {"edges": 1}).getpixel((0, 5))[0], 200)


class Tramado(unittest.TestCase):
    def test_gris_deja_solo_los_niveles_pedidos(self):
        salida = aplicar(degradado(), {"dither": 2})
        self.assertEqual({c[1][:3] for c in salida.getcolors()}, {(0, 0, 0), (255, 255, 255)})

    def test_conserva_el_tono_medio(self):
        salida = aplicar(degradado(), {"dither": {"levels": 2}}).convert("L")
        media = ImageStat.Stat(salida).mean[0]
        self.assertAlmostEqual(media, 127.5, delta=8)

    def test_color_usa_niveles_por_canal(self):
        im = Image.new("RGBA", (40, 40), (200, 60, 30, 255))
        colores = {c[1][:3] for c in aplicar(im, {"dither": {"levels": 3, "color": True}}).getcolors()}
        self.assertTrue(all(v in (0, 128, 255) for c in colores for v in c))

    def test_topes(self):
        for malo in ({"levels": 1}, {"levels": 17}, {"levels": 7, "color": True}, {"color": "si"}):
            with self.assertRaises(SpecError, msg=malo):
                aplicar(degradado(), {"dither": malo})


class Bayer(unittest.TestCase):
    def test_matriz_reparte_todos_los_umbrales(self):
        from proun.ops.efectos import _matriz_bayer
        matriz = _matriz_bayer(8)
        self.assertEqual(sorted(v for fila in matriz for v in fila), list(range(64)))
        self.assertEqual(_matriz_bayer(2), [[0, 2], [3, 1]])

    def test_gris_plano_da_la_proporcion_exacta(self):
        """Un gris de 25% en una trama ordenada pinta justo 16 de cada 64."""
        im = Image.new("RGBA", (64, 64), (64, 64, 64, 255))
        salida = aplicar(im, {"dither": {"mode": "bayer"}}).convert("L")
        self.assertEqual(salida.histogram()[255], 64 * 64 * 16 // 64)

    def test_se_repite_cada_ocho_pixeles(self):
        im = Image.new("RGBA", (32, 32), (100, 100, 100, 255))
        salida = aplicar(im, {"dither": {"mode": "bayer"}})
        self.assertEqual(salida.crop((0, 0, 8, 8)).tobytes(), salida.crop((8, 16, 16, 24)).tobytes())

    def test_color_y_niveles(self):
        im = Image.new("RGBA", (40, 40), (200, 60, 30, 255))
        colores = {c[1][:3] for c in aplicar(im, {"dither": {"mode": "bayer", "levels": 3,
                                                               "color": True}}).getcolors()}
        self.assertTrue(all(v in (0, 127, 128, 255) for c in colores for v in c))
        self.assertGreater(len(colores), 1)

    def test_modo_invalido(self):
        with self.assertRaises(SpecError):
            aplicar(degradado(), {"dither": {"mode": "atkinson"}})


class Ascii(unittest.TestCase):
    def test_solo_tinta_papel_y_bordes_suaves(self):
        salida = aplicar(degradado(400, 200), {"ascii": {"cell": 0.05}})
        tonos = {c[1][:3] for c in salida.getcolors(10000)}
        self.assertIn((242, 239, 232), tonos)
        self.assertIn((20, 18, 16), tonos)

    def test_lo_oscuro_lleva_mas_tinta_en_papel_claro(self):
        gris = aplicar(degradado(400, 200), {"ascii": {"cell": 0.05}}).convert("L")
        def tinta(x0):
            return sum(gris.crop((x0, 0, x0 + 80, 200)).histogram()[:128])
        self.assertGreater(tinta(0), tinta(320))

    def test_papel_oscuro_invierte(self):
        gris = aplicar(degradado(400, 200), {"ascii": {"cell": 0.05, "paper": "#141210",
                                                       "ink": "#f2efe8"}}).convert("L")
        def tinta(x0):
            return sum(gris.crop((x0, 0, x0 + 80, 200)).histogram()[128:])
        self.assertGreater(tinta(320), tinta(0))

    def test_blanco_con_espacio_queda_en_papel(self):
        im = Image.new("RGBA", (100, 100), (255, 255, 255, 255))
        salida = aplicar(im, {"ascii": {"cell": 0.1, "ink": "#000000", "paper": "#ffffff"}})
        self.assertEqual(salida.getcolors(), [(10000, (255, 255, 255, 255))])

    def test_color_toma_el_color_de_la_celda(self):
        im = Image.new("RGBA", (100, 100), (200, 30, 30, 255))
        salida = aplicar(im, {"ascii": {"cell": 0.2, "color": True, "paper": "#000000"}})
        self.assertIn((200, 30, 30), {c[1][:3] for c in salida.getcolors(10000)})

    def test_validacion(self):
        for malo in ({"chars": "a"}, {"chars": "ab" + chr(10)}, {"cell": 0.3}, {"color": 1},
                     {"color": True, "ink": "#000000"}, {"fuente": "x"}):
            with self.assertRaises(SpecError, msg=malo):
                aplicar(degradado(), {"ascii": malo})


class Semitono(unittest.TestCase):
    def test_gris_solo_tinta_y_papel(self):
        salida = aplicar(degradado(), {"halftone": {"cell": 0.05, "ink": "#000000", "paper": "#ffffff"}})
        self.assertEqual({c[1][:3] for c in salida.getcolors()}, {(0, 0, 0), (255, 255, 255)})

    def test_area_tintada_sigue_al_tono(self):
        """Lo oscuro lleva más tinta que lo claro, y el 50% de gris pinta
        cerca de la mitad."""
        salida = aplicar(degradado(400, 100), {"halftone": {"cell": 0.02, "angle": 0,
                                                            "ink": "#000000", "paper": "#ffffff"}})
        gris = salida.convert("L")

        def tinta(x0, x1):
            zona = gris.crop((x0, 0, x1, 100))
            return sum(zona.histogram()[:128]) / (zona.width * zona.height)

        self.assertGreater(tinta(40, 80), tinta(320, 360))
        self.assertAlmostEqual(tinta(180, 220), 0.5, delta=0.15)

    def test_formas_distintas_dan_tramas_distintas(self):
        tramas = {forma: aplicar(degradado(), {"halftone": {"cell": 0.05, "shape": forma}}).tobytes()
                  for forma in ("circle", "square", "diamond", "line")}
        self.assertEqual(len(set(tramas.values())), 4)

    def test_cmyk_reproduce_colores_planos(self):
        """Un rojo plano es magenta y amarillo a tope: sale rojo de nuevo."""
        im = Image.new("RGBA", (80, 80), (255, 0, 0, 255))
        salida = aplicar(im, {"halftone": {"mode": "cmyk", "cell": 0.05}})
        self.assertEqual({c[1][:3] for c in salida.getcolors()}, {(255, 0, 0)})

    def test_cmyk_no_acepta_tinta_propia(self):
        with self.assertRaises(SpecError):
            aplicar(degradado(), {"halftone": {"mode": "cmyk", "ink": "#ff0000"}})

    def test_conserva_alfa(self):
        im = degradado()
        im.putalpha(Image.new("L", im.size, 90))
        self.assertEqual(aplicar(im, {"halftone": {"cell": 0.05}}).getchannel("A").getextrema(), (90, 90))

    def test_validacion(self):
        for malo in ({"cell": 0.5}, {"mode": "rgb"}, {"shape": "estrella"}, {"tono": 1}, "fino"):
            with self.assertRaises(SpecError, msg=malo):
                aplicar(degradado(), {"halftone": malo})


class Separar(unittest.TestCase):
    def test_planchas_de_un_azul(self):
        planchas = separar(Image.new("RGB", (4, 4), (0, 0, 255)))
        valores = {t: round(p.getpixel((0, 0))) for t, p in planchas.items()}
        self.assertEqual(valores, {"c": 255, "m": 255, "y": 0, "k": 0})


if __name__ == "__main__":
    unittest.main()
