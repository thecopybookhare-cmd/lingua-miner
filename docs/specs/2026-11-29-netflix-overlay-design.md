# LinguaMiner sobre Netflix: los subtítulos de la app encima del video

**Fecha:** 2026-11-29
**Estado:** APROBADO por el usuario el 2026-11-29 («que funcione igual que el reproductor de LinguaMiner y que haga el mismo tipo de tarjetas que los otros reproductores»).
**Objetivo:** ver Netflix en Chrome con los subtítulos de LinguaMiner encima del video y sincronizados, con el mismo popup, los mismos comandos y las mismas tarjetas que en el reproductor de la app.

---

## Por qué

El usuario probó la versión de dos ventanas el 29-nov a las 02:54. Con 🍿 abrió «Génesis S01E01» (781 líneas), buscó «papa» y «matar» y no creó ninguna tarjeta. La descartó porque el lector no sigue al video. La API WebSocket de asbplayer no informa en qué segundo va Netflix; sus métodos son `get-bound-media`, `get-subtitles`, `seek-timestamp`, `mine-subtitle`, `load-subtitles` y `client-info`.

Lo que pidió, en sus palabras: «que pueda hacer click en las palabras para ver su significado, que pueda seguir ocupando los mismos comandos […] que la extensión me permita ver los subtítulos estilo LinguaMiner o al menos algo similar a lo que tenemos en la app».

## Metas

1. La línea de LinguaMiner aparece sobre el video de Netflix, al ritmo del video. Lleva los colores por estado, las palabras recomendadas (i+1) y, si se quiere, la traducción debajo.
2. Al pasar el ratón o hacer clic sobre una palabra se abre el popup de la app (significado, acepciones, ejemplos, estados, ➕ y ✏️).
3. Los comandos del reproductor de la app funcionan sobre Netflix (tabla más abajo), incluidas las letras que se hayan reasignado en ⚙️.
4. Las tarjetas llevan el audio del actor y la imagen de la escena, que graba asbplayer. El editor los muestra antes de enviar, como en la app.
5. Funciona en pantalla completa.
6. Se configura una sola vez: cargar la extensión desde la carpeta del repo y cambiar tres ajustes de asbplayer. No pasa por la Chrome Web Store.

## No-metas (por ahora)

- Otros sitios (Prime Video, Disney+, Max, YouTube). El código separa lo que es propio de Netflix para poder sumarlos después.
- Dejar de depender de asbplayer: los subtítulos y la grabación siguen siendo cosa suya.
- Publicar la extensión en la Chrome Web Store, o hacerla para Firefox o Safari.
- Que la ventana de LinguaMiner siga al video. El lector queda como está.
- Móvil, tablet y modo compartir.

## Anti-metas (si pasa esto, salió mal aunque funcione)

- Bajar o descifrar el video o el audio de Netflix.
- Copiar código de asbplayer (AGPL-3.0) en LinguaMiner (MIT).
- Una segunda interfaz que imita a la app y se va separando de ella con cada versión.
- Romper los controles de Netflix (barra de tiempo, volumen, menús) cuando no estás usando los subtítulos.
- Abrir el servidor de LinguaMiner a páginas web ajenas.

## Restricciones

- **Saltar en Netflix.** Si una extensión cambia `video.currentTime`, Netflix se cuelga (error M7375). Para saltar hay que usar el reproductor interno desde el contexto de la página: `netflix.appContext.state.playerApp.getAPI().videoPlayer`, la sesión de reproducción más reciente y `seek(ms)`. Así lo hacen asbplayer y Language Reactor. Nuestra versión se escribe de cero, sin copiar la de asbplayer.
- **Leer y pausar.** Leer `currentTime`, `paused` y `duration` del `<video>` y llamar a `play()` o `pause()` funciona sin trucos.
- **Ajustes de asbplayer.** Trae `streamingAutoSync: false` (no carga solo los subtítulos que detecta) y `streamingDisplaySubtitles: true` (pinta los suyos). Hay que cambiar los dos una vez.
- **Atajos de asbplayer.** Ocupa por defecto Espacio, A/D, las flechas y los números. Los registra con hotkeys-js sobre `document`.
- **Grabar con asbplayer.**
  - `mine-subtitle` con `postMineAction: 3` (exportar tarjeta) graba la línea actual. Después llama a `addNote` en la URL de AnkiConnect configurada, que es `/ankiconnect` de LinguaMiner.
  - Una nota sin palabra ya la intercepta `_asb_capture`, que guarda el audio y la imagen en el segmento.
  - Para grabar, asbplayer reproduce la línea (`recordWithAudioPlayback: true` por defecto), así que se oye una vez más.
- **Cómo se carga el iframe.** La extensión es MV3. Netflix tiene su propia CSP, y Chrome pide permiso de red local cuando una web pública intenta acceder a `127.0.0.1`. Por eso el iframe de LinguaMiner va dentro de una página de la extensión y no directamente en la página de Netflix.
- **Lo que tiene que estar abierto.** LinguaMiner (la app de escritorio) tiene que estar abierta. Anki hace falta para enviar; si está cerrado, la tarjeta espera en la cola.
- **Puerto.** El servidor escucha en `127.0.0.1:8977` y el puerto se puede cambiar.

## Enfoques

1. **LinguaMiner encima de Netflix con una extensión propia. Es el que eligió el usuario.**
   - La extensión lee el tiempo del video y mueve el reproductor de Netflix.
   - Muestra la app de LinguaMiner en un iframe transparente sobre el video.
   - asbplayer sigue trayendo los subtítulos y grabando.
2. **Netflix dentro de la ventana de LinguaMiner.** Se probó el 29-nov: el WKWebView de pywebview 6.2.1 acepta FairPlay (`com.apple.fps`), pero no Widevine. Se descartó por cuatro razones:
   - Las tarjetas irían con la voz de Piper y sin la escena. Safari no deja capturar imagen protegida (sale negra), y no está claro que se pueda grabar el audio.
   - Habría que extraer los subtítulos por nuestra cuenta.
   - Netflix puede rechazar ese navegador.
   - Solo serviría en Mac.
3. **Solo sincronizar el lector de LinguaMiner**, en su propia ventana o en el panel lateral de Chrome. Es una parte del enfoque 1 y no da lo que pidió: los subtítulos encima del video.

Dentro del enfoque 1 hay dos formas de hacer la interfaz que va sobre el video:

- **1a (elegida).** El iframe carga la app misma en modo incrustado (`/?embed=netflix`). Usa un «video remoto» que se comporta como un `<video>` pero controla Netflix. Así el reproductor de la app (línea, popup, editor, auto-pausa y teclas) corre con su propio código, y la extensión casi no cambia cuando se actualiza la app.
- **1b (descartada).** Reescribir la línea y el popup dentro de la extensión. Duplica código y con el tiempo se separaría de la app.

## Diseño

### Cómo se ve

```
┌─────────────────────────── Netflix en Chrome ───────────────────────────┐
│                                                                          │
│                               (video)                                    │
│                    ┌──────────────────────────────┐                      │
│                    │ matar · VERB  ★4             │ ← popup de la app     │
│                    │ matar, asesinar …   ➕  ✏️    │                      │
│                    └──────────────────────────────┘                      │
│                  Em  vols  matar,  papa?          ← línea de LinguaMiner  │
│                  ¿Me quieres matar, papá?         ← traducción (E)        │
│  ▶  ━━━━━━━━━━━━━━━━━●━━━━━━━━━━━━━━━━━━━━━━━━  (controles de Netflix)   │
└──────────────────────────────────────────────────────────────────────────┘
```

### Piezas

1. **`extension/`**, carpeta nueva en el repo (MV3). Permisos mínimos: `storage` y scripts solo en `https://www.netflix.com/*`.
   - **`content.js`** corre en el mundo aislado, con `run_at: document_start`.
     - Registra las teclas en cuanto carga la página.
     - Monta y desmonta el iframe al entrar y salir de `/watch/…` (Netflix navega sin recargar).
     - Lee el video y captura los clics.
     - Mientras el overlay está activo, esconde los subtítulos de Netflix (`.player-timedtext`).
   - **`page.js`** corre en el mundo `MAIN`. Hace los saltos con el reproductor de Netflix y habla con `content.js` mediante eventos del DOM.
   - **`overlay.html` y `overlay.js`** son un recurso accesible de la extensión. Contienen el iframe `http://127.0.0.1:<puerto>/?embed=netflix` y pasan los mensajes entre `content.js` y la app.
   - **`options.html`** guarda el puerto (8977 por defecto).
   - **Un service worker mínimo** atiende el clic en el icono, que enciende o apaga el overlay en esa pestaña.
2. **Modo incrustado en la app** (`?embed=netflix`, `body.embed`).
   - **`RemoteVideo`.** Un objeto con `currentTime`, `paused`, `duration`, `playbackRate`, `play()`, `pause()` y los eventos `timeupdate`, `play`, `pause`, `seeked` y `loadedmetadata`.
     - Recibe el estado desde la extensión y le devuelve las órdenes.
     - Al asignarle un tiempo, lo refleja enseguida, antes de que Netflix confirme el salto.
     - Se usa así: `const V = EMBED ? new RemoteVideo() : $("video")`.
   - **CSS.** Fondo transparente, sin cabecera, biblioteca, controles ni `<video>`. Solo quedan la línea (`#overlay-sub`), la traducción, el popup, el editor, la lista de líneas (G), la ayuda y los avisos.
   - **Sesión.** Al cargar, abre la sesión de Netflix (`POST /api/asbplayer/open`) en modo reproductor, no en el lector.
   - **Zonas y teclas.** Le dice a la extensión qué zonas son interactivas y qué teclas quiere recibir.
3. **Servidor.**
   - **`POST /api/asbplayer/capture {session_id, segment_index}`.**
     - Salta a la línea y pide `mine-subtitle` con `postMineAction: 3`.
     - Espera a que `_asb_capture` guarde el audio y la imagen de ese segmento.
     - Devuelve `{audio_file, image_file, segment_index}`.
     - Errores: 409 `err.asb_offline` y 504 `err.asb_capture_timeout`.
   - **`POST /api/asbplayer/open`** acepta el título del episodio como pista para elegir el medio de asbplayer.
   - **CSP.** La cabecera `Content-Security-Policy: frame-ancestors 'self' chrome-extension: https://www.netflix.com` va en las páginas HTML, para que otras webs no puedan meter LinguaMiner en un iframe.

### Mensajes

- **`content.js` ⇄ `overlay.js`.** Hablan por un `MessageChannel` que `content.js` crea y entrega al iframe cuando carga, para que los scripts de Netflix no lo lean.
- **`overlay.js` ⇄ app.** Hablan por `postMessage`.
  - La app solo acepta mensajes de origen `chrome-extension://` y responde a ese mismo origen.
  - La extensión solo acepta mensajes del origen de LinguaMiner.

Hacia la app:

- **`state {t, paused, dur, rate}`.** Cada 100 ms mientras reproduce, y además en cada `play`, `pause`, `seeked` y `durationchange`.
- **`key {key, code, shiftKey, altKey, ctrlKey, metaKey}`.** Las teclas reenviadas.
- **`episode {id, title}`.** Cuando cambia el `/watch/<id>`.
- **`outside-click`.** Un clic fuera de las zonas de la app mientras hay un panel abierto.

Desde la app:

- **`cmd {op: "play" | "pause" | "seek" | "rate" | "fullscreen", t?, r?}`.**
- **`zones {rects: [{x, y, w, h}], modal}`.** Las zonas interactivas, en coordenadas del reproductor. `modal` vale `true` si hay abierto un popup fijado, el editor, la ayuda o la lista.
- **`keys {list}`.** Las teclas que la extensión debe capturar: las del keymap más las fijas.

### Clics: el iframe deja pasar lo que no es suyo

El iframe cubre todo el reproductor, pero con `pointer-events: none`.

- Cuando el puntero entra en una zona de la app, `content.js` lo detecta con `pointermove` y pone `pointer-events: auto`.
- Cuando el puntero sale de esas zonas, la app avisa y el iframe vuelve a `none`.

Así el hover de 180 ms abre el popup como en la app, y la barra de Netflix sigue funcionando. Con `modal` activo, un clic fuera no llega a Netflix: se convierte en `outside-click` y la app cierra el popup, igual que en la app.

La línea se dibuja abajo, por encima de la barra de controles de Netflix. El margen es fijo y se ajusta en la prueba real.

### Teclas

`content.js` escucha `keydown` en `window`, en fase de captura, desde `document_start`. Así se adelanta a Netflix y también a los atajos de asbplayer, que escuchan en `document`.

- Si la tecla está en la lista de la app y el foco no está en un campo de texto de Netflix, hace `preventDefault` + `stopImmediatePropagation` y la reenvía.
- Las demás teclas siguen yendo a Netflix (por ejemplo, M para silenciar).
- Si el foco está dentro del iframe (después de hacer clic en una palabra o mientras se escribe en el editor), las teclas van directamente a la app.

| Tecla | En la app | En Netflix con la extensión |
|---|---|---|
| Espacio | reproducir / pausar | lo mismo en Netflix |
| A / ← · D / → | línea anterior / siguiente | lo mismo (se pierde el ±10 s de Netflix) |
| S / ↓ | repetir la línea | lo mismo (se pierde bajar el volumen) |
| W / ↑ (con Shift: la traducción) | ocultar el subtítulo | lo mismo (se pierde subir el volumen) |
| Q / Shift+Q | minar rápido / abrir el editor | lo mismo, y asbplayer graba la línea |
| 1–5 | estado de la palabra | lo mismo |
| E · P · R · C | traducción · auto-pausa · recomendada · copiar | lo mismo |
| G | lista de líneas | panel a la derecha del video |
| F | pantalla completa | pantalla completa de Netflix |
| [ / ] | desfase de ±0,1 s | lo mismo |
| K | modo condensado | lo mismo; cada salto tarda lo que tarde Netflix en saltar |
| ? · Esc · Enter | ayuda · cerrar · enviar la tarjeta | lo mismo |

En pantalla completa, Esc además sale de ella. Eso lo hace Chrome y no se puede evitar; en la app pasa lo mismo.

### La sesión y los episodios

- **Al cargar**, la app llama a `POST /api/asbplayer/open` con el título del episodio. Si asbplayer todavía no tiene subtítulos, muestra «Esperando los subtítulos de asbplayer…» y vuelve a intentarlo cada 2 s.
- **Al cambiar de episodio** (un `/watch/<id>` nuevo o la reproducción automática), vuelve a abrir la sesión hasta que sea otra. asbplayer tarda un momento en cargar la pista nueva.
- **Posición y velocidad.** No se aplican a Netflix la posición guardada ni la velocidad por defecto, porque Netflix ya reanuda solo.
- **Sondeo.** En modo incrustado no corren `pollNetflix` ni `nfJump`, porque el overlay ya sigue al video.
- **Idioma.** Si la pista no está en el idioma de estudio, sale el aviso que ya existe (`ts.nf_lang`).

### Minar: primero se graba

- **Q / ➕.** Si el segmento no tiene audio, la app llama a `/api/asbplayer/capture` y muestra el aviso «Grabando la línea en Netflix…». Después llama a `mineQuick` como siempre; la vista previa del servidor ya usa el audio y la imagen del segmento.
- **Shift+Q / ✏️.**
  - El editor se abre al instante con el texto.
  - La captura corre en paralelo, y el audio y la imagen aparecen cuando llegan.
  - Si envías antes, la tarjeta sale sin ellos y se usa el camino de hoy: asbplayer graba después y actualiza la nota (`postMineAction: 2`).
- **Botones ⏪+ / +⏩.** En modo incrustado se esconden, porque asbplayer graba con su propio margen.
- **Con Anki cerrado.** Como el audio queda en LinguaMiner antes de crear la tarjeta, una tarjeta minada con Anki cerrado espera en la cola con su audio y su imagen. Hoy eso no pasa.

### Pantalla completa

`content.js` maneja F (o la tecla reasignada) en el mismo `keydown`, para no perder la activación del usuario. Pulsa el botón de pantalla completa de Netflix y, si no lo encuentra, llama a `requestFullscreen()`.

El iframe se monta en el contenedor del reproductor: el ancestro más externo del `<video>` que mide lo mismo que la ventana. Si al entrar en pantalla completa ese elemento no lo contiene, se mueve dentro. El iframe se recarga y la sesión vuelve en un segundo.

### Si algo falta

- **LinguaMiner cerrado.** Netflix funciona normal y aparece un aviso corto: «Abre LinguaMiner para ver sus subtítulos». Se detecta porque la app no responde «lista» al cargar el iframe; no hace falta permiso de red.
- **asbplayer desconectado.** Sale el mismo aviso que hoy (`err.asb_offline`).
- **No se puede saltar** porque el reproductor de Netflix cambió. Sale el aviso «No pude mover el video de Netflix» y el resto sigue funcionando.

### Configuración (una vez)

1. En Chrome, ir a `chrome://extensions`, activar el modo desarrollador, pulsar «Cargar descomprimida» y elegir la carpeta `extension/` del repo.
2. En asbplayer, dejar activado el WebSocket client (ya lo está), activar **Auto-load detected subtitles** y desactivar **Display subtitles**.
3. La guía (`docs/netflix.md`) y ⚙️ → Netflix explican estos pasos uno por uno.

### Versión y PR

- **Rama:** `feat/netflix-overlay`, sobre `feat/asbplayer-bridge` (PR #25).
- **Versión:** 1.43.0. La app ya cargó los recursos de la 1.42.0 y su caché serviría los viejos.
- **PR:** uno nuevo, apilado sobre el #25.

## Pruebas

- **pytest.**
  - `/api/asbplayer/capture` con el `FakeHub`, que al recibir `mine-subtitle` con acción 3 simula el `addNote` sin palabra contra `/ankiconnect`. Se comprueba que devuelve los archivos, que respeta el tiempo de espera y que da 409 sin asbplayer.
  - La cabecera `frame-ancestors`.
  - Que `?embed=netflix` sirva la página.
- **Arnés en el navegador de la app**, sin extensión.
  - Montaje: una página local hace de Netflix, con un `<video>` de prueba y un `window.netflix` falso. Corre `content.js` con un `chrome` mínimo, LinguaMiner aislado (`LINGUAMINER_DIR`), un asbplayer falso y un Anki falso.
  - En el arnés, `overlay.html` no se sirve desde una extensión. Para que la app lo acepte, la variable de entorno `LINGUAMINER_EMBED_ORIGINS` añade orígenes permitidos. Solo se usa en pruebas y por defecto está vacía.
  - Se comprueba:
    - la línea sigue al video;
    - el hover y el clic abren el popup;
    - las teclas de la tabla funcionan;
    - Q graba y crea la tarjeta con audio e imagen;
    - Shift+Q rellena el editor cuando llega la captura;
    - la pantalla completa.
- **Netflix real, con el usuario.** Él carga la extensión y ve un episodio. Yo reviso el log, la base de datos y Anki sin escribir nada.

## Decisiones mías (revisables)

1. Esta versión es solo para Netflix.
2. Mientras el overlay está encendido, las teclas de LinguaMiner mandan sobre las de Netflix y las de asbplayer.
3. Se esconden los subtítulos de Netflix y se pide apagar los de asbplayer, para que solo se vean los de LinguaMiner.
4. Q y el editor graban la línea antes de crear la tarjeta, así que la línea se oye una vez más (2–5 s).
5. El icono de la extensión enciende y apaga el overlay.
6. Al abrir no se toca la posición ni la velocidad de Netflix.
7. Versión 1.43.0, en un PR apilado sobre el #25.
8. El iframe se monta en el contenedor que mide lo mismo que la ventana. Si Netflix pone otro elemento en pantalla completa, el iframe se mueve allí.

## Lo que queda para quien lo construya

- Cuánto margen dejar por encima de la barra de Netflix (se ajusta en la prueba real).
- Cómo elegir el medio de asbplayer si hay más de una pestaña de Netflix. En la v1, la activa que tenga subtítulos y el título más parecido.
- El orden exacto de los reintentos y los tiempos de espera.
- Las teclas se comparan con `e.key`, igual que en la app. La tecla reenviada se despacha en la app como un `KeyboardEvent` sintético sobre `document`, para que la maneje el mismo código de siempre.
- En modo incrustado no se guarda la posición (`saveResume`), porque Netflix lleva la suya.
- La versión del `manifest.json` es la misma que la de la app (1.43.0).
- Los dos iframes llevan `allow="clipboard-write; autoplay"`: C copia al portapapeles y el popup y el editor reproducen audio.
- Los usos directos de `$("video")` en el reproductor (`renderSegs`, la velocidad, `waiting`) pasan a usar `V`.
- Si `RemoteVideo` debe ignorar saltos de menos de 0,25 s con el video en pausa. La auto-pausa hace uno al final de cada línea, y en Netflix cada salto vuelve a cargar.

## A verificar con Netflix real

1. Qué elemento pone Netflix en pantalla completa, para saber dónde montar el iframe.
2. Si Chrome pide el permiso de red local para el iframe. Si lo pide, se acepta una vez y se anota en la guía.
3. Si asbplayer sigue grabando con «Display subtitles» apagado. Si no, se esconden sus subtítulos con CSS.
4. Que las teclas de la extensión lleguen antes que las de Netflix y las de asbplayer.
5. Cuánto tarda la captura de una línea.
