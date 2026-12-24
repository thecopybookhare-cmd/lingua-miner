"""¿Falló porque no hay conexión?

Cada biblioteca lo cuenta a su manera (requests, httpx, urllib, yt-dlp) y en
inglés. Si es la red, la app dice «comprueba tu conexión» en el idioma de quien
la usa; si es otra cosa, el mensaje de siempre, que dice más.
"""
_NAMES = {"ConnectError", "ConnectTimeout", "ConnectionError", "ConnectionRefusedError",
          "ConnectionResetError", "gaierror", "MaxRetryError", "NameResolutionError",
          "ReadTimeout", "TransportError"}
_TEXTS = ("connection refused", "failed to resolve", "name resolution", "nodename nor servname",
          "getaddrinfo failed", "network is unreachable", "no route to host",
          "timed out", "connecterror", "cannot connect to")


def is_offline(exc: BaseException | None) -> bool:
    """Mira también las causas: huggingface_hub envuelve la de httpx."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = str(exc).lower()
        if type(exc).__name__ in _NAMES or any(t in text for t in _TEXTS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False
