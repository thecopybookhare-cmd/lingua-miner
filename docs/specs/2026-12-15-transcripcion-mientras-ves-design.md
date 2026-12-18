# Transcripción mientras ves la película — diseño

**Estado:** aprobado por el usuario el 15-dic-2026 («si, haz primero la transcripción y luego el reproductor»).

## Para qué

Hoy Whisper transcribe la película entera antes de enseñar nada. En una película de ok.ru de 90 minutos son unos 12 minutos de espera: 8 para bajar el audio y 4 para transcribir. El usuario quiere darle a reproducir y que las líneas vayan llegando mientras mira, sin perder ese tiempo.

## Qué se ve

- **Al pulsar «Transcribir»:** la app empieza por donde está el vídeo, no por el minuto 0. Las primeras líneas salen en un minuto, más o menos. Se puede reproducir desde el primer momento.
- **Mientras transcribe:**
  - las líneas aparecen solas en la columna, sobre el vídeo y como marcas en la barra de tiempo;
  - el vídeo no se para ni se recarga;
  - la barra de progreso dice cuánto falta.
- **Si saltas** a una parte sin transcribir, el siguiente trozo empieza ahí.
- **Al llegar al final,** sigue por lo que quedó antes del punto de partida.
- **Si se corta** (cierras la app o falla la red), lo hecho queda guardado. «Transcribir» con el mismo modelo sigue por lo que faltaba.
- **Si abres la sesión con la transcripción en marcha,** las líneas siguen llegando. Pasa también al volver a la sesión o al recargar la página.
- **Cuándo aplica:** igual para ok.ru, para los demás streams y para los vídeos del ordenador.

## Objetivos y límites

- **Objetivo:** con el modelo pequeño, la transcripción va por delante de la reproducción.
  - En ok.ru, el audio se baja del HLS a unas 11 veces la velocidad real, y Whisper small transcribe a unas 22 veces.
  - Juntos, unas 7 veces la velocidad real: un trozo de 5 minutos tarda unos 40 segundos.
- **Fuera de alcance:**
  - bajar el trozo siguiente mientras se transcribe el actual (se puede añadir después);
  - cancelar la transcripción;
  - transcribir a la vez dos sesiones distintas de forma coordinada.
- **Lo que no puede pasar:**
  - Una tarjeta con la frase o el audio de otra línea. Al llegar líneas de antes, los números de línea se corren.
  - Que el vídeo se reinicie al terminar la transcripción.
  - Que una transcripción que falla al empezar borre los subtítulos que había.

## Enfoques considerados

1. **Por trozos, empezando donde mira (elegido).** Trozos de 5 minutos. Primero hacia delante desde el punto actual, y después lo que quedó antes.
   - A favor: líneas en ~1 minuto, estés donde estés.
   - En contra: las líneas no llegan en orden, y hay que cuidar los números de línea.
2. **Por trozos, desde el minuto 0.** Más simple: las líneas siempre se añaden al final.
   - En contra: si reanudas en el minuto 45, esperas unos 6 minutos.
3. **Whisper sobre el audio mientras se baja**, sin trozos.
   - En contra: faster-whisper no da resultados parciales fiables sobre un archivo que crece, y no deja saltar.

## Cómo funciona

- **Ventanas:**
  - Cada trozo transcribe la ventana [a, a + 300 s + 15 s].
  - De lo que sale se queda con las líneas que empiezan antes de a + 300 s y que no tocan el corte del final.
  - El trozo siguiente empieza donde acaba la última línea guardada. Así una frase cortada por la ventana se repite entera en el trozo siguiente.
  - En la última ventana antes de una parte ya hecha, o del final, se guarda todo lo que empieza antes del borde.
- **Lo cubierto:** la app guarda en la sesión qué tramos están transcritos, una lista de [desde, hasta].
  - Con eso sabe por dónde seguir: el hueco donde está el cursor; si no, el siguiente; y al llegar al final, el primero desde el inicio.
  - Los huecos de menos de 1 s cuentan como hechos.
- **Saltar:** al saltar en el vídeo, el navegador avisa al servidor. Antes de cada trozo, el servidor mira el último aviso. Si cae en un hueco y lejos del trozo siguiente, empieza ahí, 2 s antes.
- **Guardar:**
  - Cada trozo se mezcla con la transcripción guardada, ordenada por tiempo.
  - Las líneas que ya estaban se conservan tal cual, con sus traducciones.
  - Una transcripción nueva reemplaza la anterior al guardar el primer trozo, no antes.
- **Seguir o empezar de nuevo:** sigue si la sesión ya es de Whisper con el mismo modelo, tiene tramos hechos y no está completa. Si no, empieza de nuevo.
- **El audio:**
  - Cada trozo se baja con ffmpeg (`-ss` antes de la entrada y `-t`), a un wav de 16 kHz mono que se borra después.
  - Las fuentes son las de hoy: el HLS, y si falla, el mp4 más ligero que suene bien. Se usa la última que funcionó.
  - Las URL se resuelven una vez al empezar. Si fallan todas, se resuelven una vez más (pueden haber caducado) y se reintenta ese trozo. Si vuelve a fallar, el trabajo termina con `err.audio_fetch` y lo hecho queda guardado.
- **Sin duración conocida:** se transcribe como hoy, de una vez.
- **Los números de línea:** el navegador manda, con cada petición que lleva número de línea, el inicio de esa línea (`seg_start`). El servidor busca la línea por ese inicio. Son cinco peticiones:
  - traducir línea;
  - buscar palabra;
  - vista previa;
  - minar;
  - crear tarjeta.
- **En el navegador:**
  - El trabajo de transcripción lleva un contador `rev` que sube con cada trozo guardado.
  - Cuando cambia, el navegador relee la sesión, cambia las líneas por las nuevas y recoloca la línea activa por su inicio.
  - Con la ventana de la palabra o el editor de tarjeta abiertos, espera a que se cierren.
  - Las traducciones que llegan de una lista anterior se descartan.

## Lo que queda para quien construye

- Los nombres internos, salvo los que fija el plan.
- El texto exacto de los mensajes, dentro de lo dicho: frases cortas, en es, ca y en.
