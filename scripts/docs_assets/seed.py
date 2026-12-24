"""Deja la app aislada como la de alguien que lleva unos meses con alemán.

    python scripts/docs_assets/seed.py --app http://127.0.0.1:8979 --films /tmp/lm-docs

Con una carpeta de datos vacía: crea los dos episodios, un libro y el estado de
las palabras. Nunca lo apuntes a tu app de verdad (8977): marca palabras.
"""
import argparse
import time
from pathlib import Path

import requests

# Los hermanos Grimm, «Der Froschkönig» (1857): dominio público
BOOK = """In den alten Zeiten, wo das Wünschen noch geholfen hat, lebte ein König, dessen Töchter waren alle schön. Aber die jüngste war so schön, dass die Sonne selber, die doch so vieles gesehen hat, sich verwunderte, sooft sie ihr ins Gesicht schien.

Nahe bei dem Schloss des Königs lag ein großer dunkler Wald, und in dem Wald unter einer alten Linde war ein Brunnen. Wenn nun der Tag recht heiß war, so ging das Königskind hinaus in den Wald und setzte sich an den Rand des kühlen Brunnens.

Und wenn sie Langeweile hatte, so nahm sie eine goldene Kugel, warf sie in die Höhe und fing sie wieder. Und das war ihr liebstes Spielwerk.

Nun trug es sich einmal zu, dass die goldene Kugel der Königstochter nicht in ihr Händchen fiel, das sie in die Höhe gehalten hatte, sondern vorbei auf die Erde schlug und geradezu ins Wasser hineinrollte. Die Königstochter folgte ihr mit den Augen nach, aber die Kugel verschwand, und der Brunnen war tief, so tief, dass man keinen Grund sah.

Da fing sie an zu weinen und weinte immer lauter und konnte sich gar nicht trösten.
"""
KNOWN_TOP = 1500
KNOWN = ("schön kommst morgen leider arbeiten endlich warm genug weißen geschwommen "
         "hatten angst natürlich stimmen halten überhaupt besuchen öfter sonntag "
         "zusammen hinfahren muss mitbringen kind bruder hand mal wasser stehen klar tisch "
         "dorf leer draußen heute hast alle könig tochter alt jung sonne wald dunkel tag heiß").split()
LEARNING = "strand schade boot brunnen".split()
NEW = "welle kuchen schlüssel abgemacht vergiss kugel linde langeweile".split()


def main(app: str, films: Path) -> None:
    def post(path, **kw):
        r = requests.post(app + path, timeout=60, **kw)
        r.raise_for_status()
        return r.json()

    def job(r):
        while True:
            j = requests.get(f"{app}/api/jobs/{r['job_id']}", timeout=10).json()
            if j["status"] == "error":
                raise SystemExit(j)
            if j["status"] == "done":
                return j["result"]
            time.sleep(0.2)

    if requests.get(app + "/api/sessions", timeout=10).json():
        raise SystemExit("la carpeta de datos no está vacía: usa una nueva")
    job(post("/api/sessions/text", files={"file": ("Der Froschkönig.txt", BOOK.encode())}))
    for n in "21":                                  # el 1 el último: sale el primero
        sid = job(post("/api/sessions/upload", files={
            "file": (f"Am Meer - Folge {n}.mp4", (films / f"film{n}.mp4").read_bytes())}))["session_id"]
        time.sleep(1.1)                              # la biblioteca ordena por segundos
        post(f"/api/sessions/{sid}/subtitles",
             files={"file": (f"film{n}.srt", (films / f"film{n}.srt").read_bytes())})
    post("/api/words/bulk-known", json={"top_n": KNOWN_TOP})
    for status, lemmas in (("known", KNOWN), ("learning", LEARNING), ("unknown", NEW)):
        for lemma in lemmas:
            post("/api/words/status", json={"lemma": lemma, "status": status})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--app", default="http://127.0.0.1:8979")
    p.add_argument("--films", type=Path, required=True)
    a = p.parse_args()
    main(a.app, a.films)
