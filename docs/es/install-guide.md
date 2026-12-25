# Instalar LinguaMiner, paso a paso

Para quien nunca ha instalado algo así. Calcula unos 10 minutos, casi todo esperar.
[In English](../install-guide.md)

- [Windows](#windows): descargas un archivo y lo abres.
- [Mac](#mac): pegas una línea.
- [Anki](#anki-donde-van-las-tarjetas): donde van tus tarjetas.
- [Netflix y Disney+](netflix.md): solo si quieres usarlo ahí.

## Lo que necesita tu ordenador

| | |
|---|---|
| **Windows** | Windows 10 (versión 1809) o Windows 11, de 64 bits, y unos 1,5 GB libres |
| **Mac** | Chip de Apple (M1 o posterior), macOS 14 o posterior y unos 1,5 GB libres |

Aparte, cada idioma ocupa unos cientos de MB, y transcribir vídeos sin subtítulos,
al menos otros 500.

## Qué hace cada pieza

| Pieza | Qué hace | ¿Te hace falta? |
|---|---|---|
| **LinguaMiner** | Pone el vídeo, te enseña las palabras y hace las tarjetas. Funciona en tu ordenador, sin cuenta. | Sí |
| **Anki** | Guarda las tarjetas y decide cuándo te toca repasarlas. | Sí, pero puede esperar a que tengas tarjetas |
| **La extensión del navegador** | Pone los subtítulos de LinguaMiner encima del vídeo y graba la voz y la imagen de cada tarjeta. | Solo para Netflix y Disney+ |
| **asbplayer** | Consigue los subtítulos de Disney+. Es la extensión de otra persona, y es gratis. | Solo para Disney+ |

---

## Windows

### 1. Descarga el instalador

[**LinguaMiner-Setup.exe**](https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest/download/LinguaMiner-Setup.exe)

El navegador puede avisarte de que el archivo «no se descarga habitualmente». Elige
*Conservar*.

### 2. Ábrelo

Puede salir una ventana azul que dice *Windows protegió su PC*. Pulsa *Más
información* y después *Ejecutar de todas formas*.

Sale porque el instalador todavía no está firmado: la firma es un certificado que le
dice a Windows quién hizo el archivo ([política de firma](../code-signing.md), en inglés). No significa que haya encontrado algo malo. El
[código con el que se hace](https://github.com/thecopybookhare-cmd/lingua-miner/tree/main/installer/windows)
es público, y lo compila GitHub, no el ordenador de nadie. Si tu antivirus da el
nombre de una amenaza concreta, eso es distinto: déjalo activado y
[cuéntanoslo](https://github.com/thecopybookhare-cmd/lingua-miner/issues).

### 3. Pulsa Instalar y espera

Descarga lo que la app necesita, que tarda unos minutos. Al terminar abre LinguaMiner
y deja un icono en el escritorio y otro en el menú Inicio. No hacen falta permisos de
administrador.

Para quitarla: *Configuración → Aplicaciones → LinguaMiner → Desinstalar*. Te pregunta
antes de borrar tus palabras y tarjetas.

---

## Mac

Para saber si el tuyo sirve, abre el menú de la manzana → *Acerca de este Mac*: el chip
tiene que ser de Apple (M1, M2…) y el macOS, 14 o posterior. En los Mac con Intel no
funciona por ahora.

### 1. Abre la Terminal

Pulsa `⌘ Espacio`, escribe `terminal` y pulsa `Intro`. Sale una ventana con texto. Solo
es un sitio donde pegar una línea, y solo te hará falta esta vez.

### 2. Pega esta línea y pulsa Intro

```bash
curl -LsSf https://raw.githubusercontent.com/thecopybookhare-cmd/lingua-miner/main/bootstrap.sh | bash
```

Cópiala entera, haz clic en la ventana de la Terminal, pega (`⌘V`) y pulsa `Intro`.

macOS puede avisar de un posible software malicioso y no pegar la línea. Pulsa el botón
de pegar de todos modos. Sale cuando alguien que casi nunca usa la Terminal pega algo
copiado de una web, diga lo que diga el texto, porque hay estafas que funcionan así.
Hace bien en avisar, así que aquí está
[lo que ejecuta esa línea](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/bootstrap.sh):
descarga LinguaMiner de la página del proyecto en GitHub, comprueba que es el archivo
publicado y lo pone en tu carpeta de aplicaciones. Nunca te pide la contraseña.

### 3. Espera a la app

LinguaMiner se abre en su propia ventana y descarga lo que necesita, que tarda unos
minutos. Ya puedes cerrar la Terminal. Cuando acaba, la app se abre sola.

### 4. Para abrirla otro día

Pulsa `⌘ Espacio`, escribe `LinguaMiner` y pulsa `Intro`.

### Para quitarla

1. Cierra LinguaMiner. En el Finder, pulsa `⇧ ⌘ G`, pega `~/Applications` y pulsa
   `Intro`. Lleva *LinguaMiner* a la papelera.
2. Pulsa otra vez `⇧ ⌘ G`, pega `~/Library/Application Support` y pulsa `Intro`. Lleva a
   la papelera la carpeta *LinguaMinerProgram*: es lo que descargó la app.
3. Tus palabras, tarjetas y vídeos, y los modelos descargados, están en la carpeta
   *LinguaMiner*, al lado. Déjala si piensas volver. Lo que ya enviaste a Anki se queda
   en Anki.

---

## La primera vez que la abres

La app abre una guía que va contigo paso a paso. Explica qué hace cada pieza, te pregunta
qué idioma estudias y te ayuda a hacer la primera tarjeta. Al final conecta Anki y, si
quieres Netflix o Disney+, añade la extensión del navegador.

Puedes cerrarla y abrirla otra vez desde **Tutoriales**. Conviene saber que:

- **La app sale en el idioma de tu sistema** (español, catalán o inglés). Se cambia en
  **Ajustes → Idioma**.
- **Solo descarga lo del idioma que elijas.**
- **La primera vez que pulsas *Transcribir* descarga su modelo**, unos 0,5 GB. El que
  viene puesto es el rápido: un episodio de 45 minutos tarda unos diez en un portátil
  reciente. Los de más calidad son mucho más lentos: horas por episodio.

---

## Anki, donde van las tarjetas

**La forma fácil:** instala [Anki](https://apps.ankiweb.net) y, cuando tengas algunas
tarjetas, ve a **Ajustes → Anki → Tarjetas a .apkg → Exportar**. Abre el archivo y Anki
las importa, en el ordenador, en AnkiDroid o en AnkiMobile. Si importas el mismo archivo
otra vez, actualiza las tarjetas sin repetirlas.

**La forma automática**, para que las tarjetas entren solas y dejen de marcarse las
palabras que ya sabes:

1. Instala [Anki](https://apps.ankiweb.net) y ábrelo.
2. En Anki, ve a *Herramientas → Complementos → Obtener complementos*.
3. Pega el código `2055492159` y acepta. Es **AnkiConnect**, por donde LinguaMiner habla
   con Anki.
4. **Cierra Anki y vuelve a abrirlo.**

Deja Anki abierto mientras haces tarjetas. Si está cerrado, esperan dentro de LinguaMiner
y entran la próxima vez que lo vea abierto. No se pierde nada.

---

## Si algo falla

| Lo que ves | Qué hacer |
|---|---|
| La ventana de instalación dice que la descarga no terminó | Comprueba tu conexión y pulsa *Reintentar*, o ábrela más tarde: sigue donde se quedó |
| Windows dice que el instalador es un troyano, o lo borra | Deja el antivirus activado y [dinos](https://github.com/thecopybookhare-cmd/lingua-miner/issues) el nombre que le da, en *Seguridad de Windows → Historial de protección* |
| La app dice que Anki no responde | Abre Anki, comprueba que tiene AnkiConnect y pulsa el aviso para volver a mirar |
| Las traducciones salen vacías | Ve a **Tutoriales → Abrir la guía de instalación**, al paso *Idioma*, y pulsa *Descargar* |
| La transcripción parece parada | No lo está: con un episodio de 50 minutos, la barra tarda uno o dos en moverse. Después dice cuánto falta. Pulsa *Transcribir* **una vez** y déjala |
| Un vídeo no se reproduce | Los `.mkv` se convierten solos al importarlos: dale un momento |

¿Sigue sin ir? [Cuéntanoslo](https://github.com/thecopybookhare-cmd/lingua-miner/issues),
en español si quieres, o escribe a
[linguaminer@gmail.com](mailto:linguaminer@gmail.com).

---

## Actualizarla

Ve a **Ajustes → Actualizaciones → Buscar actualizaciones**. Se actualiza sola: se cierra
unos minutos y vuelve a abrirse.
