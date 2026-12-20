# Netflix tras la prueba de la v1.43.0: plan de implementación

> **Para agentes:** se ejecuta con superpowers:executing-plans en esta sesión (el usuario aprobó el diseño y dijo «empieza»). Los pasos usan casillas (`- [ ]`).

**Objetivo:** la línea se queda con el popup abierto; barra de comprensión sobre Netflix; ajustes de asbplayer en un archivo para importar, con aviso si las imágenes llegan grandes; mazo por idioma también para las notas de asbplayer; guía de Netflix dentro de la app.

**Arquitectura:** todo lo visible corre en la app (`static/`), incrustada o no. La extensión solo suma un mensaje (`top`) y su versión en el saludo. El servidor (`app/main.py`) junta en `_NF_STATE` lo que la guía necesita saber, y lee el tamaño de las imágenes de asbplayer con un módulo propio, sin librerías.

**Stack:** FastAPI + JS sin framework; Chrome MV3; pytest; el arnés de `scripts/netflix_harness/` para lo que pytest no ve.

**Spec:** `docs/specs/2026-12-02-netflix-feedback-design.md`

## Restricciones globales

- Nada de descargar ni descifrar Netflix. Cero código de asbplayer (AGPL) en LinguaMiner (MIT).
- Sin dependencias nuevas de Python ni de JS.
- Toda cadena visible nueva va en es, ca y en (`static/i18n.js`).
- La extensión sigue pidiendo solo `storage`.
- Versión 1.44.0: `pyproject.toml`, los 4 `?v=` de `static/index.html`, `CACHE` de `static/sw.js` y `extension/manifest.json`; después `uvx --from uv==0.13.6 uv lock`.
- Pruebas con `LINGUAMINER_DIR` aislado y Anki falso. Nunca contra :8977 ni el Anki del usuario (:8767).
- Umbral de imagen grande: más de **800 px** de ancho. Franja de arriba: **90 px**. La barra se esconde **1000 ms** después de salir.
- Escala de nivel: **≥ 90 % Cómodo · 75–89 % A tu nivel · 60–74 % Exigente · < 60 % Difícil**.
- Atajo de subtítulos de asbplayer: **⌃ Control+Shift+F** en Mac, **Ctrl+Shift+F** en el resto.

## Lo que más puede fallar (Review Focus)

1. **Un popup abierto desde la lista lateral (G) o desde otra línea, con el vídeo en pausa.** La línea en pantalla no debe saltar a esa otra línea. Se prueba en la tarea 1.
2. **El puntero en la franja de arriba, sobre la flecha de volver de Netflix o la barra de asbplayer.** Los clics deben llegar a Netflix: la barra solo es zona de la app mientras se ve. Se prueba en la tarea 3.
3. **La extensión sin recargar tras actualizar** (content.js viejo). La barra no aparecería nunca y nadie sabría por qué: un aviso dice que se recargue. Se prueba en la tarea 3.
4. **Una nota del diálogo de asbplayer para un idioma cuyo mazo aún no existe.** La nota llega a ese mazo, que se crea, y con Anki cerrado sigue el error de siempre. Lo cubre `test_dialog_note_goes_to_the_language_deck` (tarea 5).
5. **Datos de imagen rotos o raros** (vacíos, PNG, basura, JPEG cortado). Ni error ni aviso. Lo cubre `test_broken_data_is_none` (tarea 4).

---

### Task 1: la línea se queda con el popup abierto

**Archivos:** modificar `static/app.js` (`bindTokenEvents`, `openPopup`, el `timeupdate` del reproductor).

**Interfaces:**
- `openPopup(segIndex, selection, anchorEl, pin, onLine = false)`. `onLine` es verdadero cuando el token vive en `#overlay-ca`; `bindTokenEvents` lo calcula una vez (`container.id === "overlay-ca"`) y lo pasa en el clic, el hover y la selección arrastrada. El lector (línea ~2103) no lo pasa.
- `POP.hold` (bool) = `onLine`.

- [ ] **Paso 1:** en `openPopup`, después de pausar: si `onLine && CUR !== segIndex`, `setCur(segIndex)` antes de `positionPopup` (re-ancla con `refindAnchor` si el span murió). Guardar `hold: onLine` en `POP`.
- [ ] **Paso 2:** en el `timeupdate`, justo antes de `setCur(i)`: si `V.paused && POP?.hold && !$("word-pop").hidden`, usar `i = POP.segIndex`. Con el vídeo reproduciendo no se fija nada (el listener de `play` ya suelta `CUR` al final de la línea).
- [ ] **Paso 3:** `node --check static/app.js`.
- [ ] **Paso 4 — verificar con padre simulado** (determinista, sin depender de la latencia de las herramientas):
  1. Levantar el arnés (README del arnés: LM aislado en :8978 con `LINGUAMINER_EMBED_ORIGINS=http://127.0.0.1:8990`, `fake_asb.py`).
  2. Abrir `http://127.0.0.1:8978/?embed=netflix` como pestaña normal: ahí la app es su propio padre.
  3. Con JS en esa pestaña:
     - `postMessage({type:"hello"}, location.origin)`, y después `{type:"episode", id:"81234567", title:"Harness S01E01"}`.
     - Estado `{type:"state", t:3.3, paused:false, dur:60, rate:1}`: la línea 0 se ve (dura de 1,0 a 3,4 s).
     - `mouseenter` en el primer `.t` de `#overlay-ca` y, 250 ms después, `{type:"state", t:3.6, paused:true, dur:60, rate:1}`.
  4. **Esperado:** `#overlay-ca` sigue con la línea 0 y `#word-pop` visible. Antes del cambio queda vacío: verificarlo con `git stash`.
  5. **Lista lateral:** abrir con G, `mouseenter` en una palabra de la línea 5 con el estado en pausa en t = 6,7.
  6. **Esperado:** `#overlay-ca` muestra la línea 2 (la del tiempo), no la 5.
- [ ] **Paso 5:** suite completa (`uv run --frozen pytest tests/ -q`, `uv run --frozen ruff check app/ tests/`) y commit `fix(netflix): the word's line stays on screen while its popup is open`.

### Task 2: barra de comprensión (la app)

**Archivos:** modificar `static/app.js` (`updateComp`), `static/embed.js`, `static/index.html`, `static/style.css`, `static/i18n.js`.

**Interfaces:**
- `compStats() -> {total, known, learning, unknown, newCount}` en `app.js`.
  - Cuenta tokens con `is_word && lemma` de todo `SEGS`, sin los `ignored`.
  - `learning` incluye `tracking`.
  - `newCount` = lemas `unknown` distintos.
- `compLevel(pct) -> "easy"|"fit"|"hard"|"vhard"` con la escala de las restricciones.
- `renderNfBar(stats)`: solo con `EMBED`. `#nf-bar` queda `hidden` si `!stats.total`.
- Marcado nuevo, después de `#embed-note` en `index.html`: `#nf-bar` > `.nfb-track` (`.nfb-k`, `.nfb-l`, `.nfb-n`) y `#nf-bar-text`, con `title` traducido.
- Mensaje de la extensión `{type: "top", on: bool}`, que lo maneja `embed.js` → `nfBarHover(on)`.
- Clase `.show` en `#nf-bar`: visible. `"nf-bar"` en `EMBED_ZONES`; `embedRect` devuelve `null` si no tiene `.show`.
- Claves i18n:
  - `nfb.text`: es «{0} % conocido · {1} · {2} nuevas» / ca «{0} % conegut · {1} · {2} noves» / en «{0}% known · {1} · {2} new»;
  - `lvl.easy|fit|hard|vhard`: es «Cómodo», «A tu nivel», «Exigente», «Difícil» / ca «Còmode», «Al teu nivell», «Exigent», «Difícil» / en «Comfortable», «At your level», «Challenging», «Hard»;
  - `tip.nf_bar`: la explicación de qué cuenta, como `tip.comp_chip`.

- [ ] **Paso 1:** `updateComp()` pasa a usar `compStats()`. El texto del `comp-chip` no cambia. Llama a `renderNfBar` si `EMBED`.
- [ ] **Paso 2:** estilos.
  - `#nf-bar`: oculto fuera de `body.embed`.
  - Incrustada: `position: fixed`, arriba a **56 px**, centrada, ancho máximo ~560 px.
  - Escondida con `translateY` por encima del borde y transición de ~250 ms. Con `.show` baja.
  - Tramos con los colores de las marcas de palabra (conocida, aprendiendo, nueva). `[hidden]` la quita del todo.
- [ ] **Paso 3:** `nfBarHover(on)` en `embed.js`.
  - `on`: añade `.show` y cancela el temporizador.
  - `off`: tras 1000 ms quita `.show`, salvo que el último puntero de la app (`EMBED_PX/PY`) esté dentro de la barra.
  - Si el puntero de la app sale de la barra y queda por debajo de 90 px, arranca el mismo temporizador.
- [ ] **Paso 4:** `node --check` de `app.js` y `embed.js`.
- [ ] **Paso 5 — padre simulado** (como la tarea 1), con la sesión del arnés abierta:
  1. Enviar `{type:"top", on:true}`.
     - **Esperado:** `#nf-bar.show` visible y `#nf-bar-text` con «… % conocido · Difícil · N nuevas» (el arnés no tiene palabras conocidas).
  2. Marcar una palabra como conocida (tecla 3 con el popup).
     - **Esperado:** el porcentaje sube sin recargar.
  3. Enviar `{type:"top", on:false}`.
     - **Esperado:** la barra se va ~1 s después.
  4. Con `nf-rec` en `<html>`.
     - **Esperado:** no se ve nada.
- [ ] **Paso 6:** suite completa y commit `feat(netflix): comprehension bar that slides down at the top`.

### Task 3: la extensión — franja de arriba y versión

**Archivos:** modificar `extension/content.js`, `extension/overlay.js`, `extension/manifest.json` (versión 1.44.0), `static/embed.js`, `static/i18n.js`.

**Interfaces:**
- `content.js`: en el `pointermove` de `window`, `const top = lastY >= 0 && lastY < 90`. Si cambia, `post({type: "top", on: top})`. También manda `on: false` en `mouseleave` del documento y en `blur`.
- `overlay.js`: el `hello` lleva `ext: chrome.runtime.getManifest().version`.
- `embed.js`: `EXT_MIN = "1.44.0"`.
  - Al recibir `hello`, si `ext` falta o es menor (comparar por partes numéricas), avisa una vez con `toast(t("embed.ext_old"), "err", {label: t("embed.copy_ext"), fn: copiar "chrome://extensions"})`.
  - Claves i18n: `embed.ext_old`, es «Recarga la extensión LinguaMiner en chrome://extensions (la flecha circular): esta versión trae la barra de comprensión», y `embed.copy_ext`.

- [ ] **Paso 1:** los tres cambios de arriba y la versión del manifiesto.
- [ ] **Paso 2:** `node --check` de los cinco `.js` tocados.
- [ ] **Paso 3 — arnés completo** (`serve.py` en :8990, página `/watch/81234567?port=8978`):
  1. Llevar el ratón a y = 40 px.
     - **Esperado:** la barra baja.
  2. Bajarlo a y = 300.
     - **Esperado:** se esconde en ~1 s.
  3. Hacer clic arriba a la izquierda (x = 30, y = 30).
     - **Esperado:** llega a la página (`window.__netflixClicks` crece); la barra no lo roba.
  4. Simular la extensión vieja: en el arnés, `hello` sin `ext`.
     - **Esperado:** sale el aviso de recargar.
- [ ] **Paso 4:** suite completa y commit `feat(extension): tell the overlay when the mouse is at the top; report its version`.

### Task 4: tamaño de imagen y aviso de imagen grande (servidor)

**Archivos:**
- Crear `app/imgsize.py`.
- Modificar `app/main.py` (`_asb_capture`, `_ankiconnect`, `asb_capture_line`, `asb_events`).
- Pruebas en `tests/test_imgsize.py` (nueva) y `tests/test_netflix.py`.

**Interfaces:**
- `imgsize.dimensions(data: bytes) -> tuple[int, int] | None`:
  - WebP: `RIFF…WEBP` con `VP8X` (ancho−1 y alto−1 en 24 bits LE desde el byte 24), `VP8 ` (14 bits tras `9d 01 2a`) o `VP8L` (firma `0x2f`, 14+14 bits).
  - JPEG: el primer segmento SOF0–SOF15 que no sea DHT, JPG ni DAC.
  - PNG: IHDR.
  - Cualquier otra cosa: `None`. Nunca lanza excepciones.
- En `main.py`:
  - `BIG_IMAGE_WIDTH = 800`.
  - `_NF_STATE: dict` con las claves `ext_seen`, `note_seen` (float, 0.0), `image` (`{"width","height"}` o `None`), `image_warned` (bool) y `pending_warning` (int o `None`).
  - `_nf_reset()` lo deja así (para las pruebas).
- `_nf_image_seen(data: bytes, quiet: bool) -> int | None`:
  - Apunta `image`.
  - La primera vez que el ancho pasa de 800, marca `image_warned` y devuelve el ancho.
  - Si no es `quiet`, también lo deja en `pending_warning`.
- `_asb_capture` llama a `_nf_image_seen` con los bytes de la imagen guardada y `quiet = sid in _ASB_QUIET`. El evento lleva `image_warning` (ancho o `None`).
- `asb_capture_line` devuelve también `"image_warning": ev.get("image_warning")`.
- `_ankiconnect`, para una nota LinguaMiner no captura con `picture.data` en base64, llama a `_nf_image_seen(..., quiet=False)`.
- `asb_events` devuelve `"image_warning"`: saca `pending_warning`, una sola vez.
- `_capture_body(frase, source, picture=b"JPG")` y `FakeHub(..., picture=b"JPG")` en `tests/test_netflix.py`, para mandar una imagen real.

- [ ] **Paso 1 — pruebas que fallan** en `tests/test_imgsize.py`, con cabeceras armadas a mano:
  - `test_webp_animated_size`: `dimensions(_vp8x(3420, 2148)) == (3420, 2148)`.
  - `test_webp_lossy_size`: `(420, 264)`.
  - `test_webp_lossless_size`: `(640, 402)`.
  - `test_jpeg_size`: `(1280, 720)` con SOF0, y `(1280, 720)` con SOF2 detrás de un APP1.
  - `test_png_size`: `(800, 600)`.
  - `test_broken_data_is_none`: `b""`, `b"RIFF"`, `b"JPG"`, 64 bytes aleatorios con semilla fija, y un JPEG cortado antes del SOF → todos `None`.
- [ ] **Paso 2 — pruebas que fallan** en `tests/test_netflix.py`:
  - `test_a_big_capture_image_warns_once`:
    - FakeHub con una imagen VP8X de 3420×2148 y dos capturas de la capa.
    - La primera respuesta trae `image_warning == 3420` y la segunda `None`.
    - `/api/asbplayer/events?after=0` → `image_warning` es `None`, porque la capa ya avisó.
  - `test_a_small_capture_image_does_not_warn`: 420×264 → `None` siempre.
  - `test_a_big_dialog_note_warns_the_main_window_once`: una nota con palabra («Paraula») y una imagen de 3420 por `/ankiconnect`, con el reenvío falso de `tests/test_ankiproxy.py`.
    - El primer `events` trae `3420`; el segundo, `None`.
  - Un fixture autouse llama a `main._nf_reset()`.
- [ ] **Paso 3:** ver que fallan (`ModuleNotFoundError` / `KeyError`).
- [ ] **Paso 4:** implementar `app/imgsize.py` y lo de `main.py`.
- [ ] **Paso 5:** pasan. Suite completa.
- [ ] **Paso 6:** en la app:
  - en `nfCapture` (`embed.js`), si `r.image_warning`, `toast(t("ts.big_image", r.image_warning), "err")`;
  - en `pollNetflix` (`app.js`), si `r.image_warning`, el mismo aviso;
  - `ts.big_image`, es: «La imagen de asbplayer mide {0} px de ancho y va a pocos fps. Importa «Ajustes para asbplayer» (🍿 Netflix) o pon en asbplayer Minado → Captura de imagen → Anchura máxima de captura = 420». Con ca y en.
- [ ] **Paso 7:** `node --check`, suite, commit `feat(netflix): measure asbplayer's images and warn once when they come too big`.

### Task 5: las notas de asbplayer van al mazo del idioma

**Archivos:** modificar `app/anki.py` y `app/main.py` (`_enrich_note` y `_ankiconnect`). Pruebas en `tests/test_ankiproxy.py`.

**Interfaces:**
- `anki.ensure_deck(deck: str) -> None`: `createDeck` si no está en `deckNames`. `send_card` pasa a usarla.
- `_enrich_note`: para una nota LinguaMiner, `note["deckName"] = _deck_for(_lang())`.
- `_ankiconnect`: si hay `card`, `_guarded(anki.ensure_deck, note["deckName"], default=None)` antes de `anki.forward`.

- [ ] **Paso 1 — prueba que falla:** `test_dialog_note_goes_to_the_language_deck`.
  - Idioma `de` y mazo de `de` = `LinguaMiner::Deutsch`. Una nota con `deckName: "Netflix"`.
  - **Esperado:** llega a Anki con `deckName == "LinguaMiner::Deutsch"`, y hubo un `createDeck` de `LinguaMiner::Deutsch` (el reenvío falso devuelve `deckNames` sin él).
- [ ] **Paso 2 — prueba que falla:** `test_notes_of_other_types_keep_their_deck`. Una nota `Basic` llega con su `deckName` y no se crea ningún mazo.
- [ ] **Paso 3:** ver que fallan; implementar; pasan. Las pruebas de `send_card` siguen verdes.
- [ ] **Paso 4:** suite y commit `fix(asbplayer): notes from asbplayer's own dialog go to the study language's deck`.

### Task 6: el archivo «Ajustes para asbplayer»

**Archivos:**
- Crear `app/asbsettings.py`.
- Modificar `app/main.py` (endpoint).
- Pruebas en `tests/test_netflix_guide.py` (nueva).

**Interfaces:**
- `asbsettings.settings(port: int, note_type: str) -> dict`: exactamente las 18 claves de la tabla del spec, con esos valores; `<puerto>` = `port`.
- `GET /api/asbplayer/settings-file`:
  - JSON con `Content-Disposition: attachment; filename=linguaminer-asbplayer.json`.
  - El puerto es `request.url.port or 8977`.
  - El tipo de nota es `_guarded(anki.model_in_use, default=config.NOTE_TYPE)` si Anki está arriba; si no, `config.NOTE_TYPE`.

- [ ] **Paso 1 — pruebas que fallan:**
  - `test_asbplayer_settings_file_has_everything` (`TestClient(main.app, base_url="http://127.0.0.1:8977")`, Anki cerrado):
    - la cabecera trae el nombre de archivo;
    - el JSON es igual al diccionario esperado, escrito entero en la prueba: `webSocketServerUrl == "ws://127.0.0.1:8977/ws"`, `maxImageWidth == 420`, `streamingMediaFragmentFormat == "webp"`, `noteType == "LinguaMiner"`…
  - `test_settings_file_follows_the_port`: base `http://127.0.0.1:8990` → `ankiConnectUrl == "http://127.0.0.1:8990/ankiconnect"`.
  - `test_settings_file_uses_the_note_type_in_anki`: Anki arriba y `model_in_use` → `"CatalaMiner"` → `noteType == "CatalaMiner"`.
- [ ] **Paso 2:** ver que fallan; implementar; pasan.
- [ ] **Paso 3:** suite y commit `feat(asbplayer): a settings file to import in asbplayer, with everything set`.

### Task 7: estado de la guía y abrir la carpeta (servidor)

**Archivos:** modificar `app/main.py` (y `config.py` si hace falta). Pruebas en `tests/test_netflix_guide.py`.

**Interfaces:**
- `config.EXTENSION_DIR` = la carpeta `extension` junto a `app/` (`Path(__file__).resolve().parent.parent / "extension"`).
- `asb_open`: cuando `req.site == "netflix"` y la apertura sale bien, `_NF_STATE["ext_seen"] = time.time()`.
- `_ankiconnect`: para una captura o una nota LinguaMiner, `_NF_STATE["note_seen"] = time.time()`.
- `_asb_bound_media() -> list[dict]`: sale de `asb_status`, que la reutiliza.
- `GET /api/netflix/guide` →
  `{"asb": bool, "subs": bool, "ext": bool, "notes": bool, "image": {...}|None, "big_image": bool, "language": {"code", "name"}, "ws_url", "anki_url", "note_type"}`.
  - `subs` = algún medio con `subtitles` no vacíos.
  - Las direcciones usan el puerto de la petición, como en la tarea 6.
- `POST /api/netflix/reveal-extension`:
  - Abre `EXTENSION_DIR` con `open` (darwin), `explorer` (win32) o `xdg-open` (resto), usando `subprocess.Popen([...])`. No recibe ninguna ruta del cliente.
  - Responde `{"ok": True, "path": str}`, o 404 con `err.no_extension` si la carpeta no existe.
  - Va en `_ADMIN_POSTS` (solo desde el equipo).

- [ ] **Paso 1 — pruebas que fallan:**
  - `test_guide_starts_empty`: todo `False` y `image` `None`.
  - `test_guide_sees_asbplayer_and_subtitles`: con FakeHub, `asb` y `subs` son `True`; con un medio sin subtítulos, `subs` es `False`.
  - `test_guide_sees_the_extension`: con `_asb_open` falseado → `POST /api/asbplayer/open {"site": "netflix"}` → `ext` es `True`. Sin `site` no cambia.
  - `test_guide_sees_a_note`: una nota LinguaMiner por `/ankiconnect` → `notes` es `True`.
  - `test_reveal_extension_opens_the_folder`: `main.subprocess.Popen` falseado → se llamó con `[<cmd>, str(config.EXTENSION_DIR)]` y `ok`.
  - `test_reveal_is_host_only`: `"/api/netflix/reveal-extension" in main._ADMIN_POSTS`.
- [ ] **Paso 2:** ver que fallan; implementar; pasan.
- [ ] **Paso 3:** suite y commit `feat(netflix): what the guide needs to know, and opening the extension's folder`.

### Task 8: la guía en la app

**Archivos:** modificar `static/index.html`, `static/app.js`, `static/style.css`, `static/i18n.js` y `static/embed.js` (avisos de la capa).

**Interfaces:**
- **Marcado:** `#nf-guide-view.modal-view` > `.modal-box`, con la cabecera `.stats-head` y `#nf-guide-close`, como `#help-view`. `#nf-guide-body` con los 6 pasos del spec, cada uno con su marca (✓ / ○ / ⚠).
- **Botones:**
  - `#nfg-settings`: enlace a `/api/asbplayer/settings-file`, con `download`.
  - `#nfg-manual`: `<details>` «Configurarlo a mano», con las direcciones y la tabla de campos con botones de copiar, más los ajustes de 420 px y 25 fps.
  - `#nfg-reveal`: llama a `POST /api/netflix/reveal-extension`.
  - `#nfg-copy-ext`: copia `chrome://extensions`.
  - `#nfg-two-windows`: llama a `openNetflix()`.
  - El enlace «Guía completa» va a `docs/netflix.md` en GitHub, con `target=_blank`.
- **Comportamiento:**
  - `ASB_PICK`: «⌃ Control+Shift+F» si `/Mac|iPhone|iPad/` está en `navigator.platform` o en `navigator.userAgent`; si no, «Ctrl+Shift+F».
  - `openNfGuide()` / `closeNfGuide()`: mientras está abierta, pide `/api/netflix/guide` cada 2000 ms con `setInterval`, y lo para al cerrar. `renderNfGuide(st)` dibuja los pasos.
  - `$("nf-btn").onclick = openNfGuide`. El `title` de `nf-btn` pasa a decir que abre la guía.
- **Ajustes:**
  - En `#asb-section`, el párrafo `set.asb_how` y el enlace `asb-guide` se cambian por dos botones: `#asb-open-guide` («Abrir la guía de Netflix») y `#asb-settings-file` («Ajustes para asbplayer»).
  - Las direcciones y el estado se quedan.
- **Avisos de la capa:**
  - `embedNote(key, ...args)` pasa los argumentos a `t()`.
  - `embed.waiting_subs` suma «Si no llegan: {0} en Netflix».
  - `embed.waiting_subs` y `embed.asb_offline` suman «La guía está en LinguaMiner → 🍿 Netflix».
  - `embedOpen` pasa `ASB_PICK`.
- **Textos** de los pasos en es, ca y en. Los nombres de los ajustes van como en la interfaz de asbplayer de cada idioma: los españoles son «Minado → Captura de imagen → Anchura máxima de captura», «Streaming de Video», «Otros → Importar Ajustes».

- [ ] **Paso 1:** marcado, estilos y textos.
- [ ] **Paso 2:** lógica de `app.js` y `embed.js`.
- [ ] **Paso 3:** `node --check` de `app.js` y `embed.js`; suite completa.
- [ ] **Paso 4 — arnés**, con la app aislada en la pestaña normal (`http://127.0.0.1:8978/`):
  1. 🍿 abre la guía. Con `fake_asb` conectado, el paso 1 tiene ✓.
  2. Tras una tarjeta con Q en la capa, tienen ✓ «Ajustes de asbplayer» y «Extensión».
  3. El botón de ajustes baja el JSON: comprobar con `curl` que es el de la tarea 6.
  4. Cerrar la guía para la consulta, mirando las peticiones de red.
  5. **No** pulsar «Abrir la carpeta» en el arnés: abriría Finder en el Mac del usuario. Lo cubre pytest.
- [ ] **Paso 5:** commit `feat(netflix): step-by-step Netflix guide behind the 🍿 button`.

### Task 9: versión, documentos y PR

**Archivos:** `pyproject.toml`, `static/index.html`, `static/sw.js`, `extension/manifest.json` (ya en la tarea 3), `uv.lock`, `docs/netflix.md`, `scripts/netflix_harness/README.md`.

- [ ] **Paso 1:** versión 1.44.0 en todos los sitios de las restricciones; `uvx --from uv==0.13.6 uv lock`.
- [ ] **Paso 2:** `docs/netflix.md`, en inglés:
  - importar «LinguaMiner asbplayer settings», con la lista a mano debajo;
  - 420 px y 25 fps, y por qué;
  - ⌃ Control+Shift+F en Mac;
  - la barra de comprensión;
  - la línea que se queda con el popup;
  - recargar la extensión al actualizar.
- [ ] **Paso 3:** README del arnés: el «padre simulado» de las tareas 1 y 2 (fragmento de JS) y los puntos nuevos de «What to check».
- [ ] **Paso 4:** ruff, suite completa, `node --check` de todo `static/*.js` y `extension/*.js`.
- [ ] **Paso 5:** revisión final de la rama (executing-plans), arreglos, push de `feat/netflix-feedback` y PR «v1.44.0: …» en inglés. Merge y release esperan el OK del usuario.

### Task 10: prueba real con el usuario (manual)

- [ ] Recargar la extensión y reiniciar LinguaMiner (la de su checkout pasa a esta rama solo con su OK, o tras el merge).
- [ ] Importar el archivo en su asbplayer: sin error, y con los ajustes de la tabla puestos.
- [ ] En Netflix:
  - la línea se queda con el popup abierto;
  - la barra baja arriba y no choca con la de asbplayer;
  - en una tarjeta nueva, `webpinfo` mide ~420 px y ~25 fps (líneas ≤ 3,6 s).
- [ ] Alguien que no es el usuario sigue la guía de cero.
