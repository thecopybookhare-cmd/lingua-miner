"""Un AnkiConnect de mentira que guarda lo que le llega.

    python scripts/docs_assets/fake_anki.py --port 65010 --out /tmp/lm-docs/anki

Las imágenes de la tarjeta salen de aquí: /card/front y /card/back pintan la
última nota con la plantilla y el estilo que la propia app mandó.
"""
import argparse
import base64
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MODELS: dict[str, dict] = {}
NOTES: list[dict] = []
OUT = Path(".")


def render(side: str) -> str:
    """La última nota, como la enseña Anki: campos, {{#Campo}} y {{FrontSide}}."""
    note = NOTES[-1]
    model = MODELS[note["modelName"]]
    fields = note["fields"]

    def fill(tpl: str) -> str:
        tpl = re.sub(r"\{\{#(\w+)\}\}(.*?)\{\{/\1\}\}",
                     lambda m: m[2] if fields.get(m[1]) else "", tpl, flags=re.S)
        return re.sub(r"\{\{(\w+)\}\}", lambda m: fields.get(m[1], ""), tpl)

    front, back = fill(model["Front"]), model["Back"]
    body = front if side == "front" else fill(back.replace("{{FrontSide}}", front))
    body = re.sub(r"\[sound:[^\]]*\]", '<span class="play" aria-hidden="true"></span>', body)
    return f"<style>{model['css']}</style><div class='card'>{body}</div>"


def answer(action: str, p: dict):
    if action == "version":
        return 6
    if action == "deckNames":
        return ["Default"]
    if action == "modelNames":
        return list(MODELS)
    if action == "createModel":
        t = p["cardTemplates"][0]
        MODELS[p["modelName"]] = {"fields": p["inOrderFields"], "css": p["css"],
                                  "Front": t["Front"], "Back": t["Back"]}
    elif action == "modelFieldNames":
        return MODELS[p["modelName"]]["fields"]
    elif action == "modelTemplates":
        m = MODELS[p["modelName"]]
        return {"Card 1": {"Front": m["Front"], "Back": m["Back"]}}
    elif action == "modelStyling":
        return {"css": MODELS[p["modelName"]]["css"]}
    elif action == "storeMediaFile":
        (OUT / Path(p["filename"]).name).write_bytes(base64.b64decode(p["data"]))
        return p["filename"]
    elif action == "addNote":
        NOTES.append(p["note"])
        return 1700000000000 + len(NOTES)
    elif action in ("findCards", "findNotes", "cardsInfo", "notesInfo"):
        return []
    return None


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: bytes, kind: str):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        body = {"result": answer(q.get("action", ""), q.get("params") or {}), "error": None}
        self._send(json.dumps(body).encode(), "application/json")

    def do_GET(self):
        name = self.path.split("?")[0].strip("/")
        if name in ("card/front", "card/back"):
            self._send(render(name.split("/")[1]).encode(), "text/html; charset=utf-8")
        elif name == "card.html":
            self._send((Path(__file__).parent / "card.html").read_bytes(), "text/html; charset=utf-8")
        elif name and (OUT / Path(name).name).is_file():
            kind = {"gif": "image/gif", "jpg": "image/jpeg", "mp3": "audio/mpeg"}
            self._send((OUT / Path(name).name).read_bytes(),
                       kind.get(name.rsplit(".", 1)[-1], "application/octet-stream"))
        else:
            self._send(b"AnkiConnect", "text/plain")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=65010)
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    OUT = a.out
    OUT.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()
