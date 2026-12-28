"""Known-word backups retain the study language without breaking old files."""
import pytest

import app.main as main
from tests.fakebrowser import needs_node, run_page, server


def test_export_tags_only_the_current_language(tmp_path):
    c = server(tmp_path)
    main.db.set_word_status(main.CON, "chat", "known", "fr")
    main.db.set_word_status(main.CON, "gatto", "learning", "it")
    assert c.post("/api/settings", json={"language": "fr"}).status_code == 200
    data = c.get("/api/words/export").json()
    assert data["version"] == 1
    assert data["language"] == "fr"
    assert data["statuses"] == {"chat": "known"}


@pytest.mark.parametrize("tagged", [True, False])
def test_import_same_language_and_legacy_file(tmp_path, tagged):
    c = server(tmp_path)
    assert c.post("/api/settings", json={"language": "fr"}).status_code == 200
    main.db.set_word_status(main.CON, "chien", "learning", "fr")
    payload = {"statuses": {"chat": "known", "chien": "ignored"}, "overwrite": False}
    if tagged:
        payload["language"] = "fr"
    response = c.post("/api/words/import", json=payload)
    assert response.status_code == 200
    assert response.json() == {"imported": 1, "skipped": 1}
    assert main.db.word_statuses(main.CON, "fr") == {"chat": "known", "chien": "learning"}
    assert main.db.word_statuses(main.CON, "it") == {}


@pytest.mark.parametrize("overwrite", [False, True])
def test_mismatch_imports_nothing_even_with_overwrite(tmp_path, overwrite):
    c = server(tmp_path)
    main.db.set_word_status(main.CON, "chat", "learning", "it")
    main.db.set_word_status(main.CON, "chien", "known", "fr")
    assert c.post("/api/settings", json={"language": "it"}).status_code == 200
    response = c.post("/api/words/import", json={
        "language": "fr", "statuses": {"chat": "ignored", "nouveau": "known"},
        "overwrite": overwrite,
    })
    assert response.status_code == 400
    assert response.json()["error_key"] == "err.word_import_language"
    assert response.json()["error_args"] == ["Français", "Italiano"]
    assert main.db.word_statuses(main.CON, "it") == {"chat": "learning"}
    assert main.db.word_statuses(main.CON, "fr") == {"chien": "known"}


def test_import_keeps_the_checked_language_if_setting_changes(tmp_path, monkeypatch):
    c = server(tmp_path)
    calls = []

    def language():
        calls.append(None)
        return "fr" if len(calls) == 1 else "it"

    monkeypatch.setattr(main, "_lang", language)
    response = c.post("/api/words/import", json={
        "language": "fr", "statuses": {"chat": "known", "chien": "learning"},
    })
    assert response.status_code == 200
    assert main.db.word_statuses(main.CON, "fr") == {"chat": "known", "chien": "learning"}
    assert main.db.word_statuses(main.CON, "it") == {}


@needs_node
def test_settings_import_forwards_language_and_clears_failed_input(tmp_path):
    out = run_page(tmp_path, [{"eval": """
        setUILang("en");
        const calls = [], real = fetch;
        fetch = (url, opts) => {
          if (url !== "/api/words/import") return real(url, opts);
          calls.push(JSON.parse(opts.body));
          return Promise.resolve({ok: false, status: 400, json: async () => ({
            error: "wrong language", error_key: "err.word_import_language",
            error_args: ["Français", "Italiano"]
          })});
        };
        const input = {files: [{text: async () => JSON.stringify({
          version: 1, language: "fr", statuses: {chat: "known"}
        })}], value: "words.json"};
        await $("set-import").onchange({target: input});
        return [calls, input.value, $("toast").textContent];
    """}])
    assert not out["errors"], out["errors"]
    calls, value, toast = out["results"][0]
    assert calls == [{"statuses": {"chat": "known"}, "overwrite": False, "language": "fr"}]
    assert value == ""
    assert toast == "This word list is for Français, but you are studying Italiano. Nothing was imported."


@needs_node
def test_settings_import_legacy_envelope_and_bare_map(tmp_path):
    out = run_page(tmp_path, [{"eval": """
        const calls = [], real = fetch;
        fetch = (url, opts) => {
          if (url !== "/api/words/import") return real(url, opts);
          calls.push(JSON.parse(opts.body));
          return Promise.resolve({ok: true, status: 200,
            json: async () => ({imported: 1, skipped: 0})});
        };
        for (const data of [{version: 1, statuses: {chat: "known"}}, {language: "known"}]) {
          const input = {files: [{text: async () => JSON.stringify(data)}], value: "old.json"};
          await $("set-import").onchange({target: input});
        }
        return calls;
    """}])
    assert not out["errors"], out["errors"]
    assert out["results"][0] == [
        {"statuses": {"chat": "known"}, "overwrite": False},
        {"statuses": {"language": "known"}, "overwrite": False},
    ]
