# Plan de lanzamiento

Qué queda, en orden, y quién lo hace. Los pasos técnicos del día están en
[2026-12-24-publicar-1.46.0.md](2026-12-24-publicar-1.46.0.md).

## 1. Probar (antes de publicar)

| Quién | Qué | Por qué |
|---|---|---|
| El usuario | Usar la 1.46.0 unos días con Netflix. **Disney+: probado el 24-dic, funciona** | Cambia casi todo lo de los significados |
| Alguien con Windows | Instalar en Windows el `LinguaMiner-Setup.exe` de prueba (caduca el 31-dic) | Es el primer instalador; nadie lo ha abierto en un Windows de verdad |
| El CI | **Hecho el 24-dic:** la 1.46.0 en un Mac y un Windows limpios | Instalar, abrir, actualizar, usar y desinstalar; Defender no encontró nada |
| Alguien con otro Mac | Pegar la línea de instalar | El aviso de macOS no se puede reproducir en el CI |

## 2. Publicar (con el «súbela»)

1. PR, CI, fusión y versión 1.46.0.
2. Comprobar que se descargan el .exe y la app de Mac. Hasta entonces no se anuncia.
3. Enviar la extensión a la Chrome Web Store, solo para Netflix.
4. Cuando Google la apruebe: poner su enlace en la guía (quita dos pasos) y volver
   a grabar `00-guide`.

## 3. Compartir, primero en pequeño

Diez o veinte personas que estudien **catalán desde el español**: es lo que no hay
gratis en otro sitio. Mirar dónde se atascan antes de ir a foros grandes.

- Se dice: gratis, código abierto, traduce en tu ordenador, tarjetas con la voz y
  la escena, catalán con 3Cat. Netflix, YouTube, 3Cat, RTVE Play, archivos y libros.
- No se dice: «el Migaku gratis» (ya hay varios), ni Prime Video. Disney+, como novedad
  que todavía pide cargar la extensión desde la carpeta.

## 4. Después

1. La capa sobre YouTube, en youtube.com. Hoy YouTube funciona pegando el enlace; con
   la capa no haría falta, y quien no tiene Netflix (también el revisor de Google)
   podría probar la extensión gratis. asbplayer ya detecta sus subtítulos; falta saber
   si también los automáticos.
2. Prime Video y HBO Max. Antes, la prueba a mano: página Streaming → «Abrir aquí», que
   sale arriba cuando asbplayer tiene los subtítulos. Cada web nueva en la copia de la
   tienda pide otra revisión: mejor juntar Disney+, YouTube y Prime en una.
3. Firma de Windows (SignPath, gratis para código abierto) y de Apple (99 USD al
   año), si hay gente que la use.
4. Mac con Intel, y frases nuevas de inglés para medir.

## Cómo están las traducciones

Palabras cuya tarjeta sale bien, sin DeepL ni el traductor de macOS:

| | Al empezar el 24-dic | 1.46.0 |
|---|---|---|
| Francés (350) | 82 % | 96 % |
| Alemán (149) | 79 % | 98 % |
| Catalán (153) | 82 % | 96 % |
| Inglés (156) | 86 % | 94 % |

Son las frases con las que se ajustó, así que en una serie cualquiera será algo
menos. En frases que no se usaron: francés 91 → 100 % (74 palabras), alemán 97 → 97
(35), catalán 88 → 98 (42).

Falla todavía: argot con varios sentidos («piquer»), modismos que no están en
`app/idioms.py`, y la traducción de la línea entera cuando es muy coloquial.
