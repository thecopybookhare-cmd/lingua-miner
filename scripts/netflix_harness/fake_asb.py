"""asbplayer de mentira para el arnés del overlay de Netflix.

Se conecta a /ws de LinguaMiner como el WebSocket client de asbplayer y
contesta lo que LinguaMiner le pide:

- get-bound-media / get-subtitles: una pestaña «Netflix» con el episodio 1 o 2;
- seek-timestamp: recuerda el segundo;
- mine-subtitle con postMineAction 3 (exportar sin palabra): «graba» un
  segundo y manda a /ankiconnect la nota sin palabra, con audio e imagen de
  muestra y la hora del último salto, como asbplayer;
- mine-subtitle con postMineAction 2: dice que sí.

Un servidor de control (por defecto :8991) cambia de episodio:
GET /episode/2. Uso: ver scripts/netflix_harness/README.md.
"""
import argparse
import asyncio
import base64
import json
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import websockets

EXT_ORIGIN = "chrome-extension://hkledmpjpaehamkiehglnbelcpdflcab"
LINES = {
    1: ["Bon dia, com estàs?", "Avui fa un dia preciós.",
        "Vols venir a la platja amb nosaltres?", "No puc, tinc molta feina.",
        "Sempre dius el mateix.", "És veritat, però aquesta vegada és diferent.",
        "Què ha passat?", "El meu germà ha tornat de Londres.",
        "No m'ho havies dit mai.", "Ho sento, ho vaig oblidar.",
        "On viu ara?", "Al costat de casa dels meus pares.",
        "Doncs l'hauríem de convidar a sopar.", "Bona idea, li ho diré aquesta nit.",
        "Porta vi, si us plau.", "I tu, què portaràs?", "Unes postres de xocolata.",
        "Perfecte, ens veiem dissabte.", "Fins dissabte!", "Adéu, que vagi bé."],
    2: ["Ja som aquí.", "Quina casa més bonica!", "Passeu, passeu, que fa fred.",
        "On deixo l'abric?", "A l'habitació del fons.", "El sopar és a punt.",
        "Fa una olor boníssima.", "És la recepta de la meva àvia.",
        "Me l'has d'ensenyar algun dia.", "Quan vulguis, és molt fàcil.",
        "Algú vol més vi?", "Jo sí, gràcies.", "Explica'ns el viatge.",
        "Va ser llarg però molt interessant.", "Vaig conèixer gent de tot arreu.",
        "Tornaràs a marxar?", "Encara no ho sé.", "Pensa-hi bé.",
        "Ho faré, t'ho prometo.", "Brindem per això!"],
}


def track(ep: int) -> str:
    if State.disney:
        return f"Harness S1:E{ep} Episodio {ep} - Català · [CC].vtt"
    return f"Harness S01E0{ep} Episodio {ep} - ca - Catalán [CC].nfimsc"


def cues(ep: int) -> list[dict]:
    """Una línea cada 2,8 s desde el segundo 1, de 2,4 s cada una (en ms)."""
    return [{"text": t, "start": int((1 + i * 2.8) * 1000),
             "end": int((1 + i * 2.8 + 2.4) * 1000), "track": 0}
            for i, t in enumerate(LINES[ep])]


class State:
    episode = 1
    disney = False
    at = 0.0


def hms(secs: float) -> str:
    h, rest = divmod(secs, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h):02d}h{int(m):02d}m{s:04.1f}s"


def capture(args, frase: str, at: float):
    """Lo que asbplayer manda al exportar sin palabra, tras «grabar» la línea."""
    time.sleep(1.0)
    note = {"deckName": "Netflix", "modelName": "LinguaMiner", "tags": [],
            "fields": {"Frase": frase, "Font": f"{track(State.episode)} ({hms(at)})"},
            "options": {"allowDuplicate": True},
            "audio": {"filename": "asbp.mp3", "data": args.audio_b64, "fields": ["Audio"]},
            "picture": {"filename": "asbp.jpeg", "data": args.image_b64, "fields": ["Imatge"]}}
    body = json.dumps({"action": "addNote", "version": 6, "params": {"note": note}}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{args.lm}/ankiconnect", data=body,
                                 headers={"Origin": EXT_ORIGIN, "Content-Type": "text/plain"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            print("captura →", r.read().decode()[:80], flush=True)
    except OSError as e:
        print("captura falló:", e, flush=True)


async def serve(args):
    async with websockets.connect(f"ws://127.0.0.1:{args.lm}/ws", origin=EXT_ORIGIN) as ws:
        print("conectado a LinguaMiner", flush=True)
        async for msg in ws:
            if msg == "PONG":
                continue
            req = json.loads(msg)
            m, p = req.get("method"), req.get("params") or {}
            print(m, json.dumps(p, ensure_ascii=False)[:120], flush=True)
            res = {}
            if m == "get-bound-media":
                res = {"media": [{"id": "m1", "type": "streaming", "title": args.title,
                                  "active": True, "loadedSubtitles": [
                                      {"trackNumber": 0, "fileName": track(State.episode)}]}]}
            elif m == "get-subtitles":
                res = {"subtitles": cues(State.episode)}
            elif m == "seek-timestamp":
                State.at = float(p.get("timestamp") or 0)
            elif m == "get-playback-state":        # asbplayer 1.25+
                res = {"playbackState": {"currentTimeMs": State.at * 1000, "paused": True}}
            elif m == "mine-subtitle":
                if p.get("postMineAction") == 3:
                    frase = (p.get("fields") or {}).get("Frase", "")
                    threading.Thread(target=capture, args=(args, frase, State.at),
                                     daemon=True).start()
                res = {"published": True}
            await ws.send(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": res}))


class Control(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/episode/"):
            State.episode = 2 if self.path.endswith("2") else 1
            print("episodio", State.episode, flush=True)
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lm", type=int, default=8978, help="puerto de LinguaMiner (aislado)")
    ap.add_argument("--ctl", type=int, default=8991)
    ap.add_argument("--title", default="Netflix",
                    help="título de la pestaña: «Harness | Disney+» para la de Disney+")
    ap.add_argument("--audio", type=Path, help="mp3 de muestra")
    ap.add_argument("--image", type=Path, help="jpeg de muestra")
    args = ap.parse_args()
    State.disney = "Disney+" in args.title
    args.audio_b64 = base64.b64encode(args.audio.read_bytes() if args.audio else b"MP3").decode()
    args.image_b64 = base64.b64encode(args.image.read_bytes() if args.image else b"JPG").decode()
    srv = ThreadingHTTPServer(("127.0.0.1", args.ctl), Control)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    asyncio.run(serve(args))


if __name__ == "__main__":
    main()
