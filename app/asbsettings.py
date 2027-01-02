"""The «Ajustes para asbplayer» file: what asbplayer needs for LinguaMiner,
ready to import (asbplayer → Ajustes → Otros → «Importar Ajustes»).

asbplayer doesn't let another program change its settings (its WebSocket only
accepts mine-subtitle, load-subtitles, seek-timestamp, get-subtitles,
get-bound-media and get-mining-history), but it does import a partial file: it
only changes the keys the file carries and leaves the rest as they were. All of
them exist since asbplayer 1.23.0, the version that brought animated images.
"""


def settings(port: int, note_type: str, picture: int = 420) -> dict:
    """The asbplayer keys for this install (its port, its note type and the width of
    its cards' pictures). Never more than 720: asbplayer records the whole window, and
    with a big one it doesn't reach 25 fps."""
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
        "streamingAutoSync": True,             # loads the track it detects by itself
        "streamingDisplaySubtitles": False,    # LinguaMiner fills in the line
        "streamingRecordMedia": True,
        "streamingTakeScreenshot": True,
        "streamingMediaFragmentFormat": "webp",    # Animated WebP
        "streamingAnimatedImageFps": 25,
        "maxImageWidth": min(picture, 720),
        "maxImageHeight": 0,                   # 0: no limit; the width rules
    }
