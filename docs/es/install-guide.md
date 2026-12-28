# Instalar LinguaMiner, paso a paso

Para quien nunca ha instalado algo así. Calcula unos 10 minutos, casi todo esperar.
[In English](../install-guide.md)

- [Lista antes de empezar](#lista-antes-de-empezar): lo que hace falta, con sus enlaces.
- [Windows](#windows): pegas una línea.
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

## Lista antes de empezar

Lo que hace falta. La app enseña esta misma lista en **Tutoriales** y marca cada cosa cuando
ya la tienes.

| | Qué hace | ¿Te hace falta? |
|---|---|---|
| **LinguaMiner** ([Windows](#windows), [Mac](#mac)) | Pone el vídeo, te enseña las palabras y hace las tarjetas. Funciona en tu ordenador, sin cuenta. | Sí |
| **[Anki](https://apps.ankiweb.net)** | Guarda las tarjetas y decide cuándo te toca repasarlas. | Sí, pero puede esperar a que tengas tarjetas |
| **AnkiConnect**, un complemento de Anki: código `2055492159` | Hace que las tarjetas entren solas en Anki. [Cómo se pone](#anki-donde-van-las-tarjetas) | Recomendado |
| **[Chrome](https://www.google.com/chrome/)**, Edge o Brave | Donde ves Netflix, Disney+ y las demás webs. | Solo para vídeos de internet |
| **La extensión de LinguaMiner** | Pone los subtítulos encima del vídeo y graba la voz y la imagen de cada tarjeta. [Cómo se pone](netflix.md) | Solo para vídeos de internet |
| **DeepL y una IA** | Mejores traducciones, y cada palabra explicada. [Cómo se consiguen](next-level.md) | Opcional |

---

## Windows

### 1. Abre PowerShell

Pulsa la tecla `Windows`, escribe `powershell` y pulsa `Intro`. Sale una ventana con
texto. Solo es un sitio donde pegar una línea, y solo te hará falta esta vez.

### 2. Pega esta línea y pulsa Intro

```powershell
winget install --id Git.Git -e --source winget --accept-source-agreements --accept-package-agreements; $env:Path += ";$env:ProgramFiles\Git\cmd;$env:LOCALAPPDATA\Programs\Git\cmd"; git clone --depth 1 https://github.com/thecopybookhare-cmd/lingua-miner "$HOME\LinguaMiner"; git -C "$HOME\LinguaMiner" pull --ff-only; & "$HOME\LinguaMiner\LinguaMiner-Setup.cmd"
```

Cópiala entera, haz clic derecho dentro de la ventana para pegarla y pulsa `Intro`.

Si tu equipo no tiene Git, Windows te pide permiso para instalarlo: pulsa *Sí*. Después
tarda unos minutos. Deja la ventana abierta hasta que diga *Done!* («listo»).

Qué hace esa línea: instala [Git](https://git-scm.com), el programa que descarga el
código, desde el catálogo de Microsoft; descarga LinguaMiner de la página del proyecto en
GitHub a la carpeta `LinguaMiner`, dentro de tu carpeta de usuario; y ejecuta
[el instalador que viene ahí](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/install.ps1).
No apaga ninguna protección. Si tu antivirus da el nombre de una amenaza, déjalo
activado y [cuéntanoslo](https://github.com/thecopybookhare-cmd/lingua-miner/issues).

### 3. Ya está

LinguaMiner se abre sola. Para otro día tiene un icono en el escritorio y otro en el menú
Inicio. La ventana de PowerShell se puede cerrar.

### Para quitarla

1. Cierra LinguaMiner y borra la carpeta `LinguaMiner` de tu carpeta de usuario, y el
   icono del escritorio.
2. Tus palabras y tarjetas se quedan. Para borrarlas también, pulsa `Windows + R`,
   escribe `%APPDATA%`, pulsa `Intro` y borra la carpeta `LinguaMiner` que hay ahí.

<details><summary>¿Ya tienes LinguaMiner?</summary>

Ciérrala y pega la misma línea: actualiza tu copia y pone el icono nuevo. PowerShell dice
que la carpeta ya existe, y sigue. Tus palabras, tarjetas y ajustes están en otro sitio y
no se tocan.
</details>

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
| En el Mac, la ventana dice que la descarga no terminó | Comprueba tu conexión y pulsa *Reintentar*, o ábrela más tarde: sigue donde se quedó |
| Windows da el nombre de una amenaza al instalar | Deja el antivirus activado y [dinos](https://github.com/thecopybookhare-cmd/lingua-miner/issues) el nombre que le da, en *Seguridad de Windows → Historial de protección* |
| En Windows, PowerShell dice que no reconoce *winget* | Instala o actualiza [Instalador de aplicación](https://apps.microsoft.com/detail/9nblggh4nns1), de la Microsoft Store, y pega la línea otra vez |
| En Windows, se para a la mitad | Comprueba tu conexión y pega la misma línea otra vez: sigue donde se quedó |
| Se abre en el navegador, en una página que empieza por `localhost`, y los botones dejan de funcionar | Se cerró la ventana negra que la mantiene abierta. Usa el icono de LinguaMiner del escritorio: la abre en su propia ventana, sin navegador |
| La app dice que Anki no responde | Abre Anki, comprueba que tiene AnkiConnect y pulsa el aviso para volver a mirar |
| Las traducciones salen vacías | Ve a **Tutoriales → Abrir la guía de instalación**, al paso *Idioma*, y pulsa *Descargar* |
| La transcripción parece parada | La barra dice qué está haciendo: pedir el sonido, pasarlo a texto. Mientras no hay nada que medir se mueve sin número; después dice cuánto falta. Pulsa *Transcribir* **una vez** y déjala |
| Un vídeo no se reproduce | Los `.mkv` se convierten solos al importarlos: dale un momento |

¿Sigue sin ir? [Cuéntanoslo](https://github.com/thecopybookhare-cmd/lingua-miner/issues),
en español si quieres, o escribe a
[linguaminer@gmail.com](mailto:linguaminer@gmail.com).

---

## Actualizarla

Ve a **Ajustes → Actualizaciones → Buscar actualizaciones**. Se actualiza sola. En el Mac
se cierra unos minutos y vuelve a abrirse. En Windows, ciérrala y ábrela otra vez; si dice
que hace falta el instalador, ciérrala y pega de nuevo la línea del
[paso 2](#windows).
