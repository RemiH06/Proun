# Contrato de efectos

Lo que Proun comparte con Zootropo (y con cualquier otra implementación) sobre
los efectos de imagen de `finish`: qué claves existen, qué aceptan, qué
significan y cómo se comprueba que una implementación cumple. No comparte
código: cada quien implementa los efectos en su lenguaje.

- `efectos.schema.json`: JSON Schema (draft 2020-12) del objeto `finish`.
  Rangos, valores por defecto y una descripción de cada efecto. `x-orden` es
  el orden en que se aplican; `x-version` es la versión del contrato.
- `casos.json`: casos de prueba. Cada uno describe una entrada (se
  reconstruye, no se guarda), un `finish` y las propiedades que debe cumplir
  la salida, o marca el `finish` como `invalido`.

La fuente de verdad vive aquí, en Proun. Otro proyecto copia la carpeta
entera y anota de qué versión la copió.

## Reglas

- Las distancias van en fracción del lado mayor de la imagen, no en píxeles,
  para que una vista previa achicada se vea igual que el export. La
  excepción es `blur`, en píxeles, por compatibilidad con specs viejas.
- Todo efecto conserva el alfa que recibe.
- Un efecto en 0, `false` o con objeto vacío no se aplica.
- `grain` y `stain` necesitan semilla. El contrato no fija el generador:
  cada implementación es determinista consigo misma, no con las demás.
- Los filtros focales en píxeles (`median`, `kernel`, `edges`) tratan la
  orilla repitiendo el píxel del borde: la orilla se filtra como el resto.
- `"auto"` en un color se resuelve con el color principal de quien llama.
- Los casos no piden píxeles idénticos entre implementaciones, solo
  propiedades (colores presentes, proporción de tinta, qué zona queda más
  oscura), porque dos librerías nunca redondean igual.

## Entradas

Todas RGBA, con alfa 255 salvo que el caso traiga `alfa`.

- `degradado`: de negro a blanco de izquierda a derecha, el mismo gris en
  cada columna: `gris(x) = round(255 * x / (ancho - 1))`.
- `rect`: fondo `fondo`, y si trae `caja` (`[x0, y0, x1, y1]`, fin
  excluido) ese rectángulo de `color`.
- `rayas`: fondo `fondo` con una columna de `color` cada `paso` píxeles,
  desde x = 0.

## Propiedades

Coordenadas en píxeles de la entrada; las cajas son `[x0, y0, x1, y1]` con
el fin excluido. La luminancia es la de ITU-R 601
(`0.299 R + 0.587 G + 0.114 B`), y "oscuro" es menos de 128.

| Clave | Se cumple si |
|---|---|
| `colores` | los colores RGB presentes son exactamente esos |
| `contiene` | al menos esos colores están presentes |
| `canales_en` | cada canal de cada píxel está a `tolerancia` o menos de alguno de esos valores |
| `canal`, `en`, `valor` | ese canal (`r`, `g` o `b`) del píxel vale eso |
| `pixel`, `rgb` | el píxel es ese color, a `tolerancia` por canal (0 si no viene) |
| `luma`, `entre` | la luminancia del píxel cae en el rango, extremos incluidos |
| `luma_media`, `valor`, `tolerancia` | la luminancia media de la caja |
| `desviacion_luma`, `entre` | la desviación estándar de la luminancia de la caja cae en el rango |
| `fraccion_oscura`, `valor`, `tolerancia` | la fracción de píxeles oscuros de la caja |
| `mas_oscura`, `que` | la primera caja tiene menor luminancia media que la segunda |
| `igual`, `a` | las dos cajas tienen los mismos píxeles |
| `igual_a_entrada` | la salida es idéntica a la entrada |
| `alfa` | el mínimo y el máximo del alfa |

Una propiedad desconocida es un error, no algo que se salta: así los dos
intérpretes no se separan en silencio.

## En Proun

`tests/test_contrato.py` corre los casos contra el motor, revisa que el
schema y el motor acepten y rechacen lo mismo en las orillas de cada rango,
que los valores por defecto coincidan, y que `x-orden` sea el orden real de
`proun/ops/finish.py`. Con `jsonschema` instalado, también valida casos y
muestras contra el schema.

Al cambiar un efecto: se cambia el motor, el schema y, si hace falta, un
caso, y se sube `x-version` (y `version` de `casos.json`) si otra
implementación tendría que enterarse.

Licencia MIT, la del repo.
