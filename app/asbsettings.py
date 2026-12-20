"""El archivo «Ajustes para asbplayer»: lo que asbplayer necesita para
LinguaMiner, listo para importar (asbplayer → Ajustes → Otros → «Importar
Ajustes»).

asbplayer no deja que otro programa cambie sus ajustes (su WebSocket solo
acepta mine-subtitle, load-subtitles, seek-timestamp, get-subtitles,
get-bound-media y get-mining-history), pero importa un archivo parcial: solo
cambia las claves que trae y deja el resto como estaba. Todas existen desde
asbplayer 1.23.0, la versión que trajo las imágenes animadas.
"""


def settings(port: int, note_type: str) -> dict:
    """Las claves de asbplayer para esta instalación (su puerto y su tipo de
    nota). 420 px es el ancho de los GIF de la app (media.clip_cmd): sin
    límite, asbplayer graba la ventana entera y no llega a los 25 fps."""
    return {
        "webSocketClientEnabled": True,
        "webSocketServerUrl": f"ws://127.0.0.1:{port}/ws",
        "ankiConnectUrl": f"http://127.0.0.1:{port}/ankiconnect",
        "noteType": note_type,
        "sentenceField": "Frase",
        "wordField": "Paraula",
        "definitionField": "Definicio",
        "audioField": "Audio",
        "imageField": "Imatge",
        "sourceField": "Font",
        "streamingAutoSync": True,             # carga sola la pista que detecta
        "streamingDisplaySubtitles": False,    # la línea la pone LinguaMiner
        "streamingRecordMedia": True,
        "streamingTakeScreenshot": True,
        "streamingMediaFragmentFormat": "webp",    # Animated WebP
        "streamingAnimatedImageFps": 25,
        "maxImageWidth": 420,
        "maxImageHeight": 0,                   # 0: sin límite; manda el ancho
    }
