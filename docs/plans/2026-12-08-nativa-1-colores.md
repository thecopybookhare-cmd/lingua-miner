# Rediseño «Nativa», PR 1: colores, letra y claro/oscuro — plan de implementación

> **Para agentes:** se ejecuta tarea por tarea con superpowers:subagent-driven-development o superpowers:executing-plans (lo elige el usuario al revisar el plan). Los pasos usan casillas (`- [ ]`).

**Objetivo:** la app sigue el modo claro u oscuro del sistema con un solo juego de colores, la letra del sistema y sin emojis, sin mover nada de sitio. Es el primero de los cuatro PR del §10 de la spec.

**Arquitectura:**
- Los únicos colores escritos viven en un bloque de tokens al principio de `static/style.css`, cada uno con `light-dark(claro, oscuro)`. El resto de la hoja y el JS solo usan `var(--token)`.
- Qué valor toma cada elemento lo decide `color-scheme`:
  - `:root` sigue al sistema;
  - lo que va encima del vídeo y el `body` de la capa de Netflix van fijos en oscuro;
  - la raíz de la capa se queda en `normal`, como los iframes de la extensión, para que Chrome no la pinte opaca.
- Mientras se migran las reglas, los nombres viejos (`--panel`, `--vio`…) son alias de los nuevos. La tarea 4 los borra.
- pytest lee `style.css` y fija valores, contrastes y reglas. Playwright y el arnés de Netflix miran lo que pytest no ve.

**Stack:** HTML, CSS y JS sin framework (el servidor no cambia); pytest; Playwright (MCP); `scripts/netflix_harness/`.

**Spec:** `docs/specs/2026-12-08-rediseno-nativa-design.md`. Lo que toca este PR: §1–§4, los colores del §9, el punto 1 del §10 y «Cómo se comprueba».

## Restricciones globales

- **Colores:**
  - Los valores de la tabla del §1 van tal cual: «los nombres son una propuesta; los valores no». La prueba los compara uno a uno.
  - Fuera del bloque de tokens no queda ningún color escrito: ni hexadecimal, ni `rgb()`/`rgba()`, ni `hsl()`, ni nombres de color. Se permiten `transparent`, `currentColor` e `inherit`. En `app.js` y `embed.js` no queda ninguno.
  - Contraste en los dos modos: 4,5:1 el texto; 3:1 los subrayados, los bordes de los controles y los iconos.
  - `light-dark()` necesita Chrome 123+, Safari 17.5+ o Firefox 120+. Donde no exista, la app se ve entera en oscuro (bloque `@supports`).
- **Alcance:**
  - Un solo `style.css` para la app y la capa de Netflix. Este PR no toca `extension/`.
  - Sin mover nada: el marcado y el comportamiento no cambian. Las excepciones son el recuadro de la palabra abierta (tarea 2) y los emojis (tarea 7).
  - Sin dependencias nuevas ni descargas. Los iconos nuevos se dibujan en el sprite de `index.html`.
  - Textos en es, ca y en (`static/i18n.js`); `tests/test_i18n.py` los vigila.
  - La versión no sube en este PR. Sube en el PR que se publique, y eso lo decide el usuario (§10).
- **Pruebas:**
  - Las 621 pruebas de hoy siguen en verde (más 1 saltada).
  - Entorno: `PY=../anki-seed/.venv/bin/python`, el del worktree hermano. Crear otro descarga paquetes: preguntar antes.
  - Suite: `$PY -m pytest tests/ -q -p no:cacheprovider`. Estilo: `$PY -m ruff check app/ tests/`. JS: `node --check static/app.js`.
  - Las líneas citadas son las de la base (1a4dce9); se mueven al editar.
- **Con el usuario:**
  - Nunca contra su app (:8977) ni su Anki (:8767).
  - Ni su nombre en el código, en los commits ni en el PR.
  - Commits con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
  - Push, PR, merge y release, solo con su OK.

**La app aislada (para Playwright):**

```bash
LM=$(mktemp -d) && mkdir -p "$LM/data" && echo '{"language": "ca", "anki_port": 65010}' > "$LM/data/settings.json"
LINGUAMINER_DIR="$LM/data" $PY -m uvicorn app.main:app --host 127.0.0.1 --port 8978
```

- El `settings.json` se escribe antes de arrancar. Si no, la app busca Anki en sus puertos de siempre.
- Con la biblioteca vacía, cargar el ejemplo.
- El modo se cambia con `browser_emulate_media` (`colorScheme: "light"` o `"dark"`).
- Las capturas se guardan fuera del repo.

## Lo que más puede fallar (Review Focus)

1. **La capa de Netflix se vuelve opaca y tapa el episodio.**
   - Pasa si la raíz del documento del iframe declara otro esquema que el iframe que la contiene. La extensión pone `color-scheme: normal` en sus dos niveles de iframe.
   - Con el Mac en un modo saldría bien y en el otro, mal.
   - Lo fija `test_color_scheme_roots` (tarea 1). El arnés lo mira en claro y en oscuro (tarea 8).
2. **Algo encima del vídeo sale blanco con el Mac en claro:** la línea, los controles, el menú de calidad, la ventana de la palabra, los avisos, la barra de Netflix o su nota.
   - Lo fija `test_over_video_is_dark` (tarea 3). Playwright lo mira en claro (tarea 8).
3. **Los gráficos de Estadísticas salen negros o vacíos.**
   - `var()` en un atributo de presentación de SVG (`fill="…"`, `stroke="…"`, `stop-color="…"`) no es fiable.
   - Lo fija `test_svg_colors_go_through_style`, y Playwright lee el color calculado (los dos en la tarea 5).
4. **El recuadro de la palabra abierta se queda pegado o se pierde.**
   - Seis sitios esconden `#word-pop` sin pasar por `closePopup()` (app.js:469, 646, 1391, 2285, 2380 y 2389).
   - Además, la línea se vuelve a pintar con la ventana abierta.
   - Lo fija la comprobación de Playwright de la tarea 2.
5. **Pares de poco contraste que la tabla no lista:**
   - `--dim` sobre `--tile` (4,46 en claro) o sobre `--sel` (3,97);
   - el acento como texto fuera de `--bg` y `--surf`;
   - `--ok` o un color de estado como color de texto (`--ok` da 4,40 en claro).
   - Lo fija `test_no_weak_text_pairs` (tarea 4).

## Decisiones de este plan (para que el usuario las revise)

1. **Tokens de más.** Usan valores de la tabla, salvo uno:
   - `--on-acc` (#FFFFFF): texto de los botones rellenos;
   - `--seg-on` (#FFFFFF en claro, #3A3A3C en oscuro): el segmento elegido;
   - `--qr-bg` (#FFFFFF): fondo del código QR;
   - `--shadow-pop`: la sombra del §3;
   - `--video-bg` (#000000): las bandas negras del vídeo. Es el único valor nuevo.
2. **Detrás de los diálogos** va `--video-shade` (negro al 60 %).
3. **Al pasar el ratón** por un botón secundario se pone gris (`--tile`), no morado. El morado queda para lo que se pulsa de verdad, el foco y la línea que suena.
4. **«Anki ✓»** pasa a «Anki conectado», con un icono verde (clave nueva `anki.up`).
5. **Lo que hoy es amarillo de aviso:**
   - el texto pasa a `--err` o `--ink`;
   - el icono o el punto, a `--w-learn`;
   - «asbplayer conectado» va en `--ink`.
6. **En el donut de Estadísticas**, seguimiento va en azul (`--w-rec2`) hasta que el PR 2 rehaga la página.
7. **El manifiesto de la PWA** usa #1E1E1E (admite un solo valor). La pantalla de arranque se ve un instante, y la app de antes era oscura.
8. **Quedan para los PR 2 y 4**, donde nacen esas piezas:
   - el movimiento y el alto mínimo de los botones;
   - los tamaños de la barra de título y del texto secundario;
   - el resto de iconos nuevos.

---

### Task 1: tokens, claro/oscuro y respaldo

**Archivos:**
- Crear: `tests/test_style_tokens.py`
- Modificar:
  - `static/style.css`: el `:root` de las líneas 15–35 y la sección `html.embed` del final;
  - `static/index.html:10`;
  - `static/manifest.webmanifest`.

**Interfaces (las usan las tareas 2–7, en el mismo archivo de pruebas):**
- `_raw() -> str`: `style.css` tal cual.
- `_token_region() -> str`: lo que hay entre `/* tokens: inicio */` y `/* tokens: fin */`, sin comentarios.
- `_css() -> str`: `style.css` sin esa región y sin comentarios.
- `_rules(css: str) -> list[tuple[list[str], dict[str, str]]]`:
  - las reglas en orden, también las de dentro de `@media` y `@supports`;
  - los selectores, partidos por las comas de primer nivel y con los espacios normalizados.
- `_decl(selector: str, prop: str) -> str | None`:
  - busca en `_css()` la última regla que declara `prop`;
  - vale si su selector es `selector` o acaba en `" " + selector`.
- `_tokens() -> dict[str, str]` y `_fallback() -> dict[str, str]`:
  - todas las declaraciones del primer `:root` de la región y del `:root` dentro de su `@supports`;
  - incluyen `color-scheme`.
- `_light(v: str) -> str` y `_dark(v: str) -> str`: `v` con cada `light-dark(a, b)` cambiado por `a` o por `b`, partido en la coma de primer nivel.
- `_contrast(fg: str, bg: str | list[str], base: str = "#FFFFFF") -> float`:
  - contraste WCAG;
  - una lista en `bg` son capas, de la de arriba a la de abajo;
  - con alfa, cada capa se compone sobre la de debajo, y la última sobre `base`.

- [ ] **Paso 1: las pruebas.**
  - **`SPEC`:**
    - la tabla del §1 tal cual, de `"--bg": ("#FFFFFF", "#1E1E1E")` a `"--video-shade": ("rgba(0,0,0,.6)", "rgba(0,0,0,.6)")`;
    - más `--on-acc` (#FFFFFF, #FFFFFF), `--seg-on` (#FFFFFF, #3A3A3C), `--qr-bg` (#FFFFFF, #FFFFFF) y `--video-bg` (#000000, #000000).
  - **`test_tokens_match_the_spec`:**
    - las variables de `_tokens()` son exactamente las de `SPEC` más `--shadow-pop`;
    - cada una vale `light-dark(claro, oscuro)` con los valores de `SPEC`, comparados sin espacios ni mayúsculas;
    - `--shadow-pop` vale `0 8px 24px light-dark(rgba(0,0,0,.18), rgba(0,0,0,.5))`.
  - **`test_fallback_is_the_dark_column`:**
    - `_fallback()` tiene las mismas variables, y cada una vale `_dark()` de la principal;
    - declara `color-scheme: dark`;
    - la condición es `@supports not (color: light-dark(#000, #fff))`.
  - **`test_contrast`** (parametrizada, en claro y en oscuro): los pares del §1 y los que usa este plan.

    | Texto o trazo | Sobre | Mínimo |
    |---|---|---|
    | `--ink` | `--bg`, `--surf`, `--pop`, `--sel` | 4,5 |
    | `--dim` | `--bg`, `--side`, `--surf`, `--pop` | 4,5 |
    | `--acc` | `--bg`, `--surf` | 4,5 |
    | `--acc` | `--side`, `--track`, `--pop` | 3 |
    | `--on-acc` | `--acc-fill` | 4,5 |
    | `--err` | `--bg`, `--pop` | 4,5 |
    | `--btn-line` | `--bg`, `--surf`, `--pop` | 3 |
    | `--w-new`, `--w-learn`, `--w-rec`, `--w-rec2`, `--ok` | `--bg` | 3 |
    | `--w-new`, `--w-learn` | `--pop` | 3 |
    | `--w-learn` | `[--w-learn-bg, --bg]` | 3 |

  - **`test_color_scheme_roots`:**
    - `_tokens()["color-scheme"]` es `light dark`;
    - `_decl("html.embed", "color-scheme")` es `normal`;
    - `_decl("html.embed body", "color-scheme")` es `dark`;
    - `static/index.html` no tiene `<meta name="color-scheme"`: con esa meta, el `normal` de la raíz tomaría su valor y la capa volvería a ser opaca.
  - **`test_theme_color_follows_the_mode`:**
    - `index.html` tiene dos `<meta name="theme-color">`: `#FFFFFF` con `media="(prefers-color-scheme: light)"` y `#1E1E1E` con `media="(prefers-color-scheme: dark)"`;
    - `manifest.webmanifest` lleva `#1E1E1E` en `background_color` y en `theme_color`.
- [ ] **Paso 2: comprobar que fallan.** Correr `$PY -m pytest tests/test_style_tokens.py -q -p no:cacheprovider`. **Esperado:** fallan todas, porque no existen ni la región ni las metas.
- [ ] **Paso 3: la región de tokens.** En `style.css`, el `:root` de las líneas 15–35 se sustituye por:
  - **la región:** `/* tokens: inicio */`; un `:root` con `color-scheme: light dark;`, los tokens de `SPEC` y `--shadow-pop`; el `@supports not (color: light-dark(#000, #fff)) { :root { color-scheme: dark; …la columna oscura… } }`; y `/* tokens: fin */`.
  - **un `:root` de alias** para que la app siga en pie mientras se migra (lo borra la tarea 4):
    - `--panel: var(--surf); --panel2: var(--pop); --fg: var(--ink); --vio: var(--acc); --vio-soft: var(--acc-soft); --amber: var(--w-learn); --red: var(--w-new); --green: var(--ok); --rec-blue: var(--w-rec2);`
    - `--radius`, `--display` y `--body` se quedan como están hasta la tarea 6;
    - `--known` no se usa: se borra.
- [ ] **Paso 4: la capa de Netflix.**
  - Junto a `html.embed, html.embed body { background: transparent !important; }` van `html.embed { color-scheme: normal; }` y `html.embed body { color-scheme: dark; }`.
  - Un comentario explica el porqué: la extensión declara `normal` en sus iframes, y si la raíz difiere, Chrome pinta el iframe opaco.
- [ ] **Paso 5: las metas.**
  - `index.html:10`: las dos metas `theme-color`.
  - `manifest.webmanifest`: `#1E1E1E` en los dos campos.
- [ ] **Paso 6: comprobar que pasan.** Correr las pruebas del paso 2. **Esperado:** pasan.
- [ ] **Paso 7: Playwright,** con la app aislada.
  - **En la app:** el fondo calculado del `body` (`getComputedStyle(document.body).backgroundColor`) es `rgb(255, 255, 255)` en claro y `rgb(30, 30, 30)` en oscuro. Antes del cambio era `rgb(12, 13, 19)` en los dos.
  - **En `/?embed=netflix`, en los dos modos:**
    - el `color-scheme` calculado de `document.documentElement` es `normal`;
    - el fondo de `html` es `rgba(0, 0, 0, 0)`;
    - el color calculado del `body` es `rgb(245, 245, 247)`.
- [ ] **Paso 8: suite completa y ruff.** Después, commit `feat(style): light/dark color tokens; the Netflix layer's root stays color-scheme normal`.

### Task 2: estados de palabra y la palabra abierta

**Archivos:**
- `static/style.css`:
  - `.t`, `.t.st-*` y `.t.rec-w1`/`.rec-w2` (hoy `#overlay-ca .t.rec-w*`);
  - `.seg.rec-1`/`.rec-2`, `#rec-chip`, `.rec-sw.*`;
  - `#words-list .w.st-*` y `#wp-status button.on[…]`.
- `static/app.js`: `positionPopup`, y el `MutationObserver` junto a `const WP`.
- `static/i18n.js`: `tip.rec_chip`, en los tres idiomas.
- `static/index.html:54`: su `title` por defecto.

**Interfaces:**
- Consume `_rules` y `_decl` (tarea 1).
- Produce `markPopWord(el: Element | null)` y la clase `wp-cur` en el `.t` de la ventana abierta.

- [ ] **Paso 1: la prueba `test_word_states`** (parametrizada, con los valores del §2).

  | Selector | Propiedad | Valor |
  |---|---|---|
  | `.t` | `text-underline-offset`, `text-decoration-skip-ink` | `.24em`, `none` |
  | `.t.st-unknown` | `text-decoration`, `text-decoration-thickness` | `underline var(--w-new)`, `.08em` |
  | `.t.st-learning` | `text-decoration`, `text-decoration-thickness`, `background` | `underline var(--w-learn)`, `.08em`, `var(--w-learn-bg)` |
  | `.t.st-tracking` | `text-decoration`, `text-decoration-thickness` | `underline dotted var(--acc)`, `.12em` |
  | `.t.st-ignored` | `opacity` | `.45` |
  | `.t.rec-w1` | `text-decoration`, `text-decoration-thickness` | `underline var(--w-rec)`, `.17em` |
  | `.t.rec-w2` | `text-decoration`, `text-decoration-thickness` | `underline dashed var(--w-rec2)`, `.12em` |
  | `.t.wp-cur` | `outline`, `outline-offset` | `1px solid currentColor`, `1px` |

  La misma prueba mira dos cosas más:
  - ninguna regla de `.t.st-*` ni de `.t.rec-w*` lleva `border-bottom`;
  - la regla `.t.rec-w1` va después de `.t.st-unknown`: tienen la misma especificidad, y la recomendada, que también es nueva, tiene que ganar.
- [ ] **Paso 2: comprobar que falla.** Correrla. **Esperado:** falla.
- [ ] **Paso 3: el CSS.**
  - **Las reglas de la tabla**, sin el prefijo `#overlay-ca` en `rec-w*`: el §2 pide las mismas reglas en la línea, la transcripción y el lector.
    - Se van el relleno de hoy, el color #08120c y el `text-shadow: none`.
    - En cada regla, `text-decoration` va antes de `text-decoration-thickness`, porque el atajo reinicia el grosor.
  - **`.seg.rec-1` y `.seg.rec-2`:** `border-left: 3px solid var(--w-rec)` y `3px dashed var(--w-rec2)`.
  - **`#rec-chip`:** texto en `--ink` con el subrayado de la recomendada (`underline var(--w-rec)`, grosor `.17em`, separación `.24em`).
  - **`.rec-sw.green` y `.blue`:** `--w-rec` y `--w-rec2`.
  - **`#words-list .w.st-unknown`, `.st-learning` y `.st-tracking`:** raya en `--w-new`; raya en `--w-learn` con fondo `--w-learn-bg`; raya punteada en `--acc`.
  - **`#wp-status button.on[data-st=…]`** (§8):
    - fondo `--sel` y texto `--ink`;
    - la nueva lleva `box-shadow: inset 0 -2px 0 var(--w-new)`, y aprendiendo, `var(--w-learn)`;
    - conocida e ignorada van sin raya.
- [ ] **Paso 4: los textos de `tip.rec_chip`.**
  - es: «se resalta en verde» → «se subraya en verde».
  - ca: «es ressalta en verd» → «es subratlla en verd».
  - en: «is highlighted in green» → «is underlined in green».
  - El mismo cambio va en el `title` por defecto de `index.html:54`.
- [ ] **Paso 5: comprobar que pasa.** Correr la prueba del paso 1. **Esperado:** pasa.
- [ ] **Paso 6: Playwright, en rojo.** Con la app aislada y el ejemplo en el reproductor, clic en una palabra de `#overlay-ca`. **Esperado:** `document.querySelectorAll(".wp-cur").length` es 0, porque el JS aún no existe.
- [ ] **Paso 7: el JS.**
  - `markPopWord(el)` quita `wp-cur` de donde esté y se lo pone a `el`.
  - Se llama en `positionPopup`, justo después de fijar `anchorEl`: es el único sitio donde el ancla se asienta, también tras `refindAnchor`.
  - Para quitarlo hay un `MutationObserver` sobre el atributo `hidden` de `#word-pop`, junto a `const WP`. Cuando el popup se esconde, llama `markPopWord(null)`. Así cubre los seis sitios que lo esconden.
  - `node --check static/app.js`.
- [ ] **Paso 8: Playwright, en verde.**
  1. Clic en una palabra: hay un `.wp-cur`, y su texto es el de `#wp-word`.
  2. Se cierra con Esc, con un clic fuera y con Atrás a la biblioteca: queda 0 cada vez.
  3. Con la ventana abierta, se vuelve a pintar la línea como lo hace `setCur` y se llama `positionPopup(POP.anchor)`: sigue habiendo un `.wp-cur`, ahora en el `.t` nuevo.
  4. Se abre desde la transcripción (G): hay un `.wp-cur`, dentro de `#side-panel`.
  5. Capturas de la línea, la transcripción y la lista de palabras en claro y en oscuro, con una palabra de cada estado. Si el ejemplo no las tiene, se fuerzan las clases con JS.
- [ ] **Paso 9: suite completa y ruff.** Después, commit `feat(style): word states as underlines; a box marks the word whose popup is open`.

### Task 3: lo que flota y lo que va encima del vídeo

**Archivos:** `static/style.css`; `static/i18n.js` (`tip.nf_bar`, en los tres idiomas); `static/index.html:319` (su `title` por defecto).

**Interfaces:**
- Consume `_rules` y `_decl`.
- Produce las listas `OVER_VIDEO` y `FLOATING`. La matriz de la tarea 8 mira los mismos elementos.

- [ ] **Paso 1: las pruebas.**
  - **`OVER_VIDEO`:** `["#video-col", "#word-pop", "#toast", "#nf-bar", "#embed-note"]`. `#video-col` cubre el vídeo, la línea, los controles, sus marcas y el menú de calidad.
  - **`test_over_video_is_dark`:** `_decl(sel, "color-scheme")` es `dark` para cada uno.
  - **`FLOATING`:** `["dialog", ".modal-box", "#stats-box", "#word-pop", "#toast", "#progress-pill", "#quality-menu", "#card-panel", "#embed-note", "#nf-bar"]`.
  - **`test_floating_look`:** cada uno lleva `box-shadow: var(--shadow-pop)`, fondo `var(--pop)` y alguna propiedad `border*` con `var(--pop-line)`.
  - **`test_shadows_only_on_floating`:**
    - en las demás reglas, cada sombra de `box-shadow` (separadas por las comas de primer nivel) tiene desenfoque 0: rayas `inset` y anillos, como los de `.seg.active` o `.rd-p.rd-flash`;
    - `var(--shadow-pop)` solo sale en `FLOATING`.
- [ ] **Paso 2: comprobar que fallan.** Correrlas. **Esperado:** fallan.
- [ ] **Paso 3: el CSS,** según esta tabla. Lo que no sale aquí, lo hace la tarea 4.

  | Dónde | Hoy | Pasa a |
  |---|---|---|
  | `FLOATING` | `--panel` o `--panel2`; bordes `--line` o #333a58; sombras #000000xx | fondo `--pop`, borde `--pop-line`, `box-shadow: var(--shadow-pop)` |
  | `#wp-arrow.down` y `.up` | `--panel2` | `--pop` |
  | `OVER_VIDEO` | — | `color-scheme: dark` |
  | `#overlay-ca` y `#overlay-es` | fondos #05060acc y #05060aa8; texto #fff y #c8cbe0; sombra del texto #000 | fondo `--video-shade`, texto `--on-video`, `text-shadow: 0 1px 3px var(--video-bg)` |
  | `#overlay-ca .t:hover` | #ffffff2e | `--sel` |
  | `#controls` | #0c0d13d9, borde `--line` | `--video-shade`, borde `--pop-line`; el desenfoque se queda, porque va sobre el vídeo |
  | `#controls .icon:hover` y `.toggle.on` | `--vio-soft`; `--vio` con #14102b | `--sel`; `--acc-fill` con `--on-acc` |
  | `#quality-menu button.on` | `--vio` con #14102b | `--acc-fill` con `--on-acc` |
  | `#seek-marks i` | #8b7cf877 | `--acc` |
  | `video`, `#video-col:fullscreen` y `.fake-fs` | #000 | `--video-bg` |
  | `#video-wrap` | sombra #00000059 | sin sombra |
  | `.src-badge` (todas), `.scard .dur`, `.scard-del` | #000000a6 y #000000b0; colores de marca (#c4302baa, #2a6df0aa, #8b5cf6aa, #8b7cf8aa); texto #fff o #c8cbe0 | fondo `--video-shade`, texto `--on-video` (el nombre ya dice la fuente) |
  | `.scard-del:hover` | #e0455fcc | `--w-new` (solo lleva icono: el blanco sobre #E0564D da 3,74) |
  | `.scard .thumb::after` | degradado a #0c0d13cc | se borra |
  | `#toast.ok` y `.err` | #1d5238 y #63292e | borde `--ok` y `--err` |
  | `#progress-pill.err` y su `#gp-msg` | #2a1416, #63292e, #f2b8b4 | fondo `--pop`; borde y texto `--err` |
  | `dialog::backdrop`, `#stats-view`, `.modal-view` | rgba(0,0,0,.55) | `--video-shade` |
  | `#nf-bar`: `.nfb-k`, `.nfb-l`, `.nfb-n`, `.nfb-track` | verde, ámbar, rojo, `--line` | `--acc`, `--w-learn`, `--w-new`, `--track` (§9: las conocidas en morado) |
  | sombras de `.brand-dot`, `.scard:hover`, `.onb-card`, `#side-panel`, `.resume-bar`, `.onb-dot.ok` y `.onb-dot.warn` | brillos y sombras | se borran |

- [ ] **Paso 4: los textos de `tip.nf_bar`.**
  - es: «(verde)» → «(morado)». ca: «(verd)» → «(lila)». en: «(green)» → «(purple)».
  - El mismo cambio va en el `title` por defecto de `index.html:319`.
- [ ] **Paso 5: comprobar que pasan.** Correr las pruebas. **Esperado:** pasan.
- [ ] **Paso 6: suite completa y ruff.** Después, commit `feat(style): floating surfaces and everything over the video, always dark`.

### Task 4: el resto de la hoja a tokens

**Archivos:** `static/style.css`.

**Interfaces:** consume `_css`, `_rules` y `_decl`.

- [ ] **Paso 1: las pruebas.**
  - **`test_no_written_colors_in_css`:** fuera de la región de tokens, ningún valor de declaración tiene:
    - `#[0-9a-fA-F]{3,8}\b`, `rgba?(` ni `hsla?(`;
    - un nombre de color como palabra suelta: `black`, `white`, `red`, `green`, `blue`, `gray`, `grey`, `yellow`, `orange`, `purple` o `pink`.
  - **`test_no_old_color_names`:** ni definiciones ni usos de `--vio`, `--vio-soft`, `--panel`, `--panel2`, `--fg`, `--amber`, `--red`, `--green`, `--rec-blue` ni `--known` (regex con `\b` al final).
  - **`test_no_weak_text_pairs`:** dentro de una misma regla,
    1. `color: var(--dim)` no va con un fondo `var(--tile)` ni `var(--sel)`;
    2. `color: var(--acc)` no va con un fondo `var(--side)`, `var(--pop)`, `var(--tile)`, `var(--sel)` ni `var(--well)`;
    3. `color` no vale `var(--ok)`, `var(--w-new)`, `var(--w-learn)`, `var(--w-rec)` ni `var(--w-rec2)`. Se salvan los selectores que solo llevan icono: `.badge.up .ic`, `.nfg-step.done .nfg-mark` y `.nfg-step.warn .nfg-mark`.
- [ ] **Paso 2: comprobar que fallan.** Correrlas. **Esperado:** fallan; quedan unos 60 colores escritos y los nombres viejos.
- [ ] **Paso 3: las reglas generales.** Las excepciones van en la tabla de abajo.
  - **Nombres:** `--fg` pasa a `--ink`. `--vio-soft` pasa a `--acc-soft` en la línea activa, en `.rd-p.rd-flash` y en `mark`.
  - **Fondos `--panel` y `--panel2`,** según lo que sea el elemento:
    - listas, tarjetas y paneles (`.scard`, `#side-panel`, `.onb-card`, `#reader-page`, `.search-hit`, `.src-card`, `.nfg-step`, `.kpi`, `#stats-box section`): `--surf`;
    - campos (`input`, `select`, `textarea`, `#lib-search`, `.share-url`, `#report-what`, `#report-text`): `--bg`;
    - botones: sin fondo;
    - palabras de `#words-list`: `--tile`;
    - pistas (`#reader-bar`): `--track`.
  - **Bordes:**
    - separadores y paneles: `--line`;
    - controles (botones, campos, `.filebtn`, `.badge`, `.rd-ts`, `kbd`, `.keybtn`, `.wp-ic`, `.wp-conj-btn`, `.sense`, `.nfg-mark`): `--btn-line`, que da 3:1.
  - **Al pasar el ratón:**
    - por un control secundario: fondo `--tile` y el borde igual. Nunca morado;
    - botones rellenos: `--acc-fill` con texto `--on-acc`. Al pasar el ratón, `filter: brightness(.92)`, en lugar de #9d90fa y #9c8ffa.
  - **Foco y acento:**
    - un campo con el foco (`:focus`) lleva borde `--acc`;
    - `accent-color` (casillas, rangos, `progress`, `#seek`, `#gp-bar`): `--acc`.
  - **Morado:** los títulos que hoy van en morado pasan a `--ink`; los enlaces y lo que se pulsa con aspecto de enlace, a `--acc`.
  - **Se borran:**
    - `body::before` y `html.embed body::before`;
    - el `backdrop-filter` de `header`;
    - `::selection` (vuelve la del sistema);
    - el `:root` de alias de la tarea 1, salvo `--radius`, `--display` y `--body`, que borra la tarea 6.

  | Dónde | Hoy | Pasa a |
  |---|---|---|
  | `header` | #0c0d13d9 con desenfoque | `--bg`, sin desenfoque |
  | `.brand-dot` | `--vio` | `--acc` |
  | `.badge.up` | fondo #143526, texto verde, borde #1d5238 | sin fondo, texto `--ink`, borde `--btn-line`; su `.ic` en `--ok` |
  | `.badge.pending` | fondo #3d2d09, texto ámbar, borde #5c4715 | sin fondo, texto `--dim`, borde `--btn-line` |
  | `.badge.err` | fondo #401b1f, texto rojo, borde #63292e | sin fondo, texto `--err`, borde `--btn-line` |
  | `.pill`, `.pill.comp`, `.pill.new` | tintes morados y ámbar | sin fondo, borde `--line`; texto `--dim` (`.comp`: `--ink`) |
  | `.filebtn.primary`, `button.primary`, `.wp-primary` | `--vio` con #14102b | `--acc-fill` con `--on-acc` |
  | `#panel-tabs` y `.ptab.on` | `--panel`; `--vio` con #14102b | `--well`; `--seg-on` con `--ink` |
  | `.sense:hover` y `.sense.active` | relleno morado; contorno `--vio` | `--tile`; contorno `--acc` |
  | `#wp-word` | `--vio` | `--ink` |
  | `.wp-chip` | `--vio-soft` con `--vio` | `--sel` con `--ink` |
  | `.wp-ic:hover` | #262b45 | `--sel` |
  | `.seg.active` | `--panel2` con raya `--vio` | `--acc-soft` con raya `--acc` |
  | `.seg .t:hover` | #3a3f5a | `--sel` |
  | `#help-line`, `.seg .time` | #565b73 | `--dim` |
  | `.scard .thumb`, `.thumb-ph` | #0a0b10, #3a4059 | `--tile`, `--dim` |
  | `.search-tx mark` | #8b7cf855, texto #fff | `--acc-soft`, texto `--ink` en seminegrita |
  | `.share-qr` | #fff | `--qr-bg` |
  | `#asb-ws-state.on` | verde (#4caf7d de respaldo) | `--ink` |
  | `.nfg-mark`, `.done` y `.warn` | #8a8fa3, verde, ámbar, #10131c | sin fondo; borde `--btn-line` y texto `--dim`; `.done`: borde y texto `--ok`; `.warn`: borde y texto `--w-learn` |
  | `.nfg-warn` | ámbar | `--err` |
  | `#degraded` | #3d2d09, #5c4715, #e5cba4 | `--pop`, `--pop-line`, `--ink` |
  | `#degraded .ic` | trazo ámbar | trazo `--w-learn` |
  | `#degraded-report` | ámbar, #2a1d05, #f0b263 | botón secundario |
  | `#report-text` | #b9bccb | `--dim` |
  | `.onb-dot.ok`, `.warn` y `.opt` | verde, ámbar, #3a4059 | `--ok`, `--w-learn`, `--line` |
  | barras de desplazamiento | #2c3150; #3a4059 al pasar el ratón | `--btn-line`; `--dim` al pasar el ratón |
  | `.modal-box select:hover` y sus vecinos | borde #3a4059 | borde `--dim` |
  | `#help-body h3`, `.conj-tbl th`, `.conj-tbl tr.conj-mrow td`, `.share-url-label` | `--vio` | `--ink` |
  | `.nfg-btns a`, `.nfg-foot a`, `.nfg-manual summary`, `.asb-guide`, `.search-ts`, `.seg .time:hover`, `#offset-ctl.on #offset-val`, `.src-card .ic` | `--vio` | `--acc` |
  | `.resume-bar`, `#reader-fill`, `#reader-bar` | `--vio`, `--vio`, `--panel2` | `--acc`, `--acc`, `--track` |
  | `.kpi-dot` | `var(--kpi-c, var(--vio))` | `var(--kpi-c, var(--acc))` |

- [ ] **Paso 4: comprobar que pasan.** Correr las pruebas. **Esperado:** pasan, y las de las tareas 1–3 siguen en verde.
- [ ] **Paso 5: Playwright.** Capturas rápidas de la biblioteca, el reproductor y Ajustes, en claro y en oscuro. Sirven para cazar lo que se quedó sin color: un texto invisible o un botón sin borde.
- [ ] **Paso 6: suite completa y ruff.** Después, commit `feat(style): every remaining color comes from the tokens`.

### Task 5: los gráficos, sin colores en el JS

**Archivos:** `static/app.js`: `ST_COLORS`, `svgBars`, `svgDonut`, `svgArea`, `svgActivity` y `kpiTile`, y sus llamadas en `openStats` (líneas 1599–1714).

**Interfaces:** las firmas no cambian. Los parámetros `color` siguen siendo cadenas, ahora con la forma `"var(--token)"`.

- [ ] **Paso 1: las pruebas.**
  - **`test_no_written_colors_in_js`** (parametrizada con `static/app.js` y `static/embed.js`): ni `#[0-9a-fA-F]{3,8}\b` entre comillas o acentos graves, ni `rgba?(`, ni `hsla?(`.
  - **`test_svg_colors_go_through_style`:**
    - en `app.js` no hay `(fill|stroke|stop-color)="\$\{` ni `(fill|stroke|stop-color)="var\(`;
    - el color de un SVG va en `style="fill:…"`, `style="stroke:…"` o `style="stop-color:…"`.
- [ ] **Paso 2: comprobar que fallan.** Correrlas. **Esperado:** fallan; hay 17 colores.
- [ ] **Paso 3: `app.js`.**
  - **`ST_COLORS`:** `{ learning: "var(--w-learn)", known: "var(--acc)", ignored: "var(--dim)", tracking: "var(--w-rec2)" }`. Donde hoy pone `"#888"`, `"var(--dim)"`.
  - **En acento** (§1: los gráficos van en acento), con `"var(--acc)"`:
    - los colores por defecto de `svgBars`, `svgArea` y `svgActivity`;
    - las barras de «hoy», «7 días» y «30 días».
  - **En `svgArea`:** la línea base, `var(--line)`; el borde del último punto, `var(--surf)`.
  - **`kpiTile`:** conocidas `var(--acc)`; aprendiendo `var(--w-learn)`; minadas, racha y retención `var(--dim)`.
  - **Atributos:** cada `fill`, `stroke` y `stop-color` que lleva un color pasa a `style=`. `fill="none"`, `fill="transparent"` y `fill="url(#ga)"` se quedan como están.
- [ ] **Paso 4: comprobar que pasan.** Correr las pruebas y `node --check static/app.js`. **Esperado:** pasan.
- [ ] **Paso 5: Playwright.**
  - Abrir Estadísticas en claro y en oscuro, con datos: marcar antes unas palabras del ejemplo con las teclas 1–4.
  - `getComputedStyle(document.querySelector("#stats-box path")).stroke` no puede ser `none` ni `rgb(0, 0, 0)`.
  - Tiene que coincidir con el modo: un arco de conocidas es `rgb(108, 92, 231)` en claro y `rgb(139, 124, 248)` en oscuro.
  - Captura.
- [ ] **Paso 6: suite completa y ruff.** Después, commit `feat(stats): chart colors come from the CSS tokens`.

### Task 6: la letra y la forma

**Archivos:** `static/style.css`. Se borran con `git rm` `static/fonts/Sora-latin.woff2` y `static/fonts/Sora-latin-ext.woff2`; la carpeta se queda vacía y desaparece.

**Interfaces:** consume `_css`, `_rules` y `_decl`.

- [ ] **Paso 1: las pruebas.**
  - **`test_system_font`:**
    - no queda `Sora` ni en `style.css` ni en `static/fonts/`;
    - `--font` vale `system-ui, -apple-system, "SF Pro Text", "Segoe UI", sans-serif`;
    - `body` lleva `font: 15px/1.5 var(--font)`;
    - todo `font-family` vale `inherit`, `var(--font)` o una pila monoespaciada.
  - **`test_no_old_form_names`:** ni `--display`, ni `--body`, ni `--radius`.
  - **`test_no_pills`:** ningún `border-radius` tiene una longitud de 20 px o más; se van 999px, 99px y 20px. `50%` sí vale.
  - **`test_no_spaced_caps`:** ni `text-transform: uppercase` ni `letter-spacing`, y ningún `font-weight` pasa de 700.
  - **`test_focus_ring`:** `:focus-visible` lleva `outline: 2px solid var(--acc)` y `outline-offset: 2px`.
- [ ] **Paso 2: comprobar que fallan.** Correrlas. **Esperado:** fallan.
- [ ] **Paso 3: la letra.**
  - Se borran los dos `@font-face` y los archivos.
  - **`--font` y `body`:** `--font` (§3) va en un `:root` fuera de la región de tokens. `body { font: 15px/1.5 var(--font); }`.
  - **`font-family`:** se borra cada `font-family: var(--display)` y cada `var(--body)`. Una regla `button, input, select, textarea { font-family: inherit; }` cubre los controles.
  - **Tamaños:**
    - `.hero h2` pasa a 24 px y 700, el título de página;
    - `.kpi-v` pasa a 28 px y 700, la cifra grande.
  - **Fuera:** todos los `letter-spacing` y los dos `text-transform: uppercase`, de `#card-panel label` y `.onb-sub`.
  - **Números tabulares:** `font-variant-numeric: tabular-nums` en `.seg .time`, `#controls .tlabel`, `.scard .dur`, `.rd-ts`, `.search-ts`, `.kpi-v`, `.pill` y `#nf-bar`.
- [ ] **Paso 4: la forma.**
  - **Esquinas (§3):**
    - **6 px:** botones, campos, chapas, `.sense`, `.wp-chip`, `#wp-status button`, `.toast-do`, `#gp-close`, `.share-url` y el pulgar de las barras de desplazamiento;
    - **10 px:** tarjetas, paneles y listas, `#video-wrap`, `#controls` y `#nf-bar` (§9);
    - **12 px:** `#word-pop`, `dialog`, `.modal-box`, `#stats-box`, `#toast`, `#progress-pill`, `#quality-menu` y `#embed-note`;
    - **2 px:** `#reader-bar`, `#reader-fill` y `.nfb-track`;
    - se quedan los círculos (`50%`) y lo que ya mide 12 px o menos.
  - **Teclas** (`.help-row kbd`, `.keybtn`): borde de 1 px en `--btn-line`, esquina de 4 px, letra de 12 px y sin fondo.
  - **Foco:** `:focus-visible { outline: 2px solid var(--acc); outline-offset: 2px; }`, sin el `border-radius` de hoy, que cambiaba la forma del elemento al enfocarlo.
- [ ] **Paso 5: comprobar que pasan.** Correr las pruebas. **Esperado:** pasan.
- [ ] **Paso 6: suite completa y ruff.** Después, commit `feat(style): system font, Mac corners, no pills; drop Sora`.

### Task 7: los emojis se van; iconos y aviso de licencia

**Archivos:**
- `static/index.html`: el sprite, `#nf-btn`, `#pad-before`, `#pad-after` y el comentario de la línea 536.
- `static/i18n.js`.
- `static/app.js`: líneas 56, 172, 175, 1269, 1476, 1562, 1726, 1727, 1740, 2493, 2529, 2551 y 2555.
- `static/style.css`: el tamaño de los iconos nuevos en chapas y marcas, si hace falta.
- Crear: `THIRD_PARTY_NOTICES.md`.

**Interfaces:** produce los símbolos `i-tv`, `i-check` e `i-alert`, y la clave `anki.up`: «Anki conectado», «Anki connectat», «Anki connected».

- [ ] **Paso 1: las pruebas.**
  - **`EMOJI`:** U+1F000–1FAFF, U+2600–27BF, U+2B00–2BFF, U+23E9–23FA, U+25B6, U+25C0, U+FE0F y los sustitutos U+D800–DFFF.
  - **`test_no_emoji`** (parametrizada con `index.html`, `i18n.js`, `app.js` y `embed.js`):
    - después de decodificar los `\uXXXX` del archivo, no queda ningún carácter de `EMOJI` (en `i18n.js` hay un `⬇️`);
    - las flechas, ⇧, ⌃, ⏎, ● y ○ no son emojis y se quedan.
  - **`test_icon_license_notice`:**
    - existe `THIRD_PARTY_NOTICES.md`, y nombra Lucide (ISC) y Feather (MIT);
    - en `index.html`, un comentario justo antes del sprite remite a ese archivo.
  - **`test_new_icons`:** el sprite tiene `<symbol id="i-tv"`, `i-check` e `i-alert`, con `viewBox="0 0 24 24"`.
- [ ] **Paso 2: comprobar que fallan.** Correrlas. **Esperado:** fallan.
- [ ] **Paso 3: los iconos,** en la rejilla de 24×24, con el trazo de `.ic` y sin relleno, como los demás.
  - **`i-tv`:** un rectángulo (`x=2 y=7 width=20 height=15 rx=2`) y la antena (`polyline 17 2 12 7 7 2`).
  - **`i-check`:** `path M20 6 9 17l-5-5`.
  - **`i-alert`:** un triángulo de esquinas redondeadas, una raya de 12,9 a 12,13 y un punto en 12,17.
- [ ] **Paso 4: dónde va cada uno.** En `i18n.js`, el emoji se va y la palabra se queda, en los tres idiomas.

  | Dónde | Hoy | Pasa a |
  |---|---|---|
  | `#nf-btn` y `hero.netflix` | «🍿 Netflix» | `i-tv` y «Netflix» |
  | `ts.big_image`, `embed.waiting_subs`, `embed.asb_offline` | «🍿 Netflix» | «Netflix» |
  | `nfg.s4`, `err.geo_blocked` | «⚙️ Configuración» | «Configuración» |
  | `err.no_direct_format` | «⬇️ Importar» | «Importar» |
  | `share.warn` | «⚠️ Quien abra…» | «Quien abra…» |
  | `share.ts_on` | «activo ✓ — usa…» | «activo: usa…» |
  | `app.js:56` (en `refreshAnki`) | `` `Anki ✓ (:${port})` `` | `i-check`, `t("anki.up")` y ` (:${port})`, con `innerHTML` y `esc` |
  | `app.js:172` y `175` | «▶ YouTube» | «YouTube» |
  | `app.js:1269` | `★${lvl}` | `i-star` y `${lvl}` |
  | `app.js:2493` | «🎬 » | `i-wave` |
  | `app.js:2555` | «✓» y «!» | `i-check` e `i-alert`, con `innerHTML`; el «·» se queda |
  | `#pad-before` y `#pad-after` | «⏪+» y «+⏩» | `i-chevron-l` y «+»; «+» e `i-chevron-r`. El `aria-label` es igual que su `title` |
  | comentarios de `app.js` (1476, 1562, 1726, 1727, 1740, 2529, 2551) e `index.html:536` | emojis | sin ellos |

- [ ] **Paso 5: el aviso de licencia.**
  - `THIRD_PARTY_NOTICES.md` va en la raíz. Dice qué trazos del sprite vienen de Lucide y de Feather.
  - Lleva los textos de licencia copiados tal cual, con sus líneas de copyright:
    - Lucide (ISC): `https://github.com/lucide-icons/lucide/blob/main/LICENSE`;
    - Feather (MIT): `https://github.com/feathericons/feather/blob/main/LICENSE`.
  - Antes del sprite: `<!-- Iconos con trazos de Lucide (ISC) y Feather (MIT): ver THIRD_PARTY_NOTICES.md -->`.
- [ ] **Paso 6: comprobar que pasan.** Correr las pruebas y `$PY -m pytest tests/test_i18n.py -q -p no:cacheprovider`. **Esperado:** pasan.
- [ ] **Paso 7: Playwright.**
  - La chapa de Anki en estado conectado muestra el icono verde y «Anki conectado». Para forzarlo, se sustituye `api` en la consola para `/api/anki/status`, o se arranca un AnkiConnect falso en el puerto 65010.
  - El botón de Netflix y los de segmento anterior y siguiente, en claro y en oscuro.
- [ ] **Paso 8: suite completa y ruff.** Después, commit `feat(ui): icons instead of emoji; license notice for the Lucide/Feather strokes`.

### Task 8: comprobación final

- [ ] **Paso 1: todo en verde.** Suite completa, ruff y `node --check static/app.js static/embed.js`. **Esperado:** verde, con las 621 de antes más las nuevas y 1 saltada.
- [ ] **Paso 2: Playwright, la matriz.** Con la app aislada.
  - **Pantallas:**
    - la biblioteca;
    - el reproductor con la ventana de la palabra abierta, la transcripción y la lista de palabras;
    - el editor de tarjeta;
    - Estadísticas, Ajustes y la guía de Netflix;
    - el lector, con un `.txt` corto importado;
    - «Tu nivel» (`#level-dlg`) y el diálogo del puerto.
  - **Tamaños:** cada pantalla a 1280×860 y a 980×640, en claro y en oscuro, y también a 400 px de ancho.
  - **En cada una se comprueba:**
    - que no hay desplazamiento horizontal (`document.documentElement.scrollWidth <= innerWidth`);
    - que, en claro, el fondo calculado de `#overlay-ca`, `#controls`, `#word-pop` y `#toast` es oscuro;
    - que, con Tab, el anillo de foco se ve en cada control;
    - que la ventana de la palabra queda dentro del vídeo.
- [ ] **Paso 3: el arnés de Netflix,** en claro y en oscuro. Se sigue `scripts/netflix_harness/README.md`.
  - El episodio se ve detrás de la capa, sin fondo opaco, y la capa sale oscura.
  - La línea se queda con la ventana de la palabra abierta.
  - La barra baja al llevar el ratón a la franja de arriba y se esconde a ~1 s.
  - Mientras se graba, no se ve nada.
- [ ] **Paso 4: los documentos.** Correr `grep -rniE 'verde|green|morad|purple|violeta|ámbar|amber|Sora' README.md docs/*.md extension/README.md`. Se corrige lo que describa el aspecto viejo, como las conocidas en verde en la barra de Netflix.
- [ ] **Paso 5: entrega.**
  - Mandarle al usuario 4–6 capturas: la biblioteca y el reproductor, en claro y en oscuro, y la capa de Netflix.
  - Pedirle que, cuando lo pruebe en su Mac, cambie el aspecto en Ajustes del Sistema con la app abierta.
  - Preguntarle antes de subir la rama y abrir el PR. La base es `fix/anki-seed`, apilado sobre #32.
