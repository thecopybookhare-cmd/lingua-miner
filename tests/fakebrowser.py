"""The interface (static/*.js) running in node, with a fake browser.

The interface tests used to read app.js as text, and that doesn't show when things
happen: "Try with an example" appeared or not depending on which request came
back first. fakebrowser.js loads the same scripts as index.html and lets you
decide the order of the responses, which are those of the real app.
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

# what the page asks for on startup
BOOT = ("/api/settings", "/api/sessions", "/api/setup-status",
        "/api/anki/status", "/api/health", "/api/asbplayer/events")


def server(tmp_path) -> TestClient:
    """The app with its database in tmp_path: empty, like a fresh install."""
    import app.main as main
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def run_page(tmp_path, steps, *, hold=(), responses=None, search="") -> dict:
    """Starts the page and runs `steps` (see fakebrowser.js).

    Returns {"results": what each eval step returned, "errors": [...],
    "unanswered": the "POST /path" calls nobody answered}.
    Startup responses come from the server; `responses` adds or overrides
    (a GET goes by its path, the rest by "METHOD path"). `search`: what goes
    after the address ("?embed=disney": the overlay on Disney+).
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
