# Lleva LinguaMiner al siguiente nivel

LinguaMiner funciona entero sin nada de esto. Pero con una o dos claves, que puedes conseguir
gratis, traduce mejor y te explica por qué se dice así cada palabra.
[In English](../next-level.md)

| | Qué ganas | Qué cuesta |
|---|---|---|
| [**DeepL**](#1-mejores-traducciones-con-deepl) | Frases mejor traducidas, sobre todo las coloquiales | Gratis para empezar y sin tarjeta: un millón de caracteres, una sola vez |
| [**Explícamelo, con Gemini**](#2-que-te-lo-explique-una-ia-con-gemini) | Un botón en cada palabra que te cuenta qué significa en esa línea y por qué se dice así | Tiene plan gratis, con un límite de uso |
| [**Explícamelo, con otra IA**](#3-o-la-ia-que-tú-prefieras) | Lo mismo, con Claude, OpenAI, OpenRouter… o un modelo en tu ordenador | Depende de cuál elijas |

Puedes poner solo una, las dos o ninguna, y quitarlas cuando quieras.

![Lo que da cada una, en Tutoriales](../tutorial/next-level-es.webp)

La app te lleva con dibujos: pulsa **Activar paso a paso**. Está en **Tutoriales**, en **Ajustes** y
al final de la guía de instalación. Aquí está lo mismo, con más detalle.

**¿Qué es una clave de API?** Una contraseña larga que te da un servicio para que un programa,
en este caso LinguaMiner, lo use en tu nombre. No la compartas ni la publiques. LinguaMiner la
guarda solo en tu ordenador.

## 1. Mejores traducciones, con DeepL

DeepL entiende mejor el contexto y el lenguaje de la calle. Con tu clave, traduce la línea de
cada palabra que abres y la frase de cada tarjeta.

1. Entra en [deepl.com/en/developers](https://www.deepl.com/en/developers) y pulsa **Get a free
   API key**. Si ya usas su traductor con una cuenta, sal de ella primero: la de la API es otra.
2. Crea la cuenta. Para el plan gratis, DeepL no pide tarjeta.
3. En tu cuenta, abre [**API Keys & Limits**](https://www.deepl.com/your-account/keys) y copia la
   clave. Si no hay ninguna, pulsa **Create key**.
4. Pégala en LinguaMiner. Se comprueba sola.

![Los tres pasos de DeepL, en la app](../tutorial/next-deepl-es.webp)

Desde ese momento, las frases que traduzca llevan «DeepL» al lado. Cuánto llevas usado está en
**Ajustes → Traducción con DeepL**.

**¿Para cuánto da?** El millón de caracteres son unas 25.000 líneas de subtítulo. Es un total:
no se renueva cada mes. Si se acaba, no se rompe nada: vuelve a traducir la app.

## 2. Que te lo explique una IA, con Gemini

Al abrir una palabra tendrás el botón **Explícamelo**. Te cuenta en dos o tres frases qué
significa en esa línea y por qué se dice así, y lo guarda en las notas de su tarjeta.

1. Entra en [aistudio.google.com/apikey](https://aistudio.google.com/apikey) con tu cuenta de
   Google y acepta las condiciones.
2. Si es tu primera vez, Google ya te ha creado una clave. Si no ves ninguna, pulsa **Create API
   key**. Cópiala.
3. Pégala en LinguaMiner. Se comprueba, y el modelo se pone solo.

![Los tres pasos de Gemini, en la app](../tutorial/next-explain-es.webp)

Abre cualquier palabra y pulsa **Explícamelo**. Si quieres otro modelo, está en **Ajustes →
Explícamelo, con IA → Cambiar de IA o de modelo**.

Si la quieres en todas tus tarjetas sin pulsar nada, activa **Una explicación en cada tarjeta**, en
el mismo apartado. La tarjeta se crea igual de rápido, y la explicación llega a sus notas un momento
después.

**Antes de usarlo, conviene saber:**

- Google pide tener 18 años o más, y ofrece estas claves pensando en desarrolladores. Aquí están
  [sus condiciones](https://ai.google.dev/gemini-api/terms).
- En el plan gratis, Google puede usar lo que envías para mejorar sus productos, y puede leerlo
  una persona. En el Espacio Económico Europeo, Suiza y el Reino Unido se aplican las condiciones
  de datos del plan de pago, que no lo permiten.
- El plan gratis tiene un límite de uso, que Google cambia de vez en cuando. El tuyo está en
  [Google AI Studio](https://aistudio.google.com/rate-limit). Si llegas, espera o elige otro
  modelo.

## 3. O la IA que tú prefieras

«Explícamelo» no depende de Gemini. En **Ajustes → Explícamelo, con IA**, pulsa **Otra IA** y elige
en «Quién lo explica»:

**Claude, con tu clave.** Crea una en
[platform.claude.com](https://platform.claude.com/settings/keys), pégala y elige el modelo. Pagas
a Anthropic por lo que usas.

**Un modelo en tu ordenador u otro servicio.** Sirve cualquiera que hable como la API de OpenAI.
Escribe su dirección, tu clave y el modelo:

| Servicio | Dirección | Clave | |
|---|---|---|---|
| OpenAI | `https://api.openai.com/v1` | [Crear](https://platform.openai.com/api-keys) | Se paga por adelantado. Va aparte de ChatGPT |
| OpenRouter | `https://openrouter.ai/api/v1` | [Crear](https://openrouter.ai/settings/keys) | Muchos modelos con una sola clave. Los que acaban en `:free` son gratis, con un límite al día |
| Groq | `https://api.groq.com/openai/v1` | [Crear](https://console.groq.com/keys) | Tiene plan gratis, con límites |
| Mistral | `https://api.mistral.ai/v1` | [Crear](https://console.mistral.ai/api-keys) | Mira en su página qué plan necesitas |
| [Ollama](https://ollama.com/download) | `http://localhost:11434/v1` | No hace falta | En tu ordenador |
| [LM Studio](https://lmstudio.ai) | `http://localhost:1234/v1` | No hace falta | En tu ordenador |

Con los dos últimos, el modelo está en tu propio ordenador: es gratis, funciona sin internet y
nada sale de él. A cambio, hay que descargar un modelo de varios gigas, y los pequeños explican
peor.

## Si algo falla

| Qué ves | Qué hacer |
|---|---|
| «DeepL no reconoce esa clave» | Cópiala entera otra vez desde **API Keys & Limits**. Tiene que ser de la API, no la contraseña de tu cuenta |
| «Se acabó el cupo de DeepL» | Mientras tanto traduce la app. No tienes que hacer nada |
| «Gemini no acepta la clave» | Si la acabas de crear, espera un minuto y prueba otra vez: las nuevas tardan un poco en activarse |
| «Has llegado al límite de Gemini por ahora» | Prueba más tarde o elige otro modelo en Ajustes |
| «Gemini está saturado ahora» | Es cosa del servicio. Prueba otra vez en un momento |
| «Tu cuenta se ha quedado sin saldo» | Ese servicio se paga por adelantado: recarga tu cuenta o elige otro |
| No sale el botón «Explícamelo» | Mira en Ajustes que ponga «Activo», y vuelve a abrir la palabra |

## Qué se envía

- **A DeepL**, la línea de cada palabra que abres y la frase de cada tarjeta, con las líneas de
  al lado. En [sus condiciones](https://www.deepl.com/es/pro-license), se reserva el derecho de
  guardar lo que se envía con una clave gratis.
- **A la IA**, solo cuando pulsas «Explícamelo», o al crear una tarjeta si activaste «Una
  explicación en cada tarjeta»: la palabra, su línea, la de antes, la de después y
  tus dos idiomas.
- **A quien hace LinguaMiner, nada.** Más en la [política de privacidad](../privacy.md#español).

Para quitar una clave: **Ajustes → Quitar la clave**, en DeepL, o **Quitar**, en Explícamelo. Si
además quieres que deje de valer, bórrala en la página donde la creaste.

Los planes, precios y botones de estos servicios son de diciembre de 2026 y pueden cambiar. Si algo
ya no es así, [cuéntanoslo](https://github.com/thecopybookhare-cmd/lingua-miner/issues).
