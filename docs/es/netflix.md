# Netflix y Disney+ con LinguaMiner

LinguaMiner no puede abrir Netflix ni Disney+: el vídeo está cifrado (DRM), y saltarse eso
queda descartado. Lo que hace es ponerse encima de la página mientras la ves, con dos
extensiones de Chrome. [In English](../netflix.md)

- **LinguaMiner: Interactive Subtitles** pone la línea de subtítulos de LinguaMiner sobre
  el vídeo, con los colores, la ventana de significado y las teclas de siempre.
- **[asbplayer](https://github.com/asbplayer/asbplayer)** (gratis, de otra persona) lee los
  subtítulos de la web y graba la voz y la imagen de cada línea para la tarjeta.

| | Qué necesitas |
|---|---|
| **Netflix** | Los pasos de abajo. |
| **Disney+** | Los mismos pasos, con la extensión de LinguaMiner cargada desde su carpeta (paso 4). La de la tienda, al principio, solo servirá para Netflix. Si la cargaste antes de que llegara Disney+, pulsa su flecha circular en `chrome://extensions` y recarga la pestaña de Disney+. |

## Configurarlo, una sola vez

Antes, [instala LinguaMiner](install-guide.md). La página **Streaming**, en la barra
lateral, abre una guía con estos pasos y marca cada uno cuando está hecho.

1. **Usa Chrome** (o Edge, Brave…). En Firefox, asbplayer no puede grabar la voz.
2. **Instala [asbplayer](https://chromewebstore.google.com/detail/asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab).**
   Se abre una pestaña de bienvenida: puedes cerrarla.
3. **Configúralo con un archivo.** En la guía, pulsa **Ajustes para asbplayer** y guarda el
   archivo. En Chrome, pulsa la pieza de puzle (arriba a la derecha) y luego asbplayer. Ve a
   **Otros → Importar Ajustes** y elige `linguaminer-asbplayer.json`. Si ya usabas asbplayer
   con Anki, guarda antes lo tuyo con **Exportar Ajustes**.
4. **Añade la extensión de LinguaMiner.** Está en camino a la Chrome Web Store; cuando Google
   la publique, la guía tendrá un botón para añadirla. Mientras tanto:
   1. Abre `chrome://extensions` y activa **Modo de desarrollador**, arriba a la derecha.
   2. Pulsa **Cargar descomprimida** y elige la carpeta `extension` de LinguaMiner. El botón
      **Abrir la carpeta** de la guía te la enseña.

   Esta copia funciona en Netflix y en Disney+. Cuando te pases a la de la tienda, quita esta en `chrome://extensions`: con las dos, solo
   funciona una.
5. **Comprueba el idioma.** El que estudias en LinguaMiner tiene que ser el de la serie. Si
   los subtítulos están en otro, te avisa.

Deja LinguaMiner abierto mientras ves la serie. Puedes minimizarlo, pero si lo cierras se
van los subtítulos. Anki sí puede estar cerrado: las tarjetas esperan.

## Ver un episodio

En Netflix o Disney+, pon el audio y los subtítulos en el idioma que estudias. La línea de LinguaMiner
sale sobre el vídeo, y los subtítulos de la web se esconden. Si no sale, elige la pista a
mano: **⌃ Control+Shift+F** en un Mac (Control, no ⌘) o **Ctrl+Shift+F** en Windows.

- **Pasa el ratón por una palabra** para ver qué significa. El vídeo se pausa, y sigue cuando
  te apartas.
- **Pulsa una palabra** para dejar la ventana fija, y ahí crea la tarjeta o ábrela en el
  editor.
- **Lleva el ratón arriba** para ver cuánto entiendes del episodio y si es de tu nivel.
- **El icono de la extensión**, en la barra de Chrome, apaga y enciende la línea.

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

## Qué esperar

- **Cada tarjeta repite su línea una vez**, porque asbplayer la graba mientras suena. Son de
  2 a 5 segundos.
- **Si LinguaMiner está cerrado**, la web funciona como siempre, con un aviso pequeño.
- **Si asbplayer no está conectado**, la tarjeta sale sin voz ni imagen, y LinguaMiner lo
  dice.
- **Netflix y Disney+ cambian su página de vez en cuando.** Si los subtítulos dejan de salir, suele hacer
  falta una versión nueva de asbplayer. Chrome la actualiza sola.
- **La extensión cargada desde la carpeta no se actualiza sola:** cuando LinguaMiner se
  actualice, pulsa la flecha circular de su tarjeta en `chrome://extensions`.

Los valores que cambia el archivo de ajustes, por si prefieres ponerlos a mano, están en la
[guía en inglés](../netflix.md#what-the-settings-file-sets-or-set-it-by-hand) y en la propia
app, en *Configurarlo a mano*.

## Sin la extensión

También se puede solo con asbplayer. Cuando tiene los subtítulos de un episodio y la
extensión no los está enseñando, la página **Streaming** lo dice arriba, con el título. Pulsa
**Abrir aquí** para leerlos y hacer tarjetas en LinguaMiner; el vídeo sigue en Chrome. La
línea no sigue al vídeo: para eso está la extensión.
