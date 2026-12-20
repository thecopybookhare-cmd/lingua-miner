# Netflix: lo que pidió el usuario tras probar la v1.43.0 — diseño

**Fecha:** 2026-12-02 · **Rama:** `feat/netflix-feedback` (desde `main`, v1.43.0) ·
**Versión prevista:** v1.44.0

## Intención

El usuario ya mina en Netflix con la extensión (v1.43.0) y quiere empezar a
probarla con otra gente. Pidió cinco cosas:

1. Al pasar el ratón por una palabra, la línea entera desaparece y queda
   solo el popup. Debe quedarse.
2. Una barra arriba, como la de Migaku, con el nivel de comprensión del
   episodio, su porcentaje y si el contenido está a su nivel.
3. La imagen animada de la tarjeta va a muy pocos fps aunque puso 25.
4. La imagen es demasiado grande; el tamaño de las tarjetas de los otros
   reproductores estaba bien.
5. Un apartado de Netflix en el menú de LinguaMiner: un tutorial corto para
   que otra persona lo haga funcionar sola.

Lo que importa para quien prueba por primera vez: llegar de cero a la
primera tarjeta sin preguntarle al usuario, y que las tarjetas salgan como las
de cualquier otro reproductor de la app.

## Lo que se sabe de cada punto

### 1. La línea que desaparece

- El usuario confirma que el vídeo **sí se pausa** al abrirse el popup, y que aun
  así la línea se borra. En el arnés (`scripts/netflix_harness/`) la línea
  se queda.
- La línea solo depende de `CUR` (`renderOverlay`, `static/app.js`). Con
  `CUR = -1` se vacía. El `timeupdate` pone `CUR` en la línea que contiene el
  tiempo del vídeo, o en -1 si cae en un hueco. El popup no cuenta.
- El hover abre el popup 180 ms después de entrar en la palabra, y recién
  entonces pausa. Sobre Netflix la pausa además viaja por mensajes
  (`RemoteVideo`, `static/embed.js`). Si en ese rato pasa el final de la
  línea, el vídeo queda en pausa fuera de ella y la línea se borra.
- Es la causa más probable, pero no está reproducida en el Netflix real. Lo
  que sea que mueva el tiempo fuera de la línea con el popup abierto deja el
  mismo síntoma, y el arreglo lo cubre.

### 2. La barra de comprensión

- La app ya la calcula: `updateComp()` cuenta, en todas las líneas, las
  palabras conocidas entre todas las no ignoradas (`comp-chip`,
  «78 % conocido · 382 palabras nuevas»). Va en la cabecera, que sobre
  Netflix está oculta.
- Migaku no publica cómo calcula la suya; dice solo que da una valoración
  de lo difícil que será un contenido para tu nivel
  ([FAQ](https://migaku.com/faq/features)).
- Con las palabras del usuario: *Génesis* E06 da 78 % conocido, 1 %
  aprendiendo y 22 % nuevo (382 palabras distintas). *Lupin* (francés) da 0 %.

### 3 y 4. La imagen

- Sus tarjetas de Netflix: lienzo de 3420×2148 (la ventana entera en
  retina), 4–8 cuadros separados 0,43–0,72 s (~2 fps), 0,6–1,5 MB. El
  último cuadro dura 40 ms = 1/25 s: el ajuste de 25 fps sí está puesto.
- Causa, leída en el código de asbplayer
  (`extension/src/services/animated-webp-capture.ts`): por cada cuadro
  dibuja la pestaña en un lienzo de «Anchura/Altura máxima de captura» y
  espera a comprimirlo a WebP antes de leer el siguiente. Con anchura 0 (sin
  límite, el valor por defecto) comprime 7,3 Mpx por cuadro (~0,45 s), y los
  cuadros intermedios se pierden. Guarda como máximo 90 cuadros por tarjeta.
- Los ajustes están en asbplayer: **Minado → Captura de imagen → «Anchura
  máxima de captura»** y **Streaming de Video → «Animated image FPS»**. Su API
  por WebSocket (`mine-subtitle`, `load-subtitles`, `seek-timestamp`,
  `get-subtitles`, `get-bound-media`, `get-mining-history`) no permite
  cambiarlos. LinguaMiner no puede fijarlos.
- A 420 px (el ancho de los GIF de la app, `media.clip_cmd`), un cuadro de
  *Génesis* pesa ~6 KB con la calidad de asbplayer (0,85). A 25 fps, una
  línea de 3 s pesa ~450 KB. Los GIF de sus otras tarjetas pesan 0,4–1,9 MB.

### 5. El tutorial

- Hoy: el botón **🍿 Netflix** de la biblioteca abre el episodio de asbplayer
  como sesión en la app (el modo de dos ventanas, `openNetflix()`).
  ⚙️ Ajustes tiene la sección «Netflix y otras webs (asbplayer)», con las dos
  direcciones, el tipo de nota, el estado de la conexión, un párrafo de
  instrucciones y un enlace a `docs/netflix.md` (en inglés, en GitHub).
- `/api/asbplayer/status` ya dice si asbplayer está conectado y qué
  subtítulos tiene cargados.

## Objetivos

- La línea de la palabra sigue en pantalla mientras su popup está abierto.
- Sobre Netflix, una barra de comprensión que baja al llevar el ratón arriba.
- Tarjetas de Netflix fluidas y del tamaño de las demás, sin configurar
  asbplayer a mano: un archivo de ajustes listo para importar, la guía y un
  aviso si las imágenes llegan grandes.
- Una guía de Netflix dentro de la app, en español, catalán e inglés, que se
  marca sola a medida que cada paso queda hecho.

## No objetivos

- Cambiar la barra/`comp-chip` del reproductor normal. Mismo cálculo, sin
  etiqueta de nivel nueva (se puede sumar después).
- Re-codificar o achicar en LinguaMiner las imágenes que manda asbplayer.
- Quitar las franjas negras de la imagen animada: asbplayer solo las recorta
  en capturas fijas.
- Subir la extensión a la Chrome Web Store.
- Cambiar los ajustes de asbplayer sin que la persona importe el archivo: ni
  su WebSocket ni otra vía pública lo permiten.
- El rediseño visual de la app: va después, como proyecto aparte, y también
  cubrirá la guía y la barra nuevas.
- Publicar la release: eso espera el OK del usuario.

## Anti-objetivos

- Que algo de LinguaMiner salga en la imagen de una tarjeta (la capa entera
  se esconde mientras asbplayer graba, `html.nf-rec`; la barra también).
- Que la barra tape o robe clics a los controles de Netflix o a la barra de
  asbplayer.
- Que la barra moleste mientras se mira: no se ve hasta que el ratón va
  arriba.
- Saltos de vídeo para arreglar la línea: en Netflix cada salto recarga el
  vídeo.

## Restricciones

- Sin DRM: nada de descargar ni descifrar Netflix.
- Sin código de asbplayer (AGPL) copiado en LinguaMiner (MIT).
- Sin dependencias nuevas de Python ni de JS.
- Todo texto visible en `static/i18n.js`, en es/ca/en.
- Lo que abre carpetas o toca el disco, solo desde este ordenador
  (`_is_local_client`), como el resto de lo sensible.
- La extensión sigue pidiendo solo `storage`.

## Enfoques (elegidos con el usuario el 2026-12-02)

| Parte | Elegido | Descartado y por qué |
|---|---|---|
| 1. Línea | Fijar la línea del popup en la app mientras está abierto | Volver el vídeo al final de la línea: en Netflix cada salto recarga el vídeo y se nota |
| 2. Barra | Dentro de la capa de la app (`?embed=netflix`), con los números de `updateComp`; la extensión avisa cuando el ratón llega arriba | Dibujarla desde `content.js`: duplicaría el cálculo y el estado de las palabras |
| 3/4. Imagen | Los ajustes de asbplayer en un archivo para importar, explicados en la guía, y un aviso de LinguaMiner si llega una imagen grande | Achicarla en LinguaMiner: hace falta una librería nueva y no arregla los fps (los cuadros no grabados no existen). Ajustarlos solos al conectar: asbplayer no lo permite |
| 5. Guía | El botón 🍿 Netflix abre una guía con pasos que se marcan solos | Un icono nuevo en la cabecera, o ampliar la sección de Ajustes |

## Diseño

### 1. La línea se queda con el popup abierto

- Un popup abierto desde una palabra **de la línea en pantalla**
  (`#overlay-ca`) fija esa línea. Mientras siga abierto, `CUR` no cambia por
  el tiempo del vídeo.
- Si al abrirse la línea ya se había ido (el hover llegó al final), vuelve:
  `CUR` pasa a la línea del popup y el popup se re-ancla a su palabra
  (`refindAnchor`).
- Al cerrarse el popup todo sigue como hoy. Si se reanuda, el listener de
  `play` suelta `CUR` cuando el tiempo está al final de la línea, y la
  auto-pausa no rebota.
- Los popups de la lista lateral (G), del lector y de otras líneas **no**
  fijan nada: la línea en pantalla sigue al vídeo.
- Vale igual en el reproductor normal: es el mismo código, y allí el hueco
  de 180 ms también existe.

### 2. La barra de comprensión sobre Netflix

Decidido por el usuario:

- **Cuándo se ve:** al llevar el ratón arriba, la barra baja deslizándose.
- **Escala de nivel:** 90 % o más, «Cómodo»; 75–89 %, «A tu nivel»; 60–74 %,
  «Exigente»; menos de 60 %, «Difícil».

```
      ┌────────────────────────────────────────────────────┐
      │ ███████████████▒░░░░  78 % · A tu nivel · 382 nuevas │
      └────────────────────────────────────────────────────┘
      verde = conocidas · amarillo = aprendiendo · rojo = nuevas
```

- **Contenido:** una barra apilada con la parte de conocidas, aprendiendo y
  nuevas; el % conocido; la etiqueta de nivel; y el número de palabras nuevas
  distintas. Son los mismos números que `updateComp()` (que se amplía para
  contar también «aprendiendo»), y se actualiza al cambiar el estado de una
  palabra.
- **Los cinco estados en tres tramos (mi decisión):** «conocida» en verde;
  «aprendiendo» y «seguimiento» juntas en amarillo; «nueva» en rojo;
  «ignorada» no cuenta, como hoy en `updateComp()`.
- **Dónde (mi decisión):** centrada arriba, debajo de la barra de asbplayer
  (que ocupa unos 50 px arriba al centro). No llega a los bordes, donde
  Netflix pone la flecha de volver y su menú.
- **Cómo baja (mi decisión):**
  - Con el puntero sobre Netflix, `content.js` ya sigue el ratón en la
    página. Cuando entra en la franja de arriba (unos 90 px), avisa a la app
    con un mensaje nuevo; al salir, avisa otra vez.
  - Visible, la barra cuenta como zona de la app (`EMBED_ZONES`), así que
    el puntero sobre ella es de la app.
  - Se esconde ~1 s después de que el puntero sale de la franja y de la
    barra.
- Sin sesión (esperando subtítulos) no hay barra. Con `nf-rec` no se ve.
- El texto tiene la explicación de qué cuenta (`title`), como el `comp-chip`.

### 3 y 4. La imagen: ajustes de asbplayer de fábrica, guía y aviso

El usuario quiere que esto venga de fábrica, porque mucha gente no va a
configurarlo a mano. asbplayer no deja que otro programa cambie sus ajustes,
pero **importa un archivo de ajustes parcial**: solo cambia las claves que
trae el archivo, y deja el resto como estaba. Lo dice el código de asbplayer:
`mergeImportedSettings` y `validateSettings` en
`common/settings/import-export/settings-import-export.ts`, y el esquema es
`.partial()`. El usuario aprobó este camino el 2026-12-02.

- **Archivo «Ajustes para asbplayer»:** un botón de la guía (y de la sección
  de Ajustes) descarga `linguaminer-asbplayer.json`, hecho para esta
  instalación:

  | Clave de asbplayer | Valor |
  |---|---|
  | `webSocketClientEnabled` | `true` |
  | `webSocketServerUrl` | `ws://127.0.0.1:<puerto>/ws` |
  | `ankiConnectUrl` | `http://127.0.0.1:<puerto>/ankiconnect` |
  | `noteType` | el que ya muestra Ajustes (`CatalaMiner` en instalaciones viejas) |
  | `sentenceField` · `wordField` · `definitionField` | `Frase` · `Paraula` · `Definicio` |
  | `audioField` · `imageField` · `sourceField` | `Audio` · `Imatge` · `Font` |
  | `streamingAutoSync` | `true` (cargar solos los subtítulos detectados) |
  | `streamingDisplaySubtitles` | `false` (la línea la pone LinguaMiner) |
  | `streamingRecordMedia` · `streamingTakeScreenshot` | `true` · `true` |
  | `streamingMediaFragmentFormat` | `"webp"` (Animated WebP) |
  | `streamingAnimatedImageFps` | `25` |
  | `maxImageWidth` · `maxImageHeight` | `420` · `0` |

  - El puerto es el que usa el servidor que contesta.
  - Todas las claves existen desde asbplayer 1.23.0, la versión que trajo
    las imágenes animadas. La guía pide 1.23 o más nueva; Chrome la actualiza
    sola.
  - El mismo patrón de descarga que ya usa la app (`Content-Disposition:
    attachment`, como `linguaminer-paraules.json`), que funciona en la
    ventana de escritorio (`ALLOW_DOWNLOADS`).
- **Importarlo:** en asbplayer, **Ajustes → Otros → «Importar Ajustes»** →
  el archivo. Después la guía marca «asbplayer conectado», porque el archivo
  trae la dirección del WebSocket.
- **A mano, para quien prefiera:** la guía conserva los mismos datos con
  botones de copiar, plegados bajo «Configurarlo a mano». Los nombres van
  como en la interfaz de asbplayer:
  - **Minado → Captura de imagen → Anchura máxima de captura = 420** (la
    altura en 0);
  - **Streaming de Video → Formato de captura = Animated WebP**,
    **Animated image FPS = 25**.
- **Aviso:**
  - Cuando llega a LinguaMiner una imagen de asbplayer de más de 800 px de
    ancho, sale un aviso. Dice cuánto mide la imagen y qué poner en asbplayer
    y dónde.
  - Las imágenes llegan por la captura de Q/Shift+Q (`_asb_capture`) o por
    una nota que pasa por `/ankiconnect`. LinguaMiner lee el ancho de la
    cabecera del archivo, sin librerías: WebP (VP8X/VP8/VP8L) y JPEG.
  - El aviso sale como mucho una vez por ejecución de la app, aunque lleguen
    más imágenes grandes.
  - Sobre Netflix va como aviso de la capa, al volver la captura.
  - El último ancho visto queda en memoria para la guía.
- La tarjeta se crea igual, sin esperar al aviso ni depender de él.
- Si la imagen no viene de una captura de la capa (una nota hecha con el
  diálogo de asbplayer), el aviso sale en la ventana de LinguaMiner y en la
  guía.
- **Mazo de las notas de asbplayer (mi decisión):** una nota LinguaMiner que
  pasa por `/ankiconnect` va al mazo del idioma de estudio (`_deck_for`), como
  las tarjetas que hace LinguaMiner. Así el archivo no fija un mazo en
  asbplayer, y las tarjetas hechas con su diálogo no caen en otro mazo.

### 5. La guía de Netflix

Decidido por el usuario: **el botón 🍿 Netflix de la biblioteca la abre.**

```
🍿 Netflix: cómo empezar
 ✓ 1. Instala asbplayer (1.23 o más nueva)                  [Chrome Web Store]
 ✓ 2. Ajustes de asbplayer: [Descargar «Ajustes para asbplayer»]
      asbplayer → Ajustes → Otros → «Importar Ajustes» → ese archivo
      ▸ Configurarlo a mano (direcciones con [Copiar], campos, 420 px, 25 fps)
 ○ 3. Extensión de LinguaMiner    [Abrir la carpeta] [Copiar chrome://extensions]
 ○ 4. Idioma de estudio = el del episodio (ahora: Deutsch)
 ○ 5. Episodio con subtítulos; si no sale la línea, ⌃ Control+Shift+F en asbplayer
   6. Cómo minar: ratón sobre la palabra · Q · Shift+Q · barra arriba
 ─ Sin la extensión: [Abrir aquí el episodio de asbplayer]   Guía completa ↗
```

- **Pasos y qué los marca solos:**

  | Paso | Cuándo se marca ✓ |
  |---|---|
  | asbplayer instalado | Conectado por WebSocket (`/api/asbplayer/status`) |
  | Ajustes de asbplayer | Conectado, y ha llegado una nota por `/ankiconnect` desde que se abrió la app |
  | Imagen | Aviso ⚠ si el último ancho visto pasa de 800 px |
  | Extensión | La capa abrió una sesión (`site: "netflix"` en `/api/asbplayer/open`) desde que se abrió la app |
  | Idioma | Sin ✓; muestra el idioma de estudio actual |
  | Subtítulos | asbplayer tiene subtítulos cargados en un vídeo |
  | Cómo minar | Texto, sin ✓ |

- **El atajo de subtítulos de asbplayer** es `MacCtrl+Shift+F`: en Mac,
  **⌃ Control+Shift+F**, no Cmd; en Windows y Linux, **Ctrl+Shift+F**. La guía
  y los avisos muestran el del sistema de quien la lee.
- **Solo en la ventana de LinguaMiner** (el usuario la pidió «dentro del menú de
  LinguaMiner»). Sobre Netflix no hay guía. Los avisos de la capa
  («Conecta asbplayer…», «Esperando los subtítulos…») suman una línea: la
  guía está en LinguaMiner → 🍿 Netflix.

- **Datos y botones:** las direcciones y el tipo de nota salen de lo que ya
  usa Ajustes (puerto real, tipo de nota real). La tabla de campos es la de
  `docs/netflix.md`. Cada dato a pegar tiene su botón de copiar.
- **[Abrir la carpeta]:** abre en Finder o en el Explorador la carpeta
  `extension` de la instalación de LinguaMiner. Es un endpoint nuevo, solo
  local, que no recibe rutas del cliente. Chrome no deja abrir
  `chrome://extensions` desde una página, así que esa dirección va con botón
  de copiar.
- **Estado en vivo:** mientras la guía está abierta pide el estado cada
  ~2 s. Un endpoint nuevo junta lo de la tabla y lo que ya da
  `/api/asbplayer/status`.
- **Primera vez y después:** el botón 🍿 abre la guía siempre. El modo de dos
  ventanas (`openNetflix()`) pasa a ser un botón dentro de la guía, con el
  mismo aviso de hoy si asbplayer no está conectado.
- **Ajustes:** la sección «Netflix y otras webs (asbplayer)» se queda con las
  direcciones y el estado. El párrafo de instrucciones se cambia por un
  botón «Abrir la guía de Netflix», para no tener dos instrucciones que se
  desactualicen.
- `docs/netflix.md` se actualiza: lo de 420 px y 25 fps, la barra y la línea
  con el popup.

## Lo que queda para quien construye

- El marcado y el estilo de la guía y de la barra, siguiendo los paneles y
  colores de la app (`--green`, ámbar y rojo de las palabras).
- Los nombres de endpoints, mensajes y claves i18n.
- La duración exacta de las animaciones y de la franja de arriba, dentro de
  lo dicho.
- Cómo se distingue en el servidor que una apertura viene de la capa de
  Netflix (por ejemplo, un campo en `/api/asbplayer/open`).

## Cómo se comprueba

- **pytest:**
  - el archivo «Ajustes para asbplayer»: las claves y valores de la tabla, el
    puerto real y el tipo de nota real;
  - una nota LinguaMiner que pasa por `/ankiconnect` va al mazo del idioma;
  - el ancho de WebP (VP8X, VP8, VP8L) y JPEG, también con archivos rotos;
  - el aviso de imagen grande en la captura y en `/ankiconnect`, una sola
    vez por ejecución;
  - el endpoint de estado de la guía;
  - abrir la carpeta: solo local, con el comando falseado en las pruebas.
- **Arnés:**
  - La línea se queda con el popup abierto, también si el popup se abre
    justo al final de la línea; lo de la lista lateral no la fija.
  - La barra baja al llevar el ratón arriba, se esconde sola y no sale
    durante la grabación.
  - La guía se marca sola con el falso asbplayer.
  - `scripts/netflix_harness/README.md` suma estos puntos.
- **Netflix real, con el usuario:**
  - el archivo se importa en su asbplayer sin error y deja los ajustes de la
    tabla;
  - la línea se queda;
  - la barra baja y no choca con asbplayer;
  - con 420 px, los cuadros de la tarjeta nueva se miden con `webpinfo` (se
    espera ~25 fps en líneas de hasta 3,6 s);
  - alguien que no es el usuario sigue la guía de cero.
