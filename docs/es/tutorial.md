# Cómo se usa LinguaMiner

Un recorrido por todo lo que hace la app, en el orden en que te lo vas a encontrar. Cada
parte tiene su imagen, así que puedes ir mirándolas y leer solo lo que necesites. En las
imágenes la app sale en inglés; aquí los botones se llaman como en la app en español.
[In English](../tutorial.md)

¿Aún no la tienes instalada? Empieza por la
[guía de instalación, paso a paso](install-guide.md), y luego vuelve.

- [1. Traer un vídeo](#1-traer-un-vídeo)
- [2. Conseguir los subtítulos](#2-conseguir-los-subtítulos)
- [3. Entender los colores](#3-entender-los-colores)
- [4. Hacer una tarjeta](#4-hacer-una-tarjeta)
- [5. Leer libros y artículos](#5-leer-libros-y-artículos)
- [6. Moverte por la transcripción](#6-moverte-por-la-transcripción)
- [7. El panel de palabras y tu nivel](#7-el-panel-de-palabras-y-tu-nivel)
- [8. Audio condensado](#8-audio-condensado)
- [9. Traer las palabras que ya sabes](#9-traer-las-palabras-que-ya-sabes)
- [10. Ajustes que conviene conocer](#10-ajustes-que-conviene-conocer)
- [11. Mejores traducciones, y una IA que te lo explica](#11-mejores-traducciones-y-una-ia-que-te-lo-explica)
- [12. Atajos de teclado](#12-atajos-de-teclado)

---

## 1. Traer un vídeo

![La biblioteca](../tutorial/01-library.webp)

**En Chrome, en cualquier página.** Es la forma principal. Netflix, Disney+ o cualquier página
con un reproductor: con la [extensión del navegador](netflix.md), LinguaMiner se pone encima
del vídeo, con los subtítulos de la página o, si no tiene, con los que escribe escuchándolo.
En Netflix y Disney+ sale solo; en las demás, pulsa su icono.

**Dónde encontrar contenido**, en la portada, tiene una lista de webs con vídeos en el idioma
que estudias. Pulsa una y se abre en Chrome. Son solo ideas: cualquier otra página funciona
igual.

Si tienes el archivo o el enlace, hay tres formas más, más abajo en **Biblioteca**:

**Abrir archivo** sirve para un mp4, un mkv, un mp3 o un archivo de subtítulos de tu equipo.

**Ver online** acepta un enlace de YouTube, un `.mp4` directo o un stream HLS (`.m3u8`). No se
descarga nada: se reproduce desde su sitio, y de ahí salen el audio y la imagen de las
tarjetas. Es la forma más rápida de probar la app.

**Importar** descarga antes el vídeo, con una barra de progreso. Úsalo para verlo en HD sin
internet, o si el enlace se corta.

Los pódcast y la radio también valen: copia el enlace del episodio y pégalo en *Ver online*.
Lo que solo tiene audio se convierte en una sesión normal; lo único que falta es la imagen
del vídeo en la tarjeta.

## 2. Conseguir los subtítulos

Si el vídeo ya trae subtítulos, LinguaMiner los usa y puedes empezar a hacer tarjetas
enseguida. En la biblioteca, cada vídeo dice de dónde han salido: los de YouTube, los
automáticos de YouTube, tu propio `.srt` o ninguno todavía.

Si no hay, pulsa **Transcribir**. Si los hay y no te gustan, abre **Más** y elige
**Transcribir en vez de estos subtítulos…**

- Elige **small** para una prueba rápida. Se nota que acierta menos, pero acaba pronto.
- **large-v3** acierta más, pero es muy lento: horas por episodio en la mayoría de
  ordenadores. El catalán tiene además un modelo propio, igual de lento.
- La primera vez se descarga el modelo: unos 0,5 GB el small y 3 GB el large-v3. Después ya
  está en tu ordenador.

**Transcribir sustituye los subtítulos que hubiera.** Es a propósito: si los automáticos no
sirven, no tienes que borrar el vídeo y empezar de nuevo. El estado de tus palabras se guarda
por palabra, no por archivo de subtítulos, así que volver a transcribir nunca te hace perder
el vocabulario que ya habías marcado.

> **Las líneas llegan mientras miras.** Whisper empieza por donde va el vídeo y sigue hasta el
> final; lo que ya has visto va lo último. Solo en el primer cuarto de la película lo completa
> antes, en cuanto hay líneas para los diez minutos siguientes. Las primeras salen en un minuto
> más o menos (la primera vez también tiene que cargar el modelo) y el resto va llegando
> mientras ves el vídeo: no hace falta esperar al porcentaje. Pulsa Transcribir **una vez**; si
> saltas hacia delante, te sigue. Cerrar el vídeo no pierde nada: si vuelves a pulsar
> Transcribir, continúa donde se quedó.

También puedes poner tu propio `.srt` cuando quieras, con **⋯ → Adjuntar subtítulos…** Es lo que
buscas cuando encuentras un archivo de subtítulos mejor que el de la web. Si había una
transcripción en marcha, se para: mandan los tuyos.

## 3. Entender los colores

![Estados de las palabras y recomendaciones](../tutorial/02-colors.webp)

Cada palabra del subtítulo tiene un color según lo que sabes:

| Cómo se ve | Qué significa |
|---|---|
| subrayado rojo | nueva: nunca la has marcado |
| resaltado amarillo | aprendiendo: está en Anki, pero aún no ha madurado |
| sin marca | conocida |
| apagada | ignorada: le has dicho a la app que no pregunte más |
| **subrayado verde sobre un fondo claro** | **recomendada: haz la tarjeta de esta** |

El verde es lo que más conviene entender. Una palabra solo se resalta cuando se cumplen tres
cosas a la vez: no la sabes, es **lo bastante frecuente como para que valga la pena** y **no es
un nombre propio**.

Esa última regla importa más de lo que parece. Los datos de frecuencia te dirán tan tranquilos
que el nombre de un personaje es de las palabras más comunes de la serie: es verdad, y no
sirve de nada. La versión que solo miraba si había «una palabra desconocida en la frase» se
pasaba el rato recomendando nombres.

Cuánto de frecuente tiene que ser depende de tu nivel. Se elige en
**Ajustes → Recomendaciones → Palabras recomendadas**, desde **Muy frecuentes** (solo las que
más te van a servir) hasta **Todas (menos nombres)**. Empieza por lo más estricto y ábrelo a
medida que crezca tu vocabulario.

Arriba, en la barra de título de la ventana, ves qué porcentaje de todo el vídeo conoces ya y
cuántas palabras nuevas quedan.

## 4. Hacer una tarjeta

![Hacer la tarjeta de una palabra](../tutorial/03-mining.webp)

Pon el ratón en una palabra, o púlsala. Sale una ventana con lo que significa, qué tipo de
palabra es, si es frecuente y la frase traducida. Si forma parte de una expresión, la
expresión va primero. Los verbos en catalán, francés y español tienen el botón
**Conjugación**, con la forma que has pulsado marcada en la tabla. **Más sobre esta
palabra** tiene frases de ejemplo de tus propios vídeos.

Desde ahí:

- **Q** o **Crear tarjeta** la manda directa a Anki.
- Si pulsas uno de los significados, la tarjeta se hace con ese.
- **⇧Q** o **Editar antes** abre el editor, por si quieres corregir algún campo. Ahí, **⏎** la
  envía.
- Las teclas del **1** al **5** cambian el estado de la palabra sin hacer tarjeta, para cuando
  te das cuenta de que ya la sabías.
- Arrastra por varias palabras para hacer la tarjeta de una expresión entera.

La tarjeta llega a Anki con el audio de esa frase, recortado con ffmpeg, una imagen del vídeo,
la frase, la traducción, el lema de la palabra y qué tipo de palabra es.

**Si Anki está cerrado, no se pierde nada.** Las tarjetas esperan en tu ordenador y se envían
solas la próxima vez que la app vea Anki abierto.

### Qué llega a Anki

![La tarjeta: delante, la palabra, la frase, la escena y la voz; detrás, la traducción](../screenshots/anki-card.webp)

Delante van la frase, un **clip animado** del momento (no una foto fija) y el audio de esa
línea. Detrás se añaden la palabra y la frase en tu idioma, el episodio y el minuto de donde
salió, y si la palabra es frecuente.

**Una tarjeta de la palabra o de la frase.** Debajo de los significados, elige **Palabra** o
**Frase**. La de frase pregunta la frase entera, con la palabra marcada. Las siguientes serán
así hasta que lo cambies.

**Definiciones en vez de traducciones.** En **Ajustes → Anki → Detrás de la tarjeta**, elige
**Solo la definición**. Si estudias inglés, sale en inglés.

**Tu propio tipo de nota.** Si ya tienes uno, elígelo en **Ajustes → Anki** y comprueba que
cada cosa va en su campo.

**Revisar tus tarjetas antiguas.** LinguaMiner entiende ahora mejor algunas palabras que
antes. En **Ajustes → Anki → Mis tarjetas antiguas**, **Revisar** te enseña las que hoy dirían
otra cosa; marca las que quieras y cámbialas en Anki. Tus repasos siguen igual y se puede
deshacer.

## 5. Leer libros y artículos

![Leer un libro, con los mismos colores que en los subtítulos](../screenshots/reader.webp)

Todo lo anterior funciona también con textos. **Abrir libro**, en la página **Lector**, acepta un
`.txt` o un `.epub` y lo convierte en una sesión como cualquier otra: los mismos colores de la
parte 3, la misma ventana de la parte 4 y las mismas tarjetas en Anki.

Un EPUB se lee en el orden que marca el propio libro, así que los capítulos salen como toca y
no como estén guardados dentro del archivo. Los scripts, los estilos y las etiquetas se
quitan: queda solo el texto.

El texto se parte en frases y se reparte en **páginas**, sin romper los párrafos, para que se
lea como un libro y no como una lista de subtítulos. La app recuerda la página en la que te
quedaste: al volver a abrir una novela, sigues donde estabas.

### Tarjetas de un libro

Igual que en la parte 4, con dos diferencias: no hay imagen del vídeo, y el audio de la frase
lo dice la voz neuronal de **Piper**, porque no hay sonido de donde recortarlo. Al pie de la
tarjeta van el título del libro y el número de la frase, en vez del minuto.

### Frase a frase

![Frase a frase: una sola frase, con su audio](../screenshots/reader-sentence.webp)

El botón del bocadillo te pone delante una sola frase cada vez, y el del altavoz, a su lado, la
lee en voz alta. Va bien cuando un párrafo es denso y quieres ir más despacio. Con `S` (o `↓`)
la vuelves a oír.

### Pasar de página

El interruptor de debajo de la página, **Al pasar de página, marcar el resto como conocido**, es
la idea en la que se basa LingQ: cuando acabas una página, lo que no has pulsado es, en
principio, lo que has entendido. Eso pasa a *conocida*, y la página siguiente te enseña solo lo
que es nuevo de verdad.

Viene **apagado**, y cuando lo enciendes se diferencia del de LingQ en tres cosas que importan:

- Te dice cuántas palabras ha cambiado, siempre.
- El aviso tiene un botón **Deshacer**.
- Nunca toca un estado que hayas puesto tú. Una palabra que marcaste como *aprendiendo* se
  queda en *aprendiendo*.

LingQ lo hace sin decir nada, y por eso sus usuarios acaban sin fiarse de su propio número de
palabras conocidas. Si prefieres seguir marcando a mano, déjalo apagado y no pasa nada.

### Teclas del lector

Las mismas que en el reproductor: `A`/`←` y `D`/`→` pasan de página, `1`–`5` cambian el estado de
la palabra, `Q` hace la tarjeta de la palabra que tienes bajo el ratón y `S` lee la frase.

### Lo que no acepta

No se pueden abrir `.pdf`, `.docx` ni `.mobi`. Si tienes un PDF, exporta o copia antes el texto a
un `.txt`.

## 6. Moverte por la transcripción

![El navegador de subtítulos](../tutorial/04-transcript.webp)

Pulsa **G** para ver la transcripción entera en un panel lateral. Pulsa cualquier línea para ir
directamente a ella. Las que tienen una palabra recomendada están marcadas: puedes bajar por la
lista y elegir las que valen la pena, en vez de verlo todo seguido.

**R** salta a la siguiente frase recomendada. Es la forma más rápida de sacar tarjetas de un
episodio que ya has visto.

Para moverte también tienes **A** y **D**, que van a la frase anterior y a la siguiente; **S**,
que repite la actual; y **P**, que se para al acabar
cada línea: con **S** la vuelves a oír las veces que quieras y con **D** pasas a la siguiente.

## 7. El panel de palabras y tu nivel

![El panel de palabras](../tutorial/05-words.webp)

La pestaña **Palabras** tiene todas las del vídeo, agrupadas según lo comunes que son en el
idioma: de la 1 a la 100, de la 101 a la 300, y así.

Haz clic en una palabra para ver su entrada del diccionario. Con el clic derecho pasa de
conocida a nueva, y al revés.

**Establecer nivel de vocabulario** es lo más útil para quien empieza. Te enseña las palabras más
usadas del idioma en listas: de la 1 a la 100, de la 101 a la 200 y así, hasta 15.000. Toca las
que no sepas y sigue, hasta llegar a una lista donde casi todo sea nuevo. Entonces marca como
conocidas las que has ido pasando, para que la app no te resalte *el*, *y* o *porque* desde el
primer día. También te dice más o menos cuántas palabras sabes. Se puede deshacer, y la próxima
vez se abre por donde lo dejaste.

Las listas van agrupadas de A1 a C2, y puedes ir directamente a cualquiera. Toma los niveles como
una orientación. Hasta B2 siguen las mediciones de Milton y Alexiou con estudiantes de inglés
(2009), y C1 y C2 siguen a Milton (2022): unas 1.500 palabras para A1, 2.500 para A2, 3.500 para
B1, 5.000 para B2, 8.000 para C1 y más para C2. En otros idiomas pueden hacer falta menos palabras
para el mismo nivel.

## 8. Audio condensado

**Audio condensado** saca un MP3 solo con los diálogos de un episodio, sin los silencios ni la
música. Un capítulo de 50 minutos se suele quedar en unos 20.

Es para escuchar mientras haces otra cosa: con los auriculares de camino al trabajo, o como
segunda vuelta a algo de lo que ya has sacado tarjetas. Antes hace falta la transcripción, porque
es lo que le dice a la app dónde se habla.

En el reproductor, la tecla **K** hace lo mismo sobre la marcha: salta los huecos entre líneas
mientras miras.

## 9. Traer las palabras que ya sabes

Si ya estudias este idioma en Anki, no empieces de cero. Ve a la página **Tu nivel**, busca *Carga
lo que ya sabes* y, en *Desde tu mazo de Anki*, elige uno de tus mazos. Solo cuentan las tarjetas
que has estudiado: con un intervalo de 21 días o más, la palabra pasa a conocida; con menos, a
aprendiendo. Las tarjetas nuevas se quedan fuera.

No tienes que decir en qué campo está la palabra. En cada tipo de nota, la app elige el campo
donde hay palabras del idioma que estudias, así que también sirve un mazo que empieza por el número
de la tarjeta o que tiene la traducción delante. Al acabar te dice qué campo ha leído.

No toca las palabras que ya tienen un estado, con una excepción: si más adelante vuelves a importar
el mazo, las que estabas aprendiendo y cuyas tarjetas ya han madurado pasan a conocidas. Las
palabras de las tarjetas que haces en la app se siguen actualizando solas con tus repasos de Anki,
pero las de un mazo importado solo cambian cuando lo importas otra vez. Si pones a mano el estado de
una palabra, esa actualización la deja como la pusiste.

¿Prefieres empezar por frecuencia? En el mismo sitio tienes **Por frecuencia → Elegir…**: pasa
listas de las palabras más usadas hasta que dejes de conocerlas (también está en la pestaña
*Palabras* del reproductor, como **Establecer nivel de vocabulario**). ¿Vienes de Migaku, jpdb o
LingQ? **Desde otra app → Importar…** acepta el vocabulario que exportan.

## 10. Ajustes que conviene conocer

![Los ajustes](../tutorial/06-settings.webp)

**Idioma de la interfaz** es el de tu sistema, si no lo cambias. Está en español, catalán e inglés.

**Idioma de estudio** es el que aprendes. Se cambia aquí o arriba en la barra lateral, junto a su
bandera: los vídeos, las palabras y las tarjetas de cada idioma van por separado. Cada uno descarga su
traductor, su diccionario y su voz la primera vez que lo eliges. Si falta el tuyo, mira
[cómo se añade un idioma](../adding-a-language.md) (en inglés).

**Traducir a** es el idioma del reverso de tus tarjetas: español o inglés, según lo que permita el
idioma que estudias. El ruso solo se traduce al inglés, porque no existe ningún modelo de ruso a
español.

**Palabras recomendadas** es la frecuencia mínima de la que habla la parte 3.

**Modo compartir** abre la app a tu red local o a tu Tailscale, para usarla desde el navegador de tu
móvil o del de un amigo. Viene apagado y no tiene contraseña, así que enciéndelo solo con gente de
confianza.

**Actualizaciones** trae la última versión sin tocar una terminal.

**Traducción con DeepL** y **Explícamelo, con IA** están en el capítulo siguiente.

## 11. Mejores traducciones, y una IA que te lo explica

![Lo que da cada una, en Tutoriales](../tutorial/next-level-es.webp)

La app funciona entera sin esto. Pero con dos claves, que puedes empezar a usar gratis, le sacas más
a cada frase:

- **DeepL** traduce mejor, sobre todo cómo habla la gente. La frase que traduce lleva «DeepL» al
  lado.
- **Gemini**, la IA de Google, pone el botón **Explícamelo** en cada palabra: te cuenta qué significa
  en esa línea y por qué se dice así, y lo guarda en las notas de la tarjeta.

Pulsa **Activar paso a paso**, en **Tutoriales** o en **Ajustes**. Se abre una ventana con los tres
pasos dibujados: abrir su página, copiar la clave y pegarla. Se comprueba sola.

![Los tres pasos, en la app](../tutorial/next-explain-es.webp)

Antes de poner la clave, la ventana dice qué se envía a cada servicio y qué da el plan gratis.
[Todo con detalle, y cómo usar Claude, OpenAI o un modelo en tu propio ordenador](next-level.md).

## 12. Atajos de teclado

Son los de Migaku, y las letras se pueden cambiar en **Ajustes → Atajos de teclado**.

| Tecla | Qué hace |
|---|---|
| `A` / `←` | frase anterior |
| `D` / `→` | frase siguiente |
| `S` / `↓` | repite esta frase |
| `Q` | hace la tarjeta de la palabra que tienes bajo el ratón |
| `⇧Q` | abre el editor de la tarjeta |
| `1`–`5` | cambia el estado de la palabra |
| `R` | va a la siguiente frase recomendada |
| `W` | esconde los subtítulos |
| `E` | subtítulo dual |
| `V` | enseña la traducción de esta línea, si está difuminada |
| `⇧V` | difumina la traducción, o deja de difuminarla |
| `K` | reproducción condensada |
| `G` | panel de la transcripción |
| `P` | se para al acabar cada línea |
| `T` | dictado: escribe cada línea según la oyes |
| `F` | pantalla completa |
| `espacio` | reproduce / pausa |
| `[` `]` | adelanta o atrasa un poco los subtítulos |
| `Y` | los subtítulos van antes o después: los sincroniza |
| `⏎` | envía la tarjeta |
| `Esc` | cierra lo que esté abierto |
| `?` | esta lista, en la app |

**En el lector**, las mismas teclas pasan de página, cambian el estado de las palabras, hacen
tarjetas y leen la frase en voz alta. Las que necesitan un vídeo (pausa, subtítulos, reproducción
condensada, pantalla completa) ahí no hacen nada.

---

**También hay un recorrido narrado**, de tres minutos:
[youtu.be/_Iu7WcnNXAo](https://youtu.be/_Iu7WcnNXAo). Se grabó con una versión anterior, así que
algunos botones han cambiado de sitio.

¿Algo no se entiende, o la app hace algo que esta página no explica?
[Cuéntanoslo](https://github.com/thecopybookhare-cmd/lingua-miner/issues), en español si quieres: lo
que falta en esta guía también es un fallo.
