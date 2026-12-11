# La extensión en la Chrome Web Store

**Fecha:** 2026-12-08, revisado el 2026-12-11. **Estado:** aprobado por el usuario (2026-12-11).
**Rama:** `feat/chrome-web-store`, desde `fix/anki-seed` (3e0b74d, extensión v1.44.0).

## Por qué

Hoy la extensión de Netflix se instala a mano: `chrome://extensions` →
«Modo de desarrollador» → «Cargar descomprimida» → la carpeta `extension` de
LinguaMiner. Y tras cada actualización hay que pulsar la flecha circular de su
tarjeta (`nfg.s3`, `nfg.s3_update` en `static/i18n.js`; `#nf-guide-view` en
`static/index.html`). Para quien no sabe de extensiones, ahí se pierde.

El usuario decidió (2026-12-08) publicarla en la Chrome Web Store: se instala
con un clic («Añadir a Chrome») y Chrome la actualiza sola. Esta rama lo deja
todo listo; el usuario crea la cuenta de desarrollador, paga, rellena lo que
pide su identidad y pulsa «Enviar».

Lo que decidió en la conversación:

- **El nombre va sin «Netflix»**, porque después quiere llevarla a Disney+ y
  a las demás plataformas.
- **Esas plataformas son un proyecto aparte**, después de esta primera
  versión.
- **La extensión se sube a la tienda solo cuando cambia** (enfoque A, abajo).
- **El .zip lo prepara GitHub solo** (2026-12-11): cuando llega a `main` una
  versión que cambia la extensión, sale una release con el .zip, sin
  preguntarle cada vez (Diseño, punto 2).

## Objetivos

- Un `.zip` que la tienda acepta, solo con los archivos que la extensión
  necesita, hecho con un comando y revisado por pytest.
- La extensión con un nombre sin marcas ajenas, en inglés y en español.
- Todo lo que pide el panel de la tienda, en el repo y listo para copiar y
  pegar: la ficha en español e inglés, el propósito único, la justificación de
  cada permiso, las respuestas de privacidad, las instrucciones para el
  revisor y las imágenes.
- La política de privacidad, en español e inglés, en la web del proyecto.
- Una lista paso a paso para el usuario, en castellano: «Cómo publicar en la
  Chrome Web Store».
- La app convive con una extensión una versión por detrás o por delante.
  Cuando la extensión es demasiado vieja, lo dice con el paso que toca: el de
  la tienda o el de la carpeta.
- La dirección de la ficha vive en un solo sitio, y el rediseño «Nativa» la
  lee para su botón «Añadir a Chrome».
- Quien instala la extensión desde la tienda sin tener la app sabe qué le
  falta.

## No objetivos

- Disney+, Prime Video, Max y las demás plataformas: proyecto aparte.
- La pantalla de la app con el botón «Añadir a Chrome». La hace el rediseño
  «Nativa» (`feat/rediseno-nativa`); esta rama solo le da la dirección.
- Subir a la tienda de forma automática (la API de la Chrome Web Store desde
  GitHub Actions). Para unas pocas subidas al año, a mano es más simple, y no
  hay que guardar credenciales de Google en el repo.
- Firefox, Safari y la tienda de Edge. Edge, Brave y los demás Chromium
  instalan desde la Chrome Web Store.
- Fijar el ID de la extensión con la clave `key` del manifiesto (ver Diseño,
  punto 5).
- La ficha en catalán. Se puede sumar después con `_locales/ca`.
- Un vídeo de YouTube en la ficha.
- Avisar a quien la tiene cargada desde la carpeta de que ya está en la
  tienda. Lo dice la guía de la app.

## Anti-objetivos

Sería un fracaso, aunque se publique, si:

- algo que hoy funciona en Netflix deja de funcionar;
- el nombre, el icono o las imágenes usan la marca o el contenido de Netflix,
  o dan a entender que Netflix respalda la extensión;
- la ficha o la política de privacidad dicen algo que el código no hace, o
  callan algo que sí hace;
- la app pide una versión de la extensión que la tienda todavía no tiene;
- el usuario tiene que saber programar para publicarla o para subir una
  versión nueva;
- el nombre real del usuario aparece en el repo, en la ficha o en la política.

## Restricciones

- Nada de DRM: la extensión no descarga, no graba y no descifra Netflix. Lo
  vigila `test_never_records_or_grabs_netflix_media`.
- Permisos: `storage` y los content scripts en `https://www.netflix.com/*`.
  Ni uno más.
- Manifest V3 y sin código remoto: todo el código de la extensión va en el
  paquete.
- Límites de Chrome: `name` hasta 75 caracteres, `short_name` hasta 12 y
  `description` hasta 132. `version` lleva de 1 a 4 enteros. Con `_locales`,
  `default_locale` es obligatorio.
- La extensión y la app llevan el mismo número de versión
  (`test_manifest_version_matches_app`), como hasta ahora.
- Sin dependencias nuevas: el script del paquete usa solo la biblioteca
  estándar de Python.
- Los textos de la app, en español, catalán e inglés (`tests/test_i18n.py`).
- La cuenta, el pago, la declaración de comerciante y el envío son del
  usuario. Unir la rama, publicar versiones de la app y subir a la tienda,
  solo con su OK. La excepción, elegida por él: la release con el .zip de la
  extensión sale sola (Diseño, punto 2).
- El rediseño toca los mismos archivos: `extension/content.js` (allí cambia
  el estilo de `note()`), `static/i18n.js` y `static/index.html`. Los cambios
  de aquí son pequeños y van en otros trozos.

## Lo que pide la tienda (comprobado el 2026-12-08)

- **Cuenta.** Cuota única de 5 $. La cuenta de Google necesita la
  verificación en dos pasos para publicar y para actualizar. El correo de
  desarrollador no se puede cambiar después.
- **Revisión.** «Unos días» para la mayoría, y hasta «unas semanas». Tarda
  más si el desarrollador o la extensión son nuevos, si se piden permisos
  peligrosos o si el cambio es grande. Cada actualización vuelve a pasar una
  revisión «esencialmente igual». Tras aprobarse, se puede esperar hasta 30
  días para publicarla (publicación diferida).
- **Permisos nuevos.** Una actualización que añade permisos pide al usuario
  que los acepte; mientras tanto, la extensión queda desactivada.
- **Límite.** Un desarrollador nuevo puede publicar 2 extensiones (blog de
  agosto de 2026).
- **Imágenes.**
  - Icono de 128×128: el dibujo mide 96×96, con 16 px transparentes por lado.
  - De 1 a 5 capturas, de 1280×800 o 640×400, sin bordes.
  - Mosaico pequeño de 440×280: opcional, pero las fichas que no lo tienen
    salen detrás.
  - Marquesina de 1400×560: opcional.
  - Las imágenes promocionales no se traducen, y conviene que no lleven
    texto. Las capturas sí se pueden poner por idioma.
- **Ficha.**
  - El título y el resumen salen del manifiesto.
  - La descripción, la categoría y el idioma se rellenan en el panel.
  - Hay descripción y capturas por idioma solo si la extensión trae
    `_locales/<idioma>`.
- **Privacidad.**
  - El panel pide el propósito único, una justificación por permiso, si usa
    código remoto, los tipos de datos con tres certificaciones y la dirección
    de la política.
  - La política es obligatoria si la extensión maneja datos de usuario,
    aunque no salgan del equipo.
- **Código remoto en MV3.** Todo el código de la extensión va en el paquete.
  - Lo que corre en un contexto aislado de las APIs de la extensión, como un
    iframe, está exento.
  - Esa comunicación se trata como hablar con un servidor externo: lo que
    hace la extensión tiene que poder entenderse leyendo el código, y cumplir
    el «uso limitado» y la política de privacidad.
- **Funcionalidad mínima.** No vale una extensión cuyo único propósito sea
  abrir otra app.
- **Comerciante (UE).** Todos declaran si son comerciantes o no, y es una
  decisión legal de cada uno.
  - Si se declara comerciante, el nombre legal, el teléfono (verificado por
    SMS) y la dirección salen públicos en la ficha.
  - Si no, la ficha avisa de que los derechos del consumidor de la UE no se
    aplican.
- **Marcas.**
  - Se prohíbe dar a entender que otra empresa respalda el producto, y
    también infringir marcas.
  - Google puede bajar la visibilidad de una ficha si sospecha una
    infracción.
- **`key`.**
  - Solo sirve para fijar el ID durante el desarrollo.
  - Según el grupo de Chromium, la primera subida falla si el manifiesto la
    lleva.
- **`chrome.management.getSelf()`.** No necesita permiso. Su `installType`
  es `"development"` para la extensión cargada desde una carpeta y `"normal"`
  para la instalada.
- **Actualizaciones.** Chrome busca actualizaciones cada pocas horas.
  «Actualizar», en el modo de desarrollador de `chrome://extensions`, lo
  fuerza.

## Enfoques

Las tres decisiones, cada una con sus opciones:

**Nombre.**

- A) «LinguaMiner for Netflix», como hoy. Se entiende mejor al buscar, pero
  tiene un riesgo pequeño y real: si Netflix se queja, Google baja la ficha o
  la retira.
- **B) Sin la marca (elegido).** «Funciona en Netflix» va solo en la
  descripción. Las dos extensiones más conocidas de este tipo quitaron
  «Netflix» de su nombre al crecer: Netflix Party pasó a llamarse Teleparty, y
  Language Learning with Netflix pasó a llamarse Language Reactor. El usuario
  lo eligió porque quiere más plataformas.

**Plataformas.**

- **Netflix sola en la primera versión (elegido).** Las demás van después,
  en un proyecto aparte. Cada plataforma tiene su reproductor y hay que
  probarla en la web real con una cuenta. Google revisa todo junto, así que un
  fallo en una tumbaría la extensión entera. Añadir webs pide permisos nuevos,
  así que conviene añadir varias de una vez.
- Todas ahora: sin cuentas para probarlas, a ciegas.

**Versiones nuevas.**

- **A) Subir solo cuando la extensión cambia (elegido).** Sigue con el
  número de la app. Si una versión de la app no la toca, no se sube nada. Si
  la toca, se sube el .zip de esa versión, y la app nunca exige una extensión
  que la tienda aún no tiene.
- B) Subir en cada versión de la app. La regla es más simple, pero cada
  subida espera días de revisión, y la app la espera siempre.
- C) Numeración propia para la extensión. Por ejemplo, app 1.52 con
  extensión 1.3: es más fácil liarse, y rompe la convención del repo.

## Diseño

### 1. Nombre e idiomas

- Carpetas nuevas `extension/_locales/en/messages.json` y
  `extension/_locales/es/messages.json`, con `name`, `description` y
  `action_title`.
- Manifiesto:
  - `"name": "__MSG_name__"` y `"short_name": "LinguaMiner"`;
  - `"description": "__MSG_description__"`;
  - `"default_locale": "en"`;
  - `action.default_title: "__MSG_action_title__"`.

| Clave | en | es |
|---|---|---|
| `name` | LinguaMiner: Interactive Subtitles | LinguaMiner: subtítulos interactivos |
| `description` | Subtitles from the free LinguaMiner app on Netflix: hover a word for its meaning and make Anki cards. | Los subtítulos de la app gratuita LinguaMiner en Netflix: pasa el ratón por una palabra y crea tarjetas de Anki. |
| `action_title` | LinguaMiner: show or hide its subtitles | LinguaMiner: mostrar u ocultar sus subtítulos |

- Las dos `description` nombran la app: quien llega por la tienda tiene que
  saber que sin ella no hace nada.
- `options.html` se titula «LinguaMiner».
- El nombre nuevo también va en:
  - los comentarios de la extensión;
  - `extension/README.md`, `README.md` y `docs/netflix.md`;
  - `set.asb_desc` de la app, en `i18n.js` en los tres idiomas y en el texto
    de respaldo de `index.html`.

### 2. El paquete

```
python scripts/build_extension.py             # dist/linguaminer-extension-<versión>.zip
python scripts/build_extension.py --changed   # ¿cambió desde la versión de la tienda?
```

- **Lista cerrada de archivos**, en el propio script:
  - `manifest.json` y los dos `_locales/*/messages.json`;
  - `background.js`, `content.js`, `page.js`, `overlay.js` y `options.js`;
  - `overlay.html` y `options.html`;
  - los tres iconos.

  Fuera quedan `README.md` y cualquier otra cosa.
- **Antes de empaquetar, el script comprueba esto.** Si algo falla, para y
  dice qué.
  - El manifiesto es JSON válido y usa MV3.
  - Su versión es la de `pyproject.toml`.
  - No lleva `key` ni `update_url`.
  - Todos los archivos de la lista existen.
  - Cada archivo que nombra el manifiesto (fondo, opciones, content scripts,
    recursos accesibles e iconos) y cada `<script src>` de las páginas está en
    la lista.
  - Cada `__MSG_*__` existe en todos los idiomas.
  - El nombre, el nombre corto y la descripción caben en los límites.
- **El zip.**
  - `manifest.json` va en la raíz.
  - Las entradas van ordenadas, con fecha fija (1980-01-01) y permisos 644.
    Así los mismos archivos dan los mismos bytes.
  - El script imprime la ruta, el tamaño y el sha256.
- **La huella.** El sha256 de los archivos de la lista, en su orden, con el
  manifiesto sin su campo `version`. Dos extensiones con los mismos archivos
  dan la misma huella aunque lleven números distintos. El script la imprime
  junto al sha256 del zip.
- **`--changed`.**
  - Lee `EXTENSION_STORE_VERSION` y `EXTENSION_STORE_FINGERPRINT` de
    `app/config.py` con `ast`, sin importar la app.
  - Si están vacías, dice que aún no hay versión en la tienda.
  - Si no, compara la huella de ahora con la de la tienda. La respuesta es
    «sin cambios desde la <versión> de la tienda: no hace falta subirla» o
    «cambió: hay que subir la <versión del manifiesto>».
  - No depende de etiquetas de git: hoy no todas las versiones tienen la suya
    (la última es v1.41.0; la 1.41.1, la 1.42.0 y la 1.43.0 no la tienen).
  - La huella es una función pura (nombre y bytes de cada archivo), y se
    prueba sin git.
- `dist/` va al `.gitignore`.
- **El workflow `.github/workflows/extension-zip.yml`** (lo eligió el
  usuario: «GitHub lo hace solo»). Corre en cada push a `main` y a mano.
  1. Corre `--changed`. Si la extensión no cambió desde la tienda, termina sin
     hacer nada.
  2. Si ya existe la release `extension-v<versión>` con la misma huella,
     termina sin hacer nada.
  3. Si existe con otra huella, falla en rojo: «la extensión cambió otra vez
     con el mismo número: sube la versión». Un .zip publicado no se
     sustituye nunca.
  4. Si no existe, construye el zip y crea la release `extension-v<versión>`,
     «Extensión <versión> para la Chrome Web Store», con el .zip adjunto y la
     huella en las notas. Va con `--latest=false`, así «la última release»
     sigue siendo la de la app: el instalador de Windows
     (`releases/latest/download/LinguaMiner-Setup.cmd`) y la insignia de
     versión del `README.md` no cambian.
  - Usa solo el `GITHUB_TOKEN`, con `contents: write`. Una release creada con
    ese token no dispara `release-assets.yml`, así que no hay bucles.
  - Sin `EXTENSION_STORE_*` (la primera vez), cuenta como cambiada: al entrar
    esta rama en `main` sale la release de la primera versión.
  - GitHub avisa por correo de cada release a quien sigue el repositorio con
    «All activity» o «Releases». La lista del usuario le dice cómo
    comprobarlo.
- `release-assets.yml` no cambia: el .zip no va en las releases de la app.

### 3. La regla de compatibilidad

1. La app funciona con cualquier extensión desde `EXT_MIN` (hoy 1.44.0, en
   `static/embed.js`), e ignora los mensajes que no conoce. Ya lo hace:
   `embedOnMessage` ignora los tipos desconocidos.
2. La extensión funciona con cualquier app desde la 1.44.0, que es la primera
   que habla `hello`/`ext`, e ignora los mensajes que no conoce. Ya lo hace:
   `onApp` ignora los tipos desconocidos.
3. `EXT_MIN` solo sube a una versión que la tienda ya publicó. pytest exige
   `EXT_MIN ≤ EXTENSION_STORE_VERSION ≤ versión del manifiesto` en cuanto haya
   versión en la tienda. Por eso, la versión que cambia la extensión nunca
   sube `EXT_MIN` a la vez: lo puede subir una posterior, si hace falta.
4. Lo nuevo que necesita las dos partes nuevas se enciende solo cuando la
   otra lo anuncia: la app mira la versión que llega en `hello`. Si un día la
   extensión necesita saber la versión de la app, la app la manda en un
   mensaje después de `hello`. Hoy no hace falta.
5. Esta rama no sube `EXT_MIN`: la app no necesita nada de lo nuevo.
6. Un número que la tienda publicó significa siempre los mismos archivos.
   pytest lo exige: si la huella de ahora no es la de la tienda, la versión
   del manifiesto tiene que ser mayor que `EXTENSION_STORE_VERSION`. Así, quien
   toca la extensión después de una subida tiene que subir también el número,
   y la regla 4 puede fiarse de la versión que llega en `hello`. Hoy pasa lo
   contrario: c6296c6 arregló la extensión después de subir a la 1.43.0 sin
   cambiar el número.

En cada versión de la app (enfoque A):

- Quien toca `extension/` después de una subida sube también el número de
  versión (regla 6; pytest lo recuerda).
- Si la extensión no cambió, no se sube nada: el workflow no hace nada.
- Si cambió:
  - al llegar a `main`, el workflow crea la release
    `extension-v<versión>` con el .zip, y GitHub manda el correo;
  - la sesión de Claude que lo unió se lo dice también al usuario;
  - el usuario descarga el .zip y lo sube en el panel;
  - cuando Google lo publica, se apuntan en `app/config.py`
    `EXTENSION_STORE_VERSION` y `EXTENSION_STORE_FINGERPRINT` (la huella, de
    las notas de esa release), y la primera vez también
    `EXTENSION_STORE_URL`. Basta con un commit a `main`: la app no los usa al
    ejecutarse.

Esta rutina queda escrita en `CONTRIBUTING.md` y en la lista del usuario.

### 4. Cuando la extensión es demasiado vieja

- **`overlay.js`.** Al empezar pide `chrome.management.getSelf()`. Cuando la
  app dice `alive`, manda `{type: "hello", ext, install}`; `install` es el
  `installType`, o `""` si falla. `hello` sigue saliendo antes que cualquier
  otro mensaje, porque la app descarta lo que llega antes.
- **`embedCheckExt(ext, install)` en `static/embed.js`.**
  - `ext ≥ EXT_MIN`: nada.
  - `install` es `"development"` o no viene: el aviso de la carpeta, que es
    `embed.ext_old` («pulsa la flecha circular»). Las extensiones de antes de
    este cambio no mandan `install`, y todas venían de la carpeta.
  - Cualquier otro valor: el aviso nuevo de la tienda, `embed.ext_old_store`:
    «Chrome todavía no ha actualizado la extensión de LinguaMiner. Lo hace
    solo en unas horas; para hacerlo ya, en chrome://extensions activa «Modo
    de desarrollador» y pulsa «Actualizar».»
  - Los dos avisos llevan el botón «Copiar chrome://extensions» de hoy.
- `embed.ext_old` deja de nombrar la barra de comprensión, que solo era cosa
  de la 1.44.0.
- **Arnés.** El stub de `overlay.html` en `serve.py` suma
  `management.getSelf`. Por defecto devuelve `"development"`, y con `&store=1`
  devuelve `"normal"`.

### 5. Dos copias a la vez

- Quien pasa de la carpeta a la tienda puede quedarse con las dos copias.
  Cada una montaría su capa encima del vídeo.
- **`content.js`.** Lo primero que hace: si `<html>` ya tiene
  `data-linguaminer`, no hace nada; si no, se lo pone con su ID. Se queda la
  primera copia que llega.
- **`page.js`.** Lo mismo, con su propia marca. Así nadie salta dos veces.
- El icono de la copia callada no hace nada: el mensaje `toggle` no encuentra
  a nadie y `background.js` ya lo ignora.
- La lista del usuario y `docs/netflix.md` dicen que, tras instalarla desde
  la tienda, se quita la copia de la carpeta.
- **Sin `key`.** Nada depende del ID:
  - la CSP de `app/main.py` acepta `chrome-extension:`;
  - `app/ankiproxy.py` acepta cualquier `chrome-extension://`;
  - `embed.js` toma el origen del `hello`.

  Fijarlo obligaría a quitar la clave al empaquetar, y no evitaría las dos
  copias.

### 6. Quien la instala sin tener la app

- **`background.js`.** Con `chrome.runtime.onInstalled` y
  `reason === "install"`, abre una pestaña en
  `https://thecopybookhare-cmd.github.io/lingua-miner/extension.html`. No
  necesita permisos: `tabs.create` no los pide.
- **La página nueva, `docs/extension.md`,** en inglés y en español:
  - qué hace la extensión;
  - que necesita la app gratuita (con enlace a la guía de instalación) y
    asbplayer;
  - que la guía 🍿 de la app hace el resto;
  - cómo apagarla en Netflix (su icono);
  - un enlace a la política de privacidad.

  Se puede cambiar sin pasar por la revisión de la tienda.
- **El aviso «Abre LinguaMiner…»** de `content.js` sale una vez, y no en cada
  reintento (hoy vuelve cada ~23 s mientras la app está cerrada). Vuelve a
  salir solo después de que la app haya estado conectada. El resto no
  cambia: reintenta cada 15 s y vuelve sola.

### 7. La dirección de la ficha, en un solo sitio

`app/config.py`:

```python
# La extensión en la Chrome Web Store (docs/store/README.md). Vacíos hasta
# que Google publique la primera versión.
EXTENSION_STORE_URL = ""        # https://chromewebstore.google.com/detail/<id>
EXTENSION_STORE_VERSION = ""    # la última versión que la tienda publicó
EXTENSION_STORE_FINGERPRINT = ""  # su huella (scripts/build_extension.py)
```

Las tres se rellenan juntas, en un commit a `main`, cuando Google publica
una versión.

- `/api/netflix/guide` añade `"ext_store_url": config.EXTENSION_STORE_URL`.
  Es el endpoint que ya usa la guía, y el que usará la página Netflix del
  rediseño. Con la dirección, el rediseño enseña «Añadir a Chrome»; sin ella,
  los pasos de la carpeta.
- La lista fija de direcciones que el rediseño abre en Chrome toma la de la
  ficha de esta misma constante.
- Cuando la constante tiene valor, `README.md` y `docs/netflix.md` enlazan la
  ficha, y pytest exige que la contengan. Los documentos no pueden leer la
  constante; así no se desfasan.

### 8. Lo que se le dice a la tienda

Todo va en `docs/store/README.md`, en bloques de código: GitHub les pone el
botón de copiar.

- **Ficha (en español y en inglés).**
  - **Descripción larga:**
    - qué hace;
    - qué hace falta: la app gratuita LinguaMiner (Windows, macOS, Linux),
      asbplayer para el audio y la imagen de las tarjetas, y Chrome u otro
      Chromium;
    - que hoy funciona en Netflix;
    - una línea de privacidad: todo se queda en el ordenador;
    - «LinguaMiner no está afiliado a Netflix ni cuenta con su respaldo.
      Netflix es una marca de Netflix, Inc.».
  - **Categoría:** Educación.
  - **Web:** la del proyecto. **Soporte:** las issues de GitHub. **Contenido
    para adultos:** no.
- **Privacidad (en inglés, para los revisores; con traducción en la lista).**
  - **Propósito único:** mostrar los subtítulos de la app de escritorio
    LinguaMiner, que corre en el ordenador del usuario, sobre el reproductor
    de una plataforma de vídeo (hoy Netflix), para buscar palabras mientras
    se ve y crear tarjetas con las teclas de la app. Está escrito para que
    añadir plataformas no cambie el propósito.
  - **`storage`:** guarda un solo ajuste, el puerto de la app en el
    ordenador (8977 por defecto).
  - **netflix.com:** los scripts corren solo en `https://www.netflix.com/*`.
    - Leen el tiempo y el estado del `<video>` para enseñar la línea que toca.
    - Esconden los subtítulos de Netflix mientras se ven los de LinguaMiner.
    - Pasan las teclas de LinguaMiner y los clics en su línea.
    - Reproducen, pausan, cambian la velocidad o saltan a una línea cuando el
      usuario lo pide.

    El salto pasa por el reproductor de Netflix (`page.js`, en el mundo
    `MAIN`), porque cambiar `currentTime` desde fuera cuelga Netflix con el
    error M7375. No se graba, no se descarga y no se descifra nada.
  - **Código remoto:** «No».
  - **Tipos de datos.** Se marcan tres, porque es mejor declarar de más que
    de menos:
    - «Web history»: el número y el título del episodio, que la app guarda
      con la sesión;
    - «User activity»: las teclas y los clics que usa la capa;
    - «Website content»: el título y el tiempo del vídeo.
  - **Certificaciones:** las tres casillas.
  - **Política:** la dirección de `privacy.html`.
- **Instrucciones para el revisor (en inglés).**
  - La extensión es la mitad de navegador de LinguaMiner, una app de
    escritorio gratuita y de código abierto, con enlace al repo y a la guía
    de instalación.
  - Su interfaz se carga desde `http://127.0.0.1` en un iframe dentro de
    `overlay.html`, sin acceso a las APIs de la extensión. Habla con la
    extensión solo por `postMessage`, con un conjunto fijo de órdenes: play,
    pause, seek, rate, fullscreen y copy.
  - Para verla funcionar: instalar y abrir la app, instalar asbplayer y abrir
    un episodio de Netflix con subtítulos. Netflix pide una suscripción.
  - Sin la app, la extensión solo enseña un aviso. Es lo esperado.
  - `page.js` hace una sola cosa: el salto.
- **Distribución.** La recomendación es «Pública», en todas las regiones y
  gratis. La elige el usuario.

### 9. La política de privacidad

`docs/privacy.md` se publica en
`https://thecopybookhare-cmd.github.io/lingua-miner/privacy.html`. Está en
inglés y en español, con fecha. Dice:

- **Lo que lee la extensión.** Solo en las páginas de reproducción de
  netflix.com y con la capa encendida:
  - el tiempo y el estado del vídeo;
  - el número del episodio en la dirección y su título;
  - las teclas de LinguaMiner y los clics en su línea;
  - si el ratón está arriba del vídeo.

  Nada más de la página, y nada de otras webs.
- **Adónde va.** Solo a la app LinguaMiner, en el mismo ordenador
  (`http://127.0.0.1`, puerto 8977 por defecto). Nunca a internet, ni al
  desarrollador, ni a nadie más.
- **Lo que guarda.** Un ajuste, el puerto de la app, en el almacenamiento de
  Chrome del ordenador.
- **Lo que no hace:**
  - no tiene cuentas, analítica, anuncios, cookies ni rastreo;
  - no vende ni comparte datos;
  - no graba ni descarga Netflix.
- **El portapapeles.** Escribe una línea en él solo cuando se le pide
  copiarla.
- **La app LinguaMiner.**
  - Guarda en el ordenador las palabras, las sesiones (con los títulos de los
    episodios) y las tarjetas.
  - Usa internet solo para descargar modelos, diccionarios y actualizaciones.
  - Habla con Anki en el mismo ordenador.
  - Nunca envía lo que se ve.
- **Uso limitado.** Lleva la frase que pide la tienda: lo que recibe la
  extensión cumple la «Chrome Web Store User Data Policy», incluidos los
  requisitos de «Limited Use».
- **Contacto.** Las issues de GitHub. Sin correo, para no exponer al usuario.
- **Cambios.** Se publican en la misma página, con fecha.

### 10. Las imágenes

- **Icono.** `extension/icons/128.png` pasa a ser el dibujo a 96×96 con 16 px
  transparentes por lado. Se hace con ffmpeg desde `assets/AppIcon-1024.png`
  (escalar con lanczos y rellenar con transparencia). La misma imagen va a
  `docs/store/icon-128.png` para el panel. El 16 y el 48 no cambian.
- **Capturas.** Cuatro por idioma (español e inglés), de 1280×800, en
  `docs/store/screenshot-<n>-<es|en>.png`:
  1. la línea con las palabras de colores y la ventana de una palabra;
  2. el editor de tarjeta (Shift+Q) con la imagen y el audio;
  3. la barra de comprensión arriba;
  4. la lista de frases del episodio (el panel lateral).

  Si alguna no se entiende, bastan tres.
- **Cómo se hacen.** Con el arnés y Playwright (las herramientas MCP, sin
  dependencias nuevas):
  - una app aislada (`LINGUAMINER_DIR` propio, `anki_port` falso escrito
    antes de arrancar) y `fake_asb.py`;
  - `fake-netflix.html?clean=1`, que esconde la barra de pruebas y el falso
    subtítulo de Netflix;
  - la interfaz, en el idioma de la ficha (`ui_lang`); los subtítulos, los
    catalanes del arnés.
- **El fondo.** Una escena dibujada en el repo
  (`scripts/store_assets/scene.svg`). Pasada a PNG, hace de vídeo del arnés
  (imagen fija con el tono de prueba) y de imagen de la tarjeta. Nada de
  terceros, nada de Netflix.
- **Mosaico de 440×280** (`docs/store/promo-440x280.png`), desde
  `scripts/store_assets/promo.html`: el icono y «LinguaMiner» sobre el
  degradado de la app, con una línea de muestra de palabras de colores. No
  lleva más texto, porque no se traduce. Sin marquesina.
- El procedimiento va en `scripts/store_assets/README.md`. Las capturas
  muestran el aspecto de hoy. Cuando llegue el rediseño, se rehacen con el
  mismo procedimiento y se cambian en el panel.
- `docs/_config.yml` excluye `store/` de la web.

### 11. La lista para el usuario (`docs/store/README.md`)

En castellano llano, paso a paso. Cada texto para pegar va en su bloque.

0. **Antes de nada.** Esta rama tiene que estar en `main`. Si no, la
   política no tiene dirección y no hay .zip. Lo une una sesión de Claude,
   con su OK; al entrar, GitHub crea sola la release «Extensión <versión> para
   la Chrome Web Store» y la web publica la política. Y una comprobación: en
   el repositorio, «Watch» tiene que estar en «All activity» o en «Custom →
   Releases», para que le llegue el correo de cada .zip nuevo.
1. **La cuenta, una sola vez:**
   - la verificación en dos pasos de Google;
   - el panel, el acuerdo y los 5 $;
   - el correo, que no se puede cambiar después;
   - un nombre de editor seudónimo, como «LinguaMiner»;
   - el correo de contacto verificado. Puede verse en la ficha: mejor uno
     seudónimo.
2. **¿Comerciante o no?** Qué significa cada respuesta y qué se publica con
   cada una. Lo decide él. En un proyecto gratuito y sin ingresos, lo habitual
   es «no comerciante», pero es una decisión legal suya.
3. **Subir el .zip.** Se descarga de la release «Extensión <versión> para
   la Chrome Web Store» (en «Releases», a la derecha de la página del
   repositorio) y se sube en «Añadir elemento».
4. **La ficha:** cada imagen a su casilla y los textos en español y en
   inglés.
5. **La privacidad.**
6. **La distribución.**
7. **Las instrucciones para el revisor.**
8. **Enviar a revisión.**
9. **Después.** Llega el correo de Google. Cuando la extensión salga
   publicada, le pasa a Claude la dirección y la versión, y Claude las apunta
   en la app (punto 7).
10. **Si la rechazan.** El correo dice por qué: me lo reenvía.
11. **Cada versión nueva (A).** Cuando llega el correo de GitHub de una
    release «Extensión <versión>…»: el .zip de esa release → «Paquete» →
    «Subir paquete nuevo» → «Enviar a revisión». Si entre tanto salió otra,
    sube la más nueva. Cuando Google la publique, se lo dice a Claude, con la
    versión.
12. **Quitar la copia de la carpeta** en `chrome://extensions`.

### 12. Otros documentos

- **`docs/netflix.md`.** El paso 4 instala desde la tienda cuando existe la
  ficha; si no, desde la carpeta, como hoy. Dice que se quite la copia de la
  carpeta.
- **`extension/README.md`:**
  - el nombre;
  - la instalación desde la tienda;
  - el desarrollo (cargar la carpeta y `build_extension.py`);
  - la publicación (`docs/store/README.md`).
- **`CONTRIBUTING.md`.** Una sección corta: la regla del punto 3 (con la
  6: tocar `extension/` después de una subida obliga a subir el número),
  `--changed` y el workflow del punto 2.
- **`scripts/netflix_harness/README.md`:** `clean=1`, `store=1` y `dup=1`.
  `dup=1` carga `content.js` y `page.js` dos veces.
- **`tests/test_extension.py`.** Su docstring deja de decir que nada pasa
  por la revisión de la tienda.

## Decisiones mías (revisables)

- El nombre exacto y el `short_name` «LinguaMiner».
- La ficha en español e inglés, sin catalán.
- Categoría Educación. Recomiendo la distribución pública, pero la elige el
  usuario.
- Tres tipos de datos declarados, aunque nada salga del ordenador.
- La página de bienvenida al instalar, y el aviso «Abre LinguaMiner» una sola
  vez.
- Sin `key`. Con dos copias, gana la primera.
- Las capturas, ya y con el aspecto de hoy; se rehacen con el rediseño.
- Contacto por GitHub, sin correo, en la política y en la ficha.
- El .zip, en una release propia `extension-v<versión>` que no pasa a ser
  «la última» (el usuario eligió que salga sola; el cómo es mío). Un .zip
  publicado no se sustituye: si la extensión cambia con el mismo número, el
  workflow falla y pide subirlo.
- `EXTENSION_STORE_VERSION` y `EXTENSION_STORE_FINGERPRINT`, junto a la
  dirección, para la regla de compatibilidad y para `--changed`. La huella en
  vez de etiquetas de git, porque no todas las versiones tienen etiqueta.
- La regla 6 (tocar la extensión después de una subida obliga a subir el
  número), comprobada por pytest.

## Lo que queda para quien construye

- La redacción final de la descripción larga, de las instrucciones para el
  revisor y de la política, y el catalán de las claves nuevas de la app.
- Los códigos de salida y el formato de lo que imprime el script, y cómo se
  lo pasa al workflow.
- Las notas de la release: qué dicen además de la huella.
- El dibujo de la escena y del mosaico.
- Los nombres internos, y si la marca de `page.js` es un atributo o una
  variable de la página.
- Comprobar en la web publicada si `privacy.html` y `extension.html` se
  sirven con esa forma, como ya pasa con `netflix.html`.
- Al escribir la lista del usuario, comprobar en la documentación de la
  tienda el nombre exacto de cada casilla del panel: los tipos de datos, las
  certificaciones, las categorías y los límites de los campos. La
  comprobación detallada quedó a medias; lo que no se pueda confirmar, la
  lista lo describe sin citar el texto literal.

## Cómo se comprueba

- **pytest:**
  - El manifiesto:
    - usa `__MSG_*__` y lleva `default_locale`;
    - los dos idiomas tienen las mismas claves;
    - lo traducido cabe en los límites;
    - ningún nombre lleva «Netflix»;
    - no lleva `key` ni `update_url`.
  - El zip:
    - contiene exactamente la lista cerrada, con `manifest.json` en la raíz;
    - todo lo que nombran el manifiesto y las páginas está dentro;
    - dos construcciones dan los mismos bytes;
    - la versión va en el nombre del archivo.
  - La huella: igual si solo cambia la versión, distinta si cambia un
    archivo o su nombre.
  - La regla 6: con huella distinta a la de la tienda, la versión del
    manifiesto es mayor que `EXTENSION_STORE_VERSION`. Se prueba también con
    valores inventados, no solo con los de `config.py`.
  - El workflow: un test lee el YAML y comprueba `--latest=false`, que no usa
    secretos y que solo pide `contents: write`.
  - Tamaños de las imágenes: el icono de 128×128, las capturas de 1280×800 y
    el mosaico de 440×280, leídos de la cabecera PNG.
  - `EXT_MIN ≤ EXTENSION_STORE_VERSION ≤ versión del manifiesto`, en cuanto
    haya versión en la tienda.
  - Cuando haya dirección, `README.md` y `docs/netflix.md` la contienen.
  - `/api/netflix/guide` devuelve `ext_store_url`.
  - `background.js` abre la página solo con `reason === "install"`.
  - Las claves nuevas en los tres idiomas (`test_i18n.py`) y los enlaces de
    los documentos nuevos (`test_docs.py`).
- **Arnés:**
  - Todo lo de su README sigue igual.
  - `&oldext=1` da el aviso de la carpeta, y `&oldext=1&store=1` el de la
    tienda.
  - `?dup=1` monta una sola capa, y un salto llega una sola vez a
    `__seeks`.
  - Con la app cerrada, el aviso sale una vez y no cada ~23 s.
  - `?clean=1` sirve para las capturas.
- **Chrome real, con el usuario y con su permiso:**
  - Se descomprime el .zip en una carpeta temporal y se carga como
    descomprimida.
  - En `chrome://extensions` sale el nombre nuevo en el idioma de Chrome.
  - Al instalar se abre la página de bienvenida.
  - En Netflix, todo funciona como en la 1.44.0.
  - El título del icono sale traducido.
  - Las opciones funcionan.
- **La tienda.** La primera subida del usuario pasa las comprobaciones
  automáticas de instalación del panel. Después de publicada, la versión de
  la tienda se ve como instalada «normal», y el aviso de la tienda se prueba
  en el arnés con `&store=1`.

## Fuentes

- Registro: <https://developer.chrome.com/docs/webstore/register>. Los 5 $:
  <https://blog.chromium.org/2020/03/new-developer-dashboard-and.html>.
  Verificación en dos pasos:
  <https://developer.chrome.com/docs/webstore/program-policies/two-step-verification>.
- Imágenes: <https://developer.chrome.com/docs/webstore/images>. Ficha:
  <https://developer.chrome.com/docs/webstore/cws-dashboard-listing>.
  Distribución: <https://developer.chrome.com/docs/webstore/cws-dashboard-distribution>.
  Instrucciones para el revisor:
  <https://developer.chrome.com/docs/webstore/cws-dashboard-test-instructions>.
- Privacidad: <https://developer.chrome.com/docs/webstore/cws-dashboard-privacy>,
  <https://developer.chrome.com/docs/webstore/program-policies/privacy>,
  <https://developer.chrome.com/docs/webstore/program-policies/user-data-faq>
  y <https://developer.chrome.com/docs/webstore/program-policies/limited-use>.
- Código remoto y MV3:
  <https://developer.chrome.com/docs/webstore/program-policies/mv3-requirements>
  y <https://developer.chrome.com/docs/extensions/develop/migrate/remote-hosted-code>.
  Funcionalidad mínima:
  <https://developer.chrome.com/docs/webstore/program-policies/minimum-functionality>.
  Propósito único:
  <https://developer.chrome.com/docs/webstore/program-policies/quality-guidelines-faq>.
- Revisión: <https://developer.chrome.com/docs/webstore/review-process>.
  Actualizaciones: <https://developer.chrome.com/docs/webstore/update>.
  Publicar: <https://developer.chrome.com/docs/webstore/publish>. Blog de
  agosto de 2026: <https://developer.chrome.com/blog/cws-review-updates-2026>.
- Comerciante:
  <https://developer.chrome.com/docs/webstore/program-policies/trader-disclosure>
  y <https://developer.chrome.com/docs/webstore/program-policies/trader-verification-faq>.
- Marcas:
  <https://developer.chrome.com/docs/webstore/program-policies/impersonation-and-intellectual-property>.
  Teleparty: <https://www.teleparty.com/introducing-teleparty>. Language
  Reactor: <https://en.wikipedia.org/wiki/Language_Reactor>.
- `key`: <https://developer.chrome.com/docs/extensions/reference/manifest/key>
  y el grupo de Chromium,
  <https://groups.google.com/a/chromium.org/g/chromium-extensions/c/x_NBS6_-NKs>.
  `getSelf`: <https://developer.chrome.com/docs/extensions/reference/api/management>.
  Idiomas: <https://developer.chrome.com/docs/extensions/reference/api/i18n>.
  Límites del manifiesto:
  <https://developer.chrome.com/docs/extensions/reference/manifest>.
  Actualización cada pocas horas:
  <https://developer.chrome.com/docs/extensions/how-to/distribute/host-on-linux>.
- GitHub: lo que crea el `GITHUB_TOKEN` no dispara otros workflows,
  <https://docs.github.com/en/actions/concepts/security/github_token>;
  `--latest=false`, <https://cli.github.com/manual/gh_release_create>; avisos
  de releases con «Watch → Custom»,
  <https://docs.github.com/en/subscriptions-and-notifications/get-started/configuring-notifications>.
