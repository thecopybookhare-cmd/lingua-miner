---
title: Privacy policy
---

# Privacy policy

Last updated: 2027-01-02. *En español, más abajo.*

This covers the browser extension **LinguaMiner: Interactive Subtitles** and the
free, open source desktop app it belongs to, **LinguaMiner**.

In short: what you watch and the words you look up stay on your computer, unless you
choose to translate with your own DeepL key, or to have words explained by an AI model you
set up yourself. There are no accounts, no ads and no tracking, and the developer receives
nothing.

## English

### What the extension reads

Only while you watch something on Netflix (`www.netflix.com/watch/…`), and only while
it is turned on. The copy that comes with the app also works on Disney+
(`www.disneyplus.com/…/play/…`); the one in the Chrome Web Store, only on Netflix:

- the video's time, length, speed, and whether it is playing;
- the episode's number in the page address, and its title;
- the keys LinguaMiner uses, and clicks on LinguaMiner's line and windows;
- whether the mouse is near the top of the video, to show a bar there;
- the list of subtitle tracks and the text of the one in the language you study. It
  downloads that text from Netflix or Disney+, the same files their players use;
- on Disney+, the language of the sound, to pick between two tracks of the same language.

When you make a card, it also records that sentence: the sound of the tab and a small
moving picture of the video, only while the sentence plays (45 seconds at most). Chrome
asks you the first time, and you have to click the extension's icon once per visit.

It reads nothing else on the page. It also adds its own version and how it was installed,
so the app can tell you when it is out of date.

### On any other page

The copy that comes with the app also works on the videos of other pages; the one in the
Chrome Web Store doesn't. It reads nothing on them until you click its icon. Then, in that
tab, it reads:

- which videos there are, their time, length, speed and frames per second, and whether they are
  playing;
- the address and the title of the page. If the player belongs to another site, also that
  site's name, and its address once Chrome asks you and you say yes. Some players go on to
  one more site as they load, and Chrome doesn't tell LinguaMiner which. Only then does it
  ask for all sites, and with that yes it still reads nothing until you click its icon;
- the text of the subtitles the page has for its video. To find them it looks at the list of
  files the page has loaded, and downloads the subtitle ones again from where the page got
  them. If that isn't possible, it reads the lines as the page shows them;
- the same keys and clicks as on Netflix, and only while you use the video;
- a subtitle file, if you drop or choose one;
- the addresses of the video files the page has loaded. They go to the app only if you
  choose **Transcribe it here** or press **Sync**, and the app doesn't save them.

It goes on if you open another page of the same site in that tab, and stops when you go to
another site or close it. The app saves the title, the address and the subtitles with the
rest of your sessions. If you choose **Open it in LinguaMiner**, the app connects to that
site to open the video, as when you paste a link. If you choose **Transcribe it here**, the
app asks the sites of those addresses for the sound of the film, and writes the text on your
computer.

If you choose **Transcribe it here**, the app asks the site for the sound of the video, a
stretch at a time, saying it comes from that page and with your browser's name, but without
your cookies. It turns it into text on your computer and deletes each stretch as soon as it
is done. If you left it halfway, it goes on when you open that video again with LinguaMiner.

The permission you give for a player's site, or for all of them, stays in Chrome until you
take it away, in the extension's details in `chrome://extensions`.

### Where it goes

Only to the LinguaMiner app on the same computer, at `http://127.0.0.1` (port 8977
unless you change it). The extension never sends anything to the internet, to the
developer or to anyone else.

When you add it, and each time Chrome starts, it tells the app that it is installed, and
nothing else: that is how the app knows whether you still have to add it.

### What the extension stores

One setting, the app's port, in Chrome's storage on your computer.

### What it doesn't do

- It has no accounts, analytics, ads, cookies or tracking.
- It doesn't sell or share data.
- It doesn't download or decrypt the video or the sound of Netflix, Disney+ or any other
  protected video. The sound of other pages is only asked for if you choose to transcribe it
  or to sync its subtitles.
- It records nothing but the sentence of a card, when you make it, and, if you press **Sync**
  on a page that doesn't give its sound, up to 45 seconds of what is playing in that tab. If that
  isn't enough for the whole film, it records a few more bits like that one by itself, minutes
  apart, while you go on watching it. The app compares them with the subtitles on your computer
  and deletes them.

### The clipboard

It writes a line to the clipboard only when you ask it to copy one. It never reads
the clipboard.

### The LinguaMiner app

The app keeps your words, your sessions (with the titles of the episodes you watched)
and your cards on your computer. It talks to Anki and to asbplayer on the same
computer. It uses the internet only to:

- download language models and dictionaries, and download updates when you ask for them;
- look on GitHub once a week for a new version. GitHub sees your IP address, as any
  website does, and nothing about you or your use of the app. You can turn it off in
  Settings, under Updates;
- open a web video when you paste its link, from the site that hosts it;
- look a word up in the Catalan Wiktionary when you press that button. This is off
  unless you turn it on in Settings, and it sends only that word;
- look for subtitles on OpenSubtitles.com, only when you press **Search** in that box. It sends
  the name in the box, the season and the episode, and the language you study. If the page's
  address or title has the film's IMDb number, it sends that too, and for a film on your computer,
  a number worked out from its file that tells one copy from another. When you choose some
  subtitles, it asks for those. OpenSubtitles sees your IP address and that it is LinguaMiner
  asking, and has its own [privacy policy](https://www.opensubtitles.com/en/privacy);
- translate with DeepL if you add your own DeepL key in Settings. It then sends DeepL the
  line of each word you open and the sentence of each card, with the lines next to them.
  Without a key it sends nothing. The key is stored only on your computer, and you can
  remove it in Settings. DeepL has its own [privacy policy](https://www.deepl.com/en/privacy),
  and in [its terms](https://www.deepl.com/en/pro-license) it keeps the right to store what is
  sent with a free key;
- have a word explained by an AI model, if you set one up in Settings, and only each time you
  press "Explain it" or, if you also turn on "An explanation in every card", each time you make
  a card. It then sends the word or expression, its line, the line before, the
  line after, and which two languages you use, and nothing else. It goes to Anthropic, if
  you use your own Claude key ([privacy policy](https://www.anthropic.com/legal/privacy)); to
  Google, if you use your own Gemini key ([terms](https://ai.google.dev/gemini-api/terms): on
  the free plan it may use what is sent to improve its products, and people may read it);
  or to the address you typed: if that is a model on your own computer, it doesn't leave it.
  Until you set it up it sends nothing. The key is stored only on your computer, and you can
  remove it in Settings. The answers are stored there too, and in the notes of that word's
  card in Anki: if you sync Anki, they go with your cards.

Apart from that, it doesn't send what you watch, your words or your cards anywhere.

Netflix, Disney+, asbplayer and Anki are separate products, with their own privacy policies.

### Limited Use

The use of information received by this extension complies with the
[Chrome Web Store User Data Policy](https://developer.chrome.com/docs/webstore/program-policies/user-data-faq),
including the
[Limited Use requirements](https://developer.chrome.com/docs/webstore/program-policies/limited-use).

### Contact

Write to [linguaminer@gmail.com](mailto:linguaminer@gmail.com), or open an issue at
[github.com/thecopybookhare-cmd/lingua-miner/issues](https://github.com/thecopybookhare-cmd/lingua-miner/issues).

### Changes

Changes are published on this page, with their date.

## Español

En resumen: lo que ves y las palabras que buscas se quedan en tu ordenador, salvo que
elijas traducir con tu propia clave de DeepL, o que te explique las palabras un modelo de
IA que pongas tú. No hay cuentas, anuncios ni rastreo, y el desarrollador no recibe nada.

### Qué lee la extensión

Solo mientras ves algo en Netflix (`www.netflix.com/watch/…`) y solo si está
encendida. La copia que viene con la app funciona también en Disney+
(`www.disneyplus.com/…/play/…`); la de la Chrome Web Store, solo en Netflix:

- el tiempo del vídeo, su duración, su velocidad y si se está reproduciendo;
- el número del episodio, que va en la dirección de la página, y su título;
- las teclas que usa LinguaMiner y los clics en su línea y en sus ventanas;
- si el ratón está cerca de la parte de arriba del vídeo, para enseñar ahí una barra;
- la lista de pistas de subtítulos y el texto de la del idioma que estudias. Descarga ese
  texto de Netflix o de Disney+, los mismos archivos que usan sus reproductores;
- en Disney+, el idioma del sonido, para elegir entre dos pistas del mismo idioma.

Cuando haces una tarjeta, además graba esa frase: el sonido de la pestaña y una imagen
pequeña del vídeo en movimiento, solo mientras suena la frase (45 segundos como mucho).
Chrome te pregunta la primera vez, y hay que pulsar el icono de la extensión una vez en
cada visita.

No lee nada más de la página. Añade también su propia versión y cómo se instaló, para que
la app te avise si se ha quedado vieja.

### En cualquier otra página

La copia que viene con la app funciona también con los vídeos de otras páginas; la de la
Chrome Web Store, no. No lee nada en ellas hasta que pulsas su icono. Entonces, en esa
pestaña, lee:

- qué vídeos hay, su tiempo, su duración, su velocidad y si se están reproduciendo;
- la dirección y el título de la página. Si el reproductor es de otra web, también el nombre
  de esa web, y su dirección cuando Chrome te pregunta y dices que sí. Algunos reproductores
  pasan a otra web más al cargar, y Chrome no le dice a LinguaMiner a cuál. Solo entonces pide
  permiso para todas, y con ese sí tampoco lee nada hasta que pulsas su icono;
- el texto de los subtítulos que la página tiene para su vídeo. Para encontrarlos mira la lista
  de archivos que la página ha cargado, y descarga otra vez los de subtítulos de donde los sacó
  la página. Si no se puede, lee las líneas según las enseña la página;
- las mismas teclas y clics que en Netflix, y solo mientras usas el vídeo;
- un archivo de subtítulos, si lo sueltas o lo eliges;
- las direcciones de los archivos de vídeo que la página ha cargado. Solo llegan a la app si
  eliges **Transcribirlo aquí** o pulsas **Sincronizar**, y la app no las guarda.

Sigue si abres otra página de la misma web en esa pestaña, y se para cuando vas a otra web o
la cierras. La app guarda el título, la dirección y los subtítulos con el resto de tus
sesiones. Si eliges **Abrirlo en LinguaMiner**, la app se conecta a esa web para abrir el
vídeo, igual que cuando pegas un enlace. Si eliges **Transcribirlo aquí**, la app pide el
sonido de la película a las webs de esas direcciones, y escribe el texto en tu ordenador.

El permiso que das para la web de un reproductor, o para todas, se queda en Chrome hasta que
lo quites, en los detalles de la extensión, en `chrome://extensions`.

### Adónde va

Solo a la app LinguaMiner, en el mismo ordenador, en `http://127.0.0.1` (puerto 8977,
si no lo cambias). La extensión nunca envía nada a internet, ni al desarrollador, ni a
nadie más.

Al añadirla, y cada vez que se abre Chrome, le dice a la app que está instalada, y nada
más: así la app sabe si todavía te falta ponerla.

### Qué guarda la extensión

Un solo ajuste, el puerto de la app, en el almacenamiento de Chrome de tu ordenador.

### Lo que no hace

- No tiene cuentas, analítica, anuncios, cookies ni rastreo.
- No vende ni comparte datos.
- No descarga ni descifra el vídeo ni el sonido de Netflix, de Disney+ ni de ningún otro
  vídeo protegido. El sonido de otras páginas solo se pide si eliges transcribirlo o
  sincronizar sus subtítulos.
- No graba nada más que la frase de una tarjeta, cuando la haces, y, si pulsas **Sincronizar**
  en una página que no da su sonido, hasta 45 segundos de lo que suena en esa pestaña. La app
  lo compara con los subtítulos en tu ordenador y lo borra.

### El portapapeles

Escribe una línea en el portapapeles solo cuando le pides que la copie. Nunca lo lee.

### La app LinguaMiner

La app guarda en tu ordenador tus palabras, tus sesiones (con los títulos de los
episodios que viste) y tus tarjetas. Habla con Anki y con asbplayer en el mismo
ordenador. Usa internet solo para:

- descargar modelos de idioma y diccionarios, y las actualizaciones cuando tú lo pides;
- mirar en GitHub una vez por semana si hay una versión nueva. GitHub ve tu dirección IP,
  como cualquier página, y nada sobre ti ni sobre cómo usas la app. Puedes apagarlo en
  Ajustes, en Actualizaciones;
- abrir un vídeo de la web cuando pegas su enlace, desde la página que lo aloja;
- buscar una palabra en el Wikcionario catalán cuando pulsas ese botón. Está apagado si
  no lo enciendes en Ajustes, y envía solo esa palabra;
- buscar subtítulos en OpenSubtitles.com, solo cuando pulsas **Buscar** en esa caja. Envía el
  nombre que hay en la caja, la temporada y el capítulo, y el idioma que estudias. Si la dirección
  o el título de la página llevan el número de IMDb de la película, lo envía también, y de una
  película de tu ordenador, un número calculado con su archivo que distingue una copia de otra.
  Cuando eliges unos subtítulos, pide esos. OpenSubtitles ve tu dirección IP y que pregunta
  LinguaMiner, y tiene su propia [política de privacidad](https://www.opensubtitles.com/en/privacy);
- traducir con DeepL, si pones tu propia clave de DeepL en Ajustes. Entonces envía a DeepL
  la línea de cada palabra que abres y la frase de cada tarjeta, con las líneas de al lado.
  Sin clave no envía nada. La clave se guarda solo en tu ordenador y puedes quitarla en
  Ajustes. DeepL tiene su propia [política de privacidad](https://www.deepl.com/es/privacy), y
  en [sus condiciones](https://www.deepl.com/es/pro-license) se reserva el derecho de guardar lo
  que se envía con una clave gratis;
- que un modelo de IA te explique una palabra, si pones uno en Ajustes, y solo cada vez que
  pulsas «Explícamelo» o, si además activas «Una explicación en cada tarjeta», cada vez que creas
  una. Entonces envía la palabra o la expresión, su línea, la de antes, la
  de después y qué dos idiomas usas, y nada más. Va a Anthropic, si usas tu propia clave de
  Claude ([política de privacidad](https://www.anthropic.com/legal/privacy)); a Google, si
  usas tu propia clave de Gemini ([condiciones](https://ai.google.dev/gemini-api/terms): en el
  plan gratis puede usar lo que se envía para mejorar sus productos, y pueden leerlo
  personas); o a la dirección que escribiste: si es un modelo en tu ordenador, no sale de él. Mientras no lo
  pongas no envía nada. La clave se guarda solo en tu ordenador, y puedes quitarla en
  Ajustes. Las respuestas también se guardan ahí, y en las notas de la tarjeta de esa palabra
  en Anki: si sincronizas Anki, van con tus tarjetas.

Fuera de eso, no envía a ningún sitio lo que ves, tus palabras ni tus tarjetas.

Netflix, Disney+, asbplayer y Anki son productos aparte, con sus propias políticas.

### Uso limitado

El uso de la información que recibe esta extensión cumple la
[Chrome Web Store User Data Policy](https://developer.chrome.com/docs/webstore/program-policies/user-data-faq),
incluidos los requisitos de
[«Limited Use»](https://developer.chrome.com/docs/webstore/program-policies/limited-use).

### Contacto

Escribe a [linguaminer@gmail.com](mailto:linguaminer@gmail.com) o abre una incidencia en
[github.com/thecopybookhare-cmd/lingua-miner/issues](https://github.com/thecopybookhare-cmd/lingua-miner/issues).

### Cambios

Los cambios se publican en esta misma página, con su fecha.
