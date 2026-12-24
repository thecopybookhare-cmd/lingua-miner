"""Arnés del overlay de Netflix: un servidor local que hace de netflix.com.

- /watch/<id>        → fake-netflix.html (una página con un <video> y la API
                       mínima del reproductor de Netflix que usa page.js)
- /<idioma>/play/<id> → fake-disney.html (lo mismo, de Disney+)
- /ext/<archivo>     → la carpeta extension/ (content.js, overlay.html…)
- /store/<archivo>   → scripts/store_assets/ (la escena y el mosaico de la ficha)
- /video1.mp4, /video2.mp4 → los vídeos de prueba (con Range, para saltar)

Uso: python scripts/netflix_harness/serve.py --videos DIR [--port 8990]
Ver scripts/netflix_harness/README.md.
"""
import argparse
import http.server
import io
import json
import re
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXT = HERE.parent.parent / "extension"
STORE = HERE.parent / "store_assets"
ARGS = None


def overlay_html(old_ext: bool, store: str = "") -> bytes:
    """overlay.html con lo único de chrome.* que usa overlay.js: la versión del
    manifiesto, que la app compara para pedir que se actualice la extensión, y
    cómo se instaló. Con ?oldext=1 no trae versión, como una extensión anterior
    a la 1.44.0. Con ?store=1 viene de la tienda, y con ?store=err Chrome no
    sabe decirlo."""
    version = "" if old_ext else json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))["version"]
    stub = ("<script>window.chrome = { runtime: { getManifest: () => ({ version: "
            + json.dumps(version) + " }) }, management: { getSelf: () => "
            + ("Promise.reject(new Error('no'))" if store == "err" else
               "Promise.resolve({ installType: "
               + json.dumps("normal" if store == "1" else "development") + " })")
            + " } };</script>")
    html = (EXT / "overlay.html").read_text(encoding="utf-8")
    return html.replace("<head>", "<head>" + stub, 1).encode("utf-8")


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        p = path.split("?", 1)[0].split("#", 1)[0]
        if ".." in p:
            return str(HERE / "__nope__")
        if re.fullmatch(r"/watch/\d+", p):
            return str(HERE / "fake-netflix.html")
        if re.fullmatch(r"/[\w-]+/play/[\w-]+", p):
            return str(HERE / "fake-disney.html")
        if p.startswith("/ext/"):
            return str(EXT / p[len("/ext/"):])
        if p.startswith("/store/"):
            return str(STORE / p[len("/store/"):])
        if p in ("/video1.mp4", "/video2.mp4"):
            return str(Path(ARGS.videos) / p[1:])
        return str(HERE / p.lstrip("/"))

    def send_head(self):
        if self.path.split("?", 1)[0].split("#", 1)[0] == "/ext/overlay.html":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            body = overlay_html("oldext" in q, q.get("store", [""])[0])
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return io.BytesIO(body)
        host = re.fullmatch(r"/ext/content\.js\?host=([\w.]+)", self.path)
        if host:                         # content.js elige la web por el nombre de la página
            js = (EXT / "content.js").read_text(encoding="utf-8")
            body = js.replace("location.hostname", json.dumps(host[1])).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return io.BytesIO(body)
        # Range: el <video> salta pidiendo trozos; sin esto, cada salto rehace la descarga
        rng = self.headers.get("Range", "")
        path = Path(self.translate_path(self.path))
        m = re.fullmatch(r"bytes=(\d+)-(\d*)", rng)
        if not (m and path.suffix == ".mp4" and path.is_file()):
            return super().send_head()
        size = path.stat().st_size
        start = int(m[1])
        end = min(int(m[2]) if m[2] else size - 1, size - 1)
        if start > end:
            self.send_error(416)
            return None
        f = path.open("rb")
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        return _Slice(f, end - start + 1)

    def end_headers(self):
        # sin caché: si no, el navegador sigue usando el content.js de antes
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


class _Slice:
    """El trozo pedido de un archivo, para copyfile()."""

    def __init__(self, f, n):
        self.f, self.left = f, n

    def read(self, size=-1):
        if self.left <= 0:
            return b""
        size = self.left if size < 0 else min(size, self.left)
        data = self.f.read(size)
        self.left -= len(data)
        return data

    def close(self):
        self.f.close()


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", required=True, help="carpeta con video1.mp4 y video2.mp4")
    ap.add_argument("--port", type=int, default=8990)
    ARGS = ap.parse_args()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler)
    print(f"arnés en http://127.0.0.1:{ARGS.port}/watch/81234567?port=8978", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
