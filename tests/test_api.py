"""Pruebas de la API FastAPI (api/) que envuelve proun.spec/proun.compose."""

import contextvars
import io
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from PIL import Image

from api import access
from api import main as api_main
from api.cache import cache
from api.main import FRONTEND, app
from api import paths
from api.paths import PROJECT_ROOT, resolve_sources_path
from api.routes_render import _build_spec, _sin_explosion_de_mosaico
from api.routes_sources import usadas_en
from api.schemas import LayerSpec, PreviewRequest
from proun import compose, layout, loading
from proun import spec as spec_module
from proun.ops import blend, iso, recolor, shapes

# Carpeta de usuarios temporal; RAIZ es la del usuario `local`, el que usa
# toda petición sin Access (y las llamadas directas de este módulo).
USUARIOS = Path(tempfile.mkdtemp(prefix="proun-api-")).resolve()
RAIZ = USUARIOS / paths.USUARIO_LOCAL
FUENTES = RAIZ / "fuentes"
ARCHIVOS = [FUENTES / f"foto{i}.png" for i in range(4)]

client = TestClient(app)


GRANDE = FUENTES / "grande.png"
WALLPAPER = FUENTES / "wallpaper.png"


_USUARIOS_ANTES = os.environ.get("PROUN_USUARIOS")


def setUpModule():
    os.environ["PROUN_USUARIOS"] = str(USUARIOS)
    # Para las llamadas directas a resolve_sources_path (sin HTTP): en una
    # petición, lo fija el middleware de api/main.py.
    paths.USUARIO.set(paths.USUARIO_LOCAL)
    FUENTES.mkdir(parents=True)
    for i, archivo in enumerate(ARCHIVOS):
        Image.new("RGB", (200, 150), (20 * i, 60, 120)).save(archivo)
    # Simula una foto real (miles de px), el caso donde el mosaico se
    # disparaba: ver Mosaico más abajo.
    Image.new("RGB", (3000, 2000), (80, 40, 20)).save(GRANDE)
    # Simula un wallpaper ya exportado (duotono en el canal azul), el caso
    # que cubre Recolor más abajo.
    Image.linear_gradient("L").resize((64, 64)).convert("RGB").save(WALLPAPER)


def tearDownModule():
    if _USUARIOS_ANTES is None:
        os.environ.pop("PROUN_USUARIOS", None)
    else:
        os.environ["PROUN_USUARIOS"] = _USUARIOS_ANTES
    shutil.rmtree(USUARIOS, ignore_errors=True)


def rel(ruta, raiz=None) -> str:
    """Cómo devuelve la API una ruta: relativa a la carpeta del usuario."""
    return Path(ruta).resolve().relative_to(raiz or RAIZ).as_posix()


def capas(*overrides):
    """Una capa de imagen por override (dict de ajustes, "src" se agrega
    solo). Sin overrides, las cuatro fotos de prueba sin ajustes propios."""
    if not overrides:
        return [{"src": str(a)} for a in ARCHIVOS]
    return [{"src": str(ARCHIVOS[i % len(ARCHIVOS)]), **ov} for i, ov in enumerate(overrides)]


def cuerpo(**extra):
    return {
        "layers": capas(),
        "layout_mode": "scatter",
        "color": "#3ba7ff",
        "recolor_mode": "duotone",
        "seed": 424242,
        **extra,
    }


class ImagenesUsadas(unittest.TestCase):
    """Las imágenes que ya aparecen en los JSON de wallpapers/: ver
    api/routes_sources.py::usadas_en."""

    def setUp(self):
        self.carpeta = RAIZ / "usadas_wallpapers"
        shutil.rmtree(self.carpeta, ignore_errors=True)
        (self.carpeta / "1920x1080" / "atardecer").mkdir(parents=True)

    def escribir(self, ruta, contenido):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(contenido, encoding="utf-8")

    def test_lee_las_src_de_las_capas(self):
        self.escribir(self.carpeta / "1920x1080" / "atardecer" / "atardecer.json", json.dumps({
            "sources": [{"src": str(ARCHIVOS[0])}, {"shape": "circle"}, {"src": str(ARCHIVOS[1])}],
        }))
        self.assertEqual(usadas_en(self.carpeta), sorted(rel(a) for a in ARCHIVOS[:2]))

    def test_src_relativo_se_lee_desde_la_carpeta_del_json(self):
        """Así los escribe el export (y los lee la CLI con --spec)."""
        json_ = self.carpeta / "1920x1080" / "atardecer" / "atardecer.json"
        self.escribir(json_, json.dumps({"sources": [
            {"src": Path(os.path.relpath(ARCHIVOS[0], json_.parent)).as_posix()},
            {"src": "../../../../../../fuera.png"},
        ]}))
        self.assertEqual(usadas_en(self.carpeta), [rel(ARCHIVOS[0])])

    def test_salta_json_roto_y_sin_sources(self):
        self.escribir(self.carpeta / "roto.json", "{no es json")
        self.escribir(self.carpeta / "sin_capas.json", json.dumps({"seeds": [1]}))
        self.escribir(self.carpeta / "1920x1080" / "bueno.json", json.dumps(
            {"sources": [{"src": str(ARCHIVOS[2])}]}))
        self.assertEqual(usadas_en(self.carpeta), [rel(ARCHIVOS[2])])

    def test_ignora_archivos_que_no_son_json(self):
        self.escribir(self.carpeta / "nota.txt", json.dumps(
            {"sources": [{"src": str(ARCHIVOS[3])}]}))
        self.assertEqual(usadas_en(self.carpeta), [])

    def test_carpeta_inexistente_da_lista_vacia(self):
        self.assertEqual(usadas_en(RAIZ / "no_existe_wallpapers"), [])

    def test_ruta_de_la_api_responde_con_paths(self):
        resp = client.get("/api/sources/used")
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.json()["paths"], list)


class RutasDeFuentes(unittest.TestCase):
    def test_relativa_se_ancla_a_la_carpeta_del_usuario(self):
        # No depende de cuál sea el cwd real del proceso.
        self.assertEqual(resolve_sources_path("fuentes"), str(RAIZ / "fuentes"))

    def test_absoluta_no_se_toca(self):
        self.assertEqual(resolve_sources_path(str(FUENTES)), str(FUENTES))

    def test_el_endpoint_devuelve_la_ruta_ya_resuelta(self):
        resp = client.get("/api/sources", params={"path": "fuentes"})
        self.assertEqual(resp.json()["path"], "fuentes")

    def test_los_errores_no_dicen_donde_vive_la_carpeta(self):
        (RAIZ / "imagenes" / "falsa.png").write_bytes(b"no es imagen")
        self.addCleanup((RAIZ / "imagenes" / "falsa.png").unlink)
        resp = client.post("/api/preview", json=cuerpo(layers=[{"src": "imagenes/falsa.png"}]))
        self.assertEqual(resp.status_code, 400)
        # Sobre `detail` ya decodificado: en `text` el JSON duplica las
        # diagonales invertidas de Windows y la comparación no vería nada.
        self.assertNotIn(str(USUARIOS), resp.json()["detail"])
        self.assertIn("falsa.png", resp.json()["detail"])

    def test_la_carpeta_del_usuario_nace_con_imagenes_y_wallpapers(self):
        resp = client.get("/api/sources", params={"path": "imagenes"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 0)
        self.assertTrue((RAIZ / "wallpapers").is_dir())


class CarpetasPermitidas(unittest.TestCase):
    """Ninguna ruta del cliente sale de las raíces permitidas: ver
    api/paths.py. Afuera queda una imagen real, para que un 400 no se pueda
    deber a que el archivo no existe."""

    @classmethod
    def setUpClass(cls):
        cls.afuera = Path(tempfile.mkdtemp(prefix="proun-afuera-"))
        cls.foto = cls.afuera / "secreta.png"
        Image.new("RGB", (64, 64), (200, 10, 10)).save(cls.foto)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.afuera, ignore_errors=True)

    def assert_rechazada(self, resp):
        self.assertEqual(resp.status_code, 400)
        self.assertIn("fuera de las carpetas permitidas", resp.json()["detail"])

    def test_listar_una_carpeta_de_afuera(self):
        self.assert_rechazada(client.get("/api/sources", params={"path": str(self.afuera)}))

    def test_miniatura_de_afuera(self):
        self.assert_rechazada(client.get("/api/sources/thumbnail", params={"path": str(self.foto)}))

    def test_capa_con_src_de_afuera(self):
        self.assert_rechazada(client.post("/api/preview", json=cuerpo(
            layers=[{"src": str(self.foto)}])))

    def test_texto_con_fuente_de_afuera(self):
        self.assert_rechazada(client.post("/api/preview", json=cuerpo(
            layers=[{"text": {"text": "hola", "font": str(self.foto)}}])))

    def test_export_con_salida_de_afuera(self):
        resp = client.post("/api/export", json=cuerpo(resolution="320x200", output=str(self.afuera)))
        self.assert_rechazada(resp)
        self.assertEqual(list(self.afuera.iterdir()), [self.foto])

    def test_recolorear_de_afuera(self):
        self.assert_rechazada(client.post("/api/recolor/export", json={"path": str(self.foto)}))
        self.assertEqual(list(self.afuera.iterdir()), [self.foto])

    def test_dos_puntos_no_escapan(self):
        escape = str(FUENTES / ".." / ".." / self.afuera.name / "secreta.png")
        self.assert_rechazada(client.get("/api/sources/thumbnail", params={"path": escape}))

    def test_las_carpetas_del_repo_ya_no_estan_permitidas(self):
        for ruta in (PROJECT_ROOT / "fuentes", PROJECT_ROOT / "wallpapers", PROJECT_ROOT / "api"):
            with self.assertRaises(spec_module.SpecError):
                resolve_sources_path(str(ruta))

    def test_la_carpeta_de_otro_usuario_esta_afuera(self):
        otro = USUARIOS / "0123456789abcdef" / "imagenes"
        with self.assertRaises(spec_module.SpecError):
            resolve_sources_path(str(otro))
        with self.assertRaises(spec_module.SpecError):
            resolve_sources_path("../0123456789abcdef/imagenes")

    def test_sin_usuario_no_hay_raiz(self):
        # Nunca cae a una carpeta compartida si algo olvida fijar el usuario.
        contexto = contextvars.Context()
        with self.assertRaises(RuntimeError):
            contexto.run(resolve_sources_path, "imagenes")


class TopesDeLaApi(unittest.TestCase):
    """Lo que la auditoría del 2026-11-14 encontró que una sola petición
    podía pedir: ver api/schemas.py, api/main.py y api/paths.py."""

    def test_src_carpeta_no_se_expande(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[{"src": str(FUENTES)}]))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("archivo de imagen", resp.json()["detail"])

    def test_src_patron_no_se_expande(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[{"src": str(FUENTES / "*.png")}]))
        self.assertEqual(resp.status_code, 400)

    def test_mas_de_64_capas(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[{"shape": "rect"}] * 65))
        self.assertEqual(resp.status_code, 422)

    def test_cuerpo_de_mas_de_1_mb(self):
        resp = client.post("/api/preview", content=b"{" + b" " * 1_000_001 + b"}",
                           headers={"content-type": "application/json"})
        self.assertEqual(resp.status_code, 413)

    def test_cuota_llena_no_escribe(self):
        salida = RAIZ / "con_cuota"
        with patch.dict(os.environ, {"PROUN_CUOTA_MB": "0"}):
            resp = client.post("/api/export", json=cuerpo(resolution="320x200", output=str(salida)))
            self.assertEqual(resp.status_code, 507)
            self.assertIn("ocupa", resp.json()["detail"])
            recolor = client.post("/api/recolor/export-all", json={"path": str(WALLPAPER)})
            self.assertEqual(recolor.status_code, 507)
        self.assertFalse(salida.exists())

    def test_sin_cuota_escribe_como_siempre(self):
        with patch.dict(os.environ, {"PROUN_CUOTA_MB": ""}):
            resp = client.post("/api/export", json=cuerpo(
                resolution="320x200", output=str(RAIZ / "sin_cuota")))
        self.assertEqual(resp.status_code, 200)

    def test_sufijo_de_recolor_saneado(self):
        origen = RAIZ / "sufijo.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export", json={
            "path": str(origen), "mode": "duotone", "name": "Mi Nombre!.."})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual((RAIZ / resp.headers["x-export-path"]).name, "sufijo_mi_nombre.png")


class SitioPublicado(unittest.TestCase):
    """La misma app sirve landing, frontend y API desde un solo origen: ver
    el final de api/main.py."""

    def test_swagger_redoc_y_openapi_apagados(self):
        for ruta in ("/redoc", "/openapi.json"):
            self.assertEqual(client.get(ruta).status_code, 404, ruta)
        self.assertNotIn("swagger", client.get("/docs/").text.lower())

    def test_docs_sin_diagonal_redirige_de_forma_relativa(self):
        resp = client.get("/docs", follow_redirects=False)
        self.assertEqual(resp.status_code, 308)
        self.assertEqual(resp.headers["location"], "/docs/")

    def test_docs_sirve_la_landing(self):
        resp = client.get("/docs/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, (PROJECT_ROOT / "docs" / "index.html").read_bytes())

    def test_docs_no_deja_salir_de_su_carpeta(self):
        self.assertEqual(client.get("/docs/..%2Fapi%2Fmain.py").status_code, 404)

    def test_cabeceras_de_seguridad_en_api_y_estaticos(self):
        for ruta in ("/api/options", "/docs/"):
            cabeceras = client.get(ruta).headers
            self.assertEqual(cabeceras["x-content-type-options"], "nosniff", ruta)
            self.assertEqual(cabeceras["content-security-policy"], "frame-ancestors 'self'", ruta)

    def test_la_api_gana_sobre_el_frontend(self):
        self.assertEqual(client.get("/api/options").headers["content-type"], "application/json")

    def test_raiz_sirve_el_build_del_frontend(self):
        if not FRONTEND.is_dir():
            self.skipTest("sin frontend/dist (npm run build)")
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, (FRONTEND / "index.html").read_bytes())


class TokenDeAccess(unittest.TestCase):
    """El origen revisa el JWT de Cloudflare Access (api/access.py). Las
    llaves salen de un JWKS armado aquí: nada sale a la red."""

    EQUIPO = "equipo.cloudflareaccess.com"
    AUD = "aud-de-prueba"

    @classmethod
    def setUpClass(cls):
        cls.llave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.llave.public_key()))
        jwk.update(kid="k1", alg="RS256", use="sig")
        cls.jwks = {"keys": [jwk]}

    def setUp(self):
        self.verificador = access.Verificador(self.EQUIPO, self.AUD)
        self.verificador.claves.fetch_data = lambda: self.jwks
        parche = patch.object(api_main, "VERIFICADOR", self.verificador)
        parche.start()
        self.addCleanup(parche.stop)

    def token(self, llave=None, kid="k1", **cambios):
        ahora = int(time.time())
        claims = {"aud": [self.AUD], "iss": f"https://{self.EQUIPO}", "iat": ahora, "exp": ahora + 600,
                  "email": "alguien@ejemplo.com"}
        claims.update(cambios)
        return jwt.encode(claims, llave or self.llave, algorithm="RS256", headers={"kid": kid})

    def pedir(self, ruta="/api/options", token=None):
        cabeceras = {access.ENCABEZADO: token} if token else {}
        return client.get(ruta, headers=cabeceras, follow_redirects=False)

    def test_token_valido_pasa(self):
        self.assertEqual(self.pedir(token=self.token()).status_code, 200)

    def test_sin_token_da_403_con_cabeceras_de_seguridad(self):
        resp = self.pedir()
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.headers["x-content-type-options"], "nosniff")

    def test_rechaza_tokens_que_no_son_de_esta_app(self):
        otra = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        malos = {
            "otro aud": self.token(aud=["otra-app"]),
            "otro emisor": self.token(iss="https://otro.cloudflareaccess.com"),
            "vencido": self.token(exp=int(time.time()) - 60),
            "sin exp": jwt.encode({"aud": [self.AUD], "iss": f"https://{self.EQUIPO}", "iat": int(time.time())},
                                  self.llave, algorithm="RS256", headers={"kid": "k1"}),
            "firmado con otra llave": self.token(llave=otra),
            "kid desconocido": self.token(kid="k2"),
            "HS256 en vez de RS256": jwt.encode(
                {"aud": [self.AUD], "iss": f"https://{self.EQUIPO}"}, "s" * 32, algorithm="HS256",
                headers={"kid": "k1"}),
            "basura": "no.es.jwt",
        }
        for caso, token in malos.items():
            self.assertEqual(self.pedir(token=token).status_code, 403, caso)

    def test_todo_salvo_docs_pide_token(self):
        for ruta in ("/", "/api/sources/used", "/DOCS/", "/docsx"):
            self.assertEqual(self.pedir(ruta).status_code, 403, ruta)

    def test_docs_queda_abierta(self):
        self.assertEqual(self.pedir("/docs/").status_code, 200)
        self.assertEqual(self.pedir("/docs").status_code, 308)

    def test_sin_red_para_las_llaves_da_503(self):
        def sin_red():
            raise jwt.PyJWKClientConnectionError("sin red")

        self.verificador.claves.fetch_data = sin_red
        self.assertEqual(self.pedir(token=self.token()).status_code, 503)

    def test_token_sin_correo_da_403(self):
        token = self.token(email=None)
        self.assertEqual(self.pedir(token=token).status_code, 403)
        self.assertIn("correo", self.pedir(token=token).json()["detail"])

    def test_el_id_no_depende_de_mayusculas_ni_espacios(self):
        self.assertEqual(paths.id_de_correo(" Alguien@Ejemplo.com "), paths.id_de_correo("alguien@ejemplo.com"))
        self.assertNotEqual(paths.id_de_correo("a@ejemplo.com"), paths.id_de_correo("b@ejemplo.com"))
        self.assertRegex(paths.id_de_correo("a@ejemplo.com"), r"^[0-9a-f]{16}$")

    def test_cada_quien_ve_solo_lo_suyo(self):
        """Lo de A existe y A lo puede usar; B recibe 400 en cada ruta que
        lee o escribe algo, aunque mande la ruta absoluta exacta."""
        a = {access.ENCABEZADO: self.token(email="a@ejemplo.com")}
        b = {access.ENCABEZADO: self.token(email="b@ejemplo.com")}
        carpeta_a = USUARIOS / paths.id_de_correo("a@ejemplo.com")
        foto = carpeta_a / "imagenes" / "propia.png"
        foto.parent.mkdir(parents=True, exist_ok=True)
        (carpeta_a / "wallpapers").mkdir()
        Image.new("RGB", (64, 64), (10, 200, 10)).save(foto)
        (carpeta_a / "wallpapers" / "w.json").write_text(json.dumps({"sources": [{"src": str(foto)}]}))
        self.addCleanup(shutil.rmtree, carpeta_a, True)

        # A: el usuario llega hasta la ruta (el ContextVar cruza al hilo).
        listado = client.get("/api/sources", params={"path": "imagenes"}, headers=a)
        self.assertEqual(listado.json()["path"], "imagenes")
        self.assertEqual([i["path"] for i in listado.json()["images"]], ["imagenes/propia.png"])
        self.assertNotIn(carpeta_a.name, listado.text)
        self.assertEqual(client.get("/api/sources/thumbnail", params={"path": str(foto)},
                                    headers=a).status_code, 200)
        self.assertEqual(client.get("/api/sources/used", headers=a).json()["paths"], ["imagenes/propia.png"])

        rechazos = {
            "listar": client.get("/api/sources", params={"path": str(foto.parent)}, headers=b),
            "miniatura": client.get("/api/sources/thumbnail", params={"path": str(foto)}, headers=b),
            "preview": client.post("/api/preview", json=cuerpo(layers=[{"src": str(foto)}]), headers=b),
            "export": client.post("/api/export", json=cuerpo(
                layers=[{"shape": "rect"}], resolution="320x200", output=str(carpeta_a / "wallpapers")),
                headers=b),
            "spec": client.post("/api/spec", json=cuerpo(layers=[{"src": str(foto)}]), headers=b),
            "recolor preview": client.post("/api/recolor/preview", json={"path": str(foto)}, headers=b),
            "recolor export": client.post("/api/recolor/export", json={"path": str(foto)}, headers=b),
            "recolor todas": client.post("/api/recolor/export-all", json={"path": str(foto)}, headers=b),
            "con dos puntos": client.get("/api/sources/thumbnail", params={
                "path": f"../{carpeta_a.name}/imagenes/propia.png"}, headers=b),
        }
        for caso, resp in rechazos.items():
            self.assertEqual(resp.status_code, 400, caso)
            self.assertIn("fuera de las carpetas permitidas", resp.json()["detail"], caso)
        self.assertEqual(client.get("/api/sources/used", headers=b).json()["paths"], [])
        self.assertEqual(sorted(p.name for p in carpeta_a.rglob("*") if p.is_file()), ["propia.png", "w.json"])

    def test_la_subida_cae_en_la_carpeta_de_quien_sube(self):
        imagen = io.BytesIO()
        Image.new("RGB", (8, 8)).save(imagen, format="PNG")
        resp = client.put("/api/imagenes", params={"nombre": "mia.png"}, content=imagen.getvalue(),
                          headers={access.ENCABEZADO: self.token(email="c@ejemplo.com")})
        carpeta = USUARIOS / paths.id_de_correo("c@ejemplo.com")
        self.addCleanup(shutil.rmtree, carpeta, True)
        self.assertEqual(resp.status_code, 201, resp.text)
        self.assertEqual(resp.json()["path"], "imagenes/mia.png")

    def test_configuracion_desde_el_entorno(self):
        with patch.dict(os.environ, {"PROUN_ACCESS_EQUIPO": "", "PROUN_ACCESS_AUD": ""}):
            self.assertIsNone(access.desde_entorno())
        with patch.dict(os.environ, {"PROUN_ACCESS_EQUIPO": self.EQUIPO, "PROUN_ACCESS_AUD": ""}):
            with self.assertRaises(RuntimeError):
                access.desde_entorno()
        with patch.dict(os.environ, {"PROUN_ACCESS_EQUIPO": self.EQUIPO, "PROUN_ACCESS_AUD": self.AUD}):
            self.assertEqual(access.desde_entorno().emisor, f"https://{self.EQUIPO}")


class CajasDeLaVistaPrevia(unittest.TestCase):
    """La vista previa dice dónde cayó cada capa (cabecera X-Proun-Cajas),
    para que el GUI pueda elegir y arrastrar capas sobre la imagen."""

    def test_una_caja_por_capa_en_fraccion_del_lienzo(self):
        capas_ = [{"shape": "rect", "position": [0.25, 0.5], "resize": {"size": [0.1, 0.1]}, "z": 1},
                  {"shape": "circle", "position": [0.75, 0.5]}]
        resp = client.post("/api/preview", json=cuerpo(layers=capas_, resolution="1920x1080"))
        self.assertEqual(resp.status_code, 200)
        cajas = json.loads(resp.headers["x-proun-cajas"])
        # La de z 1 se pinta al final: queda encima.
        self.assertEqual([c[0] for c in cajas], [1, 0])
        _, x, y, w, h = cajas[1]
        self.assertAlmostEqual(x + w / 2, 0.25, delta=0.01)
        self.assertAlmostEqual(y + h / 2, 0.5, delta=0.01)
        self.assertTrue(all(0 < c[3] <= 1 and 0 < c[4] <= 1 for c in cajas))


class TopeDeResolucion(unittest.TestCase):
    def test_preview_rechaza_un_lienzo_gigante(self):
        resp = client.post("/api/preview", json=cuerpo(resolution="8000x6000"))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("no puede pasar de", resp.json()["detail"])

    def test_recolor_rechaza_una_resolucion_gigante(self):
        resp = client.post("/api/recolor/preview",
                           json={"path": str(WALLPAPER), "resolution": "9000x9000"})
        self.assertEqual(resp.status_code, 400)

    def test_4k_y_celulares_entran(self):
        resp = client.post("/api/spec", json=cuerpo(resolution="3840x2160"))
        self.assertEqual(resp.status_code, 200)


class Opciones(unittest.TestCase):
    def test_coincide_con_las_constantes_del_motor(self):
        resp = client.get("/api/options")
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        self.assertEqual(datos["layout_modes"], list(layout.MODES))
        self.assertEqual(datos["recolor_modes"], list(recolor.MODES))
        self.assertEqual(datos["blend_modes"], list(blend.MODES))
        self.assertEqual(datos["shape_kinds"], list(shapes.KINDS))
        self.assertEqual(datos["colormaps"], list(recolor.COLORMAPS))
        self.assertEqual(datos["iso_figures"],
                         {nombre: list(rango) for nombre, rango in iso.FIGURAS.items()})


class FiguraIso(unittest.TestCase):
    def capa(self, **extra):
        return {"shape": {"kind": "iso", "figure": "penrose", "size": 5},
                "position": [0.5, 0.5], **extra}

    def test_preview_con_figura_iso(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[self.capa()]))
        self.assertEqual(resp.status_code, 200)

    def test_recolor_propio_de_la_capa_llega_al_motor(self):
        # Pydantic ignora en silencio las claves que el modelo no conoce: si
        # `recolor` no estuviera en LayerSpec, las dos vistas saldrían iguales.
        del_lote = client.post("/api/preview", json=cuerpo(layers=[self.capa()]))
        caras = client.post("/api/preview", json=cuerpo(layers=[self.capa(recolor={
            "mode": "colormap", "stops": ["#6b5e5a", "#3cb4b4", "#f08c50"],
        })]))
        self.assertEqual(caras.status_code, 200)
        self.assertNotEqual(del_lote.content, caras.content)

    def test_figura_invalida_da_400_en_espanol(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[
            {"shape": {"kind": "iso", "figure": "penrose", "size": 2}},
        ]))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("entero entre", resp.json()["detail"])


def bytes_de(imagen, formato, **opciones):
    buffer = io.BytesIO()
    imagen.save(buffer, format=formato, **opciones)
    return buffer.getvalue()


class Subida(unittest.TestCase):
    """PUT /api/imagenes (api/routes_imagenes.py): lo guardado siempre es una
    imagen vuelta a codificar, sin metadatos, dentro de imagenes/."""

    def setUp(self):
        shutil.rmtree(RAIZ / "imagenes", ignore_errors=True)

    def subir(self, datos, nombre="foto.jpg", **params):
        return client.put("/api/imagenes", params={"nombre": nombre, **params}, content=datos)

    def test_jpeg_sin_exif_y_enderezado(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # orientación: girar 90° para verla derecha
        exif[0x8825] = {1: "N", 2: (20.0, 40.0, 0.0)}  # GPS
        resp = self.subir(bytes_de(Image.new("RGB", (40, 20), (200, 30, 30)), "JPEG", exif=exif))
        self.assertEqual(resp.status_code, 201, resp.text)
        guardada = RAIZ / resp.json()["path"]
        self.assertEqual(guardada, RAIZ / "imagenes" / "foto.jpg")
        with Image.open(guardada) as imagen:
            self.assertEqual(imagen.size, (20, 40))
            self.assertEqual(len(imagen.getexif()), 0)
        self.assertEqual(resp.json()["bytes"], guardada.stat().st_size)

    def test_la_extension_la_decide_el_contenido(self):
        transparente = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        resp = self.subir(bytes_de(transparente, "PNG"), nombre="Mi Foto!.jpg")
        self.assertEqual(resp.status_code, 201, resp.text)
        self.assertEqual(resp.json()["name"], "mi_foto.png")
        with Image.open(RAIZ / resp.json()["path"]) as imagen:
            self.assertEqual((imagen.format, imagen.mode), ("PNG", "RGBA"))

    def test_webp_entra(self):
        resp = self.subir(bytes_de(Image.new("RGB", (16, 16)), "WEBP"), nombre="x.webp")
        self.assertEqual(resp.status_code, 201, resp.text)

    def test_mismo_nombre_no_pisa(self):
        datos = bytes_de(Image.new("RGB", (8, 8)), "PNG")
        nombres = [self.subir(datos, nombre="repetida.png").json()["name"] for _ in range(3)]
        self.assertEqual(nombres, ["repetida.png", "repetida_2.png", "repetida_3.png"])

    def test_album_saneado(self):
        resp = self.subir(bytes_de(Image.new("RGB", (8, 8)), "PNG"), album="Mis Fotos!")
        self.assertEqual(resp.json()["path"], "imagenes/mis_fotos/foto.png")
        self.assertEqual(self.subir(bytes_de(Image.new("RGB", (8, 8)), "PNG"), album="!!!").status_code, 400)

    def test_lo_que_no_es_imagen_permitida_da_415(self):
        casos = {
            "texto": b"<script>alert(1)</script>",
            "gif": bytes_de(Image.new("P", (8, 8)), "GIF"),
            "bmp": bytes_de(Image.new("RGB", (8, 8)), "BMP"),
            "jpeg truncado": bytes_de(Image.new("RGB", (64, 64)), "JPEG")[:40],
        }
        for caso, datos in casos.items():
            self.assertEqual(self.subir(datos).status_code, 415, caso)
        self.assertEqual(list((RAIZ / "imagenes").rglob("*.*")), [])

    def test_animada_da_415(self):
        cuadros = [Image.new("RGB", (8, 8), (i * 80, 0, 0)) for i in range(3)]
        datos = bytes_de(cuadros[0], "PNG", save_all=True, append_images=cuadros[1:])
        self.assertEqual(self.subir(datos, nombre="a.png").status_code, 415)

    def test_mas_de_40_mp_da_413_sin_decodificar(self):
        # 48 MP en blanco y negro: unos KB en disco, la bomba que frena el tope.
        datos = bytes_de(Image.new("1", (8000, 6000)), "PNG")
        self.assertLess(len(datos), 1_000_000)
        resp = self.subir(datos, nombre="bomba.png")
        self.assertEqual(resp.status_code, 413)
        self.assertIn("MP", resp.json()["detail"])

    def test_mas_de_25_mb_da_413(self):
        self.assertEqual(self.subir(b"\0" * (25 * 1024 * 1024 + 1)).status_code, 413)

        def por_trozos():
            for _ in range(26):
                yield b"\0" * (1024 * 1024)

        # Sin Content-Length: el tope se aplica leyendo.
        self.assertEqual(client.put("/api/imagenes", params={"nombre": "a.png"},
                                    content=por_trozos()).status_code, 413)

    def test_mas_de_1_mb_si_pasa(self):
        # El tope global de 1 MB del cuerpo no aplica a esta ruta.
        ruido = Image.frombytes("RGB", (700, 700), os.urandom(700 * 700 * 3))
        datos = bytes_de(ruido, "PNG")
        self.assertGreater(len(datos), 1_000_000)
        self.assertEqual(self.subir(datos, nombre="ruido.png").status_code, 201)

    def test_vacio_da_400(self):
        self.assertEqual(self.subir(b"").status_code, 400)

    def test_cuota_llena_da_507_y_no_escribe(self):
        with patch.dict(os.environ, {"PROUN_CUOTA_MB": "0"}):
            resp = self.subir(bytes_de(Image.new("RGB", (8, 8)), "PNG"))
        self.assertEqual(resp.status_code, 507)
        self.assertFalse(any((RAIZ / "imagenes").rglob("*.*")))

    def test_cuota_reporta_uso_y_tope(self):
        self.assertIsNone(client.get("/api/cuota").json()["tope"])
        with patch.dict(os.environ, {"PROUN_CUOTA_MB": "1024"}):
            datos = client.get("/api/cuota").json()
        self.assertEqual(datos["tope"], 1024 * 1024 * 1024)
        self.assertGreater(datos["usado"], 0)


class AlbumesYBorrado(unittest.TestCase):
    """GET /api/albumes, DELETE /api/imagenes y DELETE /api/wallpapers
    (api/routes_imagenes.py)."""

    def setUp(self):
        for sub in ("imagenes", "wallpapers"):
            shutil.rmtree(RAIZ / sub, ignore_errors=True)
            (RAIZ / sub).mkdir()

    def imagen(self, ruta, color=(0, 0, 0)):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8), color).save(ruta)
        return ruta

    def test_lista_albumes_y_sueltas(self):
        self.imagen(RAIZ / "imagenes" / "suelta.png")
        self.imagen(RAIZ / "imagenes" / "museos" / "a.png")
        self.imagen(RAIZ / "imagenes" / "museos" / "b.png")
        (RAIZ / "imagenes" / "notas.txt").write_text("no cuenta")
        datos = client.get("/api/albumes").json()
        self.assertEqual(datos, {"albumes": [{"nombre": "museos", "imagenes": 2}], "sueltas": 1})

    def test_borrar_imagen_y_album_vacio(self):
        a = self.imagen(RAIZ / "imagenes" / "museos" / "a.png")
        b = self.imagen(RAIZ / "imagenes" / "museos" / "b.png")
        self.assertEqual(client.delete("/api/imagenes", params={"path": str(a)}).status_code, 200)
        self.assertFalse(a.exists())
        self.assertTrue(b.parent.is_dir())
        client.delete("/api/imagenes", params={"path": str(b)})
        self.assertFalse(b.parent.exists())
        self.assertTrue((RAIZ / "imagenes").is_dir())

    def test_borrar_lo_que_ya_no_existe_da_404(self):
        resp = client.delete("/api/imagenes", params={"path": str(RAIZ / "imagenes" / "nada.png")})
        self.assertEqual(resp.status_code, 404)

    def test_cada_ruta_borra_solo_en_su_carpeta(self):
        wallpaper = self.imagen(RAIZ / "wallpapers" / "w.png")
        imagen = self.imagen(RAIZ / "imagenes" / "i.png")
        json_ = RAIZ / "wallpapers" / "w.json"
        json_.write_text("{}")
        casos = {
            "wallpaper por imagenes": ("/api/imagenes", wallpaper),
            "imagen por wallpapers": ("/api/wallpapers", imagen),
            "json": ("/api/wallpapers", json_),
            "carpeta": ("/api/imagenes", RAIZ / "imagenes"),
            "fuera de la carpeta del usuario": ("/api/imagenes", ARCHIVOS[0]),
        }
        for caso, (ruta, archivo) in casos.items():
            self.assertEqual(client.delete(ruta, params={"path": str(archivo)}).status_code, 400, caso)
        for archivo in (wallpaper, imagen, json_, ARCHIVOS[0]):
            self.assertTrue(archivo.exists())

    def test_borrar_no_deja_la_imagen_vieja_en_cache(self):
        ruta = self.imagen(RAIZ / "imagenes" / "misma.png", (255, 0, 0))
        self.assertEqual(loading.load(ruta).getpixel((0, 0))[:3], (255, 0, 0))
        client.delete("/api/imagenes", params={"path": str(ruta)})
        self.imagen(ruta, (0, 0, 255))
        self.assertEqual(loading.load(ruta).getpixel((0, 0))[:3], (0, 0, 255))

    def test_wallpaper_sin_imagenes_se_va_con_su_json(self):
        carpeta = RAIZ / "wallpapers" / "320x200" / "atardecer"
        principal = self.imagen(carpeta / "atardecer.png")
        variante = self.imagen(carpeta / "atardecer_inferno.png")
        (carpeta / "atardecer.json").write_text("{}")
        client.delete("/api/wallpapers", params={"path": str(principal)})
        self.assertTrue(variante.exists())
        client.delete("/api/wallpapers", params={"path": str(variante)})
        # Sin imágenes: se van la carpeta, su JSON y la de la resolución, vacía.
        self.assertFalse((RAIZ / "wallpapers" / "320x200").exists())
        self.assertTrue((RAIZ / "wallpapers").is_dir())

    def test_carpeta_con_subcarpetas_no_se_borra_entera(self):
        # Formato plano del CLI: imágenes sueltas junto a carpetas de otros wallpapers.
        resolucion = RAIZ / "wallpapers" / "1920x1080"
        suelta = self.imagen(resolucion / "wp_0001.png")
        otro = self.imagen(resolucion / "otro" / "otro.png")
        client.delete("/api/wallpapers", params={"path": str(suelta)})
        self.assertTrue(otro.exists())


class Fuentes(unittest.TestCase):
    def test_lista_igual_que_loading_expand(self):
        resp = client.get("/api/sources", params={"path": str(FUENTES)})
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        esperado = {rel(p) for p in loading.expand([str(FUENTES)])}
        self.assertEqual({img["path"] for img in datos["images"]}, esperado)
        self.assertEqual(datos["count"], len(esperado))


class Miniaturas(unittest.TestCase):
    def test_devuelve_un_png_chico(self):
        resp = client.get("/api/sources/thumbnail", params={"path": str(ARCHIVOS[0])})
        self.assertEqual(resp.status_code, 200)
        imagen = Image.open(io.BytesIO(resp.content))
        self.assertLessEqual(max(imagen.size), 160)


class Preview(unittest.TestCase):
    def test_refleja_un_cambio_de_layout(self):
        a = client.post("/api/preview", json=cuerpo(layout_mode="scatter"))
        b = client.post("/api/preview", json=cuerpo(layout_mode="grid"))
        self.assertEqual(a.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_es_reproducible(self):
        a = client.post("/api/preview", json=cuerpo())
        b = client.post("/api/preview", json=cuerpo())
        self.assertEqual(a.content, b.content)

    def test_una_imagen_rotada_da_un_resultado_distinto(self):
        recto = cuerpo(layers=capas({}, {}))
        girado = cuerpo(layers=capas({"rotate": {"angles": [90]}}, {}))
        a = client.post("/api/preview", json=recto)
        b = client.post("/api/preview", json=girado)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_una_posicion_explicita_ubica_la_capa_ahi(self):
        # Dos posiciones bien separadas tienen que dar composiciones
        # distintas; si position no llegara al motor, darían lo mismo.
        arriba_izq = cuerpo(layers=capas({"position": [0.1, 0.1]}))
        abajo_der = cuerpo(layers=capas({"position": [0.9, 0.9]}))
        a = client.post("/api/preview", json=arriba_izq)
        b = client.post("/api/preview", json=abajo_der)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_z_alto_pinta_encima(self):
        # Dos capas centradas en el mismo punto exacto, cada una con su
        # propio color: la de z más alto tiene que quedar arriba (se ve su
        # color en el centro), sin importar en qué orden se sortearon.
        centro = {"position": [0.5, 0.5]}
        arriba_azul = cuerpo(layers=capas(
            {**centro, "z": -5, "color": "#ff0000"},
            {**centro, "z": 5, "color": "#2244ff"},
        ))
        resp = client.post("/api/preview", json=arriba_azul)
        self.assertEqual(resp.status_code, 200)
        imagen = Image.open(io.BytesIO(resp.content))
        r, g, b = imagen.getpixel((imagen.width // 2, imagen.height // 2))[:3]
        self.assertGreater(b, r)

        arriba_roja = cuerpo(layers=capas(
            {**centro, "z": 5, "color": "#ff0000"},
            {**centro, "z": -5, "color": "#2244ff"},
        ))
        resp2 = client.post("/api/preview", json=arriba_roja)
        imagen2 = Image.open(io.BytesIO(resp2.content))
        r2, g2, b2 = imagen2.getpixel((imagen2.width // 2, imagen2.height // 2))[:3]
        self.assertGreater(r2, b2)

    def test_caleidoscopio_no_revienta_y_cambia_el_resultado(self):
        sin_repeat = cuerpo(layers=capas({}))
        con_caleidoscopio = cuerpo(
            layers=capas({"repeat": {"pivot": [0.5, 0], "sectors": 4}})
        )
        a = client.post("/api/preview", json=sin_repeat)
        b = client.post("/api/preview", json=con_caleidoscopio)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_un_crop_distinto_cambia_el_resultado(self):
        libre = cuerpo(layers=capas({}))
        cuadrado = cuerpo(layers=capas({"crop": {"aspect": "1:1"}}))
        a = client.post("/api/preview", json=libre)
        b = client.post("/api/preview", json=cuadrado)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_resize_por_capa_cambia_el_resultado(self):
        chica = cuerpo(layers=capas({"resize": {"size": [0.1, 0.1]}}))
        grande = cuerpo(layers=capas({"resize": {"size": [0.8, 0.8]}}))
        a = client.post("/api/preview", json=chica)
        b = client.post("/api/preview", json=grande)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_stain_por_capa_cambia_el_resultado(self):
        sin_mancha = cuerpo(layers=capas({}))
        manchada = cuerpo(layers=capas({"stain": {"amount": 0.9}}))
        a = client.post("/api/preview", json=sin_mancha)
        b = client.post("/api/preview", json=manchada)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_finish_por_capa_cambia_el_resultado(self):
        sin_acabado = cuerpo(layers=capas({}))
        con_vineta = cuerpo(layers=capas({"finish": {"vignette": 0.9}}))
        a = client.post("/api/preview", json=sin_acabado)
        b = client.post("/api/preview", json=con_vineta)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_una_figura_sola_no_revienta(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[{"shape": "circle"}]))
        self.assertEqual(resp.status_code, 200)
        Image.open(io.BytesIO(resp.content))  # no tira, es un PNG real

    def test_un_texto_solo_no_revienta(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[{"text": "PROUN"}]))
        self.assertEqual(resp.status_code, 200)
        Image.open(io.BytesIO(resp.content))

    def test_dos_textos_distintos_dan_resultados_distintos(self):
        a = client.post("/api/preview", json=cuerpo(layers=[{"text": "PROUN"}]))
        b = client.post("/api/preview", json=cuerpo(layers=[{"text": "OTRO"}]))
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_background_explicito_cambia_el_resultado(self):
        auto = cuerpo()
        rojo = cuerpo(background={"solid": "#ff0000"})
        a = client.post("/api/preview", json=auto)
        b = client.post("/api/preview", json=rojo)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)

    def test_la_vista_previa_respeta_el_aspecto_del_canvas(self):
        vertical = cuerpo(resolution="1080x1920")
        resp = client.post("/api/preview", json=vertical)
        self.assertEqual(resp.status_code, 200)
        imagen = Image.open(io.BytesIO(resp.content))
        self.assertGreater(imagen.height, imagen.width)
        self.assertLessEqual(max(imagen.size), 480)

    def test_finish_explicito_cambia_el_resultado(self):
        sin_acabado = cuerpo()
        con_vineta = cuerpo(finish={"vignette": 0.8})
        a = client.post("/api/preview", json=sin_acabado)
        b = client.post("/api/preview", json=con_vineta)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(a.content, b.content)


class CacheDeGeometria(unittest.TestCase):
    def setUp(self):
        cache.clear()

    def test_no_rehace_geometria_si_solo_cambia_el_color(self):
        with patch.object(compose, "prepare", wraps=compose.prepare) as prep, \
             patch.object(compose, "render", wraps=compose.render) as rend:
            client.post("/api/preview", json=cuerpo(color="#3ba7ff"))
            client.post("/api/preview", json=cuerpo(color="#ff0000"))
            self.assertEqual(prep.call_count, 1)
            self.assertEqual(rend.call_count, 2)

    def test_no_rehace_geometria_si_solo_cambia_el_recolor(self):
        # Este es el caso que justifica un hash de geometría propio en vez de
        # reusar naming.content_hash tal cual: recolor sí participa de ese
        # hash (para nombrar bien los exports) pero no de la geometría.
        with patch.object(compose, "prepare", wraps=compose.prepare) as prep:
            client.post("/api/preview", json=cuerpo(recolor_mode="duotone"))
            client.post("/api/preview", json=cuerpo(recolor_mode="tint"))
            self.assertEqual(prep.call_count, 1)

    def test_no_rehace_geometria_si_solo_cambia_opacity_o_blend(self):
        with patch.object(compose, "prepare", wraps=compose.prepare) as prep:
            client.post("/api/preview", json=cuerpo(layers=capas({"opacity": 1.0})))
            client.post("/api/preview", json=cuerpo(layers=capas({"opacity": 0.4})))
            client.post("/api/preview", json=cuerpo(layers=capas({"opacity": 0.4, "blend": "screen"})))
            self.assertEqual(prep.call_count, 1)

    def test_si_cambia_el_layout_si_rehace_geometria(self):
        with patch.object(compose, "prepare", wraps=compose.prepare) as prep:
            client.post("/api/preview", json=cuerpo(layout_mode="scatter"))
            client.post("/api/preview", json=cuerpo(layout_mode="grid"))
            self.assertEqual(prep.call_count, 2)

    def test_si_cambia_rotate_si_rehace_geometria(self):
        with patch.object(compose, "prepare", wraps=compose.prepare) as prep:
            client.post("/api/preview", json=cuerpo(layers=capas({})))
            client.post("/api/preview", json=cuerpo(layers=capas({"rotate": {"angles": [90]}})))
            self.assertEqual(prep.call_count, 2)


class Mosaico(unittest.TestCase):
    """`compose._shape_layer` salta el resize automático al hueco del layout
    cuando la capa pide `mosaic` sin su propio `resize` (arranca del tamaño
    nativo del archivo). Con una foto real eso disparaba capas de decenas de
    miles de px. `_build_spec` le agrega un `resize.max_side` de compensación
    antes de que el motor vea el spec; estos tests cubren esa compensación,
    no el mosaico del motor en sí (eso ya lo prueba `tests/test_mosaic.py`)."""

    def test_agrega_resize_de_compensacion(self):
        body = PreviewRequest(layers=[LayerSpec(src=str(GRANDE), mosaic={"grid": [3, 3]})])
        built = _build_spec(body, "800x600")
        self.assertIsNotNone(built.sources[0].resize)
        self.assertIn("max_side", built.sources[0].resize)

    def test_no_toca_capas_sin_mosaico(self):
        body = PreviewRequest(layers=[LayerSpec(src=str(GRANDE))])
        built = _build_spec(body, "800x600")
        self.assertIsNone(built.sources[0].resize)

    def test_respeta_un_resize_propio(self):
        body = PreviewRequest(layers=[LayerSpec(
            src=str(GRANDE), mosaic={"grid": [3, 3]}, resize={"max_side": 111},
        )])
        built = _build_spec(body, "800x600")
        self.assertEqual(built.sources[0].resize, {"max_side": 111})

    def test_no_toca_capas_sin_grid_explicito(self):
        capa = {"src": str(GRANDE), "mosaic": {"size": [400, 400]}}
        resultado = _sin_explosion_de_mosaico(capa, 800)
        self.assertNotIn("resize", resultado)

    def test_el_resultado_final_no_explota_de_tamano(self):
        # Reproduce el bug real: antes de la compensación, una foto de
        # 3000x2000 con grid [3,3] terminaba en decenas de miles de px.
        body = PreviewRequest(layers=[LayerSpec(src=str(GRANDE), mosaic={"grid": [3, 3]})])
        built = _build_spec(body, "800x600")
        current = compose.plan(built, built.seeds[0])
        shaped = compose.prepare(built, current, built.resolutions[0])
        ancho, alto = shaped[0].tonal.size
        # Generoso a propósito: el punto es "no explota", no un tamaño exacto.
        self.assertLess(ancho, 800 * 3)
        self.assertLess(alto, 600 * 3)


class Errores(unittest.TestCase):
    def test_sin_capas_da_400_con_el_mensaje_en_espanol(self):
        resp = client.post("/api/preview", json=cuerpo(layers=[]))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("imagen", resp.json()["detail"])


class Export(unittest.TestCase):
    """Cada export desde el GUI arma su propia carpeta dentro de
    wallpapers/<resolución>/, con la imagen y su spec adentro: ver
    api/routes_render.py::_wallpaper_paths."""

    def test_da_una_imagen_real_en_la_resolucion_pedida(self):
        # output apunta dentro de RAIZ (que tearDownModule ya limpia) para no
        # escribir en el wallpapers/ real del repo al correr los tests.
        salida = RAIZ / "salida"
        resp = client.post("/api/export", json=cuerpo(
            resolution="320x200", output=str(salida),
        ))
        self.assertEqual(resp.status_code, 200)
        imagen = Image.open(io.BytesIO(resp.content))
        self.assertEqual(imagen.size, (320, 200))
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertTrue(destino.is_file())
        self.assertTrue(destino.is_relative_to(salida))

    def test_sin_nombre_usa_color_y_semilla(self):
        salida = RAIZ / "sin_nombre"
        resp = client.post("/api/export", json=cuerpo(
            resolution="320x200", output=str(salida), seed=999999,
        ))
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertEqual(destino.parent.name, "wp_3ba7ff_999999")
        self.assertEqual(destino.name, "wp_3ba7ff_999999.png")

    def test_la_carpeta_lleva_tambien_el_json_de_la_spec(self):
        salida = RAIZ / "con_json"
        resp = client.post("/api/export", json=cuerpo(resolution="320x200", output=str(salida)))
        destino = (RAIZ / resp.headers["x-export-path"])
        json_path = destino.with_suffix(".json")
        self.assertTrue(json_path.is_file())
        guardado = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(guardado["resolutions"], ["320x200"])
        # `src` relativo al propio JSON: sin rutas del servidor, y la CLI
        # (`--spec`, que las resuelve junto al archivo) lo lee tal cual.
        self.assertFalse(Path(guardado["sources"][0]["src"]).is_absolute())
        reconstruida = spec_module.build(spec_module.load(json_path))
        self.assertEqual(Path(reconstruida.sources[0].src).resolve(), Path(ARCHIVOS[0]).resolve())

    def test_nombre_propio_sanea_la_carpeta(self):
        salida = RAIZ / "con_nombre"
        resp = client.post("/api/export", json=cuerpo(
            resolution="320x200", output=str(salida), name="¡Atardecer Rojo!",
        ))
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertEqual(destino.parent.name, "atardecer_rojo")
        self.assertEqual(destino.name, "atardecer_rojo.png")

    def test_exportar_dos_veces_con_el_mismo_nombre_pisa_la_carpeta(self):
        salida = RAIZ / "repetido"
        primero = client.post("/api/export", json=cuerpo(
            resolution="320x200", output=str(salida), name="mismo",
        ))
        segundo = client.post("/api/export", json=cuerpo(
            resolution="320x200", output=str(salida), name="mismo", color="#d94f3d",
        ))
        self.assertEqual(
            (RAIZ / primero.headers["x-export-path"]).parent,
            (RAIZ / segundo.headers["x-export-path"]).parent,
        )
        carpeta = (RAIZ / segundo.headers["x-export-path"]).parent
        self.assertEqual(len(list(carpeta.iterdir())), 2)  # imagen + json, no acumula


class Spec(unittest.TestCase):
    """La spec del GUI actual como JSON, para reconstruir el wallpaper fuera
    del GUI o volver a importarla después: ver api/routes_render.py::_spec_dict."""

    def test_forma_del_dict(self):
        resp = client.post("/api/spec", json=cuerpo(resolution="800x600"))
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        self.assertEqual(datos["resolutions"], ["800x600"])
        self.assertEqual(datos["colors"], ["#3ba7ff"])
        self.assertEqual(datos["seeds"], [424242])
        self.assertEqual(datos["layout"], {"mode": "scatter"})
        self.assertEqual(datos["defaults"], {"recolor": {"mode": "duotone"}})
        self.assertEqual(len(datos["sources"]), len(ARCHIVOS))

    def test_lo_que_devuelve_lo_puede_reconstruir_spec_build(self):
        # La prueba real de "sirve para reconstruir": el propio motor tiene
        # que poder volver a leerla, igual que --spec en la CLI.
        resp = client.post("/api/spec", json=cuerpo(layers=capas({"z": 3})))
        datos = resp.json()
        # Las rutas salen relativas a la carpeta del usuario, sin nada del
        # servidor: ancladas ahí, el motor la reconstruye.
        self.assertEqual(datos["sources"][0]["src"], rel(ARCHIVOS[0]))
        self.assertNotIn(str(USUARIOS), json.dumps(datos["sources"]))
        for capa in datos["sources"]:
            capa["src"] = str(RAIZ / capa["src"])
        reconstruida = spec_module.build(datos)
        self.assertEqual(reconstruida.sources[0].z, 3)

    def test_capas_de_figura_y_texto_tambien_se_reconstruyen(self):
        resp = client.post("/api/spec", json=cuerpo(
            layers=[{"shape": "circle"}, {"text": "PROUN"}],
        ))
        datos = resp.json()
        reconstruida = spec_module.build(datos)
        self.assertEqual(len(reconstruida.sources), 2)

    def test_sin_capas_da_400_en_espanol(self):
        resp = client.post("/api/spec", json=cuerpo(layers=[]))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("imagen", resp.json()["detail"])


class Recolor(unittest.TestCase):
    """Repinta un wallpaper YA exportado (WALLPAPER), sin pasar por
    layers/compose: ver api/routes_recolor.py y recolorear.py."""

    def test_preview_usa_inferno_por_defecto(self):
        con_name = client.post("/api/recolor/preview",
                               json={"path": str(WALLPAPER), "name": "inferno"})
        sin_name = client.post("/api/recolor/preview", json={"path": str(WALLPAPER)})
        self.assertEqual(sin_name.status_code, 200)
        self.assertEqual(con_name.content, sin_name.content)

    def test_preview_respeta_el_name(self):
        inferno = client.post("/api/recolor/preview",
                              json={"path": str(WALLPAPER), "name": "inferno"})
        viridis = client.post("/api/recolor/preview",
                              json={"path": str(WALLPAPER), "name": "viridis"})
        self.assertEqual(viridis.status_code, 200)
        self.assertNotEqual(inferno.content, viridis.content)

    def test_preview_respeta_stops_propios(self):
        resp = client.post("/api/recolor/preview", json={
            "path": str(WALLPAPER), "stops": ["#000000", "#ffffff"],
        })
        otro = client.post("/api/recolor/preview", json={
            "path": str(WALLPAPER), "stops": ["#3ba7ff", "#d94f3d"],
        })
        self.assertEqual(resp.status_code, 200)
        self.assertNotEqual(resp.content, otro.content)

    def test_preview_archivo_inexistente_da_400_en_espanol(self):
        resp = client.post("/api/recolor/preview",
                           json={"path": str(FUENTES / "no_existe.png")})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("no existe", resp.json()["detail"])

    def test_preview_name_invalido_da_400(self):
        resp = client.post("/api/recolor/preview",
                           json={"path": str(WALLPAPER), "name": "arcoiris"})
        self.assertEqual(resp.status_code, 400)

    def test_export_guarda_junto_al_original_con_sufijo(self):
        origen = RAIZ / "propio.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export", json={"path": str(origen)})
        self.assertEqual(resp.status_code, 200)
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertEqual(destino, origen.with_stem("propio_inferno"))
        self.assertTrue(destino.is_file())

    def test_preview_mode_invert_da_el_negativo(self):
        colormap = client.post("/api/recolor/preview", json={"path": str(WALLPAPER)})
        invertido = client.post("/api/recolor/preview",
                                json={"path": str(WALLPAPER), "mode": "invert"})
        self.assertEqual(invertido.status_code, 200)
        self.assertNotEqual(colormap.content, invertido.content)

    def test_export_invert_da_sufijo_invertido(self):
        origen = RAIZ / "negativo.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export", json={"path": str(origen), "mode": "invert"})
        self.assertEqual(resp.status_code, 200)
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertEqual(destino, origen.with_stem("negativo_invertido"))
        self.assertTrue(destino.is_file())

    def test_preview_kmeans_con_y_sin_degradado(self):
        medios = client.post("/api/recolor/preview",
                             json={"path": str(WALLPAPER), "mode": "kmeans", "colors": 4})
        pintado = client.post("/api/recolor/preview", json={
            "path": str(WALLPAPER), "mode": "kmeans", "colors": 4, "name": "viridis",
        })
        self.assertEqual(medios.status_code, 200)
        self.assertEqual(pintado.status_code, 200)
        self.assertNotEqual(medios.content, pintado.content)
        colores = Image.open(io.BytesIO(medios.content)).convert("RGB").getcolors()
        self.assertLessEqual(len(colores), 4)

    def test_preview_kmeans_invalido_da_400(self):
        resp = client.post("/api/recolor/preview",
                           json={"path": str(WALLPAPER), "mode": "kmeans", "smooth": 4})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("impar", resp.json()["detail"])

    def test_export_kmeans_y_channels_dan_su_sufijo(self):
        origen = RAIZ / "raster.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        for cuerpo_extra, sufijo in (
            ({"mode": "kmeans", "colors": 5}, "kmeans5"),
            ({"mode": "kmeans", "colors": 5, "name": "magma"}, "kmeans5_magma"),
            ({"mode": "channels", "channels": {"c": [1.2, 0]}}, "canales"),
        ):
            with self.subTest(sufijo=sufijo):
                resp = client.post("/api/recolor/export", json={"path": str(origen), **cuerpo_extra})
                self.assertEqual(resp.status_code, 200)
                destino = (RAIZ / resp.headers["x-export-path"])
                self.assertEqual(destino, origen.with_stem(f"raster_{sufijo}"))
                self.assertTrue(destino.is_file())

    def test_preview_channels_mezclados_da_400(self):
        resp = client.post("/api/recolor/preview", json={
            "path": str(WALLPAPER), "mode": "channels", "channels": {"r": 1, "k": 1},
        })
        self.assertEqual(resp.status_code, 400)

    def test_preview_achica_y_export_no(self):
        from api.routes_recolor import VISTA_PREVIA_LADO
        origen = RAIZ / "grande.png"
        Image.linear_gradient("L").resize((2400, 1200)).convert("RGB").save(origen)
        vista = client.post("/api/recolor/preview", json={"path": str(origen)})
        self.assertEqual(Image.open(io.BytesIO(vista.content)).size,
                         (VISTA_PREVIA_LADO, VISTA_PREVIA_LADO // 2))
        export = client.post("/api/recolor/export", json={"path": str(origen)})
        self.assertEqual(Image.open(io.BytesIO(export.content)).size, (2400, 1200))

    def test_efectos_despues_de_recolorear(self):
        """El semitono va después del colormap: sin tinta ni papel propios,
        la vista previa queda en los dos colores del semitono, no en inferno."""
        resp = client.post("/api/recolor/preview", json={
            "path": str(WALLPAPER), "finish": {"halftone": {"cell": 0.05}},
        })
        self.assertEqual(resp.status_code, 200)
        colores = Image.open(io.BytesIO(resp.content)).convert("RGB").getcolors()
        self.assertEqual({c for _, c in colores}, {(20, 18, 16), (242, 239, 232)})

    def test_cada_efecto_tiene_su_sufijo(self):
        """Los efectos de `efectos.py` llevan su nombre en el archivo; solo los
        ajustes de `finish.py` se juntan como "acabado"."""
        from api.routes_recolor import _EFECTOS
        from proun.ops import finish
        basicos = {"vignette", "grain", "blur", "contrast", "brightness", "saturation", "overlay", "stain"}
        self.assertEqual(set(_EFECTOS), finish._KEYS - basicos)

    def test_efecto_invalido_da_400(self):
        resp = client.post("/api/recolor/preview", json={
            "path": str(WALLPAPER), "finish": {"median": 4},
        })
        self.assertEqual(resp.status_code, 400)

    def test_export_con_efectos_lleva_su_sufijo(self):
        origen = RAIZ / "trama.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export", json={
            "path": str(origen), "finish": {"dither": 2, "shift": 0.01, "vignette": 0.2},
        })
        self.assertEqual(resp.status_code, 200)
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertEqual(destino, origen.with_stem("trama_inferno_acabado_desfase_tramado"))

    def test_export_all_aplica_los_efectos_a_cada_variante(self):
        origen = RAIZ / "todas_trama.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export-all", json={
            "path": str(origen), "finish": {"dither": 2},
        })
        self.assertEqual(resp.status_code, 200)
        rutas = [RAIZ / r for r in resp.json()["paths"]]
        self.assertIn(origen.with_stem("todas_trama_invertido_tramado"), rutas)
        with Image.open(origen.with_stem("todas_trama_inferno_tramado")) as im:
            self.assertEqual({c for _, c in im.convert("RGB").getcolors()},
                             {(0, 0, 0), (255, 255, 255)})

    def test_preview_mode_none_no_recolorea(self):
        # Sin escala de color: el resultado tiene que ser igual al original
        # (más allá de rotar/redimensionar, que acá no se pide).
        resp = client.post("/api/recolor/preview", json={"path": str(WALLPAPER), "mode": "none"})
        self.assertEqual(resp.status_code, 200)
        with Image.open(WALLPAPER) as original:
            self.assertEqual(Image.open(io.BytesIO(resp.content)).convert("RGB").tobytes(),
                             original.convert("RGB").tobytes())

    def test_preview_mode_none_si_respeta_geometria(self):
        rectangular = RAIZ / "rectangular_none.png"
        Image.linear_gradient("L").resize((90, 60)).convert("RGB").save(rectangular)
        resp = client.post("/api/recolor/preview",
                           json={"path": str(rectangular), "mode": "none", "angle": 90})
        imagen = Image.open(io.BytesIO(resp.content))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(imagen.size, (60, 90))

    def test_export_invert_value_da_sufijo_tonos_invertidos(self):
        origen = RAIZ / "foto.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export", json={"path": str(origen), "mode": "invert_value"})
        self.assertEqual(resp.status_code, 200)
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertEqual(destino, origen.with_stem("foto_tonos_invertidos"))
        self.assertTrue(destino.is_file())

    def test_export_mode_none_da_sufijo_redimensionado(self):
        origen = RAIZ / "sin_color.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export", json={"path": str(origen), "mode": "none"})
        self.assertEqual(resp.status_code, 200)
        destino = (RAIZ / resp.headers["x-export-path"])
        self.assertEqual(destino, origen.with_stem("sin_color_redimensionado"))
        self.assertTrue(destino.is_file())

    def test_preview_angle_90_cambia_el_tamano(self):
        # Un rectángulo (no cuadrado) delata el giro: ancho y alto se cruzan.
        rectangular = RAIZ / "rectangular.png"
        Image.linear_gradient("L").resize((90, 60)).convert("RGB").save(rectangular)
        resp = client.post("/api/recolor/preview",
                           json={"path": str(rectangular), "angle": 90})
        imagen = Image.open(io.BytesIO(resp.content))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(imagen.size, (60, 90))

    def test_preview_angle_invalido_da_400(self):
        resp = client.post("/api/recolor/preview", json={"path": str(WALLPAPER), "angle": 45})
        self.assertEqual(resp.status_code, 400)

    def test_preview_flip_cambia_el_resultado(self):
        # WALLPAPER es un degradado de arriba a abajo (uniforme en cada
        # fila): voltear horizontal no cambiaría nada, voltear vertical sí.
        sin_voltear = client.post("/api/recolor/preview", json={"path": str(WALLPAPER)})
        volteada = client.post("/api/recolor/preview",
                               json={"path": str(WALLPAPER), "flip_v": True})
        self.assertNotEqual(sin_voltear.content, volteada.content)

    def test_preview_resolution_encaja_al_tamano_pedido(self):
        resp = client.post("/api/recolor/preview",
                           json={"path": str(WALLPAPER), "resolution": "40x40"})
        imagen = Image.open(io.BytesIO(resp.content))
        self.assertEqual(imagen.size, (40, 40))

    def test_preview_resolution_invalida_da_400(self):
        resp = client.post("/api/recolor/preview",
                           json={"path": str(WALLPAPER), "resolution": "no_valido"})
        self.assertEqual(resp.status_code, 400)

    def test_export_all_guarda_todas_las_variantes_junto_al_original(self):
        origen = RAIZ / "todas.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export-all", json={"path": str(origen)})
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        self.assertEqual(datos["folder"], rel(origen.parent))
        self.assertEqual(len(datos["paths"]), len(recolor.COLORMAPS) + 1)
        for ruta in datos["paths"]:
            self.assertTrue((RAIZ / ruta).is_file())
        nombres = {Path(ruta).stem for ruta in datos["paths"]}
        self.assertIn("todas_inferno", nombres)
        self.assertIn("todas_invertido", nombres)

    def test_export_all_respeta_rotar_y_redimensionar(self):
        origen = RAIZ / "todas_geo.png"
        Image.linear_gradient("L").resize((32, 32)).convert("RGB").save(origen)
        resp = client.post("/api/recolor/export-all", json={
            "path": str(origen), "angle": 90, "resolution": "50x60",
        })
        self.assertEqual(resp.status_code, 200)
        for ruta in resp.json()["paths"]:
            with Image.open(RAIZ / ruta) as im:
                self.assertEqual(im.size, (50, 60))


if __name__ == "__main__":
    unittest.main()
