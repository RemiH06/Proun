# Proun publicado: una sola imagen con la API, la landing (docs/) y el build
# del frontend, servidos por uvicorn desde el mismo origen (ver api/main.py).
# Versiones fijas, también las de segundo nivel (requirements-servidor.txt,
# el mismo que usa el CI), con sus hashes. Pillow 13: la 10.4 tenía 69 CVE
# conocidos (pip-audit, 2026-11-14), y las 979 pruebas pasan igual con la 13.
# Las imágenes base van por digest (el índice multiarquitectura de cada
# etiqueta, 2026-12-08): una etiqueta se puede volver a publicar con otro
# contenido, el digest no. Como ya no se actualizan solas, los parches de
# seguridad de node o python entran al cambiar etiqueta y digest a mano.

FROM node:24.22.1-alpine@sha256:06d7adf3e0ef61a13f1d28682726366f97a15aa1888c934d3ecec86c33918b53 AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13.17-slim-trixie@sha256:d98cc29d3266e535dd9da1099688d9cb3ca4753813571e071763d17725460962
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-servidor.txt /tmp/
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements-servidor.txt \
    && useradd --create-home --uid 10001 proun
WORKDIR /app
COPY proun/ proun/
COPY api/ api/
COPY recolorear.py ./
COPY docs/ docs/
COPY --from=frontend /frontend/dist frontend/dist
# usuarios/ es un volumen (la carpeta de cada usuario: sus imágenes y sus
# wallpapers, ver api/paths.py) que el usuario sin privilegios tiene que
# poder escribir. El volumen nuevo hereda este dueño al crearse.
RUN mkdir usuarios && chown proun:proun usuarios
USER proun
EXPOSE 8030
# 0.0.0.0 dentro del contenedor (su propia red); en el host se publica solo
# en 127.0.0.1, ver compose.yml.
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8030", "--no-server-header"]
