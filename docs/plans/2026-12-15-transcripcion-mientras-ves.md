# Transcripción mientras ves — plan de implementación

> **Para agentes:** se ejecuta tarea por tarea con superpowers:subagent-driven-development. Los pasos usan casillas (`- [ ]`).

**Objetivo:** Whisper transcribe por trozos de 5 minutos, empezando donde está el vídeo, y las líneas llegan a la app mientras se mira.

**Arquitectura:**
- **`app/progressive.py` (nuevo, puro):** decide qué ventana va después y qué líneas se guardan. No sabe de ffmpeg ni de Whisper: recibe una función `listen(a, w)`.
- **`app/main.py`:** lo conecta con:
  - el audio (`media.extract_audio` con `start`/`length`);
  - Whisper (`transcribe.transcribe_window`);
  - la base de datos (columna `whisper_done`);
  - el navegador (contador `rev` del trabajo, aviso de salto, `live_job` en la sesión).
- **Navegador:**
  - relee la sesión cuando sube `rev`;
  - recoloca la línea activa con `static/segmap.js` (nuevo, puro);
  - manda `seg_start` con cada número de línea.

**Stack:** FastAPI, faster-whisper, ffmpeg, JS sin framework, pytest; node para `segmap.js`, como `tests/test_nav.py` en la rama del rediseño.

**Spec:** `docs/specs/2026-12-15-transcripcion-mientras-ves-design.md`

## Restricciones globales

- **Valores:**
  - `CHUNK = 300.0`, `PAD = 15.0`, `LEAD = 2.0`, `MIN_GAP = 1.0`;
  - tramos a menos de 0,5 s se juntan;
  - corte: en la última ventana de un hueco, `start < w - 0.3`; en las demás, `start < a + CHUNK` y `end < w - 1.0`.
- **Sin dependencias nuevas.** Ninguna descarga en las pruebas: ffmpeg real solo con `lavfi`, y Whisper siempre falseado.
- **ok.ru:**
  - una sola extracción al empezar;
  - si fallan todas las fuentes de un trozo, se fuerza una extracción más (`stream.forget(url)`) y se reintenta ese trozo una vez;
  - nada de reintentos en bucle.
- **Textos:**
  - en es, ca y en (`static/i18n.js`), con las claves en el servidor (`jobs.set_progress(..., key=...)`) para que el navegador traduzca;
  - sin nombres de personas en código, commits ni documentos.
- **Comentarios:** en castellano, como el resto del código. Commits en inglés, con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Entorno:**
  - Base: `fix/okru-stream` (7261811), con 619 verdes y 1 saltada; rama `feat/whisper-progresivo` en `.worktrees/whisper-live`.
  - Suite: `../anki-seed/.venv/bin/python -m pytest tests/ -q -p no:cacheprovider`. Estilo: `../anki-seed/.venv/bin/python -m ruff check app tests`. JS: `node --check static/app.js static/segmap.js static/i18n.js`.
- **Pruebas a mano:**
  - solo contra una copia aislada (`LINGUAMINER_DIR` propio, con `settings.json` y un `anki_port` falso escritos antes de arrancar, y un AnkiConnect falso);
  - nunca contra la app del usuario (:8977) ni su Anki (:8767).

## Qué mirar al revisar

1. **Las ventanas de ok.ru.** Una ventana que empieza en el minuto 30 da líneas en el tiempo correcto de la película: `-ss` sobre el HLS cae donde debe. (Tarea 5, comparando con la transcripción completa del 15-dic)
2. **Tarjetas con líneas llegando de antes.** Se crea una tarjeta mientras llegan líneas anteriores (la vuelta desde el minuto 0), y lleva la frase y el audio de la línea que se veía. (Tareas 3 y 4)
3. **El vídeo no se reinicia** al llegar un trozo ni al terminar el trabajo: sigue sonando y la posición avanza. (Tarea 4, Playwright)
4. **Volver a pulsar «Transcribir».**
   - Tras cerrar la app a medias, con el mismo modelo, sigue por lo que faltaba.
   - Con otro modelo, empieza de nuevo, y las líneas viejas siguen hasta el primer trozo.

   (Tarea 2)
5. **Una URL que caduca a mitad.** Se resuelve una vez más; si vuelve a fallar, el trabajo acaba en `err.audio_fetch` con lo hecho guardado. (Tarea 2)

---

### Tarea 1: las ventanas (`app/progressive.py`) y el audio por tramos (`app/media.py`)

**Archivos:** crear `app/progressive.py` y `tests/test_progressive.py`; modificar `app/media.py` (`listen_cmd`, `extract_audio`) y `tests/test_stream_proxy.py` (la prueba parametrizada de cabeceras antes de `-i`).

**Interfaces que produce:**
- `media.listen_cmd(src, out, start: float = 0.0, length: float = 0.0) -> list[str]`:
  - con `start > 0`, `-ss f"{start:.3f}"` va antes de las opciones de entrada;
  - con `length > 0`, `-t f"{length:.3f}"` va después de la entrada.
- `media.extract_audio(src, out, duration=0, progress=None, timeout=3600, start=0.0, length=0.0)`: lo mismo que hoy, sobre ese tramo.
- `progressive.add(cov: list[list[float]], lo: float, hi: float) -> list[list[float]]`: devuelve una lista nueva, ordenada y unida.
- `progressive.done(cov, dur: float) -> float`: segundos cubiertos.
- `progressive.is_covered(cov, t: float) -> bool`: si `lo <= t < hi` en algún tramo.
- `progressive.gap_at(cov, t, dur) -> tuple[float, float] | None`:
  - el hueco que contiene `t`, o el siguiente, o el primero desde 0;
  - los de menos de `MIN_GAP` no cuentan;
  - `None` si no queda nada.
- `progressive.keep(segs: list[dict], a: float, w: float, last: bool) -> tuple[list[dict], float]`: las líneas que se guardan y dónde empieza la ventana siguiente.
  - `last`: guarda las que empiezan antes de `w - 0.3`, y sigue en `w`.
  - Si no:
    - guarda las que empiezan antes de `a + CHUNK` y acaban antes de `w - 1.0`;
    - `hi = min(a + CHUNK, inicio de la primera descartada)`;
    - si hay guardadas, `hi = max(hi, fin de la última)`;
    - si `hi < a + 1.0`, `hi = a + CHUNK`.
- `progressive.run(*, dur, start, cov, listen, save, focus=lambda: None, progress=lambda p: None) -> list[list[float]]`:
  - el bucle de la spec («Cómo funciona»): `cursor = max(0, start - LEAD)`;
  - en cada vuelta:
    1. mira `focus()`: si devuelve `f`, no cubierto y fuera de `[cursor, cursor + CHUNK)`, pone `cursor = max(0, f - LEAD)`;
    2. busca el hueco con `gap_at`;
    3. calcula `a` y `w = min(a + CHUNK + PAD, hueco_hi)`;
    4. llama `listen(a, w)`, que devuelve líneas en tiempo absoluto;
    5. aplica `keep`, luego `add`, y llama `save(guardadas, cov)` y `progress(done/dur)`.
  - Devuelve `cov`.

- [ ] **Paso 1: las pruebas que fallan.**
  - En `tests/test_progressive.py`, con una película falsa:
    - una línea de 4 s cada 10 s;
    - `listen(a, w)` devuelve las que tocan `[a, w]`, recortadas a ese tramo, como haría el audio cortado.
  - Las pruebas:
    - `test_add_merges_and_sorts`;
    - `test_gap_at_wraps_to_the_start`;
    - `test_small_gaps_count_as_done`;
    - `test_keep_cuts_before_the_window_end` (la línea cortada no se guarda y la ventana siguiente empieza en su inicio);
    - `test_keep_last_window_keeps_up_to_the_edge`;
    - `test_silence_moves_one_chunk`;
    - `test_run_starts_where_you_are_and_wraps` (`dur=1800`, `start=902`: la primera ventana en 900, luego hacia delante, luego desde 0; `cov` final `[[0, 1800]]`; `progress` sube hasta 1.0);
    - `test_run_lines_never_overlap_and_cover_every_word` (`start` en 0, en 902 y en mitad de una línea: no se solapan más de 0,01 s y cada línea falsa queda cubierta);
    - `test_run_resumes_from_what_is_done` (`cov=[[0, 600]]`, `start=0`: la primera ventana en 600);
    - `test_focus_jumps_to_an_untranscribed_part` (tras la primera ventana, `focus` devuelve 1500: la siguiente en 1498);
    - `test_focus_on_done_part_is_ignored`.
  - En `tests/test_stream_proxy.py`, `listen_cmd(..., start=1800, length=315)` lleva `-ss 1800.000` antes de `-i` y `-t 315.000` después.
  - `test_extract_audio_cuts_a_window`: con ffmpeg real y un seno de `lavfi` de 10 s, `start=2, length=3` da un wav de 3 s ±0,05 a 16 kHz mono.
- [ ] **Paso 2:** correrlas y verlas fallar.
- [ ] **Paso 3:** implementar.
- [ ] **Paso 4:** suite y ruff en verde.
- [ ] **Paso 5: commit** `feat(whisper): plan transcription in 5-minute windows from where you are`.

### Tarea 2: el servidor transcribe por ventanas

**Archivos:** `app/transcribe.py`, `app/db.py`, `app/jobs.py`, `app/stream.py`, `app/main.py`, `static/i18n.js` (solo las claves de trabajo) y `tests/test_transcribe_live.py` (nuevo). También `tests/test_stream_proxy.py`, para adaptar las pruebas de Whisper del PR #37 al camino nuevo.

**Consume** `progressive.run` y `media.extract_audio(start, length)` (tarea 1).

**Interfaces que produce:**
- `transcribe.transcribe_window(model_key: str, wav_path: str, offset: float) -> list[dict]`:
  - las mismas líneas que `transcribe()`: `start`, `end`, `text`, `logprob`, `words` y `tokens`;
  - con `offset` sumado a todos los tiempos;
  - comparte con `transcribe()` el bucle que arma las líneas.
- `db`:
  - columna `sessions.whisper_done TEXT NOT NULL DEFAULT '[]'`, con migración como las de `stream_height` o `resume_pos`;
  - `db.save_whisper(con, sid, transcript_json, model_size, done_json, tok_version)` deja `srt_source='whisper'`.
- `jobs`:
  - cada trabajo nace con `"rev": 0`;
  - `jobs.bump(jid)` lo sube en 1.
- `stream.forget(url)`: borra de la caché de `resolve()` lo de esa URL. `upstream(fresh=True)` pasa a usarla.
- `main`:
  - `TranscribeReq.start: float = 0.0`;
  - `POST /api/sessions/{sid}/transcribe/focus`, con cuerpo `{"t": float}`, devuelve `{"running": bool}` y guarda `t` en `_TR_FOCUS[sid]`;
  - si ya hay una transcripción en marcha, `do_transcribe` guarda `req.start` como aviso de salto y devuelve la misma, como hoy;
  - `GET /api/sessions/{sid}` añade `live_job`: el id del trabajo en marcha, o `null`.
- **Mensajes de progreso:**
  - antes del primer trozo, la clave `job.live_first` («Preparando las primeras líneas…»);
  - después, `job.live` con el porcentaje («Transcrito el {0} %. Puedes ir mirando.»).

**Lo que hace `work()`:**
- `use_sidecar`: como hoy.
- **Sin duración:** el camino de hoy (`_whisper_source` + `transcribe`).
- **Con duración:**
  - **Decidir si sigue o empieza:** sigue si la sesión ya es `whisper`, con el mismo modelo, `whisper_done` no vacío y no completo (`done < dur - MIN_GAP`). Si no, empieza con `cov = []`, y el primer `save` reemplaza la transcripción en vez de mezclarla.
  - **Fuentes:** `_whisper_sources(s)` da la lista: HLS y luego archivo (en streams), o `[media_path]`.
  - **`listen(a, w)`:**
    - baja `[a, w]` a `DL_DIR/whisper-{sid}-{a:.0f}.wav`, empezando por la última fuente que funcionó;
    - si fallan todas, llama `stream.forget(page_url)`, rehace las fuentes una vez y reintenta;
    - si vuelve a fallar, lanza `JobError("err.audio_fetch", …)`;
    - transcribe con `transcribe_window` y borra el wav siempre.
  - **`save`:**
    - dentro de `db.LOCK`, relee la sesión;
    - la base es `[]` en el primer guardado de un empiece y, si no, la transcripción actual;
    - añade lo nuevo, ordena por `start` y guarda con `save_whisper`;
    - después, `jobs.bump(jid)`.
  - **`focus`:** saca y borra `_TR_FOCUS[sid]`.

- [ ] **Paso 1: las pruebas que fallan**, en `tests/test_transcribe_live.py`, con el `_session` de `test_stream_proxy` (o uno igual), `extract_audio` falseado (escribe un archivo y apunta `src`, `start` y `length`) y `transcribe_window` falseado:
  - `test_lines_arrive_window_by_window` (`rev` sube con cada trozo, y la transcripción está ordenada);
  - `test_starts_where_the_video_is` (`start=1800`: la primera ventana en 1798);
  - `test_whole_film_marks_done_and_cleans_up` (`whisper_done == [[0, dur]]`, `srt_source == "whisper"`, sin wavs en `DL_DIR`);
  - `test_old_subtitles_stay_if_the_first_window_fails`;
  - `test_partial_work_stays_if_a_later_window_fails`;
  - `test_same_model_continues_where_it_stopped`;
  - `test_other_model_starts_over`;
  - `test_hls_first_then_file_and_it_sticks`;
  - `test_expired_urls_are_resolved_once_more` (una extracción más, no dos);
  - `test_focus_moves_the_next_window`;
  - `test_pressing_again_moves_the_running_one`;
  - `test_session_says_which_job_is_running`;
  - `test_without_duration_it_transcribes_in_one_go`;
  - `test_local_file_is_cut_too`.

  Las pruebas de Whisper del PR #37 en `test_stream_proxy.py` se adaptan: mismo comportamiento de fuentes y errores, por ventanas.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** implementar.
- [ ] **Paso 4:** suite y ruff en verde.
- [ ] **Paso 5: commit** `feat(whisper): transcribe window by window and save as it goes`.

### Tarea 3: el servidor busca la línea por su inicio

**Archivos:** `app/main.py` y `tests/test_transcribe_live.py`.

**Interfaces que produce:**
- `_seg_index(segs: list[dict], idx: int, start: float | None) -> int`:
  - con `start=None`, o si `segs[idx]` empieza ahí (±0,001), devuelve `idx`;
  - si no, el índice de la línea que empieza ahí;
  - si no hay ninguna, `idx`.
- `seg_start: float | None = None` en `LookupReq`, `PreviewReq`, `MineReq` y `CardReq`; cada uno lo resuelve con `_seg_index` antes de usar el índice.
- `POST /api/sessions/{sid}/segments/{idx}/translate?start=…` hace lo mismo.

- [ ] **Paso 1: las pruebas que fallan.** Con una sesión de tres líneas a la que se le añade una antes:
  - `test_preview_uses_the_line_the_browser_saw` (con el índice viejo y `seg_start`, la frase es la de esa línea);
  - `test_card_keeps_the_right_line_index`;
  - `test_translate_caches_on_the_right_line`;
  - `test_lookup_translates_the_right_sentence`;
  - `test_without_seg_start_nothing_changes`.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** implementar.
- [ ] **Paso 4:** suite y ruff en verde.
- [ ] **Paso 5: commit** `fix(cards): find the line by its start while lines are still arriving`.

### Tarea 4: el navegador recibe las líneas mientras mira

**Archivos:**
- crear `static/segmap.js` y `tests/test_segmap.py`;
- modificar `static/index.html` (`<script src="/segmap.js?v=…">` antes de `app.js`, con la misma versión que los demás);
- modificar `static/sw.js` (añadir `"/segmap.js"`);
- modificar `static/app.js` y `static/i18n.js`.

**Interfaces:**
- `segmap.js` define `window.SegMap = { remap(oldSegs, newSegs) }`, que devuelve `(i) => j`: el índice nuevo de la línea vieja `i` según su `start`, o -1. Si el archivo se carga en node, exporta lo mismo por `module.exports`.
- En `app.js`:
  - `LIVE = { sid, jid, rev }` mientras hay una transcripción de la sesión abierta;
  - `pollJob(jid, label, { eta, onTick })` llama `onTick(j)` en cada vuelta;
  - `refreshTranscript()` relee `/api/sessions/{sid}` y cambia `SEGS`, `CUR` (recolocado), `ES_CACHE` (rehecho), `LOOKUP_CACHE` (vacío) y `SEG_GEN` (+1). Después pinta:
    - `renderSegs`, `renderSeekMarks`, `updateComp` y `renderOverlay`;
    - `scrollBrowserTo(CUR)` si la columna está abierta.

    No toca el `<video>`.
  - Con `#word-pop` o `#card-panel` abiertos, la recarga espera a la siguiente vuelta.
  - Al terminar el trabajo:
    - si la sesión sigue abierta, `refreshTranscript()` y no `openSession`;
    - si no, no hace nada.
  - «Transcribir» manda `start: max(0, V.currentTime - OFFSET)`. Si el trabajo que devuelve ya se está siguiendo, no abre otro bucle.
  - Con `LIVE` de esta sesión, `seeked` manda el aviso de salto (como mucho uno cada 2 s).
  - En `openSession`, si `s.live_job`, se engancha a ese trabajo sin esperar.
  - `fillDual` descarta respuestas con otro `SEG_GEN`.
  - Las peticiones de traducir, buscar, vista previa, minar y crear tarjeta mandan `seg_start` (la de traducir, `?start=`). `CARD` guarda su `seg_start` al crearse.
  - **La columna vacía,** con `LIVE` de esta sesión, dice `pl.live_wait` («Las primeras líneas llegan en un minuto. Ya puedes darle a reproducir.»).

- [ ] **Paso 1: las pruebas que fallan,** en `tests/test_segmap.py` con node, saltada si no está:
  - `test_same_list_maps_to_itself`;
  - `test_lines_added_before_shift_the_index`;
  - `test_missing_line_is_minus_one`.

  Además, `test_live_texts` en `tests/test_i18n.py` o uno nuevo: `job.live_first`, `job.live` y `pl.live_wait` existen en los tres idiomas.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** implementar.
- [ ] **Paso 4:** suite, ruff y `node --check` en verde. En Playwright, sobre la copia aislada con Whisper y el audio falseados por variable de entorno de prueba (o con el vídeo de prueba y el modelo small, si ya está en caché):
  - se reproduce el vídeo, se pulsa «Transcribir» y llegan líneas sin que `video.currentTime` vuelva atrás;
  - con el editor de tarjeta abierto llega un trozo de antes, y la tarjeta creada lleva la frase que se veía;
  - al terminar, el vídeo sigue.
- [ ] **Paso 5: commit** `feat(whisper): lines show up while you watch`.

### Tarea 5: la prueba con ok.ru

**Archivos:** ninguno, salvo lo que salga.

- [ ] **Paso 1: la copia aislada.**
  - Datos de `scratchpad/okru-e2e`, el modelo small de `scratchpad/whisper-hf` y `HF_HUB_OFFLINE=1`.
  - Se abre la película, se salta al minuto 30 y se pulsa «Transcribir».
  - Esperado:
    - líneas cerca del minuto 30 en ~1–2 min;
    - «Eh, viens faire un tour avec moi dans Paris» a 1818,9 s ±0,5;
    - la barra marca las líneas que van llegando.
  - Se para tras dos o tres trozos: no se baja la película entera.
- [ ] **Paso 2:** se cierra la app a mitad, se vuelve a abrir y se pulsa «Transcribir». Esperado: sigue por donde iba.
- [ ] **Paso 3:** se paran todos los procesos de la prueba y se borran los wav temporales.
