# Rediseño «Nativa», PR 4: el reproductor y Netflix — plan de implementación

> **Para agentes:** se ejecuta tarea por tarea con superpowers:subagent-driven-development (como el PR 1 y el PR 2) o superpowers:executing-plans. Los pasos usan casillas (`- [ ]`).

**Objetivo:** el reproductor, la ventana de la palabra, el editor de tarjeta, los avisos y la barra de comprensión toman la forma del §8 y el §9 de la spec. Es el cuarto PR del §10, que se hace antes que el tercero (ver «Decisiones de este plan»).

**Arquitectura:**
- **`static/index.html`:**
  - `#stage` = `#video-col` (vídeo + controles) a la izquierda y `#side-panel` (270 px) a la derecha.
  - `#side-panel` contiene, en este orden:
    - el selector «Subtítulos | Palabras»;
    - `#subs`, `#words-view` y `#subs-empty` (nuevo, para cuando no hay transcripción);
    - `#card-panel`, que entra aquí desde `#video-col`.
  - `#player-top` desaparece. Lo que tenía se reparte entre `#subs-empty` y el menú «Más».
  - `#controls` lleva:
    - fuera: reproducir, tiempo, barra, Anterior, Repetir, Siguiente, velocidad, pantalla completa y «Más» (`#more-btn`);
    - en `#more-menu`: calidad, dual, auto-pausa, condensado, sincronía, columna, volver a transcribir, adjuntar subtítulos, audio condensado y atajos.
  - En la barra de título, `#comp` (nuevo) sustituye a `#comp-chip`.
  - `#nf-bar` usa el mismo marcado que `#comp`.
- **`static/app.js`:**
  - `renderComp(root, s)` pinta los dos medidores. `updateComp()` y `renderNfBar()` la llaman.
  - `lineToast(msg, cls)`: los avisos que responden a una tecla, junto a la línea.
  - `setPanelMode("subs" | "words" | "card" | "empty")` decide qué se ve en la columna.
  - `toggleBrowser()` muestra o esconde la columna con la regla de anchura de la tarea 1.
- **`static/style.css`:** las reglas nuevas, solo con tokens.
- **`extension/content.js`:** `note()` con el estilo de lo que flota.
- **Lo que no cambia:** el servidor.

**Stack:** HTML, CSS y JS sin framework; pytest (estructura del HTML y del CSS, como `tests/test_shell.py` y `tests/test_style_tokens.py`); Playwright (MCP); `scripts/netflix_harness/`.

**Spec:** `docs/specs/2026-12-08-rediseno-nativa-design.md`. Lo que toca este PR:
- §8 (el reproductor y la ventana de la palabra);
- §9 (Netflix);
- el punto 4 del §10;
- de §3, las esquinas, las sombras y el movimiento.

## Restricciones globales

- **Alcance:**
  - Sin dependencias nuevas ni descargas. Los iconos nuevos (`#i-more`, tres puntos) se dibujan en el sprite con trazo de Lucide (24×24, trazo 2).
  - El servidor no cambia.
  - El lector (`#reader`) no se rediseña: solo pasa a la barra de título lo de su cabecera que ya pasó en el PR 2.
  - La versión no sube (ver «Decisiones de este plan»).
- **Se conservan los `id` de hoy:**
  - `play-btn`, `prev-btn`, `replay-btn`, `next-btn`, `seek`, `speed-btn`, `quality-btn`, `dual-btn`, `autopause-btn`, `condensed-btn`, `offset-minus`, `offset-plus`, `offset-val`, `browser-btn`, `fs-btn`;
  - `card-panel`, `c-*`, `word-pop`, `wp-*`, `side-panel`, `subs`, `words-view`;
  - `model-select`, `transcribe-btn`, `subs-input`, `condensed-dl`, `rec-chip`, `nf-bar`, `nf-bar-text`.

  Cambian de sitio, no de nombre: los manejadores de `app.js` y `embed.js` siguen valiendo. `tests/test_shell.py::test_every_referenced_id_exists` lo vigila.
- **Lo del PR 1 y el PR 2 sigue valiendo:**
  - colores solo con tokens y `tests/test_style_tokens.py` en verde;
  - el acento como texto, solo sobre `--bg` o `--surf`;
  - esquinas de 6, 10 y 12 px; sombras solo en lo que flota; sin píldoras, sin mayúsculas espaciadas, sin textos unidos con «·»;
  - **un botón relleno por vista como mucho:**
    - con la ventana de la palabra abierta, es «Crear tarjeta»;
    - con el editor abierto, el suyo;
    - sin transcripción, «Transcribir».
- **Letra:**
  - el tiempo de cada línea, 13 px `--dim` con `font-variant-numeric: tabular-nums`;
  - los botones de los controles, 13 px;
  - el texto del medidor, 13 px.
- **Movimiento:**
  - el menú «Más», la ventana de la palabra y los avisos entran en 150 ms;
  - la columna se abre en 200 ms;
  - con `prefers-reduced-motion: reduce`, sin transición.
- **Textos:**
  - en es, ca y en (`static/i18n.js`), y `tests/test_i18n.py` los vigila;
  - «Añadir a Anki (⏎)» pasa a «Crear tarjeta (⏎)» en el editor, para que el botón diga lo mismo que en la ventana de la palabra.
- **Pruebas:**
  - Base: 013e5f3 (`feat/nativa-2-barra` + `fix/okru-stream` + `feat/whisper-progresivo`, vía `integ/nativa-2-whisper`), con 905 verdes y 1 saltada. Siguen en verde.
  - Toda ejecución de pytest lleva `LINGUAMINER_DIR=/private/tmp/claude-501/s/611388588879/scratchpad/test-data` delante: al importar `app.main` se abre la base de datos de esa carpeta, y sin la variable es la real del usuario.
  - Entorno: `PY=../anki-seed/.venv/bin/python`, desde `.worktrees/nativa-4`.
  - Suite: `LINGUAMINER_DIR=… $PY -m pytest tests/ -q -p no:cacheprovider -o addopts=""` (con `-o addopts=""` sale la línea de resumen). Estilo: `$PY -m ruff check app/ tests/`. JS: `node --check static/app.js static/i18n.js static/embed.js static/nav.js extension/content.js`.
  - Las pruebas nuevas van en `tests/test_player_layout.py`, que reutiliza `_tree` y `_by_id` de `tests/test_shell.py` y `_decl` y `_rules` de `tests/test_style_tokens.py`.
- **Con el usuario:**
  - Playwright solo contra una copia aislada:
    - `LINGUAMINER_DIR` con `settings.json` y un `anki_port` falso escritos antes de arrancar;
    - un AnkiConnect falso en otro puerto;
    - nunca contra su app (:8977) ni su Anki (:8767).
  - Sin push ni PR sin su OK.

## Decisiones de este plan (para revisar)

1. **El PR 4 va antes que el PR 3.**
   - La spec decía lo contrario (decisión 21). Pero el 14-dic el usuario preguntó cuándo cambiaría el reproductor.
   - Además, la transcripción mientras se ve la película vive en la columna derecha. Así esa columna se construye una sola vez.
   - Este PR se construye sobre `feat/nativa-2-barra` (#36) **más** la transcripción mientras ves (#37 + #38), juntas en `integ/nativa-2-whisper` (decisión del usuario del 18-dic: las dos tocan el botón Transcribir y la columna). Su PR en GitHub se abre limpio cuando las dos líneas estén en main. El PR 3 irá encima de este.
2. **La versión no sube aquí.** Sube en el último PR que se publique, que ahora es el 3, salvo que el usuario quiera publicar después de este. Cuando suba, la app y la extensión suben juntas (§9).
3. **Transcribir y adjuntar subtítulos pasan a la columna.** Sin transcripción, `#subs-empty` ofrece:
   - el modelo;
   - «Transcribir» (el botón relleno de la vista);
   - «Adjuntar .srt».

   Con transcripción, lo mismo va en el menú «Más»: «Volver a transcribir…» y «Adjuntar subtítulos…».
4. **Fuera del menú «Más» queda lo que se usa a cada frase:** reproducir, tiempo, barra, Anterior, Repetir, Siguiente, velocidad y pantalla completa. Lo demás va en el menú. Las teclas de todo siguen igual.
5. **Anchura:**
   - Desde 1100 px, la columna se ve siempre.
   - Entre 760 y 1099 px, sale escondida. G o abrir el editor la muestran y estrechan el vídeo. Al cerrar el editor, vuelve a como estaba.
   - Por debajo de 760 px, va debajo del vídeo.
   - En la barra de título, cuando no cabe, se esconde primero «N nuevas», luego la etiqueta de nivel, y el chip i+1 queda en su número.
6. **Qué aviso va junto a la línea.** Va con `lineToast()` lo que responde a una tecla del reproductor o a un botón de la ventana de la palabra:
   - copiar;
   - tarjeta creada o repetida;
   - cambio de estado 1–5;
   - «no hay más i+1»;
   - condensado activado;
   - la tecla que no hace nada sin palabra debajo (`ts.hover`).

   Lo demás (Anki, red, trabajos, errores de la app) va arriba a la izquierda con `toast()`, con su botón si lo tiene.
7. **El medidor de comprensión es un solo componente** (`.comp`), en la barra de título del reproductor y en `#nf-bar`.

## La transcripción mientras ves (ya está en la base)

La base trae la transcripción por ventanas de #38. Lo que este PR no puede romper:

- **El botón Transcribir** (`#transcribe-btn`) conserva su manejador tal cual: manda `start = V.currentTime` (reloj del vídeo, sin `OFFSET`) y sigue el trabajo con `followLive()`. Cambia de sitio, no de lógica. «Volver a transcribir…» del menú «Más» llama al mismo manejador (p. ej. `$("transcribe-btn").click()`), no a otro camino.
- **Al terminar Whisper no se recarga la sesión.** Las líneas llegan solas: `refreshTranscript()` las cambia en su sitio sin tocar el vídeo, y llama a `renderSegs()`. `openSession(…, { reload: true })` solo queda para un `.srt` propio y para Ajustes.
- **Mientras llegan líneas, la lista se recoloca por su inicio** (`SegMap.remap`, `SEG_GEN`, `popupsOpen()`, `MINING`). Lo que este PR mueva de sitio (ventana de la palabra, editor de tarjeta en la columna) sigue contando en `popupsOpen()`: con el editor abierto en la columna no se recoloca nada. Por eso `setPanelMode()` muestra y esconde `#card-panel` (y la tarea 5, `#word-pop`) con el atributo `hidden`, que es lo que mira `popupsOpen()`; si se usa una clase, `popupsOpen()` se actualiza en el mismo commit y una prueba lo vigila (`test_card_panel_hidden_is_what_popups_watch` en la tarea 6: `setPanelMode` pone `hidden` en `#card-panel`, leído del texto de `app.js`).
- **Las peticiones con índice de línea llevan su inicio** (`seg_start`, `?start=`): si el editor nuevo arma la tarjeta, usa `cardLine()` / `CARD.seg_start` como hoy.
- **Al cerrar la sesión** (`closeSession`) se deja de seguir la transcripción (`LIVE = null`); al volver, `openSession` se engancha por `live_job`.

## Qué mirar al revisar

Cinco casos que ninguna prueba de las tareas cubre del todo. Cada uno tiene su prueba en la tarea que lo toca.

1. Una palabra en el borde del vídeo (primera o última de una línea larga, a 980×640 y en pantalla completa): la ventana queda dentro del vídeo, con la flecha apuntando a la palabra. (Tarea 5)
2. El editor abierto en una ventana de 900 px: la columna aparece; al cancelar, vuelve a esconderse. (Tarea 6)
3. Una sesión recién abierta sin transcripción: la columna explica qué hacer; al pulsar Transcribir dice que las primeras líneas llegan en un minuto, y cuando llega la primera ventana pasa a las líneas sin recargar ni parar el vídeo. Si el usuario está en «Palabras» o con el editor abierto, no se le saca de ahí. (Tarea 2)
4. El menú «Más» abierto: Esc lo cierra y devuelve el foco a «Más», Tab recorre sus elementos, y las teclas del reproductor siguen funcionando con el menú cerrado. (Tarea 3)
5. Sobre Netflix, con el sistema en claro: la capa sale oscura, la barra baja y se esconde como hoy, y no se ve nada mientras se graba. (Tarea 8)

---

### Task 1: la disposición y la columna derecha

**Archivos:** `static/index.html`, `static/style.css`, `static/app.js` (`toggleBrowser`, `setPanelTab`), `tests/test_player_layout.py` (nuevo).

**Interfaces:**
- Produce `setPanelMode(mode)`, con `mode` en `"subs"`, `"words"`, `"card"` y `"empty"`. Muestra uno de `#subs`, `#words-view`, `#card-panel` o `#subs-empty`, y marca el selector. `setPanelTab()` queda como envoltura de `setPanelMode()` para los modos `"subs"` y `"words"`.
- Produce la clase `#stage.col-open`, que decide si la columna se ve entre 760 y 1099 px.

- [ ] **Paso 1: las pruebas que fallan**, en `tests/test_player_layout.py`:
  - `test_side_panel_holds_the_column`: `#side-panel` contiene `#panel-tabs`, `#subs`, `#words-view`, `#subs-empty` y `#card-panel`, y ya no está dentro de `#video-col`;
  - `test_side_panel_is_the_spec_column`: `#side-panel` tiene `width: 270px`, `background: var(--surf)` y un `border-left` con `var(--line)`;
  - `test_video_corner`: `#video-wrap` tiene `border-radius: 10px`;
  - `test_line_times`: `.seg .time` tiene `font-size: 13px`, `color: var(--dim)` y `font-variant-numeric: tabular-nums`;
  - `test_help_line_is_gone`: no existe `#help-line` (los atajos están en Tutoriales y en «?»);
  - `test_narrow_rules`:
    - hay un `@media (max-width: 1099px)` que esconde `#side-panel` salvo con `#stage.col-open`;
    - hay un `@media (max-width: 759px)` que pone `#stage` en columna.
- [ ] **Paso 2:** correrlas y ver que fallan porque falta el marcado o la regla.
- [ ] **Paso 3:** el marcado y el CSS.
  - `#side-panel` deja de llevar `hidden` de inicio.
  - El selector «Subtítulos | Palabras» es segmentado, con el estilo de los selectores del PR 2.
  - `toggleBrowser()`:
    - desde 1100 px esconde y muestra `#side-panel`;
    - por debajo, alterna `#stage.col-open`.
- [ ] **Paso 4:** la suite y `node --check`. Esperado: todo verde.
- [ ] **Paso 5: commit** `feat(player): video on the left, a 270 px column on the right`.

### Task 2: transcribir desde la columna

**Archivos:** `static/index.html`, `static/app.js` (`loadSession`, el manejador de `#transcribe-btn`, `#subs-input`), `static/i18n.js`, `tests/test_player_layout.py`.

**Interfaces:**
- Consume `setPanelMode()` (tarea 1).
- `renderSegs()` decide la columna cuando no hay líneas:
  - sin líneas y sin transcripción en marcha de esta sesión → `setPanelMode("empty")` con la oferta (modelo, Transcribir, Adjuntar .srt);
  - sin líneas y con transcripción en marcha por ventanas (`LIVE.sid === SESSION.id` y `duration_secs > 0`) → `#subs-empty` en modo espera: el texto `pl.live_wait` y sin el botón Transcribir (está ocupado); el progreso sigue en su sitio de hoy;
  - con líneas → si la columna estaba en `"empty"`, pasa a `"subs"`; si estaba en `"words"` o `"card"`, se queda donde está.
- Las líneas llegan por `refreshTranscript()` → `renderSegs()` (ver «La transcripción mientras ves»). Un `.srt` propio pasa por `openSession(…, { reload: true })`, que también acaba en `renderSegs()`.

- [ ] **Paso 1: las pruebas que fallan:**
  - `test_player_top_is_gone`: no existe `#player-top`;
  - `test_empty_column_offers_transcription`: `#subs-empty` contiene `#model-select`, `#transcribe-btn` (con clase `primary`) y la etiqueta de `#subs-input`;
  - `test_empty_column_texts`: las claves `pl.empty_title` («Este vídeo aún no tiene subtítulos») y `pl.empty_hint` («Transcríbelo con Whisper o adjunta un .srt») existen en los tres idiomas;
  - `test_live_wait_lives_in_the_empty_column`: en `app.js`, `renderSegs` ya no escribe `pl.live_wait` dentro de `#subs` (lo pone `#subs-empty`), y el manejador de `#transcribe-btn` sigue mandando `start` y llamando a `followLive(` (lectura del texto de `app.js`, como `tests/test_shell.py`).
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** mover los controles, y en `app.js` el cambio de modo en `renderSegs()` según las tres reglas de arriba. El manejador de `#transcribe-btn` y el de `#subs-input` no cambian de lógica.
- [ ] **Paso 4:** la suite. Además, en Playwright, sobre la copia aislada:
  - se abre una sesión sin transcripción y se ve `#subs-empty`;
  - al adjuntar un `.srt` de prueba (`tests/data/` o uno escrito en el momento), salen las líneas sin recargar;
  - con un vídeo con voz (p. ej. generado con `say -v "Eddy (Francés (Francia))"` + ffmpeg) y el modelo `small` copiado a `HF_HOME` del scratchpad: Transcribir desde la columna vacía → la columna pasa a «las primeras líneas llegan en un minuto» → llegan líneas y pasa a «Subtítulos» sin eventos `emptied`/`loadstart` en el vídeo.
- [ ] **Paso 5: commit** `feat(player): transcribe or attach subtitles from the empty column`.

### Task 3: los controles y el menú «Más»

**Archivos:** `static/index.html` (sprite: `#i-more`), `static/style.css`, `static/app.js`, `static/i18n.js`, `tests/test_player_layout.py`.

**Interfaces:**
- Produce `openMoreMenu()` y `closeMoreMenu()`.
- El menú es `#more-menu`, con `role="menu"`. Cada elemento es un `button` con `role="menuitemcheckbox"` (los interruptores) o `role="menuitem"`, y conserva su `id`.

- [ ] **Paso 1: las pruebas que fallan:**
  - `test_controls_outside_the_menu`: dentro de `#controls` y fuera de `#more-menu` están `play-btn`, `time-cur`, `seek`, `prev-btn`, `replay-btn`, `next-btn`, `speed-btn`, `fs-btn` y `more-btn`;
  - `test_more_menu_holds_the_rest`: `#more-menu` contiene `quality-wrap`, `dual-btn`, `autopause-btn`, `condensed-btn`, `offset-ctl`, `browser-btn`, `retranscribe-btn` (nuevo), `attach-btn` (nuevo), `condensed-dl` y `shortcuts-btn` (nuevo);
  - `test_prev_replay_next_have_words`: `prev-btn`, `replay-btn` y `next-btn` llevan texto visible (`data-i18n` `pl.prev`, `pl.replay` y `pl.next`) además del icono;
  - `test_seek_in_accent`: `#seek` usa `accent-color: var(--acc)`;
  - `test_controls_below_the_video`: `#controls` está dentro de `#video-col` y fuera de `#video-wrap`. Hoy flotan sobre el vídeo, como en YouTube; el §8 los pone debajo;
  - `test_controls_float_in_fullscreen`: en `#video-col:fullscreen` y `#video-col.fake-fs`, `#controls` sigue encima del vídeo y se esconde con `.hide-ctl`, como hoy;
  - `test_more_menu_floats`: `#more-menu` tiene `background: var(--pop)`, borde de 1 px, `border-radius: 10px` y `box-shadow: var(--shadow-pop)`.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** el marcado, el CSS y en `app.js`:
  - los controles salen de `#video-wrap`. Fuera de pantalla completa, la línea ya no tiene que subir por encima de ellos: la regla `#video-wrap:not(.hide-ctl) #overlay-sub` solo vale en pantalla completa;
  - abrir y cerrar con «Más»;
  - cerrar con Esc, con un clic fuera y al elegir una acción (los interruptores no lo cierran);
  - el foco vuelve a `#more-btn`;
  - las teclas de hoy (E, P, K, [, ], G, ?) siguen llamando a lo mismo.
- [ ] **Paso 4:** la suite. En Playwright:
  - Tab llega a cada elemento del menú y el foco se ve;
  - con el menú cerrado, E y K siguen cambiando dual y condensado;
  - en pantalla completa (`fake-fs`), los controles aparecen al mover el ratón y se esconden solos, como hoy.
- [ ] **Paso 5: commit** `feat(player): the controls you use every line, the rest under More`.

### Task 4: la barra de título del reproductor y el medidor de comprensión

**Archivos:** `static/index.html`, `static/style.css`, `static/app.js` (`updateComp`, `renderNfBar`, `updateRecs`), `static/i18n.js`, `tests/test_player_layout.py`.

**Interfaces:**
- Produce `renderComp(root, s)`, con `s` el resultado de `compStats()`. En `root`:
  - pone el ancho de `.comp-k`, `.comp-l` y `.comp-n`;
  - escribe el texto en `.comp-text`;
  - pone `data-level` (`easy`, `fit`, `hard` o `vhard`, como `compLevel()`);
  - esconde `root` si `s.total` es 0.
- `updateComp()` la llama con `#comp`. `renderNfBar()` la llama con `#nf-bar` y conserva lo suyo (`show` y `NFB_WANT`).

- [ ] **Paso 1: las pruebas que fallan:**
  - `test_comp_replaces_the_chip`: no existe `#comp-chip`. `#comp` está en `#title-right` y contiene `.comp-track` (con `.comp-k`, `.comp-l`, `.comp-n` y tres `.comp-mark`) y `.comp-text`;
  - `test_nf_bar_uses_the_same_component`: `#nf-bar` contiene `.comp-track` y `.comp-text`, y `#nf-bar-text` es el `.comp-text`;
  - `test_comp_colors`: `.comp-k` usa `var(--acc)`, `.comp-l` `var(--w-learn)` y `.comp-n` `var(--w-new)`;
  - `test_comp_marks_at_60_75_90`: los `.comp-mark` llevan `style="left:60%"`, `left:75%` y `left:90%`;
  - `test_comp_text`: la clave `comp.text` es «Entiendes el {0} %» en es, y `comp.new` es «{0} nuevas», en los tres idiomas;
  - `test_rec_chip_is_not_a_pill`: `#rec-chip` no tiene la clase `badge` y es un `button`.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** el componente y el CSS (barra de 6 px, esquina de 3 px). Las reglas de anchura de la decisión 5 para `.comp-new` y `.comp-level`.
- [ ] **Paso 4:** la suite. En Playwright, a 1280×860 y a 980×640, en claro y en oscuro:
  - el medidor dice lo mismo que decía `#comp-chip` para la misma sesión;
  - nada se sale de la barra de título.
- [ ] **Paso 5: commit** `feat(player): one comprehension meter, in the title bar and over Netflix`.

### Task 5: la ventana de la palabra

**Archivos:** `static/index.html` (`#word-pop`), `static/style.css`, `static/app.js` (`positionPopup` solo si hace falta para el ancho nuevo), `static/i18n.js`, `tests/test_player_layout.py`, `tests/test_style_tokens.py` (si una regla existente nombra los botones viejos).

**Interfaces:**
- `#wp-card` y `#wp-edit` pasan a ser botones con texto. Su manejador no cambia.
- `#wp-status` pasa a ser un selector segmentado. Cada botón lleva su `data-st` y una raya (`::after`) del color del estado: `unknown` en `var(--w-new)`, `learning` en `var(--w-learn)`, y `known` e `ignored` sin color.

- [ ] **Paso 1: las pruebas que fallan:**
  - `test_word_pop_is_dark_and_floats`: `#word-pop` tiene `color-scheme: dark`, `width: 345px`, `background: var(--pop)`, `border-radius: 10px` y `box-shadow: var(--shadow-pop)`;
  - `test_create_card_is_the_one_purple_action`: `#wp-card` tiene clase `primary` y texto (`data-i18n` `wp.create`, «Crear tarjeta»). `#wp-edit` tiene texto (`wp.edit_first`, «Editar antes») y no es `primary`;
  - `test_status_stripes`: `#wp-status [data-st=unknown]::after` usa `var(--w-new)`, `[data-st=learning]::after` `var(--w-learn)`, y `known` e `ignored` no tienen raya de color;
  - `test_tracking_key_still_5`: la tecla 5 sigue en el manejador del reproductor (`act === "tracking"` o su equivalente).
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** marcado y CSS. Replay, decir y diccionario siguen como iconos. Lo demás de la ventana (sentidos, conjugación, ejemplos, definiciones propias) no cambia más que de estilo.
- [ ] **Paso 4:** la suite. En Playwright (caso 1 de «Qué mirar»):
  - la primera y la última palabra de una línea larga, a 980×640 y en pantalla completa (`fake-fs`);
  - el rectángulo de `#word-pop` queda dentro del de `#video-wrap`, y la flecha apunta a la palabra.
- [ ] **Paso 5: commit** `feat(player): the word window, dark, with one purple action`.

### Task 6: el editor de tarjeta en la columna

**Archivos:** `static/index.html`, `static/style.css`, `static/app.js` (`openCard`/`closeCard` o sus nombres de hoy, y `sendCard`), `static/i18n.js`, `tests/test_player_layout.py`.

**Interfaces:**
- Consume `setPanelMode("card")` y `#stage.col-open` (tarea 1).
- Al abrir, guarda el modo anterior y si la columna estaba abierta. Al cerrar (Cancelar, Esc o tras crear), los restaura.

- [ ] **Paso 1: las pruebas que fallan:**
  - `test_card_panel_in_the_column`: `#card-panel` está dentro de `#side-panel`;
  - `test_card_actions`: `#c-send` es `primary` con texto `card.create` («Crear tarjeta (⏎)»), y `#c-cancel` va antes que `#c-send`;
  - `test_card_panel_is_not_floating`: `#card-panel` no tiene `box-shadow` (vive en la columna, no flota).
  - `test_card_panel_hidden_is_what_popups_watch`: en `app.js`, `setPanelMode` muestra y esconde `#card-panel` con `.hidden`, y `popupsOpen` sigue mirando `$("card-panel").hidden` (o lo que lo sustituya, en los dos sitios a la vez).
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** mover el marcado. En `app.js`, abrir y cerrar con el modo de columna. ⏎ y Esc no cambian.
- [ ] **Paso 4:** la suite. En Playwright (caso 2 de «Qué mirar»):
  - a 900×700, ⇧Q sobre una palabra abre la columna con el editor;
  - Cancelar la vuelve a esconder;
  - a 1280×860, al crear la tarjeta vuelve a la transcripción en la línea activa.
- [ ] **Paso 5: commit** `feat(player): the card editor takes the right column`.

### Task 7: la línea sobre el vídeo y los avisos

**Archivos:** `static/style.css`, `static/app.js` (`toast`, `lineToast` nuevo, y las llamadas de la decisión 6), `tests/test_player_layout.py`, `tests/test_style_tokens.py` (`test_over_video_is_dark` si hace falta).

**Interfaces:**
- `toast(msg, cls, accion, ms)` no cambia de firma: el aviso sale arriba a la izquierda de `#page-area`.
- Produce `lineToast(msg, cls = "ok")`:
  - el aviso sale dentro de `#video-wrap`, encima de `#overlay-sub`, y dura 1,6 s;
  - fuera del reproductor (lector, Netflix) hace lo mismo que `toast()`.

- [ ] **Paso 1: las pruebas que fallan:**
  - `test_line_is_white_on_dim_black`: `#overlay-ca` tiene `color: var(--on-video)`, `background: var(--video-shade)` (los tokens del PR 1: blanco, y negro al 60 % en los dos modos) y `font-weight: 600` (hoy le falta el peso);
  - `test_general_toast_top_left`: `#toast` tiene `top` y `left` y no `bottom`;
  - `test_line_toast_exists`: existe `#line-toast` dentro de `#video-wrap`;
  - `test_key_answers_use_line_toast`: en `app.js`, las claves `ts.copied`, `ts.hover`, `ts.condensed_on` y `ts.no_recs` se pasan a `lineToast(`, no a `toast(` (búsqueda por texto).
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** el CSS, `lineToast()` y cambiar las llamadas de la decisión 6. Las demás llamadas a `toast()` (82 hoy) no se tocan.
- [ ] **Paso 4:** la suite. En Playwright:
  - Q sobre una palabra deja el aviso junto a la línea;
  - un error de Anki (el AnkiConnect falso apagado) sale arriba a la izquierda, con su botón.
- [ ] **Paso 5: commit** `feat(player): the line in white on dim black; notices where you are looking`.

### Task 8: Netflix

**Archivos:** `static/style.css` (`#nf-bar`, `#embed-note`), `extension/content.js` (`note()`), `tests/test_player_layout.py`, `tests/test_netflix.py` (si mira el estilo de `note()`).

**Interfaces:** ninguna nueva. `embed.js` no cambia: el hover, el escondido a ~1 s y el no verse mientras se graba siguen donde están.

- [ ] **Paso 1: las pruebas que fallan:**
  - `test_nf_bar_floats`: `#nf-bar` tiene `background: var(--pop)`, borde de 1 px y `border-radius: 10px`;
  - `test_embed_note_same_style`: `#embed-note` tiene los mismos tres valores;
  - `test_content_note_style`:
    - el estilo de `note()` en `extension/content.js` usa la fuente del sistema (`-apple-system` o `system-ui`), esquina de 10 px y el fondo y el borde de `--pop` en oscuro (los valores del bloque de tokens, escritos, porque `content.js` vive en la página de Netflix);
    - ya no usa `#16182a`.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** el CSS y el estilo de `note()`.
- [ ] **Paso 4:** la suite y el arnés `scripts/netflix_harness/` (caso 5 de «Qué mirar»):
  - la línea se queda con la ventana de la palabra abierta;
  - la barra baja y se esconde;
  - nada se ve mientras se graba;
  - con el sistema en claro, la capa sale oscura.
- [ ] **Paso 5: commit** `feat(netflix): the comprehension bar and notices in the new look`.

### Task 9: la comprobación de todo

**Archivos:** ninguno nuevo, salvo lo que salga de la revisión.

- [ ] **Paso 1:** Playwright sobre la copia aislada. Reproductor, lector y Netflix (arnés):
  - a 1280×860, a 980×640 y a 400 px;
  - en claro y en oscuro;
  - capturas en el scratchpad.
  - Esperado:
    - sin desplazamiento horizontal;
    - nada se sale de la barra de título;
    - la ventana de la palabra queda dentro del vídeo;
    - el foco se ve con Tab en los controles, el menú, la columna y la ventana de la palabra.
- [ ] **Paso 2:** la suite, ruff y `node --check`. Esperado: verde, con las pruebas nuevas sumadas a las 783 de la base.
- [ ] **Paso 3:** la revisión de toda la rama (subagent-driven: un revisor con el modelo más capaz), con esta lista de «Qué mirar» y las decisiones del plan.
- [ ] **Paso 4:** una prueba en una fusión de prueba sobre la versión que el usuario tiene (`94cc71f` o la que haya entonces). Si conflictúa con lo de ok.ru o con la transcripción mientras se ve, se resuelve ahí y se apunta.
