# Rediseño «Nativa», PR 2: barra lateral y páginas — plan de implementación

> **Para agentes:** se ejecuta tarea por tarea con superpowers:subagent-driven-development (la forma que el usuario eligió para el PR 1) o superpowers:executing-plans. Los pasos usan casillas (`- [ ]`).

**Objetivo:** la app se navega con una barra lateral de seis destinos y páginas con su propia ruta, en lugar de la cabecera y las ventanas modales. Es el segundo de los cuatro PR del §10 de la spec.

**Arquitectura:**
- **`static/nav.js` (nuevo):** la lógica de navegación, sin DOM:
  - las rutas;
  - qué hacer al ir atrás o adelante;
  - cuándo se ve la barra;
  - a quién van las teclas.

  Se carga antes de `app.js` como `window.LMNav`, y node la prueba con `require`.
- **`static/index.html`:**
  - `#app` = `nav#sidebar` + `#page-area`, que contiene `#titlebar`, `#degraded` y seis `section.page`.
  - Lo que había en las ventanas de Configuración, Estadísticas y la guía de Netflix pasa a sus páginas, con los mismos `id`.
  - Se quedan como hojas encima de la página: `#help-view` (tecla ?), `#conj-view`, `#level-dlg` y `#port-dlg`.
- **`static/app.js`:**
  - `showPage()` y el historial (`history.pushState` con `{page, session}`);
  - cada página carga sus datos al mostrarse, y salir de Biblioteca pausa el vídeo;
  - `#app` lleva `data-page` y `data-view` (`list`, `player` o `reader`), y el CSS los usa para decidir qué sale en la barra de título.
- **Dentro de Netflix** (`EMBED`) no arranca nada de esto: ni rutas, ni historial, ni barra.

**Stack:** HTML, CSS y JS sin framework (el servidor solo cambia dos textos); pytest; node para `nav.js`; Playwright (MCP); `scripts/netflix_harness/`.

**Spec:** `docs/specs/2026-12-08-rediseno-nativa-design.md`. Lo que toca este PR:
- §5 (la ventana y la barra lateral) y §6 (de dónde a dónde);
- §7, salvo «Configura Netflix», «Conectar Anki» y los nueve capítulos, que son del PR 3;
- el punto 2 del §10;
- los tamaños de letra del §3.

## Restricciones globales

- **Alcance:**
  - Sin dependencias nuevas ni descargas. Los iconos nuevos se dibujan en el sprite de `index.html`, con trazo de Lucide (24×24, trazo 2), que el aviso de `THIRD_PARTY_NOTICES.md` ya cubre.
  - Un solo `style.css` para la app y la capa de Netflix. La capa no cambia de comportamiento ni de aspecto: dentro de `body.embed` no hay barra lateral ni barra de título.
  - El reproductor y la ventana de la palabra no se rediseñan aquí (PR 4). Solo cambia dónde viven sus chapas y su botón de volver.
  - La versión no sube (§10).
- **Lo del PR 1 sigue valiendo:**
  - colores solo con tokens (`var(--x)`), y las pruebas de `tests/test_style_tokens.py` en verde;
  - el acento como texto, solo sobre `--bg` o `--surf`; sobre la barra lateral, solo en iconos; sobre `--sel`, el texto va en `--ink`;
  - esquinas de 6, 10 y 12 px; sombras solo en lo que flota; sin píldoras, sin mayúsculas espaciadas, sin textos unidos con «·»;
  - un botón relleno por vista como mucho.
- **Letra (§3):**
  - grupos de la barra lateral: 12 px seminegrita, en minúscula normal;
  - filas de la barra: 14 px;
  - barra de título: 15 px seminegrita;
  - frase principal de página: 24 px negrita;
  - cifras grandes: 28 px negrita con números tabulares.
- **Movimiento:** la barra se pliega en 200 ms. Con `prefers-reduced-motion: reduce`, sin transición.
- **Textos:**
  - en es, ca y en (`static/i18n.js`), y `tests/test_i18n.py` los vigila;
  - en español, «Configuración» pasa a «Ajustes». El catalán («Configuració») y el inglés («Settings») no cambian.
- **Pruebas:**
  - Base: 96b442c, con 708 verdes y 1 saltada. Siguen en verde.
  - Entorno: `PY=../anki-seed/.venv/bin/python`, desde `.worktrees/nativa-2`. Crear otro descarga paquetes: preguntar antes.
  - Suite: `$PY -m pytest tests/ -q -p no:cacheprovider`. Estilo: `$PY -m ruff check app/ tests/`. JS: `node --check static/nav.js static/app.js static/i18n.js static/embed.js`.
  - Las líneas citadas son las de la base y se mueven al editar.
- **Con el usuario:**
  - nunca contra su app (:8977) ni su Anki (:8767);
  - ni su nombre en el código, en los commits ni en el PR;
  - commits con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`;
  - push, PR, merge y release, solo con su OK.

**La app aislada (para Playwright):**

```bash
LM=$(mktemp -d) && mkdir -p "$LM/data" && echo '{"language": "ca", "anki_port": 65011}' > "$LM/data/settings.json"
LINGUAMINER_DIR="$LM/data" $PY -m uvicorn app.main:app --host 127.0.0.1 --port 8981
```

- El `settings.json` se escribe antes de arrancar.
- Si una prueba necesita «Anki conectado», el controlador arranca un AnkiConnect falso en el 65011. No está en el repo.
- El ejemplo se carga con `POST /api/sessions/sample`.
- El modo se cambia con `browser_emulate_media`.
- Las capturas se guardan fuera del repo.

## Decisiones de este plan

Rellenan huecos de la spec y van en el PR para que el usuario las revise:

1. **Títulos.** La barra de título lleva el nombre de la página, o el título del vídeo o del libro abierto. No se repite debajo. Los 24 px son para la frase principal de la página («Conoces 2.340 palabras de catalán»).
2. **Entre 760 y 1100 px**, la barra lateral empuja el contenido; no va encima.
3. **El estado de Anki** en verde abre Ajustes → Anki. En rojo abre el diálogo del puerto, como hoy, hasta que el PR 3 traiga «Conectar Anki».
4. **La tecla ?** sigue abriendo la lista de atajos como hoja, encima de cualquier página, sin dejar el vídeo. La misma lista sale en Tutoriales.
5. **Netflix** en este PR: la guía de hoy y la sección de asbplayer. La cara «Listo para ver Netflix» y «Configura Netflix» son del PR 3. El botón «Netflix» de la biblioteca se va.
6. **Tutoriales** en este PR: el ejemplo, la lista de atajos y «Más detalles en la guía». Los nueve capítulos son del PR 3.
7. **Un vídeo que termina de importarse** mientras se está en otra página se abre en Biblioteca y lleva allí, como hoy bajo las ventanas modales.
8. **Volver a la lista.**
   - Pulsar en la barra la página en la que ya se está no hace nada.
   - «‹ Biblioteca» cierra el vídeo y añade una entrada al historial, así que Atrás lo vuelve a abrir, como en un navegador.
   - Al recargar con un vídeo abierto, sale la lista: el reproductor no tiene ruta propia (§5).
9. **Tarjetas de la biblioteca.** La línea secundaria junta lo de las chapas de hoy con comas: «72 % conocido, 8 nuevas, Whisper».
10. **Fuera de la biblioteca:** el título «Tu biblioteca» y la frase de debajo. Lo dice la barra de título.
11. **Estadísticas** pierde la línea «N tarjetas en M sesiones»; la cifra «tarjetas» lo cubre. El anillo de estados pasa a ser la barra de Tu nivel (§6).
12. **Esc** también cierra la barra lateral cuando va encima (ventanas de menos de 760 px).

## Lo que más puede fallar (Review Focus)

1. **La capa de Netflix.**
   - Si el enrutador corre dentro del iframe, cada línea abierta deja entradas en el historial de la pestaña de Netflix, y su botón Atrás deja de salir del episodio.
   - Si la barra lateral o la de título se pintan, tapan el episodio.
   - Lo fijan `test_embed_has_no_shell` (tarea 2) y `test_router_never_runs_embedded` (tarea 3). El arnés lo mira (tarea 10).
2. **Un cambio en Ajustes o una transcripción que termina saca al usuario de donde está.**
   - Cuatro sitios vuelven a pintar la sesión con `openSession(SESSION.id)` (app.js:670, 682, 2126 y 2144). Ninguno puede cambiar de página ni dejar una entrada en el historial.
   - Lo fija `test_rerenders_do_not_navigate` (tarea 3), y Playwright lo mira (tarea 3, caso k).
3. **Las teclas del reproductor actúan en otra página.** Espacio, A, D, Q o 1–4 en Estadísticas no pueden tocar el vídeo escondido.
   - Lo fijan `test_keys_go_to_what_is_on_screen` (tarea 1) y `test_keys_use_keystarget` (tarea 3), y Playwright lo mira (tarea 3, caso g).
4. **Atrás, Adelante y recargar.**
   - Atrás desde un vídeo vuelve a la lista.
   - Atrás desde Ajustes vuelve al vídeo, pausado y sin recargarlo.
   - Recargar en `#ajustes` se queda en Ajustes.
   - Recargar con un vídeo abierto da la lista.
   - Lo fijan las pruebas de `reconcile` (tarea 1), y Playwright lo mira (tarea 3, casos b–f).
5. **Una referencia a un elemento que ya no existe rompe toda la app al cargar.** Por ejemplo, `$("settings-view").onclick` sobre `null`.
   - Lo fija `test_every_referenced_id_exists` (tarea 2), que vale para todas las tareas siguientes.

---

### Task 1: la lógica de navegación (`static/nav.js`)

**Archivos:**
- Crear: `static/nav.js` y `tests/test_nav.py`.
- Modificar: `static/index.html` (añadir `<script src="/nav.js?v=1.44.0"></script>` justo antes del de `app.js`) y `static/sw.js` (`"/nav.js"` en `SHELL`, después de `"/app.js"`).

**Interfaces que produce** (`window.LMNav` en el navegador, `module.exports` en node; funciones puras que no tocan DOM ni almacenamiento):
- `PAGES`: `["biblioteca", "netflix", "estadisticas", "nivel", "tutoriales", "ajustes"]`.
- `parseHash(hash: string) -> {page, section}`:
  - compara en minúsculas;
  - `"#ajustes/anki"` da `{page: "ajustes", section: "anki"}`;
  - vacío, `"#"` o una página que no existe dan `{page: "biblioteca", section: null}`.
- `hashFor(page, section = null) -> string`: `"#nivel"` o `"#ajustes/anki"`.
- `reconcile(target: {page, session}, current: {page, session}) -> {page, open, close}`:
  - si `target.page` no es Biblioteca: `{page: target.page, open: null, close: false}`; la sesión abierta sigue abierta;
  - si es Biblioteca y `target.session` es otra que `current.session`: `open: target.session`;
  - si es Biblioteca, `target.session` es `null` y hay sesión abierta: `close: true`;
  - si no, nada que abrir ni cerrar.
- `layoutFor(width) -> "wide" | "medium" | "narrow"`: `wide` con 1100 o más; `narrow` con menos de 760.
- `sidebarStep(state, event, layout) -> state`:
  - `state` es `{pref: "shown" | "hidden", auto: boolean, overlay: boolean}` y no se modifica: se devuelve uno nuevo;
  - `event.type` es `toggle`, `openSession`, `closeSession`, `choose` o `escape`.
- `sidebarShown(state, layout) -> boolean`.
- `isSidebarShortcut(e, isMac) -> boolean`, con `e = {key, ctrlKey, metaKey, shiftKey, altKey}`.
- `keysTarget({page, view, blocked}) -> "player" | "reader" | null`.

**Reglas de la barra:**

| Evento | Qué hace |
|---|---|
| `toggle` | en `narrow`, invierte `overlay`; si no, cambia lo que se ve: si la barra está a la vista, `pref = "hidden"`; si no, `pref = "shown"`; en los dos casos, `auto = false` |
| `openSession` | fuera de `wide`: `auto = true` y `overlay = false` |
| `closeSession` | `auto = false` |
| `choose` y `escape` | `overlay = false` |

- `sidebarShown`: en `narrow`, `overlay`; en los otros, `pref === "shown" && !auto`.
- El atajo, en Mac: Control+Comando+S, sin Mayúsculas ni Opción. Fuera del Mac: Control+Mayúsculas+S, sin Comando ni Alt. La letra, en mayúscula o minúscula.

- [ ] **Paso 1: las pruebas.** `tests/test_nav.py` se salta si `shutil.which("node")` es `None`.
  - **El ayudante:** `nav(expr)` corre `node -e` con `const N = require(<ruta absoluta de static/nav.js>); process.stdout.write(JSON.stringify(<expr>))` y devuelve el JSON.
  - **`test_pages_and_routes`:**
    - `N.PAGES` es la lista de arriba;
    - `parseHash` de `""`, `"#"` y `"#nada"` da Biblioteca;
    - `"#Estadisticas"` da `estadisticas`;
    - `"#ajustes/anki"` da sección `anki`;
    - `parseHash(hashFor(p))` devuelve `p` para las seis.
  - **`test_back_from_a_video_closes_it`:** `reconcile({page:"biblioteca",session:null},{page:"biblioteca",session:"a"})` es `{page:"biblioteca",open:null,close:true}`.
  - **`test_forward_reopens_the_video`:** destino `{biblioteca,"a"}` desde `{biblioteca,null}` da `open: "a"`.
  - **`test_other_pages_keep_the_session`:**
    - destino `{ajustes,null}` desde `{biblioteca,"a"}` da `{page:"ajustes",open:null,close:false}`;
    - destino `{biblioteca,"a"}` desde `{ajustes,"a"}` no abre ni cierra nada.
  - **`test_switching_videos_in_history`:** destino `{biblioteca,"b"}` desde `{biblioteca,"a"}` da `open: "b"` y `close: false`.
  - **`test_layouts`:** 1280 y 1100 dan `wide`; 1099 y 760, `medium`; 759 y 400, `narrow`.
  - **`test_sidebar_hides_itself_for_a_video_below_1100`:** desde `{pref:"shown",auto:false,overlay:false}`:
    - con `openSession` en `medium`, `sidebarShown` es falso;
    - después, con `toggle`, verdadero, y `pref` sigue en `"shown"`;
    - con `openSession` en `wide`, sigue a la vista.
  - **`test_toggle_is_remembered`:**
    - en `wide`, `toggle` pasa `pref` a `"hidden"` y otro `toggle`, a `"shown"`;
    - `closeSession` tras `openSession` en `medium` devuelve la barra.
  - **`test_narrow_is_an_overlay`:**
    - en `narrow` empieza escondida;
    - `toggle` la abre; `choose` la cierra;
    - `toggle` y luego `escape` la cierran;
    - `pref` no cambia en todo el recorrido.
  - **`test_step_does_not_mutate`:** el objeto de entrada sale igual (comparado con `JSON.stringify` antes y después).
  - **`test_sidebar_shortcut`:**
    - con Mac:
      - `{key:"s",ctrlKey:true,metaKey:true}` da verdadero;
      - lo mismo con `shiftKey:true`, falso;
      - `{key:"s",metaKey:true}` (guardar), falso;
    - fuera del Mac:
      - `{key:"S",ctrlKey:true,shiftKey:true}` da verdadero;
      - `{key:"s",ctrlKey:true}`, falso;
      - Control+Comando+S, falso.
  - **`test_keys_go_to_what_is_on_screen`:**
    - `{page:"biblioteca",view:"player",blocked:false}` da `"player"`, y con `view:"reader"`, `"reader"`;
    - con `page:"ajustes"` y `view:"player"`, `null`;
    - con `view:"list"`, `null`;
    - con `blocked:true`, `null`.
  - **`test_nav_is_loaded_before_app`:**
    - en `index.html`, el `<script>` de `nav.js` va antes que el de `app.js`;
    - `sw.js` tiene `"/nav.js"` en `SHELL`.
- [ ] **Paso 2: comprobar que fallan.** Correr `$PY -m pytest tests/test_nav.py -q -p no:cacheprovider`. **Esperado:** fallan; `nav.js` no existe.
- [ ] **Paso 3: `static/nav.js`.**
  - Un módulo UMD: si existe `module.exports`, se exporta ahí; si no, va a `window.LMNav`.
  - Los cortes, en constantes `WIDE = 1100` y `NARROW = 760`.
  - Después, el `<script>` en `index.html` y la entrada en `sw.js`.
- [ ] **Paso 4: comprobar que pasan.** Correr las pruebas y `node --check static/nav.js`. **Esperado:** pasan.
- [ ] **Paso 5: suite completa y ruff.** Después, commit `feat(nav): navigation logic without the DOM (routes, history, sidebar, keys)`.

### Task 2: el armazón: barra lateral, barra de título y páginas

**Archivos:** `static/index.html`, `static/style.css`, `static/i18n.js`, `static/app.js` (solo lo que dejaría de funcionar), `app/main.py` y `app/ytdlp.py` (los textos «Configuración»), `tests/test_shell.py` (nueva), `tests/test_icons.py` y `tests/test_style_tokens.py`.

**Interfaces que produce:**
- **El armazón:**
  - `#app` (con `data-page="biblioteca"` y `data-view="list"`);
  - `nav#sidebar`, con `a[data-page]` y `.side-foot`;
  - `#anki-badge`: un `<button>` con `data-state` (`up`, `down` o `squatted`), `.dot`, `.anki-label` y `.anki-sub`;
  - `#sb-scrim`.
- **La barra de título:** `#titlebar`, con `#sb-toggle`, `#crumb`, `#page-title` y `#title-right`.
- **Las páginas:** `section#page-<nombre>.page` × 6, cada una con un `.page-body`. La clase `.page-h` es la frase de 24 px.
- **Clases del CSS para la tarea 3:**
  - `#app.sb-hidden`: barra plegada en `wide` y `medium`;
  - `#app.sb-open`: barra encima en `narrow`.
- **Se mueven con el mismo `id`:**
  - lo de Configuración y `#stats-body`;
  - los `nfg-*`, `asb-*` y `seed-*`;
  - `#lib-search-sec` y `#lib-search`, `#rec-chip` y `#comp-chip`.

- [ ] **Paso 1: las pruebas** (`tests/test_shell.py`; las de CSS usan `_css`, `_rules` y `_decl` de `tests/test_style_tokens.py`).
  - **`test_six_destinations`:**
    - en `nav#sidebar`, seis `<a href="#X" data-page="X">`, en orden: biblioteca, netflix, estadisticas, nivel, tutoriales, ajustes;
    - sus textos llevan `data-i18n` `nav.library`, `nav.netflix`, `nav.stats`, `nav.level`, `nav.tutorials` y `nav.settings`;
    - entre netflix y estadisticas, un `.side-group` con `data-i18n="nav.progress"`;
    - tutoriales, ajustes y `#anki-badge` van dentro de `.side-foot`;
    - el `nav` lleva `data-i18n-aria="nav.aria"`.
  - **`test_six_pages`:**
    - seis `<section id="page-X" class="page"`;
    - todas menos `page-biblioteca` llevan `hidden`;
    - `#home`, `#reader` y `#player` están dentro de `#page-biblioteca`;
    - `#degraded` va en `#page-area`, justo después de `#titlebar`.
  - **`test_the_header_and_the_modal_windows_are_gone`:** no quedan `id="brand"`, `stats-btn`, `settings-btn`, `nf-btn`, `settings-view`, `stats-view`, `nf-guide-view`, `stats-close`, `settings-close` ni `nf-guide-close`, ni `<header>` fuera de `#titlebar`.
  - **`test_every_referenced_id_exists`:** cada `$("x")` literal de `app.js` (regex `\$\("([A-Za-z][\w-]*)"\)`) tiene un `id="x"` en `index.html` o dentro de una plantilla de `app.js`. **Esperado ya en la base:** pasa (235 de 235). Es una guarda.
  - **`test_titlebar`:**
    - `#titlebar` contiene `#sb-toggle` (con `aria-controls="sidebar"`, `data-i18n-title="nav.toggle"` y `data-i18n-aria="nav.toggle"`);
    - `#crumb`, con `hidden` y un texto `data-i18n="nav.library"`;
    - `#page-title`;
    - `#title-right`, con `#lib-search-sec`, `#rec-chip` y `#comp-chip` dentro.
  - **`test_shell_css`:**
    - `#sidebar`: `width: 200px`, `background: var(--side)` y `border-right: 1px solid var(--line)`;
    - `#sidebar a`: `min-height: 32px` y `font-size: 14px`;
    - `#sidebar a .ic`: 18 px de ancho y alto, `color: var(--acc)`;
    - `#sidebar a[aria-current="page"]`: `background: var(--sel)` y `color: var(--ink)`;
    - `.side-group`: `font-size: 12px`, `font-weight: 600` y sin `text-transform`;
    - `#titlebar`: `height: 48px` y `border-bottom: 1px solid var(--line)`;
    - `#page-title`: `font-size: 15px` y `font-weight: 600`;
    - `.page-h`: `font-size: 24px` y `font-weight: 700`.
  - **`test_title_right_follows_the_view`:**
    - existe una regla con `display: none` para `#rec-chip` y `#comp-chip` cuando `#app` no es `[data-page="biblioteca"][data-view="player"]`;
    - otra para `#lib-search-sec` cuando no es `[data-page="biblioteca"][data-view="list"]`.
  - **`test_embed_has_no_shell`:** en el bloque de la capa:
    - `body.embed #sidebar`, `body.embed #titlebar` y `body.embed #sb-scrim` con `display: none !important`;
    - `body.embed #app` con `display: block`.
  - **`test_fake_fullscreen_covers_the_shell`:**
    - el `z-index` de `#video-col.fake-fs` (50) es mayor que el de `#sidebar`, `#titlebar` y `#sb-scrim`;
    - ninguna regla de `#app`, `#page-area` o `.page` declara `z-index`, `transform`, `filter`, `contain` ni `will-change`, que atraparían el vídeo debajo de la barra.
  - **`test_anki_status_in_the_sidebar`:**
    - `#anki-badge` es un `<button` dentro de `.side-foot`, con un `class="dot"`;
    - en CSS, `#anki-badge[data-state="up"] .dot` lleva `background: var(--ok)`, y `down` y `squatted`, `var(--err)`.
  - **`test_settings_is_called_ajustes_in_spanish`:**
    - no queda «Configuración» en `static/i18n.js`, `app/main.py`, `app/ytdlp.py` ni `static/index.html`;
    - `nav.settings` vale «Ajustes», «Configuració» y «Settings».
  - **En `tests/test_icons.py`:**
    - `test_geo_blocked_names_settings` lee `nav.settings` en lugar de `hdr.settings`;
    - `test_aria_sync_only_on_pad_buttons` admite los `id` `pad-before`, `pad-after`, `sb-toggle` y `sidebar`, y donde hay `data-i18n-title`, la clave de `aria` es la misma;
    - `test_new_icons` añade `i-sidebar`, `i-library` e `i-gauge` (`<symbol id="…" viewBox="0 0 24 24">`).
  - **En `tests/test_style_tokens.py`:** `#stats-box` sale de las listas de superficies flotantes; `.modal-box` se queda, porque lo usan las hojas.
- [ ] **Paso 2: comprobar que fallan.** **Esperado:** fallan todas menos `test_every_referenced_id_exists`.
- [ ] **Paso 3: el marcado.**
  - **El orden en `body`:** el sprite; `<div id="app">` con `nav#sidebar`, `#sb-scrim` (`hidden`) y `#page-area`. Fuera de `#app` se quedan, en su orden de hoy: `#toast`, `#embed-note`, `#nf-bar`, `#help-view`, `#conj-view`, `#progress-pill`, los dos `dialog` y los `script`.
  - **La barra lateral, de arriba abajo:**
    - Biblioteca (`i-library`) y Netflix (`i-tv`);
    - el grupo «Tu progreso»: Estadísticas (`i-chart`) y Tu nivel (`i-gauge`);
    - `.side-foot`: Tutoriales (`i-book`, el libro abierto del §4), Ajustes (`i-gear`) y `#anki-badge`.
  - **`#anki-badge`:** `<button id="anki-badge" type="button" data-state="down"><i class="dot"></i><span class="anki-label">Anki…</span><small class="anki-sub" hidden></small></button>`.
  - **Iconos nuevos en el sprite:** `i-sidebar` (panel con columna izquierda, «panel-left»), `i-library` («library») e `i-gauge` («gauge»).
  - **`#titlebar`:**
    - `#sb-toggle` con `i-sidebar`;
    - `#crumb` con `i-chevron-l` y `nav.library`;
    - `<h1 id="page-title">`;
    - `#title-right`.
  - **La cabecera se va:**
    - `#rec-chip` y `#comp-chip` pasan a `#title-right`;
    - `#stats-btn`, `#settings-btn` y `#brand` se borran;
    - `#lib-search-sec` deja de ser `section` y pasa a ser el `div.search-wrap` con `#lib-search`, dentro de `#title-right`;
    - `#search-results` se queda en `#home`.
  - **`#nf-btn`** se borra de `.new-session`.
  - **Las páginas:**
    - **`#page-biblioteca`:** `#home`, `#reader` y `#player`, como están.
    - **`#page-ajustes`:** `<div class="page-body" id="settings-box">` con las secciones de hoy, sin `.stats-head` ni el botón de cerrar.
    - **`#page-estadisticas`:** `<div class="page-body" id="stats-box"><div id="stats-body"></div></div>`.
    - **`#page-netflix`:** `<div class="page-body">` con lo que había dentro del `.modal-box` de la guía, sin el botón de cerrar. Su `h2` lleva la clase `page-h`.
    - **`#page-nivel` y `#page-tutoriales`:** un `.page-body` vacío. Las tareas 8 y 9 los llenan.
- [ ] **Paso 4: el CSS.**
  - **`#app`:**
    - `display: grid; grid-template-columns: 200px minmax(0, 1fr); min-height: 100vh; transition: grid-template-columns 200ms;`
    - `#app.sb-hidden`: `grid-template-columns: 0 minmax(0, 1fr)`, y `#app.sb-hidden #sidebar`, `visibility: hidden`.
  - **`#sidebar`:**
    - `position: sticky; top: 0; height: 100vh; overflow-y: auto; z-index: 20;` y los valores de la prueba;
    - las filas, sin subrayado y con 6 px de esquina, y su texto en `--ink`.
  - **`#titlebar`:** `position: sticky; top: 0; z-index: 20; display: flex; align-items: center; gap: 8px; padding: 0 14px; background: var(--bg);`. `#title-right` lleva `margin-left: auto`.
  - **`.page-body`:** `max-width: 960px; margin: 0 auto; padding: 24px 22px;`.
  - **Con menos de 760 px:**
    - `#app` en una sola columna;
    - `#sidebar`: `position: fixed; inset: 0 auto 0 0; width: 240px; z-index: 45; transform: translateX(-100%); transition: transform 200ms`;
    - `#app.sb-open #sidebar`: `transform: none`;
    - `#sb-scrim`: `position: fixed; inset: 0; z-index: 44; background: var(--video-shade)`;
    - `#stage` en columna y `#side-panel` a lo ancho, con `max-height: 45vh`. Esto sale del bloque de 480 px.
  - **Sin movimiento:** con `prefers-reduced-motion: reduce`, sin transición en `#app` ni en `#sidebar`.
  - **Fuera:**
    - `header`, `h1#brand`, `.brand-dot` y `.header-right`;
    - sus reglas de 480 px y la de `#stats-btn, #settings-btn`;
    - `#stats-view` y `#stats-view[hidden]`.
  - **La capa:** la regla de `test_embed_has_no_shell`, en el bloque de `body.embed`.
- [ ] **Paso 5: los textos** (es / ca / en).

  | Clave | es | ca | en |
  |---|---|---|---|
  | `nav.aria` | Secciones | Seccions | Sections |
  | `nav.toggle` | Mostrar u ocultar la barra lateral | Mostra o amaga la barra lateral | Show or hide the sidebar |
  | `nav.library` | Biblioteca | Biblioteca | Library |
  | `nav.netflix` | Netflix | Netflix | Netflix |
  | `nav.progress` | Tu progreso | El teu progrés | Your progress |
  | `nav.stats` | Estadísticas | Estadístiques | Statistics |
  | `nav.level` | Tu nivel | El teu nivell | Your level |
  | `nav.tutorials` | Tutoriales | Tutorials | Tutorials |
  | `nav.settings` | Ajustes | Configuració | Settings |
  | `anki.closed` | Anki no responde | L'Anki no respon | Anki is not responding |
  | `anki.squatted` | Puerto de Anki ocupado | Port de l'Anki ocupat | Anki port taken |
  | `tip.anki_up` | Abrir Ajustes → Anki | Obre Configuració → Anki | Open Settings → Anki |

  - **Se borran** `hdr.stats` y `hdr.settings`.
  - **En español:**
    - `set.title` pasa a «Ajustes»;
    - `err.geo_blocked`, a «(Ajustes → Buscar actualizaciones)».
  - **En `app/main.py` y `app/ytdlp.py`,** los textos en español que nombran «Configuración» pasan a «Ajustes». Son los de R21 del PR 1.
- [ ] **Paso 6: `app.js`,** lo mínimo para que nada se rompa.
  - **`refreshAnki`:**
    - escribe `data-state`;
    - `.anki-label`: con Anki activo, `t("anki.sending", n)` si hay pendientes y `t("anki.up")` si no; `t("anki.squatted")` con el puerto ocupado; `t("anki.closed")` en el resto;
    - `.anki-sub`: `t("anki.queued", n)`, solo si Anki no está y hay cola;
    - `title`: `t("tip.anki_up")` si Anki está y `t("tip.anki_badge")` si no.

    El clic sigue abriendo el diálogo del puerto. La tarea 3 lo cambia.
  - **Se borran los manejadores** de `#stats-btn`, `#stats-close`, `#settings-btn`, `#settings-close` y `#nf-btn`, `#nf-guide-close`, y los clics en el fondo de las tres ventanas.
  - **`openStats` y `openSettings`** dejan de quitar el `hidden` a su ventana.
  - **La guía de Netflix:**
    - `openNfGuide` y `closeNfGuide` solo arrancan y paran el sondeo;
    - `refreshNfGuide` mira `$("page-netflix").hidden`;
    - `#asb-open-guide`, de momento, solo llama a `openNfGuide()`.
  - **Esc** deja de tocar las tres ventanas. Sigue cerrando la ventana de la palabra, el editor, la ayuda, la conjugación y la pantalla completa falsa.
  - **Teclas:** en sus dos guardas (app.js:1580 y 1583) se quita la condición `$("settings-view").hidden`.
- [ ] **Paso 7: comprobar que pasan.** Pruebas nuevas, suite completa, ruff y `node --check`. **Esperado:** verde.
- [ ] **Paso 8: Playwright.** A 1280×860, en claro y en oscuro.
  - **Esperado:**
    - la barra lateral con sus seis destinos y el estado de Anki abajo;
    - la barra de título encima de la biblioteca de siempre;
    - ningún error en la consola.
  - Con el AnkiConnect falso, el punto es verde y dice «Anki connectat»: la interfaz sigue el idioma del navegador o el de los ajustes.
  - Captura.
  - Hasta la tarea 3 es normal que las páginas nuevas aún no se puedan abrir. También que `#app[data-view]` siga en `list`, así que en el reproductor no salen las chapas. No es un fallo de esta tarea.
- [ ] **Paso 9: commit** `feat(ui): sidebar, title bar and page containers; the header and the modal windows go`.

### Task 3: la navegación: rutas, historial, barra y teclas

**Archivos:**
- `static/app.js`;
- `static/index.html`: se borran `#back` (en `#player-top`) y `#reader-back` (en `#reader-top`); el `#crumb` los sustituye;
- `tests/test_shell.py`.

**Interfaces:**
- **Consume** `LMNav` (tarea 1) y el armazón (tarea 2).
- **Produce,** en `app.js`:
  - `let PAGE = "biblioteca"` y `let VIEW = "list"`.
  - `showPage(page, {push = false, section = null} = {})`:
    - si se sale de Biblioteca con el vídeo en marcha, `V.pause()`, y la frase del lector (`RD_AUDIO`), en pausa;
    - corre `PAGE_LEAVERS[old]` y luego `PAGE_LOADERS[page]`;
    - pone `#app[data-page]`, el `hidden` de cada `.page` y `aria-current="page"` en su enlace;
    - pone `#page-title`: el nombre de la página, o el título de la sesión en Biblioteca con `VIEW` distinto de `list`;
    - con `section`, lleva a la vista el elemento `#sec-<page>-<section>`;
    - con `push`, llama a `pushEntry`.
  - `setView(view)`: pone `#app[data-view]`, muestra `#crumb` solo con Biblioteca y `VIEW !== "list"`, y actualiza `#page-title`.
  - `pushEntry(page, section = null)` y `replaceEntry(page)`:
    - el estado es `{page, session: SESSION?.id ?? null}`;
    - la dirección, `LMNav.hashFor(page, section)`;
    - las dos empiezan por `if (EMBED) return;`.
  - `PAGE_LOADERS = { netflix: openNfGuide, estadisticas: openStats, ajustes: openSettings }` y `PAGE_LEAVERS = { netflix: closeNfGuide }`. Las tareas 8 y 9 añaden `nivel` y `tutoriales`.
  - `openSession(sid, opts)`, con dos opciones nuevas:
    - `reload: true`: vuelve a pintar sin cambiar de página ni tocar el historial;
    - `fromHistory: true`: no añade entrada.

    En los demás casos:
    - pasa a Biblioteca;
    - llama a `setView("player")` o a `setView("reader")`;
    - aplica `sidebarStep` con `openSession`;
    - añade la entrada después de cargar.
  - `closeSession({fromHistory = false} = {})`:
    - une los cuerpos de hoy de `$("back").onclick` (app.js:642–654) y `$("reader-back").onclick` (2447–2451), según la vista;
    - llama a `setView("list")` y aplica `sidebarStep` con `closeSession`;
    - si no viene del historial, añade una entrada de Biblioteca sin sesión.
  - `applySidebar()`:
    - con `LMNav.sidebarShown(SB, LMNav.layoutFor(innerWidth))` pone o quita `#app.sb-hidden` y `#app.sb-open`, el `hidden` de `#sb-scrim` y `aria-expanded` de `#sb-toggle`;
    - guarda `SB.pref` en `localStorage["lm.sidebar"]`;
    - se llama también en `resize`.
  - `initNav()`, que se llama una vez, con `if (!EMBED) initNav();`:
    - lee la preferencia de la barra;
    - con `LMNav.parseHash(location.hash)` muestra la página y la sección;
    - `replaceEntry(page)`, para que tras recargar no quede una sesión vieja en `history.state`;
    - escucha `popstate`, `hashchange` y los clics de `#sidebar a`;
    - es la única que añade los oyentes de `popstate` y `hashchange`.

**Cómo responde:**
- **`popstate`:**
  - con `LMNav.reconcile(e.state ?? {page: parseHash(location.hash).page, session: null}, {page: PAGE, session: SESSION?.id ?? null})`, muestra la página;
  - con `open`, llama a `openSession(open, {fromHistory: true})`; con `close`, a `closeSession({fromHistory: true})`.
- **`hashchange`** (la dirección se edita a mano): muestra la página y llama a `replaceEntry`.
- **Clic en la barra:**
  - `preventDefault`;
  - si es la página actual, solo `sidebarStep` con `choose`;
  - si no, `showPage(page, {push: true})` y `choose`.
- **`#crumb`:** `closeSession()`.
- **`#sb-toggle`:** `toggle`. **`#sb-scrim`:** `escape`.
- **Teclado** (`keydown`):
  - lo primero, antes de mirar si se escribe en un campo: si `LMNav.isSidebarShortcut(e, isMac)`, `preventDefault`, `toggle` y fuera. `isMac` usa la misma prueba que `ASB_PICK`;
  - Esc, además, aplica `escape` a la barra;
  - la guarda de las teclas del reproductor y del lector pasa a ser `const target = LMNav.keysTarget({page: PAGE, view: VIEW, blocked: CAPTURING || !!document.querySelector("dialog[open]") || !$("conj-view").hidden})`. Con `"reader"`, `readerKey(e)`; si no es `"player"`, fuera;
  - `?` sigue abriendo la hoja de atajos en cualquier página.
- **`#anki-badge`:** en verde, `showPage("ajustes", {push: true, section: "anki"})`; si no, el diálogo del puerto.
- **Las cuatro llamadas que vuelven a pintar** (app.js:670, 682, 2126 y 2144) pasan `{ reload: true }`.

- [ ] **Paso 1: las pruebas** (en `tests/test_shell.py`, leyendo el texto de `app.js` y de `index.html`).
  - **`test_rerenders_do_not_navigate`:** toda llamada `openSession(SESSION.id` lleva `, { reload: true })`.
  - **`test_router_never_runs_embedded`:**
    - `app.js` contiene `if (!EMBED) initNav();`;
    - `history.pushState(` y `history.replaceState(` solo salen dentro de `pushEntry` y `replaceEntry`, y las dos empiezan por `if (EMBED) return;`;
    - `addEventListener("popstate"` y `addEventListener("hashchange"` solo salen dentro de `function initNav(`.
  - **`test_keys_use_keystarget`:** el manejador de `keydown` llama a `LMNav.keysTarget(` y ya no contiene `if ($("player").hidden ||`.
  - **`test_back_buttons_become_the_crumb`:** no quedan `id="back"` ni `id="reader-back"`, y existe `$("crumb").onclick`.
- [ ] **Paso 2: comprobar que fallan.** **Esperado:** fallan.
- [ ] **Paso 3: implementar** lo de las interfaces de arriba.
- [ ] **Paso 4: comprobar que pasan.** Suite completa, ruff y `node --check`. **Esperado:** verde.
- [ ] **Paso 5: Playwright** con la app aislada y el ejemplo cargado. Cada caso con su **Esperado:**
  - **a.** Al abrir `/`: Biblioteca, `aria-current` en su enlace, `location.hash === "#biblioteca"`, sin errores en la consola.
  - **b.** Clic en Estadísticas: se muestra, con `#estadisticas`. Atrás lleva a Biblioteca y Adelante, a Estadísticas.
  - **c.** Recargar en `#ajustes`: sale Ajustes.
  - **d.** Abrir el ejemplo, darle a reproducir y pulsar Ajustes:
    - `V.paused` es verdadero y `#comp-chip` no se ve;
    - con Atrás, Biblioteca con el mismo vídeo, sin una nueva petición `GET /api/sessions/<id>` (`browser_network_requests`);
    - se ve `#crumb`.
  - **e.** Desde el vídeo, Atrás da la lista y Adelante, el mismo vídeo.
  - **f.** «‹ Biblioteca» da la lista; luego, Atrás vuelve a abrir el vídeo.
  - **g.** En Estadísticas, con un vídeo abierto, pulsar Espacio, D y 2: el vídeo sigue pausado, `CUR` no cambia y ninguna palabra cambia de estado. En Biblioteca, Espacio lo reproduce.
  - **h.** El atajo (Control+Mayúsculas+S en el navegador de Playwright, o Control+Comando+S si `navigator.platform` es de Mac): la barra se pliega; al recargar sigue plegada; con el atajo otra vez, vuelve.
  - **i.** A 980×640, abrir un vídeo: la barra se pliega sola; el botón la devuelve; «‹ Biblioteca» la deja a la vista.
  - **j.** A 400×800:
    - la barra no se ve;
    - el botón la abre encima, con el fondo oscurecido;
    - elegir un enlace la cierra, y Esc también;
    - `scrollWidth <= innerWidth`.
  - **k.** Con un vídeo abierto, en Ajustes, cambiar «Idioma de las traducciones» (`#set-base`): sigue en Ajustes y `history.length` no cambia.
  - Capturas de b, d, i y j.
- [ ] **Paso 6: commit** `feat(nav): pages with routes, back and forward, the sidebar toggle, and keys that follow the screen`.

### Task 4: Biblioteca

**Archivos:** `static/index.html` (`#home`), `static/app.js` (`loadSessions`), `static/style.css`, `tests/test_shell.py`.

**Interfaces:**
- **Consume** `setView` y `showPage` (tarea 3).
- **Produce** `#open-file`: la `label.filebtn` de «Abrir archivo».

- [ ] **Paso 1: las pruebas.**
  - **`test_library_actions_row`:**
    - `.new-session` contiene `#open-file` (con `#file-input`), la `label` de `#text-input` y `.yt` (`#yt-url`, `#yt-btn` y `#url-btn`);
    - no quedan `class="hero"` con `h2`, ni `#hero-sub`.
  - **`test_card_has_one_secondary_line`:**
    - la plantilla de la tarjeta en `loadSessions` tiene `class="scard-sub"` y ni `class="pills"` ni `class="pill`;
    - las partes se unen con `", "`, sin `·`.
  - **`test_card_css`:**
    - `.scard .thumb`: `border-radius: 10px`;
    - `.scard-title`: `font-size: 14px`;
    - `.scard-sub`: `font-size: 13px` y `color: var(--dim)`;
    - ninguna regla de `.scard` lleva `box-shadow` distinta de `none`.
  - **`test_empty_library_has_one_highlighted_action`:** `app.js` contiene `$("open-file").classList.toggle("primary", $("sample-cta").hidden)`, después de decidir `#sample-cta`.
  - **`test_onboarding_is_a_grouped_list`:**
    - `#onboarding .onb-card`: `border: 1px solid var(--line)`, `border-radius: 10px`, `background: var(--surf)` y sin sombra;
    - `#onb-steps li + li`: `border-top: 1px solid var(--line)`.
- [ ] **Paso 2: comprobar que fallan.**
- [ ] **Paso 3: implementar.**
  - **Arriba de `#home`:**
    - se borra `.hero` (el `h2` y `#hero-sub`);
    - `.new-session` queda como primera fila;
    - la `label` de «Abrir archivo» lleva `id="open-file"`.
  - **La línea secundaria:**
    - es `<div class="scard-sub">` con las partes que existan: `t("pill.known", comp_pct)`, `t("pill.new", new_words)` y `SRC_LABEL()[srt_source] ?? srt_source`, unidas con `", "`;
    - el icono `i-chart` de la chapa se va.
  - **Las reglas `.pills` y `.pill`:** si ya no las usa nadie (`grep`), se borran.
  - **«Abrir archivo»** se rellena solo si `#sample-cta` está escondido.
  - **El orden de `#home`:** acciones, `#onboarding`, `#search-results`, la rejilla, `#sample-cta` y `#library-empty`. `#sources-sec` va al final.
- [ ] **Paso 4: comprobar que pasan.** Suite y ruff.
- [ ] **Paso 5: Playwright.**
  - **Con datos vacíos** (otro `LINGUAMINER_DIR`), en claro y en oscuro:
    - «Probar con un ejemplo» es el único botón relleno de la página;
    - «Primeros pasos» se ve como lista agrupada.
  - **Con el ejemplo:**
    - cada tarjeta tiene una sola línea secundaria;
    - buscar «nit» en la barra de título muestra resultados, y uno lleva al vídeo en esa línea.
  - **A 400 px,** sin desplazamiento horizontal.
  - Capturas.
- [ ] **Paso 6: commit** `feat(library): actions row, cards with one secondary line, search in the title bar`.

### Task 5: Ajustes

**Archivos:** `static/index.html` (`#page-ajustes`, y se mueven `#asb-section` a `#page-netflix` y `#seed-section` a `#page-nivel`), `static/style.css` y `tests/test_shell.py`.

**Interfaces:** produce `#sec-ajustes-idioma` y `#sec-ajustes-anki`, el destino de `showPage("ajustes", {section})`. El PR 3 usa `idioma`.

- [ ] **Paso 1: las pruebas.**
  - **`test_settings_order`:**
    - las claves de los `h3` de `#page-ajustes`, en este orden: `set.sec_lang`, `set.sec_anki`, `set.sec_subs`, `set.sec_play`, `set.sec_cardaudio`, `set.sec_dict`, `set.sec_userdict`, `set.sec_rec`, `set.sec_keys`, `set.sec_data`, `set.sec_share`, `set.sec_update` y `set.sec_report`;
    - en `#page-ajustes` no hay `set.sec_asb` ni `set.sec_seed`;
    - la sección de Idioma es `#sec-ajustes-idioma` y la de Anki, `#sec-ajustes-anki`;
    - `#asb-section` está en `#page-netflix` y `#seed-section`, en `#page-nivel`. `tests/test_seed.py` sigue en verde.
  - **`test_settings_groups_css`:**
    - `#page-ajustes section`: `background: var(--surf)`, `border: 1px solid var(--line)`, `border-radius: 10px` y sin sombra;
    - `#page-ajustes .set-row`: `display: flex`, `align-items: center`, `justify-content: space-between` y `min-height: 40px`;
    - `#page-ajustes .set-row + .set-row`: `border-top: 1px solid var(--line)`.
- [ ] **Paso 2: comprobar que fallan.**
- [ ] **Paso 3: implementar.**
  - **La sección Idioma:** la fila de `#set-ui-lang`, y `#set-lang-section` y `#set-base-section`, que dejan de ser `section` y pasan a ser `div.set-row` con el mismo `id` y el mismo `hidden`.
  - **El orden** es el de la prueba. Cada sección mantiene su `id` si lo tenía (`share-section`, `update-section`, `report-section`).
  - **Los textos de explicación** (`p.dim`) se quedan dentro de su sección, debajo de las filas.
  - **`#asb-section` y `#seed-section`** se mueven tal cual: las tareas 6 y 8 les dan forma.
- [ ] **Paso 4: comprobar que pasan.** Suite y ruff.
- [ ] **Paso 5: Playwright.**
  - Ajustes en claro y en oscuro, a 1280 y a 400 px.
  - En `#set-ui-lang`, `#set-deck` y `#set-sub-scale`, el control queda a la derecha de su etiqueta: su `left` es mayor que el `right` de la etiqueta.
  - Con el AnkiConnect falso, clic en el estado verde: Ajustes, con `#sec-ajustes-anki` a la vista.
  - Capturas.
- [ ] **Paso 6: commit** `feat(settings): Ajustes as a page with grouped sections; asbplayer and known vocabulary move out`.

### Task 6: Netflix

**Archivos:** `static/index.html` (`#page-netflix`), `static/app.js`, `static/i18n.js`, `static/style.css` y `tests/test_shell.py`.

- [ ] **Paso 1: las pruebas.**
  - **`test_netflix_page`:**
    - `#page-netflix` contiene todos los `id` `nfg-*` de la base, `#nfg-two-windows` y, después de la guía, `#asb-section`;
    - no queda `asb-open-guide` ni en `index.html` ni en `app.js`;
    - `app.js` tiene `netflix: closeNfGuide` en `PAGE_LEAVERS`, y `refreshNfGuide` mira `PAGE !== "netflix"`.
  - **`test_netflix_steps_are_a_grouped_list`:** la lista de pasos (`#page-netflix ol`) lleva `border: 1px solid var(--line)`, `border-radius: 10px` y `background: var(--surf)`.
- [ ] **Paso 2: comprobar que fallan.**
- [ ] **Paso 3: implementar.**
  - Se borran `#asb-open-guide` y la clave `set.asb_open_guide`.
  - `set.sec_asb` pasa a «asbplayer» en los tres idiomas.
  - Los pasos, como lista agrupada.
  - El sondeo de 2 s arranca al entrar y para al salir.
- [ ] **Paso 4: comprobar que pasan.** Suite y ruff.
- [ ] **Paso 5: Playwright.**
  - En Netflix, `GET /api/netflix/guide` sale cada ~2 s.
  - Al irse a Biblioteca, no sale ninguna más en 5 s.
  - Las direcciones de asbplayer (`#asb-url` y `#asb-ws`) están llenas.
  - En claro y en oscuro.
- [ ] **Paso 6: commit** `feat(netflix): Netflix page with today's guide and the asbplayer section`.

### Task 7: Estadísticas

**Archivos:** `static/app.js` (`openStats`, `svgArea`, `svgActivity`, `kpiTile`, `svgDonut` y `ST_COLORS`), `static/i18n.js`, `static/style.css`, `tests/test_shell.py` y `tests/test_style_tokens.py`.

**Interfaces:** `svgArea(points, color, aria)` y `svgActivity(days, color, aria)`. El tercer parámetro va al `aria-label`.

- [ ] **Paso 1: las pruebas.**
  - **`test_stats_page_has_three_figures`:**
    - `openStats` pinta `class="figs"` con tres `class="fig"` (`t("stats.cards")`, `t("stats.days")` y `t("stats.retention_anki")`);
    - no queda `kpi` ni en `app.js` ni en `style.css`.
  - **`test_stats_text_is_translated`:**
    - `app.js` ya no contiene «Palabras conocidas · progreso», «Actividad de minado», «Palabras por estado», «Repasos en Anki (mazo», «Abre Anki para ver», «Cargando…», «tarjetas en», «Carga futura» ni «maduras (≥»;
    - las claves de la tabla de abajo existen en los tres idiomas.
  - **`test_charts_have_labels`:** `svgArea` y `svgActivity` devuelven `<svg role="img" aria-label="${esc(aria)}"`.
  - **En `tests/test_style_tokens.py`:** donde se nombran `.kpi` o `.kpi-v` (números tabulares, 28 px), pasan a `.fig-v`.
- [ ] **Paso 2: comprobar que fallan.**
- [ ] **Paso 3: implementar.**
  - **Arriba, tres cifras:**
    - tarjetas (`s.total_cards`);
    - días seguidos (`s.streak_days`);
    - retención (`s.anki.retention + " %"`, o «—» sin Anki).

    Con `.fig-v` en 28 px negrita y números tabulares, y la etiqueta en 13 px y `--dim`.
  - **Debajo:**
    - «Palabras conocidas», con `svgArea`;
    - «Tarjetas por día», con `svgActivity`;
    - «Repasos en Anki», con tres cifras en línea: hoy, próximos 7 días y próximos 30 días.

    Sin Anki, en lugar de esa sección, `t("stats.no_anki")`.
  - **Fuera:**
    - `kpiTile` y la línea «tarjetas en sesiones»;
    - `svgDonut` y `ST_COLORS` si ya no los usa nadie (`grep`);
    - las claves `stats.*` que queden sin usar.

  | Clave | es | ca | en |
  |---|---|---|---|
  | `stats.cards` | tarjetas | targetes | cards |
  | `stats.days` | días seguidos | dies seguits | days in a row |
  | `stats.retention_anki` | retención en Anki | retenció a l'Anki | retention in Anki |
  | `stats.h_known` | Palabras conocidas | Paraules conegudes | Known words |
  | `stats.h_daily` | Tarjetas por día | Targetes per dia | Cards per day |
  | `stats.h_reviews` | Repasos en Anki | Repassos a l'Anki | Reviews in Anki |
  | `stats.today` | Hoy | Avui | Today |
  | `stats.next7` | Próximos 7 días | Propers 7 dies | Next 7 days |
  | `stats.next30` | Próximos 30 días | Propers 30 dies | Next 30 days |
  | `stats.no_anki` | Abre Anki para ver la retención y los repasos. | Obre l'Anki per veure la retenció i els repassos. | Open Anki to see retention and reviews. |
  | `stats.loading` | Cargando… | Carregant… | Loading… |
  | `stats.aria_known` | Palabras conocidas a lo largo del tiempo | Paraules conegudes al llarg del temps | Known words over time |
  | `stats.aria_daily` | Tarjetas hechas cada día | Targetes fetes cada dia | Cards made each day |
- [ ] **Paso 4: comprobar que pasan.** Suite y ruff.
- [ ] **Paso 5: Playwright.**
  - Estadísticas con datos (marcar unas palabras del ejemplo con 1–4), en claro y en oscuro.
  - Sin el AnkiConnect falso, sale el texto de `stats.no_anki`.
  - Con la interfaz en inglés (Ajustes → Idioma), todo en inglés.
- [ ] **Paso 6: commit** `feat(stats): three figures without color boxes; titles and chart labels translated`.

### Task 8: Tu nivel

**Archivos:** `static/index.html` (`#page-nivel`), `static/app.js`, `static/i18n.js`, `static/style.css` y `tests/test_shell.py`.

**Interfaces:** `loadLevel()`, en `PAGE_LOADERS.nivel`.
- Pide `/api/stats` y usa `status_counts.known` y `status_counts.learning`, y `activeLangName()`.
- Llama a `loadSeedDecks()`.
- Se vuelve a llamar cuando se cierra `#level-dlg` con «ok» y cuando termina una importación (`#seed-btn` o `#seed-file`), si `PAGE === "nivel"`.

- [ ] **Paso 1: las pruebas.**
  - **`test_level_page`:**
    - `#page-nivel` contiene, en orden:
      - `h2.page-h#lvl-known`;
      - `p#lvl-learning`;
      - `#lvl-bar` (`role="img"`), con `span.k` y `span.l`;
      - la leyenda (`level.legend_known` y `level.legend_learning`);
      - `h3` `level.scale_h` y `ol#lvl-scale`, con cuatro `li`: `lvl.vhard` y `level.r_vhard`, `lvl.hard` y `level.r_hard`, `lvl.fit` y `level.r_fit`, `lvl.easy` y `level.r_easy`;
      - `#seed-section`;
    - `#seed-section` tiene tres `.lvl-row`: la de Anki es `#seed-anki`, con `#seed-deck` y `#seed-btn`; la de frecuencia tiene `#set-level-btn`; la de otra app, `#seed-file`;
    - siguen `#seed-status`, `#set-level-status` y `#seedfile-status`.
  - **`test_level_bar_css`:**
    - `#lvl-bar`: `background: var(--track)` y `border-radius: 2px`;
    - `#lvl-bar .k`: `background: var(--acc)`;
    - `#lvl-bar .l`: `background: var(--w-learn)`.
  - **`test_level_loader`:** `app.js` tiene `nivel: loadLevel` y `loadLevel` pide `"/api/stats"`.
- [ ] **Paso 2: comprobar que fallan.**
- [ ] **Paso 3: implementar.**
  - **Las cifras:**
    - `#lvl-known`: `t("level.known", n.toLocaleString(UILANG), activeLangName())`;
    - `#lvl-learning`: `t("level.learning", m)`;
    - en `#lvl-bar`, los anchos de `.k` y `.l` son `known / (known + learning)` y `learning / (known + learning)`, en %, con `aria-label` = el texto de `#lvl-known`.
  - **La escala:** cada `li` lleva el nombre (`lvl.*`) en `--ink` y el tramo en `--dim`.
  - **`#seed-section`:**
    - `h3` `level.load_h` y una lista agrupada con tres `.lvl-row`;
    - cada fila: título, nota corta en 13 px y `--dim`, y a la derecha sus controles;
    - el botón de frecuencia pasa a decir `level.choose`, y la `label` de `#seed-file`, `level.import`;
    - `set.seed_note` se queda como texto pequeño debajo de la lista;
    - `set.level_note` y `set.seedfile_note` salen de la página; la nota corta de cada fila los sustituye.

  | Clave | es | ca | en |
  |---|---|---|---|
  | `level.known` | Conoces {0} palabras de {1} | Coneixes {0} paraules de {1} | You know {0} {1} words |
  | `level.learning` | Y estás aprendiendo {0}. Cuentan las de tus vídeos, tus libros y Netflix. | I n'estàs aprenent {0}. Compten les dels teus vídeos, els teus llibres i Netflix. | And you're learning {0}. Words from your videos, books and Netflix all count. |
  | `level.legend_known` | Conocidas | Conegudes | Known |
  | `level.legend_learning` | Aprendiendo | Aprenent | Learning |
  | `level.scale_h` | Cuánto entiendes de un vídeo | Quant entens d'un vídeo | How much of a video you understand |
  | `level.r_vhard` | menos del 60 % | menys del 60 % | under 60% |
  | `level.r_hard` | 60–74 % | 60–74 % | 60–74% |
  | `level.r_fit` | 75–89 % | 75–89 % | 75–89% |
  | `level.r_easy` | 90 % o más | 90 % o més | 90% or more |
  | `level.load_h` | Carga lo que ya sabes | Carrega el que ja saps | Load what you already know |
  | `level.from_anki` | Desde tu mazo de Anki | Des de la teva baralla de l'Anki | From your Anki deck |
  | `level.from_anki_note` | Las tarjetas maduras pasan a conocidas | Les targetes madures passen a conegudes | Mature cards become known |
  | `level.by_freq` | Por frecuencia | Per freqüència | By frequency |
  | `level.by_freq_note` | Las más frecuentes, hasta donde elijas | Les més freqüents, fins on triïs | The most frequent ones, as far as you choose |
  | `level.from_app` | Desde otra app | Des d'una altra app | From another app |
  | `level.from_app_note` | Listas de Migaku, jpdb o LingQ | Llistes de Migaku, jpdb o LingQ | Lists from Migaku, jpdb or LingQ |
  | `level.choose` | Elegir… | Tria… | Choose… |
  | `level.import` | Importar… | Importa… | Import… |
- [ ] **Paso 4: comprobar que pasan.** Suite y ruff (incluida `tests/test_seed.py`).
- [ ] **Paso 5: Playwright.**
  - Con el ejemplo y unas palabras marcadas, las cifras de Tu nivel coinciden con `/api/stats`.
  - El ancho de `.k` es el esperado, con ±1 %.
  - «Elegir…» abre `#level-dlg`; al marcar 500, la cifra sube sin recargar.
  - En claro, en oscuro y a 400 px.
- [ ] **Paso 6: commit** `feat(level): Tu nivel page with what you know, the comprehension scale and three ways to load it`.

### Task 9: Tutoriales

**Archivos:** `static/index.html` (`#page-tutoriales`), `static/app.js`, `static/i18n.js`, `static/style.css` y `tests/test_shell.py`.

**Interfaces:**
- `renderHelp(target = $("help-body"))`: la tecla ? la sigue usando sin argumento.
- `loadTutorials()`, en `PAGE_LOADERS.tutoriales`:
  - pinta los atajos en `#tut-keys`;
  - esconde `#tut-first` si `!SETTINGS?.has_sample`;
  - pone `#tut-first-p` con `t("tut.first_p", activeLangName())`.
- `startSample(btn)`: el cuerpo de hoy del clic en `#sample-btn`, sin cambios. Lo usan `#sample-btn` y `#tut-sample`.

- [ ] **Paso 1: las pruebas.**
  - **`test_tutorials_page`:** `#page-tutoriales` contiene, en orden:
    - `#tut-first` (un bloque de lista agrupada), con `h2.page-h` `tut.first_h`, `p#tut-first-p` y `button#tut-sample.primary` `tut.try`;
    - `h3` `help.title` y `div#tut-keys`;
    - un enlace `a[target="_blank"][rel="noopener"]` a `https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/docs/tutorial.md` con `data-i18n="tut.more"`.
  - **`test_tutorials_wiring`:** `app.js` tiene:
    - `tutoriales: loadTutorials`;
    - `function renderHelp(target`;
    - `$("sample-btn").onclick` y `$("tut-sample").onclick`, las dos con `startSample(`.
- [ ] **Paso 2: comprobar que fallan.**
- [ ] **Paso 3: implementar.**

  | Clave | es | ca | en |
  |---|---|---|---|
  | `tut.first_h` | Haz tu primera tarjeta en un minuto | Fes la teva primera targeta en un minut | Make your first card in a minute |
  | `tut.first_p` | Un vídeo de 15 segundos en {0}, con los subtítulos hechos. | Un vídeo de 15 segons en {0}, amb els subtítols fets. | A 15-second video in {0}, with the subtitles done. |
  | `tut.try` | Probar el ejemplo | Prova l'exemple | Try the example |
  | `tut.more` | Más detalles en la guía (GitHub, en inglés) | Més detalls a la guia (GitHub, en anglès) | More details in the guide (GitHub) |
- [ ] **Paso 4: comprobar que pasan.** Suite y ruff.
- [ ] **Paso 5: Playwright.**
  - En Tutoriales, «Probar el ejemplo» abre el ejemplo en Biblioteca, y Atrás vuelve a Tutoriales.
  - La lista de atajos muestra las teclas del `keymap`: cambiar «mine» a otra letra en Ajustes y volver.
  - La tecla ? en Estadísticas abre la hoja de atajos.
- [ ] **Paso 6: commit** `feat(tutorials): Tutoriales page with the example and the shortcut list`.

### Task 10: comprobación final y documentos

- [ ] **Paso 1: todo en verde.** Suite completa, ruff y `node --check` de los cuatro archivos. **Esperado:** verde, con las 708 de antes más las nuevas y 1 saltada.
- [ ] **Paso 2: Playwright, la matriz.**
  - **Páginas:**
    - Biblioteca, en lista y con el reproductor (ventana de la palabra abierta y transcripción);
    - el lector, con un `.txt` corto importado;
    - Netflix, Estadísticas, Tu nivel, Tutoriales y Ajustes;
    - la hoja de atajos y el diálogo del puerto.
  - **Tamaños:** cada una a 1280×860 y a 980×640, en claro y en oscuro, y a 400 px.
  - **En cada una:**
    - `document.documentElement.scrollWidth <= innerWidth`;
    - con Tab, el anillo de foco se ve en los enlaces de la barra, en `#sb-toggle` y en `#crumb`;
    - en claro, `#overlay-ca`, `#controls`, `#word-pop` y `#toast` siguen oscuros;
    - la ventana de la palabra queda dentro del vídeo;
    - con la pantalla completa falsa (`#video-col.fake-fs`), el vídeo tapa la barra lateral y la de título.
- [ ] **Paso 3: el arnés de Netflix,** en claro y en oscuro (`scripts/netflix_harness/README.md`).
  - No se ve ni la barra lateral ni la de título.
  - La línea se queda con la ventana de la palabra abierta.
  - La barra de comprensión baja y se esconde.
  - Mientras se graba, no se ve nada.
  - `history.length` de la página de arriba no crece al abrir líneas.
- [ ] **Paso 4: los documentos.** Correr:

  ```bash
  grep -rniE 'Configuración|⚙|gear|top right|arriba a la derecha|header|cabecera|stats button|🍿' README.md docs/*.md extension/README.md
  ```

  - Se corrige lo que diga dónde estaban las cosas: ahora es la barra lateral (Ajustes, Estadísticas, Netflix, Tu nivel).
  - `docs/tutorial.md` no se traduce (§ No objetivos).
- [ ] **Paso 5: entrega.**
  - Mandarle al usuario capturas de las seis páginas, en claro y en oscuro, y el reproductor con la barra plegada.
  - Preguntarle antes de subir la rama y abrir el PR. La base es `feat/rediseno-nativa`, apilado sobre #35.
