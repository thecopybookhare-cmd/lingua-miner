# ¿Aciertan las traducciones?

Una vara de medir, no una prueba: mira unas 960 palabras dentro de su frase y
dice cuántas salen bien. Se pasa antes y después de tocar los diccionarios, el
orden de las acepciones o la palabra que va a la tarjeta.

```bash
LINGUAMINER_DIR=/una/carpeta/de/pruebas python scripts/translation_check/check.py fr --save antes.tsv
# …el cambio…
LINGUAMINER_DIR=/una/carpeta/de/pruebas python scripts/translation_check/check.py fr --against antes.tsv --bad
```

`LINGUAMINER_DIR` es obligatorio y no puede ser la carpeta de verdad: el guion
cambia los ajustes. Dentro, `models/` tiene que llevar ya los diccionarios y el
traductor del idioma (vale un enlace a los tuyos). No usa DeepL ni el traductor
de macOS, así que mide lo que recibe cualquiera.

| Columna | Qué es |
|---|---|
| tarjeta | la palabra que va a Anki es buena en esa frase |
| normal | además va en su forma de diccionario |
| marcada | la acepción que la ventana resalta es buena |
| entre 5 | la buena está entre las cinco que se ven |
| lema, visto, categ. | si la palabra se lee bien antes de buscarla |

- `sentences/<idioma>.txt`: las frases con las que se ajustó el código. Mejorar
  aquí no demuestra nada por sí solo.
- `sentences/<idioma>-new.txt` (`--new`): frases que nunca se han usado para
  ajustar. **Son las que cuentan.** Si un día se arregla algo mirando una de
  ellas, pásala al otro archivo y escribe otra. El inglés aún no tiene.
- `decisions.txt`: casos juzgados a mano, cuando la respuesta es buena pero no
  está en la lista.

No mide si la frase entera está bien traducida; eso hay que leerlo.
