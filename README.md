![Made with Python](https://raw.githubusercontent.com/RemiH06/ReadMyWidgets/main/badges/made-with-python.svg)

```ascii
██████╗ ██████╗  ██████╗ ██╗   ██╗███╗   ██╗
██╔══██╗██╔══██╗██╔═══██╗██║   ██║████╗  ██║
██████╔╝██████╔╝██║   ██║██║   ██║██╔██╗ ██║
██╔═══╝ ██╔══██╗██║   ██║██║   ██║██║╚██╗██║
██║     ██║  ██║╚██████╔╝╚██████╔╝██║ ╚████║
╚═╝     ╚═╝  ╚═╝ ╚═════╝  ╚═════╝ ╚═╝  ╚═══╝

       by RemLam (@RemiH06)          version 3.0
```

![Maintained](https://img.shields.io/badge/Maintained%3F-yes-green.svg?style=for-the-badge)
![MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=for-the-badge)

### General Description

En 1919, exiliado de la pintura por decreto propio, El Lissitzky empezó a llamar
Proun a unos objetos que no eran ni cuadros ni edificios: *Projects for the
Affirmation of the New*, decía la sigla rusa, aunque él prefería explicarlo
como "la estación de trasbordo entre la pintura y la arquitectura". Un Proun no
representaba nada; era una estructura que existía en varios planos a la vez,
girando sobre un eje que el espectador tenía que completar caminando alrededor
del cuadro. Klutsis, Ródchenko y Kulagina llevaron el mismo principio al
fotomontaje: fragmentos fotográficos ajenos, aplanados a una sola tinta,
obligados a compartir una superficie que ninguno de ellos pedía compartir.

Esta herramienta hace ese trasbordo con el archivo personal de quien la usa.
Toma imágenes de orígenes irreconciliables (una radiografía de museo, una foto
de años escolares, un cianotipo de 1843, una foto del refrigerador) y las obliga a
existir en la misma tinta. El resultado pretende ser lo
que un Proun: un plano de tránsito y no necesariamente arte.

```diff
- Warnings
```

La normalización de paleta es agresiva por diseño: espera que se lo digas si
el resultado te parece demasiado uniforme.

## Installation

1. Instala Pillow, la única dependencia:

   `pip install -r requirements.txt`

2. Pon tus imágenes en `fuentes/` (o donde prefieras; se declara en la
   configuración).

3. Corre la herramienta:

   `python main.py`

   Editando `CONFIG` dentro de `main.py`, o por línea de comandos:

   `python main.py --images fuentes/ --resolutions 1920x1080 --spectrum 6 --count 4`

No hay paso 4. No hay ChromeDriver, no hay cuentas, no hay proxies. Es una
herramienta de escritorio que lee imágenes y escribe imágenes.

## Launch arguments

- `--images RUTA...` archivos, directorios o globs con las fuentes
- `--spec ARCHIVO` especificación completa en JSON
- `--resolutions WxH...` una carpeta de salida por resolución
- `--colors HEX...` / `--spectrum N` paleta explícita o generada
- `--count N` / `--seed N` / `--seeds N...` cuántas composiciones y con qué semilla
- `--layers N|MIN-MAX` cuántas capas entran a cada collage
- `--layout MODO` scatter, free, grid, row, column, stack, align
- `--mode MODO` / `--strength N` modo de recoloreado y su fuerza
- `--background COLOR` / `--no-tones` fondo y normalización tonal
- `--format png|jpg|webp` / `--quality N` / `--optimize`
- `--clean` borra los wallpapers generados (acepta los mismos filtros)
- `--overwrite` / `--dry-run` / `--quiet`

Todas documentadas con `python main.py --help`.

## Versiones

- **v1.0, línea de comandos**: el motor en Python puro, con `CONFIG`,
  recetas y specs en JSON.
- **v2.0, editor visual**: una interfaz en React sobre el mismo motor
  (envuelto en una API de FastAPI, sin reescribir nada). El collage es una
  pila de capas como en un programa de dibujo: imágenes, figuras,
  isométricas y texto, cada una con su recorte, tamaño, posición, giro,
  mosaico, repetición, manchas y acabado propios. Vista previa en vivo,
  exportar con su JSON (y volver a importarlo) y una pestaña para recolorear,
  rotar o redimensionar un wallpaper ya hecho.
- **v3.0, hosteada**: el editor corre en
  [proun.remlam.dev](https://proun.remlam.dev) para cuentas invitadas.
  Cada cuenta tiene su propia carpeta, sube sus imágenes desde la página
  (con álbumes, 1 GB de cuota, y cada foto vuelta a codificar sin EXIF ni
  GPS) y no ve nada de las demás.

## Editor en tu máquina

1. Backend: `pip install -r api/requirements.txt` y después
   `uvicorn api.main:app --reload --port 8030`
2. Frontend: `cd frontend && npm install && npm run dev`
3. Abre `http://localhost:5183` y sube tus imágenes desde el selector de
   fuentes (quedan en `usuarios/local/imagenes/`).

O todo en un contenedor con `docker compose up -d --build`, en
`http://localhost:8031`. El `compose.yml` es el de la instancia pública: para
usarlo sin Cloudflare Access, quita `PROUN_ACCESS_EQUIPO` y
`PROUN_ACCESS_AUD`.

## Screenshots

<p>
  <img src="docs/images/obras/penrose-800.webp" alt="Triángulo de Penrose isométrico en rojo, tinta y papel, con cubo, marco y escalera" width="49%">
  <img src="docs/images/obras/vitrina_kmeans-800.webp" alt="Radiografía de pez sierra clasificada en seis clases con k-means y pintada con magma" width="49%">
</p>
<p>
  <img src="docs/images/obras/imposibles-800.webp" alt="Cubo imposible, escalera de Penrose y triángulo de Penrose isométricos sobre fotos de museo en tinta" width="49%">
  <img src="docs/images/obras/cuatricromia_semitono-800.webp" alt="Collage a color tramado en puntos cian, magenta, amarillo y negro, como una página impresa" width="49%">
</p>

Documentación con más ejemplos en [proun.remlam.dev/docs](https://proun.remlam.dev/docs/).

## Features

- Normalización de paleta: cualquier color puede volverse transparente, y de
  ahí sale la polaridad de tinta sobre papel o de luz sobre oscuridad
- Recoloreado por brillo con colormaps (inferno, viridis, magma, turbo,
  cianotipo o un degradado propio), clasificación en N colores con k-means y
  ajuste por canal de luz (r, g, b) o de tinta (c, m, y, k) con negro real
- Efectos de imprenta: semitono de una tinta o en cuatricromía con su ángulo
  por plancha, tramado Floyd-Steinberg o Bayer, la imagen como texto ASCII y
  desfase de canales
- Filtros de imagen sin IA: Kuwahara (aspecto pintado), convolución con
  matrices con nombre o propias, mediana, bordes y tilt-shift
- Figuras isométricas a tres colores por cara, incluidas las imposibles:
  triángulo de Penrose, cubo imposible y escalera de Penrose
- Mosaico y repetición por proporciones, con espejado y giro acumulado
- Figuras geométricas generadas (rect, circle, triangle, diamond, polygon) con
  contorno hacia adentro del borde real
- Texto generado con fuente empaquetada, sin depender del sistema operativo
- Manchas de humedad y desgaste, por capa o sobre el fondo
- Composición alineada tipo estantería, con `layout.mode = "align"`
- Reproducible: el nombre de cada archivo trae la semilla que lo regenera
- El motor no depende de nada más que Pillow; la API y el editor son una capa
  encima
- Los efectos tienen un contrato propio (`contrato/`: JSON Schema y casos de
  prueba) para que otra implementación los reproduzca con los mismos
  parámetros

## Future Features

- LUT `.cube` como efecto de acabado
- Los mismos efectos en Zootropo
  (Rust), aplicados cuadro por cuadro sobre video, siguiendo el contrato
