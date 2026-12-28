"""The models of Hugging Face, file by file.

snapshot_download asks first for the list of files with their sizes, and Hugging Face may
refuse that list to an address for a good while («429 Too Many Requests», 28 Dec 2026) and
still give the files: the first transcription failed however many times it was tried. The
names are also in what it says of the model, which is asked for anyway.
"""
from fnmatch import fnmatch
from pathlib import Path


def fetch(repo: str, wanted: tuple = ("*",), dest: Path | None = None) -> str:
    """The folder with the files of `repo` that are like `wanted`: `dest`, or the usual
    place for models. What is already there isn't downloaded again."""
    from huggingface_hub import HfApi, hf_hub_download, snapshot_download
    from huggingface_hub.utils import LocalEntryNotFoundError
    try:
        # without a time limit of ours it has none, and a network that doesn't answer keeps it there
        info = HfApi().model_info(repo, timeout=10)
        names = [f.rfilename for f in info.siblings or []]
        names = [n for n in names if any(fnmatch(n, w) for w in wanted)]
        if not names:
            raise LocalEntryNotFoundError(f"Hugging Face says that {repo} has no files")
    except Exception:
        if dest:
            raise
        folder = snapshot_download(repo, allow_patterns=list(wanted), local_files_only=True)   # downloaded before?
        if not (Path(folder) / "model.bin").exists():
            raise                                        # only in part: it is still to be downloaded
        return folder
    # the model, the last one: with it there, the rest is too
    names.sort(key=lambda n: n.endswith("model.bin"))
    for i, name in enumerate(names):
        # the first one also notes down which version it is, for when there is no connection;
        # by its version, what is already there isn't even asked for
        path = Path(hf_hub_download(repo, name, local_dir=dest, revision=info.sha if i else None))
    return str(dest or path.parents[name.count("/")])


def refused(exc: BaseException) -> bool:
    """Whether it is Hugging Face that doesn't give it, and not the disk, say."""
    from huggingface_hub.utils import HfHubHTTPError, LocalEntryNotFoundError
    return isinstance(exc, (HfHubHTTPError, LocalEntryNotFoundError))
