# LinguaMiner sobre Netflix: plan de implementación

**Estado:** IMPLEMENTADO (tareas 1–6). Falta la prueba con Netflix real (tarea 7).

> **Para agentes:** se ejecuta con superpowers:executing-plans (el usuario pidió que lo haga en esta misma sesión). Los pasos usan casillas (`- [ ]`).

**Objetivo:** la línea, el popup, las teclas y las tarjetas del reproductor de LinguaMiner, encima del video de Netflix en Chrome.

**Arquitectura:** una extensión MV3 (`extension/`) monta un iframe transparente sobre el reproductor de Netflix. Dentro va una página de la extensión, que a su vez carga la app en modo incrustado (`/?embed=netflix`). En ese modo, `V` es un `RemoteVideo` que refleja el `<video>` de Netflix y le devuelve las órdenes. Así corre el código del reproductor de siempre. Antes de crear la tarjeta, el servidor pide a asbplayer que grabe la línea (`postMineAction: 3`).

**Stack:** FastAPI + JS sin framework (la app); Chrome MV3 (la extensión); pytest; un arnés en el navegador de la app para lo que pytest no ve.

**Spec:** `docs/specs/2026-11-29-netflix-overlay-design.md`

## Restricciones globales

- Nunca bajar ni descifrar video o audio de Netflix. Cero código copiado de asbplayer (AGPL-3.0); LinguaMiner es MIT.
- Versión 1.43.0 en `pyproject.toml`, en todos los `?v=` de `static/index.html`, en `CACHE` de `static/sw.js` y en `extension/manifest.json`. Después, `uvx --from uv==0.13.6 uv lock`.
- Permisos de la extensión: solo `storage`. Scripts solo en `https://www.netflix.com/*`.
- Las teclas se comparan con `e.key`, igual que la app. No se capturan combinaciones con Ctrl, Cmd o Alt (Ctrl+Shift+Z sigue siendo de asbplayer).
- La app solo acepta mensajes de `window.parent`. La extensión solo acepta los de su iframe.
- `frame-ancestors 'self' chrome-extension: https://www.netflix.com`, más `LINGUAMINER_EMBED_ORIGINS` (solo para pruebas; vacío por defecto).
- Cada cadena nueva de la interfaz va en es, ca y en (`static/i18n.js`).
- Las pruebas con LinguaMiner corren con `LINGUAMINER_DIR` aislado y un Anki falso. Nunca contra :8977 ni el Anki real del usuario (:8767).

## Lo que más puede fallar (Review Focus)

1. **LinguaMiner cerrado, o reiniciado a mitad de episodio.** Netflix sigue intacto, el overlay desaparece sin errores y vuelve solo. Se prueba en el arnés (tarea 5).
2. **asbplayer tiene subtítulos de otra pestaña (su tutorial) o del episodio anterior.** El overlay espera; nunca abre el tutorial. Lo cubre `test_open_netflix_skips_other_tabs` (tarea 1).
3. **Escribir en el buscador de Netflix o en el editor de la tarjeta.** Las teclas no se secuestran y los atajos de Netflix no se disparan dos veces. Se prueba en el arnés (tarea 5).
4. **Netflix pasa solo al siguiente episodio.** El overlay cambia de sesión y no muestra las líneas viejas. Se prueba en el arnés (tarea 5).
5. **asbplayer tarda o no graba.** La tarjeta sale igual (sin audio, con el camino de hoy) y el editor no se queda colgado. Lo cubre `test_capture_timeout_504` (tarea 1) y se prueba en el arnés.

---

### Task 1: grabar la línea antes de la tarjeta (servidor)

**Archivos:** modificar `app/main.py` (bloque «Netflix desde LinguaMiner»). Pruebas en `tests/test_netflix.py`.

**Interfaces:**
- Produce `POST /api/asbplayer/capture {session_id, segment_index}`. Responde `{segment_index, audio_file, image_file}`. Errores: 404 sin sesión, 400 `err.bad_segment` con `(len(segs)-1,)`, 409 `err.asb_offline` sin hub, 502 `err.asb_offline` si no se publicó, 504 `err.asb_capture_timeout`.
- Produce `AsbOpenReq{name, site, title}` y `_asb_media(name=None, site=None, title=None)`. Con `site="netflix"`, solo valen los medios con «netflix» en el título o con subtítulos `.nf*`. Con `title`, gana el que más palabras comparte con el `fileName` de la pista; después, el activo; después, el de streaming.
- Produce el campo `quiet: bool` en los eventos de `/api/asbplayer/events`. Vale `true` cuando la captura la pidió `/capture`.
- Produce `_asb_capture_timeout(seg) -> float` = `min(30, (end-start) + 12)`. Las pruebas lo reemplazan.

- [ ] **Paso 1: pruebas que fallan** (`tests/test_netflix.py`). El `FakeHub` aprende `postMineAction: 3`: llama a `_capture(c, frase=params.fields.Frase, source=f"{TRACK} ({h:02d}h{m:02d}m{s:04.1f}s)")` con el último `seek-timestamp`, como haría asbplayer.
  - `test_capture_records_line_before_card`: abrir el episodio y capturar el segmento 1. La respuesta trae `segment_index == 1` y archivos `asb-*.mp3` / `asb-*.jpeg` que existen. Las llamadas son `seek-timestamp {timestamp: 544.05, mediaId: "m1"}` y luego `mine-subtitle {postMineAction: 3, mediaId: "m1", fields: {Frase: …}}`. Después, `POST /api/cards/mine` sobre esa línea devuelve `netflix == "captured"`.
  - `test_capture_event_is_quiet`: tras la captura, `/api/asbplayer/events?after=0` trae un evento con `quiet: true`. Una captura con Ctrl+Shift+Z (`_capture` directo) trae `quiet: false`.
  - `test_capture_timeout_504`: el hub publica pero no captura, y `_asb_capture_timeout` devuelve 0.05. La respuesta es 504 `err.asb_capture_timeout`.
  - `test_capture_offline_409` y `test_capture_bad_segment_400`.
  - `test_open_netflix_skips_other_tabs`: el hub tiene la pestaña «asbplayer - Welcome» (activa, con `Tutorial.srt`) y «Netflix» sin subtítulos. `open {site: "netflix"}` da 404 `err.asb_no_media`. Con la pista de Netflix cargada, abre `TRACK`.
  - `test_open_title_hint`: hay dos pestañas de Netflix (episodios 1 y 2). `title: "Génesis E2 Episodio 2"` abre el 2.
- [ ] **Paso 2:** `pytest tests/test_netflix.py -q`. Deben fallar las nuevas (404 de ruta o `TypeError`).
- [ ] **Paso 3: implementar.**
  - `_ASB_QUIET: set[str]` y `_ASB_COND = threading.Condition()`.
  - `_asb_capture` añade `quiet` al evento y hace `notify_all()`.
  - La ruta guarda `n0 = _ASB_N`, marca la sesión como quieta, salta a `start + 0.05`, espera 0.6 s y pide `mine-subtitle`. Luego espera un evento de esa sesión con `n > n0`, y siempre quita la marca.
  - Añadir `"/api/asbplayer/capture"` a `_ADMIN_POSTS`.
- [ ] **Paso 4:** `pytest tests/test_netflix.py -q` pasa, y también `pytest -q -x`.
- [ ] **Paso 5:** commit `feat(netflix): record the line through asbplayer before the card`.

### Task 2: quién puede meter LinguaMiner en un iframe

**Archivos:** modificar `app/config.py` (añadir `EMBED_ORIGINS`) y `app/main.py` (middleware `no_stale_ui`). Pruebas en `tests/test_netflix.py`.

**Interfaces:** produce `config.EMBED_ORIGINS: list[str]`, leído de `LINGUAMINER_EMBED_ORIGINS` (separado por comas o espacios).

- [ ] **Paso 1: pruebas.**
  - `test_frame_ancestors_header`: `GET /` lleva `Content-Security-Policy` con `frame-ancestors 'self' chrome-extension: https://www.netflix.com`.
  - `GET /api/health` no la lleva.
  - Con `config.EMBED_ORIGINS = ["http://127.0.0.1:8990"]`, ese origen aparece en la cabecera.
- [ ] **Paso 2:** ejecutarlas; fallan.
- [ ] **Paso 3:** la cabecera se pone en las mismas respuestas HTML que ya reciben `no-cache` (`/` y `*.html`).
- [ ] **Paso 4:** pasan.
- [ ] **Paso 5:** commit `feat(security): only LinguaMiner, the extension and Netflix may frame the app`.

### Task 3: modo incrustado en la app

**Archivos:**
- Crear `static/embed.js`, que se carga después de `i18n.js` y antes de `app.js`.
- Modificar `static/app.js`, `static/index.html` (script, `#embed-note`, sin service worker con `embed=`), `static/style.css` (reglas `html.embed` / `body.embed`) y `static/i18n.js`.
- Prueba en `tests/test_netflix.py`.

**Interfaces** (globales de script clásico; `embed.js` usa las funciones de `app.js` solo al ejecutarse, nunca al cargar):

- **`EMBED: boolean`** (`?embed=netflix`). `embed.js` pone `html.embed` en cuanto carga y `body.embed` en `DOMContentLoaded`.
- **`class RemoteVideo extends EventTarget`.**
  - `currentTime` (get/set), `paused`, `duration`, `playbackRate` (get/set), `play(): Promise<void>`, `pause()`, `onState({t, paused, dur, rate})`.
  - `src`, `removeAttribute()` y `load()` no hacen nada; `canPlayType()` devuelve `""`.
  - **Reglas.** El getter extrapola mientras reproduce, como mucho 0.25 s más allá del último estado. El setter manda `cmd seek` salvo cuando está en pausa y el salto es de menos de 0.25 s. `play()` y `pause()` cambian `paused` al instante y mandan `cmd`.
  - **Eventos `play` / `pause`.** Salen solo de las transiciones que llegan en `state`.
  - **`timeupdate`.** En cada `state` mientras reproduce, y una vez al pausar o saltar.
  - **`seeked`.** Cuando se alcanza el destino pedido (a menos de 0.6 s) o cuando hay un salto de más de 1.5 s que no se pidió.
  - **`loadedmetadata`.** Cuando cambia `dur`.
- **`embedPost(msg)`, `nfCapture(segIndex) -> Promise<{audio_file, image_file} | null>` y `embedNote(key | "")`.**
- **Mensajes.** Los de la spec, más `alive` (al cargar), `session {title}` (sesión abierta), `release` (el puntero salió de las zonas), `offline` y `seek-failed`.
- **Zonas.** Se informan cada 200 ms si cambiaron.
  - Rectángulos visibles de `#overlay-ca`, `#overlay-es`, `#word-pop`, `#card-panel`, `#side-panel`, `#help-view`, `#conj-view` y `#toast`.
  - `modal = (POP && PINNED) || card-panel || side-panel || help || conj` visibles.
  - `keys` = las teclas de `KEY2ACTION` más `" "`, las cuatro flechas, `"1"`–`"5"`, `"["`, `"]"`, `"k"`, `"?"` y `"Escape"`; y `"Enter"` solo si el editor está abierto.
  - `fsKey` = `keymap.fullscreen`.

**Cambios en `app.js`:**
- `const V = EMBED ? new RemoteVideo() : $("video")`.
- `openSession`: `lector = !EMBED && (…)`; con `EMBED`, nada de `setVideoSrc`, posición guardada ni velocidad.
- `renderSegs` usa `V` para saltar.
- `toggleFullscreen` con `EMBED` hace `embedPost({type: "cmd", op: "fullscreen"})`.
- `saveResume` no hace nada con `EMBED`.
- `mineQuick` llama a `await nfCapture(i)` si el segmento no tiene audio. `mine` abre el editor y rellena audio e imagen cuando llega `nfCapture`, si el editor sigue en esa línea.
- `pollNetflix` ignora los eventos `quiet`.
- Con `EMBED` no corren `loadSessions()`, el `flush` de 15 s ni el sondeo de Netflix.

**Claves nuevas (es/ca/en):** `ts.nf_capturing`, `err.asb_capture_timeout`, `embed.waiting_subs`, `embed.asb_offline`, `embed.no_seek`.

- [ ] **Paso 1: prueba.** `test_embed_page_served`: `GET /?embed=netflix` da 200; el HTML trae `/embed.js?v=` antes de `/app.js?v=` y el `div#embed-note`.
- [ ] **Paso 2:** ejecutarla; falla.
- [ ] **Paso 3: implementar** `embed.js`, los cambios en `app.js`, el CSS y el HTML.
  - CSS: fondo transparente; se esconden la cabecera, la biblioteca, el lector, `#player-top`, `#help-line`, `#controls` y `video`.
  - `#video-wrap` va fijo a toda la ventana y el subtítulo se coloca con `bottom: var(--embed-sub-bottom, 13%)`.
  - El aviso sale arriba, `#side-panel` fijo a la derecha, y `#pad-before` / `#pad-after` ocultos.
- [ ] **Paso 4:** `pytest -q` pasa, con `test_i18n` y `test_assets` incluidos.
- [ ] **Paso 5:** commit `feat(netflix): the app's player can run embedded over Netflix`.

### Task 4: la extensión

**Archivos:** crear `extension/manifest.json`, `content.js`, `page.js`, `overlay.html`, `overlay.js`, `background.js`, `options.html`, `options.js`, `icons/{16,48,128}.png` (con `sips` desde `static/icons/icon-512.png`) y `README.md`. Pruebas en `tests/test_extension.py`.

**Interfaces:**
- **`page.js`** (mundo `MAIN`). Escucha `linguaminer:seek` (`detail` = ms) y llama al `seek` del reproductor de Netflix de la sesión más reciente. Si no puede, emite `linguaminer:seek-failed`.
- **`content.js`.** Al cargar el iframe le entrega un `MessageChannel` con `{type: "lm-hello"}`.
  - Monta en `/watch/*` y desmonta al salir, revisando cada 500 ms.
  - Contenedor: el ancestro más externo del `<video>` que mide lo mismo que la ventana (si no hay, `body`).
  - El iframe lleva `position: fixed; inset: 0; z-index: 2147483000; border: 0; pointer-events: none; color-scheme: normal` y `allow="clipboard-write; autoplay"`.
  - `keydown` y `keyup`: `window`, captura, desde `document_start`.
  - `pointermove`, `pointerdown`, `mousedown`, `click` y `pointerup` en captura. Un clic fuera de las zonas con `modal` se bloquea y se manda `outside-click`.
  - Esconde `.player-timedtext` tras recibir `session`.
  - Avisos propios (es/ca/en según `navigator.language`): «Abre LinguaMiner…» al recibir `offline`, y reintento cada 15 s.
  - `chrome.runtime.onMessage {type: "toggle"}` → responde `{enabled}`.
- **`overlay.js`.** El iframe va a `http://127.0.0.1:${port}/?embed=netflix`, con el puerto sacado de `#port=`.
  - Reenvía en los dos sentidos.
  - Manda `offline` si no llega `alive` en 8 s.
- **`background.js`.** Al pulsar el icono, el toggle; la insignia muestra «off» cuando está apagado.

- [ ] **Paso 1: pruebas** (`tests/test_extension.py`).
  - La versión del manifest es la de `pyproject`; los permisos, `["storage"]`.
  - Los `content_scripts` son solo para `https://www.netflix.com/*`, y `page.js` corre con `world: "MAIN"`.
  - `web_accessible_resources` == `["overlay.html"]`.
  - Todos los archivos que nombra el manifest existen.
- [ ] **Paso 2:** ejecutarlas; fallan.
- [ ] **Paso 3:** escribir la extensión.
- [ ] **Paso 4:** pasan. `node --check` en cada `.js` (si hay Node).
- [ ] **Paso 5:** commit `feat(extension): LinguaMiner for Netflix (overlay, keys, seeking)`.

### Task 5: arnés de punta a punta

**Archivos:** crear `scripts/netflix_harness/{fake-netflix.html, serve.py, fake_asb.py, README.md}`.

- **`fake-netflix.html`.** Un `<video>` local, un `window.netflix` falso cuyo `seek(ms)` mueve el video, un buscador `<input>` y un botón de pantalla completa con `data-uia="control-fullscreen-enter"`.
  - Un `chrome` mínimo: `runtime.getURL` → `/ext/…`, `runtime.id`, `storage.local.get`, `runtime.onMessage`.
  - Carga `/ext/page.js` y `/ext/content.js`.
- **`serve.py`.** Sirve el arnés, `/ext/` (la carpeta `extension/`) y `/video.mp4`.
- **`fake_asb.py`.** Se conecta a `/ws` y contesta `get-bound-media`, `get-subtitles`, `seek-timestamp` y `mine-subtitle`.
  - Con acción 3, manda el `addNote` sin palabra a `/ankiconnect`, con audio e imagen de muestra y la hora del último salto.
  - Al recibir la señal, cambia de episodio.

- [ ] **Paso 1: preparar.**
  - Video de prueba con `ffmpeg` (60 s, `testsrc` + `sine`) en el scratchpad.
  - LinguaMiner aislado en :8978 con `LINGUAMINER_EMBED_ORIGINS=http://127.0.0.1:8990`.
  - Anki falso en :65010, `fake_asb.py` y `serve.py` en :8990.
- [ ] **Paso 2: comprobar en el navegador de la app.**
  - La línea sigue al video y tiene los colores de la app.
  - El hover y el clic abren el popup; el clic fuera lo cierra sin pausar.
  - Teclas: Espacio, A/D/S/W, ←/→, E, P, G, `?`, Esc. Q crea la tarjeta con audio e imagen; Shift+Q rellena el editor al llegar la captura.
  - Escribir en el buscador no dispara nada.
  - Al cambiar de episodio, cambia la sesión.
  - LinguaMiner apagado y vuelto a encender: aviso y vuelta sola.
  - La captura no llega: la tarjeta sale igual.
- [ ] **Paso 3:** arreglar lo que falle (vuelve a las tareas 3 y 4) hasta que todo pase.
- [ ] **Paso 4:** commit `test(netflix): end-to-end harness for the overlay`.

### Task 6: versión, guía y PR

**Archivos:** `pyproject.toml`, `uv.lock`, `static/index.html` (`?v=`), `static/sw.js` (`CACHE` y `/embed.js` en `SHELL`), `docs/netflix.md` (reescrita para la extensión), `README.md`, ⚙️ → Netflix (`set.asb_desc` y `set.asb_how` en `i18n.js`, con un enlace a la guía), y el estado de la spec y del plan.

- [ ] **Paso 1:** subir a 1.43.0 y `uvx --from uv==0.13.6 uv lock`.
- [ ] **Paso 2:** guía con los pasos de una sola vez:
  - cargar la extensión;
  - en asbplayer, Auto-load detected subtitles activado, Display subtitles desactivado y, para que la imagen se mueva como en los otros reproductores, la imagen en WebP;
  - la tabla de teclas;
  - qué esperar.
- [ ] **Paso 3:** `pytest -q` y `ruff check app tests scripts` pasan.
- [ ] **Paso 4:** push y PR apilado sobre `feat/asbplayer-bridge`, título `v1.43.0: LinguaMiner subtitles on top of Netflix`.

### Task 7: prueba real con el usuario

- [ ] Él carga la extensión y ajusta asbplayer. Ve un episodio, pasa el ratón por las palabras, prueba las teclas y crea una tarjeta con Q y otra con el editor.
- [ ] Yo reviso, sin escribir, `desktop.log`, la sesión y las tarjetas en `app.db`, y las notas en Anki (:8767, `notesInfo`).
- [ ] Ajustes de la prueba (margen del subtítulo, pantalla completa, permiso de red local) en commits pequeños sobre el mismo PR.
