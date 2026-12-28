"""app/hub.py: the models of Hugging Face, when it gives the files and not their list
(28 Dec 2026: «429 Too Many Requests» for more than twenty minutes, on the first transcription)."""
from pathlib import Path
from types import SimpleNamespace

import httpx
import huggingface_hub
import pytest
from huggingface_hub.utils import HfHubHTTPError, LocalEntryNotFoundError

from app import hub, jobs, languages
from app import transcribe as T

ROOT = Path(__file__).resolve().parent.parent


def too_many():
    request = httpx.Request("GET", "https://huggingface.co/api/models/x/tree/main")
    return HfHubHTTPError("429 Too Many Requests", response=httpx.Response(429, request=request))


@pytest.fixture()
def hugging_face(monkeypatch, tmp_path):
    """It says what a model has and gives each file, but not the list with the sizes."""
    asked, versions = [], []

    def snapshot(repo, local_files_only=False, **kw):
        asked.append("kept" if local_files_only else "list")
        raise LocalEntryNotFoundError("Got: HfHubHTTPError: 429 Too Many Requests") from too_many()

    def one(repo, name, local_dir=None, revision=None):
        asked.append(name)
        versions.append(revision)
        path = Path(local_dir or tmp_path / "hub" / "snapshots" / "abc") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(repo, encoding="utf-8")
        return str(path)

    names = [".gitattributes", "README.md", "model.bin", "config.json", "tokenizer.json", "vocabulary.txt"]
    monkeypatch.setattr(huggingface_hub, "snapshot_download", snapshot)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", one)
    monkeypatch.setattr(huggingface_hub.HfApi, "model_info", lambda self, repo, timeout: SimpleNamespace(
        sha="abc", siblings=[SimpleNamespace(rfilename=n) for n in names]))
    return SimpleNamespace(asked=asked, versions=versions, names=names, folder=tmp_path / "hub" / "snapshots" / "abc")


def test_a_voice_model_is_downloaded_without_the_list(hugging_face):
    assert T._folder("small") == str(hugging_face.folder)
    assert hugging_face.asked == ["config.json", "tokenizer.json", "vocabulary.txt", "model.bin"], \
        "the model, the last one: a download cut short isn't taken for a whole one"
    assert (hugging_face.folder / "model.bin").read_text(encoding="utf-8") == "Systran/faster-whisper-small"
    T._folder("someone/their-model")
    assert (hugging_face.folder / "model.bin").read_text(encoding="utf-8") == "someone/their-model"


def test_what_is_there_is_not_asked_for_file_by_file(hugging_face):
    """With its version, the library looks in the computer first. The first one goes without
    it: that is what notes down the version, and without the note there is no model offline."""
    T._folder("small")
    assert hugging_face.versions == [None, "abc", "abc", "abc"]


def test_a_translator_goes_to_its_own_folder_whole(hugging_face, tmp_path):
    hugging_face.names.append("sub/more.json")
    dest = tmp_path / "translate-x"
    assert hub.fetch("a/b", dest=dest) == str(dest)
    assert {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()} == set(hugging_face.names)


def down(monkeypatch, error):
    def model_info(self, repo, timeout):
        raise error
    monkeypatch.setattr(huggingface_hub.HfApi, "model_info", model_info)


def test_without_connection_the_one_there_is_goes_on_working(hugging_face, monkeypatch, tmp_path):
    down(monkeypatch, httpx.ConnectError("getaddrinfo failed"))
    kept = tmp_path / "kept"
    kept.mkdir()
    asked = []
    monkeypatch.setattr(huggingface_hub, "snapshot_download",
                        lambda repo, **kw: asked.append((repo, kw["local_files_only"])) or str(kept))
    (kept / "config.json").touch()
    with pytest.raises(jobs.JobError):
        T._folder("small")          # cut short: what is left of it isn't a model
    (kept / "model.bin").touch()
    assert T._folder("small") == str(kept) and set(asked) == {("Systran/faster-whisper-small", True)}


@pytest.mark.parametrize("error", [too_many(), httpx.ConnectError("getaddrinfo failed")], ids=["refused", "offline"])
def test_when_it_cannot_be_downloaded_it_is_said_in_your_language(hugging_face, monkeypatch, error):
    """What came out was the library's, in English and with its addresses."""
    down(monkeypatch, error)
    with pytest.raises(jobs.JobError) as e:
        T._folder("small")
    assert e.value.key == "err.model_fetch" and "http" not in str(e.value)


def test_a_model_without_files_is_one_that_could_not_be_downloaded(hugging_face, tmp_path):
    hugging_face.names.clear()
    with pytest.raises(jobs.JobError) as e:
        T._folder("small")
    assert e.value.key == "err.model_fetch" and hugging_face.asked == ["kept"], "the one from before, if there is one"
    with pytest.raises(LocalEntryNotFoundError, match="a/b has no files"):
        hub.fetch("a/b", dest=tmp_path / "x")


@pytest.mark.parametrize("code", languages.PROFILES)
def test_each_voice_model_is_where_faster_whisper_has_it(monkeypatch, code):
    from faster_whisper.utils import _MODELS
    monkeypatch.setattr(hub, "fetch", lambda repo, wanted: repo)
    for name in languages.PROFILES[code]["whisper_models"].values():
        assert T._folder(name) == _MODELS.get(name, name)


def test_another_failure_says_what_it_is(hugging_face, monkeypatch):
    def full(*a, **kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", full)
    with pytest.raises(OSError, match="No space left"):
        T._folder("small")


def test_a_long_message_stays_inside_its_box():
    """An address in it left the box over the video with a scroll bar."""
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    assert "overflow-wrap: anywhere" in css.split("#ea-text {")[1].split("}")[0]
