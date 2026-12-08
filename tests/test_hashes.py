"""Pruebas de scripts/hashes.py, sin red: PyPI se reemplaza por un dict."""

import unittest
from pathlib import Path

from scripts.hashes import con_hashes

RAIZ = Path(__file__).resolve().parent.parent

FALSOS = {("uno", "1.0"): ["bb", "aa"], ("dos", "2.1"): ["cc"]}


def consultar(nombre, version):
    return FALSOS[(nombre, version)]


class ConHashes(unittest.TestCase):
    def test_agrega_hashes_ordenados_y_deja_comentarios(self):
        texto = "# cabecera\n\nuno==1.0\ndos==2.1\n"
        self.assertEqual(con_hashes(texto, consultar), (
            "# cabecera\n\n"
            "uno==1.0 \\\n    --hash=sha256:aa \\\n    --hash=sha256:bb\n"
            "dos==2.1 \\\n    --hash=sha256:cc\n"
        ))

    def test_renovar_tira_los_hashes_viejos(self):
        viejo = "uno==1.0 \\\n    --hash=sha256:zz\n"
        self.assertEqual(con_hashes(viejo, consultar), "uno==1.0 \\\n    --hash=sha256:aa \\\n    --hash=sha256:bb\n")

    def test_es_idempotente(self):
        una = con_hashes("uno==1.0\ndos==2.1\n", consultar)
        self.assertEqual(con_hashes(una, consultar), una)

    def test_rechaza_lo_que_no_esta_fijado(self):
        for linea in ("uno>=1.0", "uno==1.0; sys_platform == 'win32'", "uno[extra]==1.0"):
            with self.assertRaises(ValueError, msg=linea):
                con_hashes(linea, consultar)

    def test_rechaza_version_sin_archivos(self):
        with self.assertRaises(ValueError):
            con_hashes("uno==1.0", lambda n, v: [])


class RequirementsDelServidor(unittest.TestCase):
    def test_cada_paquete_lleva_hash(self):
        """La imagen instala con --require-hashes: una línea sin hash la
        rompería en el siguiente despliegue."""
        lineas = (RAIZ / "requirements-servidor.txt").read_text(encoding="utf-8").splitlines()
        paquetes = [i for i, l in enumerate(lineas) if "==" in l and not l.startswith("#")]
        self.assertTrue(paquetes)
        for i in paquetes:
            self.assertTrue(lineas[i].endswith(" \\") and lineas[i + 1].strip().startswith("--hash=sha256:"),
                            lineas[i])


if __name__ == "__main__":
    unittest.main()
