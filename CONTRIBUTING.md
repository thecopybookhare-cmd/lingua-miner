# Contribuir a LinguaMiner

¡Gracias por tu interés! Este es un proyecto personal de código abierto (MIT).

## Puesta a punto

```bash
git clone <repo>
cd lingua-miner
./install.sh          # crea el venv, instala deps y modelos (macOS + Homebrew)
```

Para desarrollo sin los modelos pesados basta con:

```bash
uv venv --python 3.12 .venv
uv pip install -p .venv/bin/python -e . --group dev
```

## Antes de un PR

```bash
.venv/bin/ruff check app/ tests/     # lint (debe pasar; el CI lo exige)
.venv/bin/python -m pytest tests/    # tests (74, deben pasar)
node --check static/app.js           # sanidad del JS del frontend
```

- **Estilo:** sigue el estilo del código que rodea tu cambio (comentarios en
  español/catalán donde ya los hay, líneas ~80-100 col). No corras
  `ruff format` sobre todo el repo — el formato es a mano a propósito.
- **Tests:** todo cambio de backend lleva su test (patrón en `tests/`).
- **Commits:** mensaje claro en español; una unidad de trabajo por commit.

## La extensión y la tienda

La app y la extensión se actualizan por separado: la app, desde GitHub; la
extensión, desde la Chrome Web Store, cuando Google la aprueba. Por eso:

- **La app entiende cualquier extensión desde `EXT_MIN`** (`static/embed.js`), y
  la extensión, cualquier app desde la 1.44.0. Cada una ignora los mensajes que no
  conoce.
- **`EXT_MIN` solo sube a una versión que la tienda ya publicó.** La versión que
  cambia la extensión nunca lo sube a la vez: si no, la gente se queda esperando
  una extensión que todavía no existe.
- **Un número publicado significa siempre los mismos archivos.** Si tocas
  `extension/` después de una subida, sube también la versión. pytest lo recuerda.
- Para saber si la extensión cambió desde la de la tienda:
  `python scripts/build_extension.py --changed`.
- Si cambió, al llegar a `main` el workflow `extension-zip.yml` publica una
  release aparte, `extension-v<versión>`, con el .zip para subir. No pasa a ser
  «la última», porque el instalador de Windows cuelga de `releases/latest`.
- Cuando Google publica esa versión, se rellenan en `app/config.py`
  `EXTENSION_STORE_VERSION` y `EXTENSION_STORE_FINGERPRINT` (la huella está en las
  notas de esa release) y, la primera vez, `EXTENSION_STORE_URL`. Lo hace quien
  mantiene el repositorio, en un commit a `main`.

Los pasos en el panel de Google, con todos los textos: `docs/store/README.md`.

## Arquitectura

Ver `README.md` (sección Arquitectura) y los diseños en `docs/specs/`.
FastAPI + SQLite + JS vanilla; sin build step en el frontend.
