"""Did it fail because there is no connection?

Each library says it its own way (requests, httpx, urllib, yt-dlp) and in
English. If it's the network, the app says "check your connection" in the
language of whoever is using it; if it's something else, the usual message,
which says more.
"""
_NAMES = {"ConnectError", "ConnectTimeout", "ConnectionError", "ConnectionRefusedError",
          "ConnectionResetError", "gaierror", "MaxRetryError", "NameResolutionError",
          "ReadTimeout", "TransportError"}
_TEXTS = ("connection refused", "failed to resolve", "name resolution", "nodename nor servname",
          "getaddrinfo failed", "network is unreachable", "no route to host",
          "timed out", "connecterror", "cannot connect to")


def is_offline(exc: BaseException | None) -> bool:
    """Looks at the causes too: huggingface_hub wraps httpx's one."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = str(exc).lower()
        if type(exc).__name__ in _NAMES or any(t in text for t in _TEXTS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False
