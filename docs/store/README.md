# Publicar la extensión en la Chrome Web Store

Los pasos, en orden, y cada texto que pide Google, listo para copiar (GitHub
pone el botón de copiar en cada bloque).

El panel puede salir en español o en inglés. Aquí va el nombre en inglés, que es
el de la documentación de Google; en español, la casilla está en el mismo sitio.

## 0. Antes de nada

- El código de la extensión tiene que estar en la rama `main`. Si no, la página
  de privacidad no existe y no hay paquete que subir.
- Al entrar en `main`, GitHub crea sola una release que se llama **«Extension
  \<versión\> for the Chrome Web Store»**. Está en
  [Releases](https://github.com/thecopybookhare-cmd/lingua-miner/releases).
- Abre la [página de privacidad](https://thecopybookhare-cmd.github.io/lingua-miner/privacy.html)
  y comprueba que se ve.
- En el repositorio, el botón **Watch** tiene que estar en **All activity**, o en
  **Custom → Releases**. Así te llega un correo cada vez que hay un paquete nuevo.

## 1. La cuenta (una sola vez)

1. Crea una [cuenta de Google](https://accounts.google.com/signup) solo para
   LinguaMiner, con una dirección que no lleve tu nombre: se verá en la ficha.
   **El correo de la cuenta no se puede cambiar después.**
   - Pon tu correo de siempre como correo de recuperación.
   - Activa la verificación en dos pasos: sin ella no deja publicar.
   - En Gmail, **Ajustes → Reenvío**, reenvía todo a tu correo de siempre: a esta
     cuenta llegan los avisos de la tienda.
2. Entra en el [panel de desarrollador](https://chrome.google.com/webstore/devconsole),
   acepta el acuerdo y paga el registro (5 USD, una vez).
3. En **Account**:
   - **Publisher name**: sale en la ficha como autor. Puede ser un seudónimo:

     ```text
     LinguaMiner
     ```

   - **El correo de contacto** hay que verificarlo, y se ve en la ficha. Puede ser
     distinto del de la cuenta, que no se enseña:

     ```text
     linguaminer@gmail.com
     ```

   - Activa los avisos por correo de cuando algo se publica.

## 2. ¿Comerciante o no? (*trader / non-trader*)

Lo pide la ley europea, y la respuesta es tuya: es una declaración legal.

- **Non-trader**: lo haces fuera de tu profesión o negocio. La ficha avisa de que
  no se aplican los derechos del consumidor. Es lo habitual en un proyecto
  gratuito y sin ingresos.
- **Trader**: lo haces como parte de tu actividad profesional. Google verifica tu
  nombre legal y tus datos de contacto, y **los enseña en la ficha**.

## 3. Subir el paquete

1. En [Releases](https://github.com/thecopybookhare-cmd/lingua-miner/releases),
   abre la última **«Extension \<versión\> for the Chrome Web Store»** y descarga
   `linguaminer-extension-<versión>.zip`. No lo descomprimas.
2. En el panel: **Add new item → Choose file**, elige el .zip y **Upload**.

El nombre y la frase corta ya van dentro del paquete, en español y en inglés.

## 4. La ficha (*Store listing*)

Arriba hay un selector de idioma. Rellena primero el inglés y luego el español.

### Descripción en inglés

```text
Learn a language with the shows you already watch. This extension puts LinguaMiner's subtitles on top of the Netflix player: hover a word to see what it means, and turn it into an Anki card with one key.

WHAT YOU GET
• Every word in the subtitles is clickable: meaning, part of speech, how common it is and the translation of the whole line.
• Colours that follow you: new words, words you are learning and words you know.
• One key makes an Anki card with the sentence, its translation, the actor's voice and the scene. Another one opens the editor first.
• How much of the episode you understand, at the top of the video.
• All the lines of the episode in a list, repeat a line, pause at the end of each one, and more, from the keyboard.

WHAT YOU NEED
This extension is the browser half of LinguaMiner and does nothing on its own. You also need:
1. LinguaMiner, a free and open source app for Windows, macOS and Linux. It runs on your computer and has to be open while you watch.
2. Chrome or another Chromium browser, and your own Netflix account.
A guide inside the app sets everything up step by step: https://thecopybookhare-cmd.github.io/lingua-miner/extension.html

Today it works on Netflix.

PRIVACY
The extension only talks to the app on the same computer, and what you watch and look up stays there. If you choose to translate with DeepL, using your own key, the app sends those lines to DeepL. If you set up an AI model to explain words, the app sends it the word and its lines when you press the button. No accounts, no ads, no tracking. It records only the sentence of a card, when you make it, and never downloads or decrypts any video.

LinguaMiner is open source (MIT): https://github.com/thecopybookhare-cmd/lingua-miner

LinguaMiner is not affiliated with or endorsed by Netflix. Netflix is a trademark of Netflix, Inc.
```

### Descripción en español

```text
Aprende un idioma con las series que ya ves. Esta extensión pone los subtítulos de LinguaMiner encima del reproductor de Netflix: pasa el ratón por una palabra para ver qué significa y conviértela en una tarjeta de Anki con una tecla.

QUÉ HACE
• Cada palabra de los subtítulos se puede pulsar: significado, tipo de palabra, si es frecuente y la traducción de la frase entera.
• Colores que van contigo: palabras nuevas, las que estás aprendiendo y las que ya sabes.
• Una tecla crea la tarjeta de Anki con la frase, su traducción, la voz del actor y la escena. Otra abre antes el editor.
• Cuánto entiendes del episodio, arriba del vídeo.
• Todas las frases del episodio en una lista, repetir una frase, pausar al final de cada una y más, con el teclado.

QUÉ HACE FALTA
Esta extensión es la mitad de navegador de LinguaMiner y sola no hace nada. También necesitas:
1. LinguaMiner, una app gratuita y de código abierto para Windows, macOS y Linux. Funciona en tu ordenador y tiene que estar abierta mientras ves la serie.
2. Chrome u otro navegador Chromium, y tu cuenta de Netflix.
Una guía dentro de la app te lo deja listo paso a paso: https://thecopybookhare-cmd.github.io/lingua-miner/extension.html

Hoy funciona en Netflix.

PRIVACIDAD
La extensión solo habla con la app, en el mismo ordenador, y lo que ves y lo que buscas se queda ahí. Si eliges traducir con DeepL, con tu propia clave, la app envía esas frases a DeepL. Si pones un modelo de IA para que te explique las palabras, la app le envía la palabra y sus líneas cuando pulsas el botón. Sin cuentas, sin anuncios y sin rastreo. Solo graba la frase de una tarjeta, cuando la haces, y nunca descarga ni descifra ningún vídeo.

LinguaMiner es de código abierto (MIT): https://github.com/thecopybookhare-cmd/lingua-miner

LinguaMiner no está afiliado a Netflix ni cuenta con su respaldo. Netflix es una marca de Netflix, Inc.
```

### Lo demás de la ficha

- **Categoría:** Education.
- **Idioma:** el que estés rellenando.
- **Mature content:** no.
- **Official URL:** déjalo sin elegir.
- **Homepage URL:**

  ```text
  https://thecopybookhare-cmd.github.io/lingua-miner/
  ```

- **Support URL:**

  ```text
  https://github.com/thecopybookhare-cmd/lingua-miner/issues
  ```

### Las imágenes

Están en esta carpeta. Para bajar una, ábrela y pulsa **Download raw file**.

| Casilla | Archivo |
|---|---|
| Icono de la tienda (128×128) | [icon-128.png](icon-128.png) |
| Mosaico pequeño (440×280) | [promo-440x280.png](promo-440x280.png) |
| Mosaico grande (*marquee*) y vídeo | Se dejan vacíos |
| Capturas en inglés, en este orden | [1](screenshot-1-en.png), [2](screenshot-2-en.png), [3](screenshot-3-en.png), [4](screenshot-4-en.png) |
| Capturas en español, en este orden | [1](screenshot-1-es.png), [2](screenshot-2-es.png), [3](screenshot-3-es.png), [4](screenshot-4-es.png) |

Las capturas van en **Localized screenshots**, cada idioma con las suyas.

## 5. La privacidad (*Privacy*)

Los textos van en inglés, porque los leen los revisores. Debajo de cada uno está
lo que dice.

**Single purpose description**

```text
LinguaMiner shows the subtitles of the LinguaMiner desktop app, which runs on the user's own computer, on top of a video platform's player (today, Netflix), so that the user can look up words while watching and make flashcards with the app's keys.
```

> Enseña los subtítulos de la app de escritorio encima del reproductor, para
> buscar palabras mientras ves la serie y crear tarjetas.

**Permissions justification: `storage`**

```text
It stores one setting: the port of the LinguaMiner app on the user's computer (8977 by default), so the extension knows where to find it. Nothing else is stored.
```

> Guarda un solo ajuste: el puerto de la app en tu ordenador.

**Permissions justification: `offscreen`**

```text
Chrome doesn't let a service worker record. When the user makes a flashcard, the extension opens an offscreen document (reason USER_MEDIA) that records that one sentence, a few seconds, and closes it right after.
```

> La página invisible donde se graba la frase de una tarjeta. Se cierra al acabar.

**Permissions justification: `tabCapture`** (opcional: se pide con la primera tarjeta)

```text
It is optional and requested only when the user makes their first flashcard and clicks the extension's icon. It records the current tab while one sentence plays, to put the actor's voice and a small moving picture of the scene on the user's own card. The recording goes to the LinguaMiner app on the same computer and nowhere else.
```

> Graba la pestaña mientras suena una frase, para la voz y la imagen de la tarjeta.

**Host permission justification: `netflix.com`**

```text
The content scripts run only on https://www.netflix.com/*. On watch pages they read the episode's title and the time and state of the <video> element to show the right subtitle line, hide Netflix's own subtitles while LinguaMiner's are on screen and the player's controls while the sentence of a card is recorded, pass LinguaMiner's keys and the clicks on its line to the app, and play, pause, change the speed or jump to a line when the user asks. Jumping goes through Netflix's own player (page.js, in the MAIN world), because changing currentTime from outside stops Netflix with error M7375. page-subs.js reads the list of subtitle tracks and the text file of the one in the user's language. No video or audio is downloaded or decrypted.
```

> Solo corre en netflix.com. Lee el título del episodio y el tiempo del vídeo, esconde
> los subtítulos de Netflix mientras se ven los de LinguaMiner y los controles mientras
> graba la frase de una tarjeta, pasa las teclas a la app y mueve el vídeo cuando lo
> pides. Lee el texto de los subtítulos en tu idioma. No descarga ni descifra vídeo ni
> sonido.

**Remote code:** marca **No, I am not using remote code**. Si aun así pide una
explicación:

```text
All the extension's code is in the package. The interface is a page of the user's own LinguaMiner app, loaded from http://127.0.0.1 in an iframe with no access to the extension's APIs. They only exchange messages with a fixed set of commands.
```

**Data usage.** En la primera lista, marca estos tres tipos y ninguno más. La
extensión no saca nada de tu ordenador (la app sí manda líneas a DeepL, o al
modelo de IA que las explica, si alguien lo pone en Ajustes), y es mejor declarar de más
que de menos:

- el historial de navegación (*Web history*): el número y el título del episodio;
- la actividad del usuario (*User activity*): las teclas y los clics que usa la
  capa;
- el contenido de la web (*Website content*): el título y el tiempo del vídeo, el texto
  de los subtítulos y la frase grabada de cada tarjeta.

En la segunda lista, marca todas las casillas: que no vendes los datos, que no los
usas para otra cosa y que no sirven para decidir créditos. Las tres son verdad.

**Privacy policy**

```text
https://thecopybookhare-cmd.github.io/lingua-miner/privacy.html
```

## 6. La distribución (*Distribution*)

- Gratis.
- **Visibility: Public** es lo que recomiendo. Con **Unlisted** solo la instala
  quien tenga el enlace. La revisión es la misma, y se puede cambiar después.
- **All regions**.

## 7. Las instrucciones para el revisor (*Test instructions*)

Usuario y contraseña: vacíos. **No pongas los tuyos de Netflix.** En las
instrucciones:

```text
Browser half of LinguaMiner, a free open source desktop app. To test it: 1) install and open the app (https://github.com/thecopybookhare-cmd/lingua-miner, docs/install-guide.md); 2) open a Netflix episode with subtitles in the language chosen in the app (needs a subscription); 3) press Q to make a card, and click the extension's icon when it asks. The app's Streaming page guides you. Without the app, the extension only shows a note asking to open it: that is expected.
```

Si la casilla deja escribir más, añade esto:

```text
The interface is loaded from http://127.0.0.1 in an iframe inside overlay.html, with no access to the extension's APIs. It talks to the extension only through postMessage, with a fixed set of commands: play, pause, seek, rate, fullscreen, copy, record and hear. The last one listens to a bit of the tab to put subtitles on time, and does nothing on Netflix. The app also says which keys and areas of the screen it is using, and which language it wants the subtitles in. page.js does one thing: it seeks with Netflix's own player.
```

## 8. Enviar a revisión

1. Pulsa **Submit for Review**. Si está en gris, el panel dice qué falta.
2. En la ventana que sale, deja marcado que se publique sola al aprobarse.

Google dice que suele tardar unos días y que puede llegar a unas semanas. Si pasan
más de tres, se les puede escribir desde el panel.

## 9. Cuando la publiquen

Te llega un correo. Apunta **la dirección de la ficha y la versión
publicada**, y la app enseñará el botón para instalarla desde la tienda.

## 10. Si la rechazan

No se pierde nada: ni la cuenta ni la ficha. El correo dice el motivo: se
corrige y se vuelve a enviar.

## 11. Cada versión nueva

1. Te llega un correo de GitHub con una release **«Extension \<versión\> for the
   Chrome Web Store»**. Si han salido varias, usa la más nueva.
2. Descarga su .zip.
3. En el panel, abre LinguaMiner → **Package → Upload New Package** → elige el
   .zip → **Submit for Review**.
4. Cuando Google la publique, se apunta la versión en `app/config.py`, como dice
   [CONTRIBUTING.md](../../CONTRIBUTING.md).

La app puede actualizarse sin que cambie la extensión: entonces no llega correo y
no hay nada que subir.

## 12. Quita la copia de la carpeta

Cuando tengas la de la tienda, entra en `chrome://extensions` y quita la otra
LinguaMiner, la que cargaste desde la carpeta. Con las dos a la vez funciona, pero
solo trabaja una.

---

## Para quien mantiene el repositorio

Después de cada publicación, en un commit a `main`:

1. Rellena las tres constantes `EXTENSION_STORE_*` de
   [app/config.py](../../app/config.py): la dirección de la ficha, la versión
   publicada y su huella. La huella está en las notas de la release que se subió
   (`Fingerprint: …`). Con eso, la guía y la página Streaming de la app cambian solas
   «Cargar descomprimida» por el botón de la tienda.
2. Solo la primera vez, pon el enlace de la ficha en el
   [README](../../README.md) y en [docs/netflix.md](../netflix.md).

Si cambia el aspecto de la app, se rehacen las imágenes con
[scripts/store_assets](../../scripts/store_assets/README.md) y se cambian en el
panel. Si cambia lo que lee la extensión, hay que cambiar a la vez
[la política](../privacy.md) y los textos del punto 5.
