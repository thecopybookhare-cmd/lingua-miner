# Rediseño «Nativa»: LinguaMiner con aspecto de app del Mac

**Fecha:** 2026-12-08. **Estado:** aprobado («Sí, apruébalo y pasa al plan»). El usuario eligió la
dirección «Nativa» y aprobó la barra lateral («por ahora está bien, démosle»).
Después pidió que Netflix y Anki se puedan configurar sin saber de extensiones
ni de GitHub, los tutoriales dentro de la app y publicar la extensión en la
Chrome Web Store (tarea aparte).

## Por qué

LinguaMiner se ve como una app hecha por IA. En `static/style.css` hay violeta
#8b7cf8 sobre azul marino, dos brillos radiales de fondo, Sora en peso 800,
13 píldoras de 999 px, 21 sombras, una fila de cifras en cajas de colores y
emojis como iconos (🍿, ⚙, ⚠, ★, 🎬). Además, varias funciones están
escondidas: las estadísticas detrás de un icono, el nivel dentro de
Configuración, Netflix detrás de un botón 🍿 y el tutorial solo en GitHub.

El 7-dic se propusieron tres direcciones en maquetas de la misma pantalla
(Sala, Diccionario y Nativa). El 8-dic el usuario eligió Nativa: claro u
oscuro según el sistema, «porque también es más barato de mantener y se adapta
a la estética Mac». Pidió además:

- que las palabras que no se conocen sigan subrayadas en rojo;
- el morado de siempre (#8B7CF8) como acento;
- los subrayados de Sala: amarillo para «aprendiendo», verde para la
  recomendada (i+1) y azul para i+2;
- un menú lateral tipo Mac que explique el paso de Netflix a la app, las
  estadísticas, medir el nivel y los tutoriales.

La barra lateral aprobada: Biblioteca, Netflix, Estadísticas, Tu nivel,
Tutoriales y Ajustes.

Al hablar de los tutoriales marcó la prioridad: «la parte más importante yo
creo que es la de Netflix, dejarla bien explicada porque esa es un poco más
compleja, lo de conectarlo con Anki también, que todo sea como un botón o que
sea como lo más intuitivo posible. Para alguien que no conoce de este tema de
GitHub ni de conectarse, extensiones». Los tutoriales van dentro de la app en
los idiomas que más se usan («quizá el español, el inglés y quizá alguno más»)
y, «en el peor de los casos», en GitHub. Además decidió publicar la extensión
en la Chrome Web Store, como tarea aparte en otra rama.

## Cambios del 20-dic (mandan sobre lo de abajo)

Con la 1.44.1 instalada, el usuario la comparó con las maquetas y pidió que se
parecieran. Donde este documento diga otra cosa, vale esto:

- **Lector y Palabras** tienen su entrada en la barra lateral, con Netflix y
  Biblioteca. La decisión 5 queda anulada.
- **La app se llama LinguaMiner** arriba de la barra y en el menú del Mac.
- **La ventana de la palabra** no lleva X. El altavoz va junto a la palabra;
  luego, qué forma es, la frase traducida, las acepciones numeradas, «Crear
  tarjeta» y «Editar antes» con su tecla, y los cuatro estados. La traducción
  se corrige en «Editar antes».
- **Estadísticas** lleva las cifras con su cambio de la semana, tres periodos,
  la línea de palabras conocidas y las tarjetas por día con su media, su mejor
  día y, al pulsar una barra, las de ese día.
- **Netflix** dice qué está listo, abre Chrome y enseña tus episodios. La guía
  de siempre queda plegada.
- **Tutoriales** son ocho capítulos que se despliegan y los atajos de teclado.
- **Sin hacer:** la hoja guiada «Conectar Anki» (hoy lo explica el primer
  capítulo) y las imágenes de los capítulos.

## Objetivos

- La app sigue el modo claro u oscuro del sistema, en vivo y sin ajuste propio.
- Un solo juego de colores, cada uno con su valor en claro y en oscuro. No
  quedan colores sueltos en el CSS ni en el JS.
- Fuente del sistema (San Francisco en Mac, Segoe UI en Windows). Sora se va.
- El morado sale solo en lo que se pulsa, en los iconos de la barra lateral,
  en la línea que suena, en el foco y en los gráficos.
- En el texto (subtítulos, transcripción y lector), el color solo indica el
  estado de la palabra.
- Una barra lateral con seis destinos. Cada función de hoy tiene sitio en ella
  (tabla «De dónde a dónde»).
- Lo que va encima del vídeo (la línea, la ventana de la palabra, los avisos y
  la barra de comprensión) es siempre oscuro, en la app y sobre Netflix.
- Todo pasa contraste en los dos modos: 4,5:1 el texto; 3:1 los subrayados,
  los bordes de los controles y los iconos.
- Alguien que no sabe de extensiones ni de GitHub conecta Anki y deja Netflix
  listo siguiendo la app: un paso a la vez, un botón por paso y cada paso se
  marca solo.
- Los tutoriales están dentro de la app, en español, inglés y catalán.

## No objetivos

- Funciones nuevas, salvo las de la configuración guiada: abrir en Chrome unas
  direcciones fijas, abrir Anki y saber si Chrome y Anki están instalados.
- Publicar la extensión en la Chrome Web Store. Es otra tarea, en la rama
  `feat/chrome-web-store`; este diseño solo usa la dirección de su ficha
  cuando exista.
- Un idioma de interfaz más, aparte de los tres de hoy.
- Una lista global de palabras («Palabras» en la barra) y «Deshacer» después
  de crear una tarjeta. Quedan fuera.
- Cambiar las tarjetas de Anki (tipo de nota, campos y plantillas).
- Cambiar cómo se comporta la capa de Netflix de la v1.44.0. Solo cambia su
  aspecto.
- La página de opciones de la extensión y el icono de la app.
- Traducir `docs/tutorial.md`.

## Anti-objetivos

Sería un fracaso, aunque funcione, si:

- vuelve a parecer un panel genérico: cajas de colores con cifras, degradados,
  brillos, píldoras, emojis como iconos, etiquetas en mayúsculas espaciadas o
  textos unidos con «·»;
- hay morado por todas partes;
- dentro del texto, un color de estado significa otra cosa;
- algo que hoy funciona en Netflix deja de funcionar, o la capa tapa la línea;
- una función de hoy se queda sin sitio.

## Restricciones

- El mismo HTML, CSS y JS, sin framework ni paso de compilación. Sin
  dependencias nuevas y sin descargas: los iconos que faltan se dibujan en el
  repo.
- Un solo `style.css` para la app y para la capa de Netflix, que es la app en
  un iframe con `?embed=netflix` (`extension/overlay.js`).
- `light-dark()` necesita Chrome 123+, Safari 17.5+ o Firefox 120+. Donde no
  exista, la app se ve entera en oscuro (bloque `@supports`).
- En el Mac, pywebview declara `NSRequiresAquaSystemAppearance = NO`, así que
  WKWebView sigue el modo del sistema.
- Textos en español, catalán e inglés. `tests/test_i18n.py` exige las mismas
  claves en los tres y nada sin traducir en el HTML.
- Nada de DRM: la app no descarga ni descifra Netflix.
- Lo que abre la configuración guiada (Chrome con una dirección, Anki) solo
  funciona desde la propia máquina, nunca desde «Compartir con amigos», y solo
  con direcciones de una lista fija: Netflix, la ficha de asbplayer, la ficha
  de LinguaMiner y `chrome://extensions`.
- El código, los commits y los PR no llevan el nombre del usuario.
- Merges y releases, solo con su OK.
- Las 621 pruebas de hoy siguen en verde (base 3e0b74d).

## Enfoques

**Cómo se ve.** El 7-dic hubo tres direcciones en maquetas: «Sala» (penumbra,
botones blancos y Atkinson Hyperlegible), «Diccionario» (blanca, con Literata
y Source Sans 3) y «Nativa» (app del Mac). El usuario eligió Nativa, con el
morado de LinguaMiner y los subrayados de Sala.

**Cómo se construye (decisión mía).**

1. **Vestir de nuevo la app que ya existe, en cuatro PR (elegido).** Tokens de
   color con `light-dark()` en `style.css` y el mismo HTML, con una barra
   lateral y páginas en lugar de ventanas modales. Es el camino barato: una
   hoja de estilos sirve a la app y a Netflix, no añade dependencias y cada PR
   se puede publicar por separado.
2. **Una app nativa en SwiftUI que envuelva las vistas web.** Descartada:
   habría dos interfaces que mantener, la capa de Netflix tiene que seguir
   siendo web y Windows y Linux se quedarían fuera.
3. **Rehacer el frontal con un framework (React o Svelte).** Descartada: añade
   un paso de compilación y dependencias a un proyecto que no los tiene, y
   nada del rediseño lo necesita.

## Diseño

### 1. Colores

Un bloque de tokens al principio de `style.css`, cada uno con
`light-dark(claro, oscuro)`. Los nombres son una propuesta; los valores no.

| Token | Claro | Oscuro | Para qué |
|---|---|---|---|
| `--bg` | #FFFFFF | #1E1E1E | fondo de la página |
| `--side` | #F5F5F7 | #262628 | barra lateral |
| `--sel` | #E3E3E8 | #3A3A3C | fila elegida de la barra |
| `--surf` | #FBFBFD | #232325 | listas agrupadas y transcripción |
| `--well` | #E9E9EE | #1C1C1E | fondo del selector segmentado |
| `--track` | #E3E3E8 | #3A3A3C | pista de barras y medidores |
| `--tile` | #F0F0F4 | #2C2C2E | celdas de la escala de nivel |
| `--ink` | #1D1D1F | #F5F5F7 | texto |
| `--dim` | #6E6E73 | #98989D | texto secundario |
| `--line` | #D2D2D7 | #38383A | separadores |
| `--btn-line` | #8E8E93 | #8E8E93 | borde de los botones |
| `--acc` | #6C5CE7 | #8B7CF8 | iconos, enlaces, foco, línea activa y gráficos |
| `--acc-fill` | #6C5CE7 | #6C5CE7 | botón principal, con texto blanco |
| `--acc-soft` | rgba(108,92,231,.10) | rgba(139,124,248,.17) | fondo de la línea que suena |
| `--ok` | #248A3D | #7BC67E | comprobaciones y «Anki conectado» |
| `--err` | #C5221F | #FF6B5E | errores |
| `--pop` | #F6F6F8 | #2C2C2E | ventanas flotantes, diálogos y avisos |
| `--pop-line` | #D2D2D7 | #48484A | su borde |
| `--w-new` | #E0564D | #E0564D | palabra nueva |
| `--w-learn` | #B07D00 | #F2C230 | aprendiendo: la raya |
| `--w-learn-bg` | #FFF1B8 | rgba(242,194,48,.22) | aprendiendo: el marcador |
| `--w-rec` | #248A3D | #7BC67E | recomendada (i+1): la raya |
| `--w-rec-bg` | #DCF2E1 | rgba(123,198,126,.22) | recomendada: el marcador |
| `--w-rec2` | #2F6FD6 | #8FB4FF | también buena (i+2): la raya |
| `--w-rec2-bg` | #E1ECFF | rgba(143,180,255,.22) | también buena: el marcador |
| `--on-video` | #FFFFFF | #FFFFFF | texto de la línea y controles sobre el vídeo |
| `--video-shade` | rgba(0,0,0,.6) | rgba(0,0,0,.6) | fondo de la línea sobre el vídeo |

Fuera del bloque de tokens no queda ningún color escrito: ni hexadecimal, ni
`rgb()`/`rgba()`, ni `hsl()`. Se permiten `transparent`, `currentColor` e
`inherit`.

- El morado va en dos tonos porque el texto blanco sobre #8B7CF8 da 3,31:1.
  En claro y en los botones rellenos se usa #6C5CE7 (4,86:1); en oscuro, el
  #8B7CF8 de siempre.
- El rojo es el de hoy (#E0564D) en los dos modos: pasa sobre blanco, sobre
  oscuro y sobre la línea del vídeo.
- En oscuro, los colores de Sala son los mismos. En claro van más oscuros,
  porque los de Sala dan 1,7–2,1:1 sobre blanco.
- Encima del vídeo, los elementos fijan `color-scheme: dark` y toman los
  valores oscuros aunque el Mac esté en claro.

Contrastes medidos (WCAG):

| Par | Claro | Oscuro | Mínimo |
|---|---|---|---|
| texto sobre fondo | 16,8 | 15,3 | 4,5 |
| secundario sobre fondo | 5,07 | 5,81 | 4,5 |
| secundario sobre barra lateral | 4,66 | 5,26 | 4,5 |
| acento sobre fondo | 4,86 | 5,03 | 4,5 |
| acento sobre barra lateral | 4,46 | 4,56 | 3 (solo iconos) |
| acento sobre pista de medidor | 3,80 | 3,42 | 3 |
| blanco sobre botón principal | 4,86 | 4,86 | 4,5 |
| borde de botón sobre fondo | 3,26 | 5,11 | 3 |
| nueva (rojo) sobre fondo | 3,74 | 4,45 | 3 |
| aprendiendo sobre fondo y sobre su marcador | 3,63 y 3,21 | 9,95 | 3 |
| i+1 (verde) sobre fondo | 4,40 | 8,11 | 3 |
| i+1 (verde) sobre su marcador | 3,73 | 5,14 | 3 |
| i+2 (azul) sobre fondo | 4,81 | 8,05 | 3 |
| i+2 (azul) sobre su marcador | 4,04 | 5,10 | 3 |
| texto sobre los marcadores verde y azul | 14,3 y 14,1 | 9,7 | 4,5 |
| error sobre fondo | 5,80 | 5,97 | 4,5 |
| sobre `--pop` oscuro: texto, secundario, rojo y acento | 12,8; 4,85; 3,72; 4,21 | | 4,5 / 3 |

Reglas que salen de la tabla:

- Sobre la fila elegida (`--sel`), el texto va en `--ink`: `--dim` da 3,97 en
  claro y 3,95 en oscuro.
- El acento como texto, solo sobre `--bg` o `--surf`. Sobre la barra lateral,
  solo iconos.

### 2. Estados de palabra

Las mismas reglas en la línea del vídeo, la transcripción y el lector.

| Estado | Cómo se ve | Tecla |
|---|---|---|
| Nueva | subrayado rojo fino (grosor 0,08em, separado 0,24em) | 1 |
| Aprendiendo | marcador amarillo claro con una raya amarilla debajo | 2 |
| Conocida | sin marca | 3 |
| Ignorada | texto atenuado (opacidad 0,45) | 4 |
| Seguimiento | subrayado punteado morado (`--acc`) | 5 |
| Recomendada (i+1) | marcador verde claro con subrayado verde grueso (0,17em) | R salta a la siguiente |
| También buena (i+2) | marcador azul claro con subrayado azul a rayas | — |
| La de la ventana abierta | recuadro de 1 px del color del texto | — |

- Cada estado tiene también una forma propia (fino, marcador, grueso, a rayas,
  punteado), así que no depende solo del color.
- La recomendada (verde) y la i+2 (azul) conservan un marcador de fondo claro,
  como el de la que se está aprendiendo (amarilla), y llevan además su
  subrayado. Lo que desaparece es el relleno fuerte en negrita de antes
  (`#overlay-ca .t.rec-w1` y `.rec-w2`): un marcador suave lo sustituye.
- Seguimiento deja su morado propio (#b678f0) y usa el acento.

### 3. Letra, forma, sombras y movimiento

- **Letra:** `system-ui, -apple-system, "SF Pro Text", "Segoe UI", sans-serif`.
  - Texto: 15 px. Secundario: 13 px.
  - Grupos de la barra lateral: 12 px seminegrita, en minúscula normal.
  - Barra de título: 15 px seminegrita. Título de página: 24 px negrita.
  - Cifras grandes: 28 px negrita. Cifras de tablas, tiempos y medidores con
    números tabulares.
  - La línea del vídeo mantiene su tamaño configurable (Ajustes → Subtítulos).
- **Esquinas:** 6 px en botones, campos y selector segmentado; 10 px en listas
  agrupadas, paneles y el vídeo; 12 px en la ventana de la palabra, los
  diálogos y los avisos. Se acaban las píldoras de 999 px; barras y medidores
  con 2 px.
- **Sombras**, solo en lo que flota (ventana de la palabra, diálogos, menús y
  avisos): `0 8px 24px` negro al 18 % en claro y al 50 % en oscuro, siempre con
  borde de 1 px `--pop-line`. Las listas y los paneles van sin sombra.
- **Fondo liso:** se van los dos `radial-gradient` de `body::before` y el
  `backdrop-filter` de la cabecera.
- **Movimiento:** la ventana de la palabra y los diálogos entran en 150 ms
  (opacidad y 4 px) y salen en 100 ms; la barra lateral se pliega en 200 ms.
  Con `prefers-reduced-motion: reduce`, sin desplazamiento.
- **Foco:** anillo de 2 px en `--acc`, separado 2 px, en todo lo que se puede
  pulsar.
- **Botones:** el principal va relleno (`--acc-fill`, texto blanco) y hay uno
  por vista como mucho. El secundario lleva borde `--btn-line` y texto
  `--ink`. Las acciones de fila van sin relleno. Zona de clic de 28 px de alto
  como mínimo.
- **Atajos:** se muestran como una tecla (borde de 1 px, esquina de 4 px y
  12 px de letra). La tecla que se ve sale del `keymap` del usuario, no va
  fija: Q es solo el valor por defecto de `keymap.mine`.

### 4. Iconos

- Se queda el sprite de `index.html` (estilo Lucide: 24×24, trazo 2, sin
  relleno).
- Los que faltan se dibujan con la misma rejilla y el mismo trazo: barra
  lateral, televisor (Netflix), medidor (Tu nivel), libro abierto
  (Tutoriales), reproducir y pausa, anterior y siguiente, repetir, más (…),
  comprobado y aviso.
- En la barra lateral, a 18 px y en `--acc`.
- Se van los emojis de `index.html`, `i18n.js` y `app.js` (🍿, ⚙, ⚠, ✓, ★,
  🎬). Donde hacía falta una marca, va un icono o una palabra.
- El sprite copia trazos de Lucide y Feather sin su aviso de licencia (ISC y
  MIT). El primer PR añade ese aviso.

### 5. La ventana y la barra lateral

```
┌───────────────┬──────────────────────────────────────────────────────┐
│ ▣ Biblioteca  │ ◧  ‹ Biblioteca   Català, ejemplo    Entiendes el 62 %│
│ ▣ Netflix     ├──────────────────────────────────────────────────────┤
│               │                                                      │
│ Tu progreso   │              contenido de la página                  │
│ ▣ Estadísticas│                                                      │
│ ▣ Tu nivel    │                                                      │
│               │                                                      │
│ ▣ Tutoriales  │                                                      │
│ ▣ Ajustes     │                                                      │
│ ● Anki conectado                                                     │
└───────────────┴──────────────────────────────────────────────────────┘
```

- Arriba queda la barra de título nativa de la ventana (pywebview). Nada imita
  los semáforos del Mac.
- **Barra lateral:**
  - 200 px de ancho, fondo `--side` y borde derecho `--line`.
  - Es un `<nav>` con enlaces (`<a href="#biblioteca">`…) y `aria-current="page"`
    en el elegido.
  - Filas de 32 px, icono de 18 px y texto de 14 px.
  - Grupo «Tu progreso» con Estadísticas y Tu nivel.
  - Abajo van Tutoriales, Ajustes y el estado de Anki: punto verde y «Anki
    conectado», o punto rojo y «Anki no responde». En rojo, el clic abre
    «Conectar Anki»; en verde, Ajustes → Anki. El diálogo del puerto
    (`#port-dlg`) se abre desde «Conectar Anki».
- **Barra de título de cada página** (48 px, borde inferior `--line`):
  - el botón de la barra lateral;
  - las migas cuando hay un vídeo o un libro abierto («‹ Biblioteca»);
  - el título;
  - a la derecha, lo propio de la página.
- **Rutas:** `#biblioteca`, `#netflix`, `#estadisticas`, `#nivel`, `#tutoriales`
  y `#ajustes`.
  - Atrás y adelante funcionan, y al recargar se vuelve a la misma página.
  - Sin ruta, se abre Biblioteca.
  - El reproductor y el lector cuelgan de Biblioteca y no tienen ruta propia,
    como hoy. Abrir un vídeo o un libro añade una entrada al historial, así que
    Atrás vuelve a la lista.
- **La sesión abierta se conserva:** al ir a otra página, el vídeo se pausa;
  al volver a Biblioteca, se vuelve al vídeo, y «‹ Biblioteca» lleva a la
  lista. Es lo que pasa hoy al cerrar una ventana modal. Los atajos del
  reproductor solo actúan con el reproductor a la vista.
- **Esc** cierra los diálogos y la ventana de la palabra. Las páginas no se
  cierran con Esc.
- **Mostrar y ocultar:** con ⌃⌘S (Ctrl+Mayús+S fuera del Mac) o con el botón.
  Se recuerda en `localStorage`.
- **Ventanas estrechas:**
  - Con menos de 1100 px, la barra se oculta sola al abrir un vídeo o un
    libro, y el botón la devuelve.
  - Con menos de 760 px (el móvil, con «Compartir con amigos»), la barra es un
    panel que se abre encima con el botón y se cierra al elegir. En el
    reproductor, la transcripción pasa debajo del vídeo.
- Dentro de Netflix (`html.embed`) no hay barra lateral ni barra de título.

### 6. De dónde a dónde

| Hoy | En Nativa |
|---|---|
| `header` con `#brand` | se va; el nombre queda en el título de la ventana |
| `#stats-btn` → `#stats-view` (modal) | página Estadísticas |
| `#settings-btn` → `#settings-view` (modal) | página Ajustes |
| `#anki-badge` | estado al pie de la barra lateral; en rojo, abre «Conectar Anki» |
| `#comp-chip` | medidor de comprensión en la barra de título del reproductor |
| `#rec-chip` | botón «12 frases i+1» en la barra de título del reproductor (tecla R) |
| `#nf-btn` («🍿 Netflix») → `#nf-guide-view` | página Netflix; la guía pasa a ser «Configura Netflix» |
| Configuración → «Netflix y otras webs (asbplayer)» | página Netflix, sección «asbplayer» |
| Configuración → «Vocabulario que ya sabes» y `#level-dlg` | página Tu nivel |
| Estadísticas → «Palabras por estado» (anillo) | barra de conocidas y aprendiendo en Tu nivel |
| Cajas de colores (conocidas, aprendiendo, tarjetas, racha y retención) | tres cifras en Estadísticas (tarjetas, días seguidos y retención); conocidas y aprendiendo, en Tu nivel |
| `#help-view` (lista de atajos) | Tutoriales → «Atajos de teclado» |
| Configuración → «Atajos de teclado» (cambiarlos) | se queda en Ajustes |
| `#degraded` | aviso arriba de la página, con su botón |
| `#onboarding` y `#sample-cta` | Biblioteca, la primera vez, con «Conectar Anki»; el ejemplo, también en Tutoriales |
| `#conj-view`, `#level-dlg` y `#port-dlg` | diálogos con el estilo nuevo |

Los `id` de los que depende `app.js` se mantienen donde se pueda, aunque cambie
el contenedor.

### 7. Las páginas

**Biblioteca**

```
Biblioteca                                    [ Buscar en los subtítulos ]
[Abrir vídeo…] [Abrir libro…] [ Enlace de YouTube o .mp4…  ] [Importar] [Ver online]

┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│ miniatura│ │ miniatura│ │ miniatura│ │ miniatura│
└──────────┘ └──────────┘ └──────────┘ └──────────┘
Título        Título        Título        Título
línea secundaria
```

- Arriba, una fila de acciones; el botón «🍿 Netflix» desaparece.
- Vídeos y libros en rejilla:
  - miniatura con esquina de 10 px;
  - título de 14 px y una línea secundaria de 13 px;
  - sin sombras.
- Con la biblioteca vacía:
  - «Probar con un ejemplo» es la única acción destacada;
  - «Primeros pasos» (`#onboarding`) va como lista agrupada, con sus botones;
  - «Dónde encontrar contenido», debajo.

**Netflix**

La página tiene dos caras. Si falta algo, «Configura Netflix», un paso a la vez
(más abajo). Si todo está listo, esto:

```
Netflix
Listo para ver Netflix
Ves el episodio en Chrome y LinguaMiner pone encima la línea, la ventana
de la palabra y lo que entiendes.
┌──────────────────────────────────────────────────────────────────┐
│ ✓ Extensión de LinguaMiner     Cargada en Chrome                  │
│ ✓ asbplayer                    Conectado; graba audio e imagen    │
│ ✓ Idioma de los episodios      Catalán                  [Cambiar] │
└──────────────────────────────────────────────────────────────────┘
[Abrir Netflix en Chrome]   [Ver la guía]

Cómo funciona
1  Abre un episodio, con subtítulos en catalán
2  Pasa por una palabra: el vídeo se pausa y ves qué significa
3  Pulsa Q: la tarjeta va a Anki con audio e imagen

Lo de Netflix cuenta aquí: las palabras que marcas en Netflix son las
mismas que en tus vídeos. Suben Tu nivel y salen en Estadísticas.

asbplayer                              (lo de hoy en Configuración)
```

- Las comprobaciones salen de `/api/netflix/guide`, lo mismo que usa la guía
  de hoy, y se actualizan solas.
- «Cambiar» abre Ajustes en «Idioma».
- «Ver la guía» vuelve a abrir los pasos de «Configura Netflix».

**Configura Netflix** (sustituye a `#nf-guide-view`)

```
Configura Netflix                                        2 de 5 listos
✓ Chrome                                                     instalado
✓ asbplayer                                                  conectado
● Los ajustes de asbplayer
    Descarga este archivo y ábrelo desde asbplayer.
    [Descargar los ajustes]
    [captura: asbplayer › Ajustes › Otros › Importar ajustes]
○ La extensión de LinguaMiner
○ Prueba con un episodio
```

- Un paso a la vez: los hechos se pliegan en una línea con su marca; el actual
  se abre con su botón y una captura de dónde hacer clic; los siguientes
  esperan. Cada paso se marca solo.
- Los textos `nfg.*` se reescriben para alguien que no sabe de extensiones:
  frases cortas, una acción por frase y los menús con su nombre exacto.
- Los pasos:
  1. **Chrome.** Si no está, [Descargar Chrome]. En Mac se sabe si está
     mirando si existe la app; en Windows y Linux, el paso se marca cuando
     llega la extensión.
  2. **asbplayer.** [Abrir asbplayer en Chrome] abre su ficha de la Chrome Web
     Store en Chrome, y ahí se pulsa «Añadir a Chrome». Se marca cuando
     asbplayer se conecta (`/api/asbplayer/status`).
  3. **Los ajustes de asbplayer.** [Descargar los ajustes], el archivo de hoy,
     y la captura de dónde importarlo. Se marca como hoy.
  4. **La extensión de LinguaMiner.**
     - Si ya existe la ficha en la tienda: [Añadir a Chrome], que abre la
       ficha en Chrome.
     - Mientras no exista: [Abrir las extensiones de Chrome]; «Activa Modo de
       desarrollador»; «Pulsa Cargar descomprimida» y [Copiar la carpeta]. Una
       captura por paso.
     - Se marca cuando la extensión avisa a la app.
  5. **Prueba con un episodio.** [Abrir Netflix en Chrome] y «elige subtítulos
     en catalán» (el idioma que estudias, con [Cambiar]).
- **Abrir en Chrome (nuevo):**
  - un endpoint local que abre en Chrome una dirección de la lista fija (en
    Mac, `open -a "Google Chrome"`; el equivalente en Windows y Linux);
  - si Chrome no está, un aviso lo dice y deja la dirección para copiar;
  - la dirección de la ficha de LinguaMiner vive en un solo sitio; la pone la
    tarea de la Chrome Web Store (rama `feat/chrome-web-store`);
  - en las pruebas, el comando va falseado, como «abrir la carpeta» de la
    extensión.

**Estadísticas**

```
Estadísticas
128           6                87 %
tarjetas      días seguidos    retención en Anki

Palabras conocidas               [área en --acc]
Tarjetas por día                 [barras en --acc]
Repasos en Anki     Hoy 14     Próximos 7 días 62     Próximos 30 días 140
```

- Los mismos datos de hoy (`/api/stats`): cifras grandes sin cajas de color.
- Sin Anki abierto, en lugar de la sección: «Abre Anki para ver la retención y
  los repasos».
- Los títulos de esta página pasan por `t()`. Hoy `openStats` los tiene fijos
  en español.
- Cada gráfico lleva un `aria-label` que dice lo que muestra.

**Tu nivel**

```
Tu nivel
Conoces 2.340 palabras de catalán
Y estás aprendiendo 312. Cuentan las de tus vídeos, tus libros y Netflix.
[▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▭▭▭]      ■ Conocidas   ■ Aprendiendo

Cuánto entiendes de un vídeo
[Difícil: menos del 60 %] [Exigente: 60–74 %] [A tu nivel: 75–89 %] [Cómodo: 90 % o más]

Carga lo que ya sabes
┌──────────────────────────────────────────────────────────────────────┐
│ Desde tu mazo de Anki  Las tarjetas maduras pasan a conocidas [Importar…] │
│ Por frecuencia         Las más frecuentes, hasta donde elijas  [Elegir…]   │
│ Desde otra app         Listas de Migaku, jpdb o LingQ          [Importar…] │
└──────────────────────────────────────────────────────────────────────┘
```

- Conocidas en `--acc` y aprendiendo en `--w-learn`.
- La escala usa las etiquetas que ya existen (`lvl.*`) y los cortes de
  `app.js` (60, 75 y 90).
- Las tres filas son los controles de «Vocabulario que ya sabes» y de
  `#level-dlg`, con el mismo comportamiento de hoy.

**Tutoriales**

```
Tutoriales
┌──────────────────────────────────────────────────────────┐
│ Haz tu primera tarjeta en un minuto                       │
│ Un vídeo de 15 segundos en catalán, con los subtítulos    │
│ hechos.                                [Probar el ejemplo]│
└──────────────────────────────────────────────────────────┘
La guía, paso a paso
  Conecta Anki               Para que las tarjetas lleguen a Anki
  Trae un vídeo              Archivo, enlace de YouTube o 3Cat
  Los subtítulos             Transcribir o usar los del vídeo
  Los colores de las palabras  Qué significa cada subrayado
  Haz una tarjeta            Con audio, imagen y traducción
  Libros y artículos         El lector, página a página
  Netflix                    La capa encima del episodio
  Lo que ya sabes            Importar de Anki o por frecuencia
  Atajos de teclado          Todas las teclas en una página
```

- «Probar el ejemplo» usa `/api/sessions/sample`, igual que el botón de la
  biblioteca vacía.
- **Los capítulos viven dentro de la app** (decisión del usuario), en español,
  inglés y catalán:
  - cada uno, corto: de 3 a 6 frases y una imagen;
  - al final, «Más detalles en la guía» abre `docs/tutorial.md` en GitHub, en
    inglés. Es el último recurso, no el camino normal;
  - «Conecta Anki» abre los pasos de «Conectar Anki»; «Netflix», los de
    «Configura Netflix»; «Lo que ya sabes» termina con un botón a Tu nivel;
    «Atajos de teclado» muestra la lista de hoy (`#help-view`).
- Las imágenes de los capítulos se hacen al final, con la app ya rediseñada.
  Los GIF de `docs/tutorial/` muestran el diseño viejo y también se rehacen.

**Conectar Anki** (una hoja que se abre desde varios sitios)

```
Conectar Anki                                            1 de 4 listos
✓ Anki                                                       instalado
● Ábrelo
    [Abrir Anki]
○ Añade AnkiConnect
○ Reinicia Anki
```

- Se abre desde «Primeros pasos» en la biblioteca vacía, desde el estado de
  Anki en la barra lateral cuando está en rojo, desde Ajustes → Anki y desde
  Tutoriales → «Conecta Anki».
- Los pasos, con la misma forma que «Configura Netflix»:
  1. **Instala Anki.** [Descargar Anki] abre https://apps.ankiweb.net. En Mac
     se marca si existe la app.
  2. **Ábrelo.** [Abrir Anki] (nuevo, solo local). En Mac se marca si Anki
     está abierto.
  3. **Añade AnkiConnect.** [Copiar el código] copia 2055492159. Debajo: «En
     Anki: Herramientas → Complementos → Obtener complementos. Pega el código
     y pulsa Aceptar», con una captura.
  4. **Reinicia Anki.** «Cierra Anki y vuelve a abrirlo», con [Abrir Anki].
     Se marca cuando AnkiConnect responde, y la barra lateral pasa a «Anki
     conectado».
- En Windows y Linux, los pasos 1 y 2 no se pueden comprobar y se marcan
  junto con el 4.
- Para quien lo necesite, abajo: «Usar otro puerto», que abre `#port-dlg`.

**Ajustes**

- Una columna de secciones con título, como los Ajustes del Mac: la etiqueta a
  la izquierda y el control a la derecha.
- Orden: Idioma; Anki; Subtítulos; Reproducción; Audio de tarjetas;
  Diccionario; Diccionarios propios; Recomendaciones; Atajos de teclado;
  Datos; Compartir con amigos; Actualizaciones; Reportar un problema.
- Se van «Netflix y otras webs (asbplayer)» (a Netflix) y «Vocabulario que ya
  sabes» (a Tu nivel).
- En español se llama «Ajustes», como en el Mac (hoy, «Configuración»).

### 8. El reproductor y la ventana de la palabra

```
◧ ‹ Biblioteca  Català, ejemplo      12 frases i+1   Entiendes el 62 % ▬▬▬▭ Exigente
┌────────────────────────────────────────────┐ ┌─[Subtítulos|Palabras]─┐
│                                            │ │ 0:00 Ahir a la nit…   │
│                 vídeo                      │ │ 0:03 No trobo les…    │
│     ┌─────────────────────────────────┐    │ │ 0:05 Què vols fer…    │
│     │ claus  🔈                        │    │ │ 0:07 Aquest llibre…   │
│     │ plural de clau, sust. femenino   │    │ │ 0:10 Fa molt de…      │
│     │ No encuentro las llaves de casa. │    │ │                       │
│     │ [Crear tarjeta Q] [Editar antes ⇧Q]   │ │                       │
│     │ [Nueva|Aprendiendo|Conocida|Ignorar]  │ │                       │
│     └─────────────────────────────────┘    │ │                       │
│          No trobo les claus de casa.       │ │                       │
└────────────────────────────────────────────┘ └───────────────────────┘
▶  0:03 / 0:13  ▬▬▬▭▭▭▭   Anterior  Repetir  Siguiente  1×  …
```

- **Vídeo:** a la izquierda, con esquina de 10 px. Debajo, los controles:
  reproducir, tiempo, barra de avance en `--acc`, Anterior, Repetir, Siguiente,
  velocidad y más.
- **Columna derecha** (270 px, `--surf`, borde izquierdo):
  - selector segmentado «Subtítulos | Palabras»;
  - en la transcripción, el tiempo en 13 px `--dim` con números tabulares, y
    la línea activa con fondo `--acc-soft`.
- **Medidor de comprensión:**
  - barra apilada con conocidas en `--acc`, aprendiendo en `--w-learn` y
    nuevas en `--w-new`, y marcas en 60, 75 y 90;
  - al lado, «Entiendes el 62 %», la etiqueta de nivel y, si cabe,
    «382 nuevas»;
  - los números son los mismos que `updateComp()`;
  - es el mismo componente que sobre Netflix (sección 9).
- **«12 frases i+1»:** es el `#rec-chip` de hoy; el clic o la R saltan a la
  siguiente.
- **Ventana de la palabra (`#word-pop`):**
  - siempre oscura (`color-scheme: dark`), de unos 345 px de ancho, con flecha
    hacia la palabra;
  - una sola acción en morado: «Crear tarjeta» (Q). «Editar antes» (⇧Q) va
    con borde;
  - los cuatro estados en un selector segmentado gris, cada uno con su raya de
    color debajo (nueva roja y aprendiendo amarilla; conocida e ignorar sin
    color). Seguimiento sigue en la tecla 5, como hoy;
  - lo demás (diccionario, conjugación, ejemplos y definiciones propias), como
    hoy, con el estilo nuevo.
- **Editor de tarjeta (`#card-panel`):** mientras se edita, ocupa la columna
  derecha en lugar de la transcripción, con «Cancelar» y «Crear tarjeta».
- **Línea sobre el vídeo:** texto blanco seminegrita sobre negro al 60 %. Las
  palabras llevan sus estados con los valores oscuros.
- **Avisos (`#toast`):**
  - los generales, arriba a la izquierda de la página, con el botón que lo
    arregla;
  - lo que responde a una tecla (Q, R…), junto a la línea.
- **Lector:** mantiene su maquetación de página. Lo de su cabecera pasa a la
  barra de título, con las migas.

### 9. Netflix

- Los mismos componentes que en el reproductor, siempre en oscuro: la raíz
  queda en `color-scheme: normal` (Chrome pinta opaco un iframe cuando el
  esquema de su raíz difiere del de la página que lo aloja) y `html.embed body`
  es oscuro, así que todo lo de dentro lo es.
- **Barra de comprensión (`#nf-bar`):**
  - el contenido de la v1.44.0: barra apilada, % conocido, etiqueta de nivel y
    número de palabras nuevas;
  - con el estilo de lo que flota (`--pop`, borde de 1 px y esquina de 10 px);
  - las conocidas en morado en lugar de verde, porque en el texto el verde ya
    significa «recomendada»;
  - marcas en 60, 75 y 90;
  - misma posición y mismo comportamiento: baja al llevar el ratón a la franja
    de arriba, se esconde a ~1 s y no se ve mientras se graba.
- `#embed-note` y el aviso propio de la extensión (`note()` en
  `extension/content.js`, hoy una píldora #16182a) toman el mismo estilo, con
  la fuente del sistema.
- Ningún comportamiento cambia: la línea se queda con la ventana de la palabra
  abierta, la barra no choca con la de asbplayer, etc.
- Como cambia `content.js`, la extensión y la app suben de versión juntas,
  como hace el repo.

### 10. Entregas

Cuatro PR apilados sobre #32 (`fix/anki-seed`). Cada uno se puede publicar
por separado. El tercero es la prioridad del usuario y va antes que el
reproductor.

1. **Colores, letra y claro/oscuro, sin mover nada.**
   - Los tokens.
   - Los 116 colores escritos a mano en `style.css` y los 17 de `app.js` pasan
     a tokens.
   - La fuente del sistema; se borran `static/fonts/Sora-*.woff2` y su
     `@font-face`.
   - Esquinas, sombras y fin de las píldoras.
   - Los estados de palabra.
   - Lo que va encima del vídeo, siempre oscuro.
   - Emojis por iconos.
   - `theme-color` con valor para claro y para oscuro.
   - El `@supports` para navegadores sin `light-dark()`.
   - El aviso de licencia de Lucide y Feather.
2. **Barra lateral y páginas.**
   - La barra lateral, la barra de título y las rutas.
   - Las cinco páginas a partir de las ventanas modales (Netflix, de momento,
     con la guía de hoy dentro).
   - Las reglas de ventana estrecha y ⌃⌘S.
   - Los textos nuevos en los tres idiomas.
3. **Configurar Netflix y Anki, y los tutoriales.**
   - «Configura Netflix» y «Conectar Anki», un paso a la vez.
   - Abrir en Chrome (lista fija) y abrir Anki, solo en local; saber si Chrome
     y Anki están instalados (Mac).
   - Los textos de la guía, reescritos para quien no sabe de extensiones.
   - Los nueve capítulos de Tutoriales, en los tres idiomas.
   - El botón «Añadir a Chrome» cuando exista la ficha de la tienda.
4. **Reproductor y Netflix.**
   - La disposición del reproductor y la ventana de la palabra.
   - El editor en la columna derecha.
   - Los avisos.
   - El medidor de comprensión compartido con Netflix.
   - El aviso de `content.js`.
   - La versión.

Después del cuarto se hacen las capturas de los capítulos y de los pasos, y
viene la prueba con 2–3 personas: cada una hace su primera tarjeta sin ayuda,
y al menos una deja Netflix listo desde cero solo con la app.

La versión (y con ella el `?v=` de los archivos y la caché del service worker)
sube en el PR que se vaya a publicar. Si se publica una sola vez al final, sube
solo en el cuarto. Cuándo se publica lo decide el usuario.

## Decisiones mías, para revisar

1. Morado en dos tonos: #6C5CE7 en claro y en botones rellenos; #8B7CF8 en
   oscuro.
2. El rojo de hoy (#E0564D) en los dos modos.
3. Los colores de Sala, más oscuros en claro e iguales en oscuro.
4. Lo que va encima del vídeo, siempre oscuro.
5. Sin «Lector» ni «Palabras» en la barra: los libros están en Biblioteca y no
   existe una lista global de palabras.
6. Lo único nuevo es lo de la configuración guiada: abrir en Chrome
   direcciones de una lista fija, abrir Anki y mirar si Chrome y Anki están
   instalados.
7. Una acción en morado por vista; los estados, en un selector gris.
8. Seguimiento punteado e i+2 a rayas, para no depender solo del color.
9. Los iconos salen del sprite que ya existe, sin Phosphor (la página de
   maquetas decía Phosphor), así no hay nada que descargar.
10. La barra de comprensión es la de la v1.44.0, con las conocidas en morado
    (antes, verde). La misma barra va en el reproductor.
11. El editor de tarjeta ocupa la columna derecha.
12. Rutas con `#` para las seis páginas.
13. En español, «Configuración» pasa a ser «Ajustes».
14. asbplayer pasa a la página Netflix; «Vocabulario que ya sabes», a Tu
    nivel; la lista de atajos, a Tutoriales.
15. Sin `light-dark()`, la app se ve entera en oscuro.
16. «Deshacer», fuera.
17. La sesión abierta se conserva al cambiar de página, y Atrás desde un vídeo
    vuelve a la lista.
18. Los idiomas de los tutoriales y de los pasos son los tres de la app:
    español, inglés y catalán.
19. «Conectar Anki» es una hoja que se abre desde cuatro sitios; el estado en
    rojo de la barra lateral la abre.
20. Tutoriales tiene nueve capítulos (se suma «Conecta Anki»), y GitHub solo
    sale en «Más detalles».
21. La configuración guiada y los tutoriales van en su propio PR, antes del
    reproductor.
22. Las capturas de Chrome y de Anki, en español; los textos nombran los
    menús en el idioma de la app.

## Lo que queda para quien construye

- El marcado y los nombres de clases, de claves i18n, de tokens (los valores
  de la tabla, no) y de los endpoints de abrir en Chrome y abrir Anki.
- Dónde va el aviso de licencia de Lucide y Feather: junto al sprite o en un
  archivo de avisos de terceros.
- Las capturas de Chrome y de Anki para los pasos y los capítulos: se hacen
  con permiso del usuario para usar su Chrome, o las hace él.
- El texto exacto de los capítulos y de los pasos, dentro de lo dicho: frases
  cortas, una acción por frase y los menús con su nombre exacto.
- Cómo se dibujan los gráficos en SVG, dentro de los colores dichos.
- Los trazos de los iconos nuevos, en el estilo del sprite.
- Las duraciones exactas de las animaciones, entre 100 y 200 ms.
- Si la barra lateral empuja el contenido o va encima entre 760 y 1100 px.
- Qué se esconde primero en la barra de título del reproductor cuando no cabe.
- `background_color` y `theme_color` del manifiesto de la PWA (un solo valor).
- La página de error de arranque de `app/desktop.py` puede seguir el sistema
  con los mismos valores. No es obligatorio.

## Cómo se comprueba

- **pytest:**
  - todo lo de hoy (621 pruebas) en verde;
  - `tests/test_style_tokens.py` (nueva):
    - cada token del bloque tiene valor claro y oscuro;
    - los pares de la tabla de contrastes cumplen su mínimo en los dos modos,
      calculado con los valores de `style.css`;
    - no hay colores escritos (hexadecimal, `rgb()`, `rgba()`, `hsl()`) fuera
      del bloque de tokens en `style.css`, ni ninguno en `app.js`;
    - no queda `Sora`;
    - no hay emojis en `index.html`, `i18n.js` ni `app.js`;
    - las seis rutas están en `index.html`, con sus claves i18n;
  - abrir en Chrome: solo local, solo direcciones de la lista, el comando
    correcto por sistema (falseado) y el aviso si falta Chrome;
  - abrir Anki: solo local y con el comando falseado;
  - saber si Chrome y Anki están instalados, con las rutas falseadas;
  - las pruebas de i18n que ya existen cubren los textos nuevos.
- **Playwright,** con una copia aislada (`LINGUAMINER_DIR` con `settings.json`
  y un `anki_port` falso antes de arrancar) y un AnkiConnect falso:
  - cada página a 1280×860 y a 980×640, en claro y en oscuro, y también a
    400 px de ancho;
  - sin desplazamiento horizontal;
  - la ventana de la palabra queda dentro del vídeo;
  - con Tab, el foco se ve en todo;
  - «Conectar Anki» con el AnkiConnect falso apagado y luego encendido: el
    último paso se marca solo.
- **Arnés de Netflix** (`scripts/netflix_harness`):
  - la línea se queda con la ventana de la palabra abierta;
  - la barra baja y se esconde;
  - nada se ve mientras se graba;
  - la capa sale oscura con el sistema en claro;
  - los pasos de «Configura Netflix» se marcan solos con el falso asbplayer y
    la extensión.
- **Con personas:** 2–3 hacen su primera tarjeta sin ayuda, y al menos una que
  no sabe de extensiones deja Netflix listo desde cero solo con la app.
- **En el Mac del usuario:**
  - al cambiar el aspecto en Ajustes del Sistema, la app abierta cambia
    también;
  - las dos pruebas en Netflix de la v1.44.0 siguen pasando.
