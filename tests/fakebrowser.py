"""La interfaz (static/*.js) corriendo en node, con un navegador de mentira.

Los tests de la interfaz leían app.js como texto, y así no se ve cuándo pasan
las cosas: «Probar con un ejemplo» salía o no según qué petición llegara
antes. fakebrowser.js carga los mismos scripts que index.html y deja decidir
el orden de las respuestas, que son las de la app de verdad.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None,
                                reason="hace falta node para correr la interfaz")

# lo que pide la página al arrancar
BOOT = ("/api/settings", "/api/sessions", "/api/setup-status",
        "/api/anki/status", "/api/health", "/api/asbplayer/events")


def server(tmp_path) -> TestClient:
    """La app con la base en tmp_path: vacía, como una instalación nueva."""
    import app.main as main
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def run_page(tmp_path, steps, *, hold=(), responses=None, search="") -> dict:
    """Arranca la página y corre `steps` (ver fakebrowser.js).

    Devuelve {"results": lo que devolvió cada paso eval, "errors": [...],
    "unanswered": los «POST /ruta» que nadie contestó}.
    Las respuestas de arranque salen del servidor; `responses` añade o pisa
    (un GET va por su ruta, lo demás por «MÉTODO ruta»). `search`: lo que va
    tras la dirección («?embed=disney»: la capa sobre Disney+).
    """
    c = server(tmp_path)
    answers = {p: c.get(p).json() for p in BOOT}
    answers.update(responses or {})
    scenario = tmp_path / "escenario.json"
    scenario.write_text(json.dumps({"responses": answers, "hold": list(hold), "search": search,
                                    "steps": steps}), encoding="utf-8")
    r = subprocess.run(
        [NODE, str(ROOT / "tests" / "fakebrowser.js"), str(ROOT / "static"),
         str(scenario)],
        capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)
