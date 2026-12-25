# Netflix y Disney+ con LinguaMiner

LinguaMiner no puede abrir Netflix ni Disney+: el vídeo está cifrado (DRM), y saltarse eso
queda descartado. Lo que hace es ponerse encima de la página mientras la ves, con una
extensión de Chrome: los colores, la ventana de significado y las teclas de siempre.
[In English](../netflix.md)

| | Qué necesitas |
|---|---|
| **Netflix** | La extensión de LinguaMiner. |
| **Disney+** | La extensión de LinguaMiner y otra más, [asbplayer](https://github.com/asbplayer/asbplayer), que es gratis. |

Antes, [instala LinguaMiner](install-guide.md). También necesitas Chrome o un navegador
hecho a partir de él (Edge, Brave…). La página **Streaming**, en la barra lateral de
LinguaMiner, tiene estos mismos pasos y los va marcando.

## Netflix

### Añade la extensión, una sola vez

Está en camino a la Chrome Web Store. Cuando Google la publique, la página **Streaming**
tendrá un botón para añadirla. Mientras tanto:

1. En Chrome, abre `chrome://extensions` y activa **Modo de desarrollador**, arriba a la
   derecha.
2. Pulsa **Cargar descomprimida** y elige la carpeta `extension` de LinguaMiner. El botón
   **Abrir la carpeta** de la página Streaming te la enseña.
3. Deja su icono a la vista: pulsa la pieza de puzle, arriba a la derecha de Chrome, y luego
   la chincheta de LinguaMiner. Te hará falta para las tarjetas.

Cuando te pases a la de la tienda, quita esta en `chrome://extensions`: con las dos, solo
funciona una.

### Abre un episodio

Deja LinguaMiner abierto y pon algo en el idioma que estudias. La línea de LinguaMiner sale
sola sobre el vídeo, y los subtítulos de Netflix se esconden. Puedes minimizar LinguaMiner,
pero si lo cierras se va la línea.

### Tu primera tarjeta

Pon el ratón en una palabra y pulsa **Q**. Un aviso te pedirá **pulsar el icono de
LinguaMiner** en la barra de Chrome, o las teclas **Alt+Mayús+L** (**Opción+Mayús+L** en un
Mac), que van bien a pantalla completa. Sin ese clic, Chrome no deja que una extensión grabe
la pestaña.

- La primera vez de todas, Chrome también pide permiso. Acéptalo y, si el aviso lo dice,
  pulsa el icono una vez más.
- Después es un clic por visita: vale mientras sigas en Netflix en esa pestaña, aunque
  cambies de episodio.

La frase suena una vez mientras se graban su voz y su imagen, y el vídeo vuelve a como lo
tenías.

Si ya tienes asbplayer, puedes dejarlo instalado. En Netflix no hace falta, y es mejor
tenerlo apagado ahí. Mientras esté conectado y no hayas pulsado el icono, graba él.

## Disney+

Ahí la extensión de LinguaMiner aún no puede leer los subtítulos, y los consigue asbplayer.
Se configura una sola vez:

1. **Carga la extensión de LinguaMiner desde su carpeta**,
   [como para Netflix](#netflix). La de la tienda, al principio, solo
   servirá para Netflix. Si la cargaste antes de que llegara Disney+, pulsa su flecha circular
   en `chrome://extensions` y recarga la pestaña de Disney+.
2. **Instala [asbplayer](https://chromewebstore.google.com/detail/asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab).**
   Se abre una pestaña de bienvenida: puedes cerrarla.
3. **Configúralo con un archivo.** En la página **Streaming**, en *Disney+, con asbplayer*,
   pulsa **Ajustes para asbplayer** para descargarlo. En Chrome, pulsa la pieza de puzle y
   luego asbplayer, ve a **Otros → Importar Ajustes** y elige `linguaminer-asbplayer.json`.
   Cambia sus ajustes de Anki y apaga sus subtítulos en todas las webs: si ya lo usabas con
   Anki, guarda antes lo tuyo con **Exportar Ajustes**.
4. **Abre un episodio** con el audio y los subtítulos en el idioma que estudias. Si la línea
   de LinguaMiner no sale, elige la pista a mano: **⌃ Control+Shift+F** en un Mac (Control,
   no ⌘) o **Ctrl+Shift+F** en Windows.

Los valores que cambia el archivo, por si prefieres ponerlos a mano, están en la
[guía en inglés](../netflix.md#what-the-settings-file-sets-or-set-it-by-hand) y en la propia
app, en *Configurarlo a mano*.

## Ver un episodio

- **Pasa el ratón por una palabra** para ver qué significa. El vídeo se pausa, y sigue cuando
  te apartas.
- **Pulsa una palabra** para dejar la ventana fija, y ahí crea la tarjeta o ábrela en el
  editor.
- **Lleva el ratón arriba** para ver cuánto entiendes del episodio y si es de tu nivel.
- **El icono de la extensión** apaga y enciende la línea, salvo cuando una tarjeta está
  esperando ese clic para grabar.

## Teclas

Son las del reproductor de LinguaMiner, con los cambios que hayas hecho en Ajustes.

| Tecla | Qué hace |
|---|---|
| Espacio | Pausa y sigue |
| A o ← · D o → | Línea anterior / siguiente |
| S o ↓ | Repite la línea |
| W o ↑ (con Shift, la traducción) | Esconde el subtítulo |
| Q / Shift+Q | Tarjeta directa a Anki / abre el editor, con la palabra bajo el ratón |
| 1–5 | Marca la palabra: nueva, aprendiendo, conocida… |
| E | Traducción debajo de la línea |
| P | Pausa al final de cada línea |
| R | Siguiente frase recomendada |
| C | Copia la línea |
| G | Todas las líneas del episodio, a la derecha |
| F | Pantalla completa |
| [ / ] | Adelanta o atrasa los subtítulos 0,1 s |
| K | Salta los silencios |
| ? | Todas las teclas |

Con la línea encendida, estas teclas son de LinguaMiner. Las de la web vuelven al apagarla.

## Si algo falla

| Qué ves | Qué hacer |
|---|---|
| **No sale la línea sobre el vídeo** | Mira que LinguaMiner esté abierto y que el icono de la extensión no diga *off*. Después recarga la página. |
| **«Netflix no tiene subtítulos en…»** | No todos los títulos los tienen en todos los idiomas. Prueba con otro, o mira en **Ajustes** qué idioma estudias. |
| **Netflix solo los tiene como imágenes** | No se pueden leer. Prueba con otro título. |
| **No se pudieron leer los subtítulos** | Enciéndelos en el menú de Netflix, en el idioma que estudias, y recarga la página. |
| **Una tarjeta sin voz ni imagen** | Faltó pulsar el icono: el aviso espera unos 25 segundos. Púlsalo cuando te lo pida la siguiente tarjeta. |
| **«Recarga la extensión de LinguaMiner»** | La app se actualizó y la extensión de la carpeta no. Pulsa la flecha circular de su tarjeta en `chrome://extensions` y recarga la página. La de la tienda la actualiza Chrome. |
| **En Disney+, «Conecta asbplayer»** | asbplayer está apagado o sin configurar: repasa [sus pasos](#disney). |

Netflix y Disney+ cambian su página de vez en cuando, y la línea puede dejar de salir hasta
que haya una actualización.

## Conviene saber

- **Anki puede estar cerrado.** Las tarjetas esperan en LinguaMiner, con su voz y su imagen.
- **Si LinguaMiner está cerrado**, la web funciona como siempre, con un aviso pequeño.
- **Todo se queda en este ordenador.** Ni otros aparatos ni otras webs pueden usar esto.

## Sin la extensión

También se puede [solo con asbplayer](#disney), en las dos webs. Cuando tiene los subtítulos
de un episodio y la extensión no los está enseñando, la página **Streaming** lo dice arriba,
con el título. Pulsa **Abrir aquí** para leerlos y hacer tarjetas en LinguaMiner; el vídeo
sigue en Chrome. La línea no sigue al vídeo: para eso está la extensión.
