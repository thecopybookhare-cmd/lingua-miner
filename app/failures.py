"""Avisar una vez de los fallos que degradan en silencio.

La app está llena de `except Exception: return ""` a propósito: si no hay voz
neural, o no hay IPA, mejor seguir que reventar. El problema es cuando lo que
falla es una pieza CENTRAL — la traducción, el diccionario, los subtítulos —
porque el usuario ve campos vacíos y no tiene forma de saber por qué.

Esto no cambia la degradación: sigue devolviendo lo que devolvía. Solo deja
una línea en el log, una sola vez por causa, para que el informe de
diagnóstico la lleve. Tres veces en una semana un fallo silencioso costó horas
de investigación: spaCy saliendo por SystemExit, wordfreq devolviendo 0 sin
jieba y el hilo del servidor muriendo sin dejar rastro.
"""
import logging
import time

# clave -> (mensaje para el usuario, detalle técnico). Separados a propósito:
# volcar la excepción cruda en la interfaz da avisos de seis líneas ilegibles
# (yt-dlp suelta el traceback entero dentro del mensaje).
_SEEN: dict[str, tuple[str, str]] = {}


def warn_once(key: str, msg: str, exc: BaseException | None = None) -> None:
    """Registra `msg` la primera vez que se ve `key`. Las siguientes, calla.

    La clave agrupa por causa, no por llamada: traducir 500 subtítulos con el
    motor roto tiene que dejar una línea, no quinientas.
    """
    if key in _SEEN:
        return
    detalle = "" if exc is None else f"{type(exc).__name__}: {exc}"
    _SEEN[key] = (msg, detalle)
    logging.getLogger("degradado").warning(
        "%s", msg if not detalle else f"{msg} ({detalle})")


def forget(key: str) -> None:
    """Ya funciona: que la app no siga diciendo que falta."""
    _SEEN.pop(key, None)


# Lo que trae la descarga del idioma. Mientras no se ha hecho, que falte no es
# un fallo: a quien acaba de instalar la app le decía «4 cosas no funcionan».
_LANGUAGE = ("translate-load-", "spacy-", "piper-", "sample-", "nouns-", "slang-", "wikdict-")


def forget_language() -> None:
    """Recién bajado el idioma: lo que siga roto se volverá a avisar."""
    for key in [k for k in _SEEN if k.startswith(_LANGUAGE)]:
        forget(key)


def active(language_ready: bool = True) -> list[str]:
    """Lo que va degradado, en cristiano y sin la excepción.

    El log lo mira quien ya sabe que hay un problema. Esto es para que la app
    lo DIGA: si el traductor está roto, el usuario ve las tarjetas vacías y
    supone que es normal. Nadie reporta lo que cree normal.
    """
    return [msg for key, (msg, _) in _SEEN.items()
            if language_ready or not key.startswith(_LANGUAGE)]


def details() -> list[str]:
    """Con la excepción: para el informe de diagnóstico, no para la interfaz."""
    return [f"{msg} ({det})" if det else msg for msg, det in _SEEN.values()]


def reset() -> None:
    """Solo para los tests."""
    _SEEN.clear()


# Los diccionarios que no se pudieron bajar se vuelven a pedir pasado un rato:
# un corte de red no puede dejar sin ellos hasta reiniciar la app.
RETRY_SECS = 300.0


def retry_due(failed_at: dict, threads: dict, key: tuple) -> bool:
    """¿Toca volver a pedir lo que no se pudo bajar?"""
    return (key in failed_at and key not in threads
            and time.time() - failed_at[key] >= RETRY_SECS)
