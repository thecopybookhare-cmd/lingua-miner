"""The service worker, run in node with a cache and a network that are not real."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SW = Path(__file__).resolve().parent.parent / "static" / "sw.js"

# the cache takes a while to open; the browser reads the answer as soon as it has it
RUN = """
const on = {}, kept = [], lost = [];
process.on("unhandledRejection", (e) => lost.push(String(e)));
globalThis.self = { addEventListener: (type, f) => { on[type] = f; }, location: { origin: "http://app" } };
globalThis.caches = {
  open: () => new Promise((ok) => setTimeout(() => ok({
    put: async (key, res) => { kept.push([key, await res.text()]); } }), 20)),
  match: async () => undefined,
};
globalThis.fetch = async () => new Response("fresh");
eval(require("fs").readFileSync(process.argv[1], "utf8"));
(async () => {
  let answer;
  on.fetch({ request: { method: "GET", url: "http://app" + process.argv[2], mode: process.argv[3] },
             respondWith: (p) => { answer = p; } });
  const read = await (await answer).text();
  setTimeout(() => console.log(JSON.stringify({ read, kept, lost })), 60);
})();
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="sin node")
@pytest.mark.parametrize("path, mode, key", [("/", "navigate", "/index.html"),
                                             ("/app.js?v=1", "no-cors", "/app.js")])
def test_what_is_shown_is_also_kept_for_offline(path, mode, key):
    r = subprocess.run(["node", "-e", RUN, str(SW), path, mode], capture_output=True,
                       text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"read": "fresh", "kept": [[key, "fresh"]], "lost": []}
