# Vocabulario que ya sabes: leer bien el mazo de Anki, y el nivel en Ajustes

**Fecha:** 2026-12-02. **Estado:** aprobado («dale, hazlo así y pon el nivel en Ajustes»).

## Por qué

El usuario quería ubicar su nivel de francés con las tarjetas que ya hizo. Eligió «Refold FR1K» en Ajustes → «Vocabulario que ya sabes» y la app respondió «0 palabras marcadas como conocidas». Tiene estudiadas las 1.000 notas del mazo, y 988 están maduras.

La causa está en `anki.deck_words`, que lee solo el primer campo de cada nota. En Refold FR1K (tipo FR1Kv1) ese campo es `Index` (1, 2, 3…), y `is_wordlike` descarta los números. En sus otros mazos de francés el resultado sería peor:

- **«Frances 500 palabras mas usadas»** (Basic+): Front está en español y Back en francés, así que marcaría palabras españolas como francesas.
- **«5000 Most Common French Words Pt. 2»**: tiene 18.000 notas y solo 64 estudiadas. Como también lee las nuevas, marcaría 5.000 como conocidas.
- Las entradas de dos palabras («une mère») se descartan.

También preguntó por el nivel «tipo Language Reactor», el de marcar las N palabras más frecuentes. Existe desde el 8 de julio (b9f644e), pero solo en el panel del reproductor → pestaña Palabras, así que no lo encontró en Ajustes.

## Objetivos

- Del mazo cuenta solo lo estudiado:
  - intervalo de 21 días o más → conocida;
  - menos → aprendiendo;
  - las tarjetas nuevas no cuentan.

  Es la misma regla que `/api/anki/sync-statuses`.
- Se lee el campo que tiene la palabra en el idioma activo. Se elige solo, por tipo de nota.
- En las entradas de 2–3 palabras cuenta cada palabra («une mère» → «une» y «mère»).
- Al terminar, la app dice qué campo leyó y cuántas quedaron conocidas y aprendiendo. Si no hay tarjetas estudiadas, o ningún campo está en el idioma activo, no marca nada y lo dice.
- El nivel por frecuencia también está en Ajustes, en la misma sección.

## No objetivos

- Elegir el campo a mano.
- Cambiar la importación de archivos (Migaku, jpdb, LingQ).
- Deshacer un sembrado.

## Anti-objetivos

- Marcar como conocidas palabras de la traducción, que están en otro idioma.
- Pisar un estado que el usuario ya puso.

## Enfoques

1. **Elegir el campo por idioma (elegido).** Para cada tipo de nota se puntúa cada campo por sus entradas cortas cuyas palabras son del idioma activo, según wordfreq comparado con español e inglés. Gana el mejor, si pasa un mínimo. No hace falta UI nueva y acierta en los tres mazos del usuario.
2. **Selector de campo junto al mazo.** Da más control, pero suma UI y obliga a saber qué campo es cuál.
3. **Por nombre o posición** (Word, Target, Front, o el primer campo no numérico). Falla con Basic+ cuando el Front es la traducción.

El usuario aprobó el enfoque 1.

## Diseño

- **`anki.studied_notes(deck)`** sustituye a `deck_words`:
  - `findCards "deck:X" -is:new`;
  - `cardsInfo` en lotes de 500, y por cada nota el intervalo mayor de sus tarjetas (los negativos, que son segundos de aprendizaje, cuentan como 0);
  - `notesInfo` en lotes de 200.
- **Cuándo una palabra es del idioma.** Tiene que estar entre las 100.000 más frecuentes del idioma activo (wordfreq). Además, su rango no puede ser más de 8 veces peor que en español o en inglés (los que no sean el idioma activo). Ejemplos:
  - «buenos»: rango 12.731 en francés, 301 en español → español.
  - «camp»: rango 1.199 en francés, 1.685 en inglés → francés.
- **Cuándo cuenta una entrada.** Después de quitar el HTML y los `[sound:]`, debe tener de 1 a 3 palabras y no más de 40 caracteres. Al menos la mitad de sus palabras tienen que ser del idioma.
- **Puntuación de un campo:** entradas que cuentan / notas estudiadas de ese tipo. Gana la más alta (en empate, el campo que va antes), con un mínimo de 0,3.
- **Lemas.**
  - Una sola palabra: `_lemma_of`, como hasta ahora (diccionario de formas, o la palabra tal cual).
  - Con espacio o apóstrofo: `nlp.tokenize` y los lemas de sus palabras, con el mismo lematizador que los subtítulos.
- Si la misma palabra está en varias notas, manda el intervalo mayor. Los estados que ya existen no se tocan.
- **Resultado:** `{"known", "learning", "skipped", "read", "fields"}`.
- **Interfaz.** Los mensajes posibles:
  - «Del campo «Target»: N conocidas y M aprendiendo (K ya tenían estado)».
  - «Todavía no has estudiado ninguna tarjeta de este mazo».
  - «No encontré palabras en francés en este mazo. ¿Es de otro idioma?».

  La nota de la sección explica la regla, y el botón pasa a decir «Importar del mazo».
- **Ajustes.** La sección se ve siempre; si no hay mazos, solo se esconde la parte de Anki. Debajo:
  - un botón «Establecer nivel de vocabulario» que abre el mismo diálogo del panel Palabras;
  - el resultado queda escrito en la sección.

## Lo que queda al constructor

- Los textos exactos en catalán e inglés.
- Los nombres internos.
