"""In-memory background job registry, polled by the frontend."""
import threading
import traceback
import uuid

JOBS: dict[str, dict] = {}


class JobError(Exception):
    """Foreseeable failure of a job, with a key for the browser to translate. A
    normal `raise ValueError("…")` reaches the user as it is, in Spanish,
    whatever the interface language."""

    def __init__(self, key: str, msg: str, args: tuple | list = ()):
        super().__init__(msg)
        self.key = key
        self.msg_args = list(args)


def running_with_label(label: str) -> str | None:
    """Running job with that tag, if any. Avoids launching two heavy jobs on the
    same thing (e.g. two Whisper runs on one video at once, which fight for the
    CPU and look hung)."""
    for jid, j in list(JOBS.items()):     # copy: another thread may add/remove
        if j["status"] == "running" and j["label"] == label:
            return jid
    return None


def start(target, *args, label="") -> str:
    # cap: the oldest finished jobs are dropped so as not to grow without limit
    # (relevant with share-mode guests launching streams)
    if len(JOBS) > 100:
        done = [k for k, j in JOBS.items() if j["status"] != "running"]
        for k in done[:len(JOBS) - 100]:
            del JOBS[k]
    jid = uuid.uuid4().hex[:8]
    # `message` is the usual text (Spanish) and is still the fallback;
    # `key`+`args` are what the browser translates into the interface language.
    # Without the key, a user in English stared at a bar in Spanish for the three
    # minutes a transcription takes.
    JOBS[jid] = {"status": "running", "progress": 0.0, "label": label,
                 "message": "", "key": "", "args": [], "result": None,
                 "rev": 0}

    def _run():
        try:
            JOBS[jid]["result"] = target(jid, *args)
            JOBS[jid]["status"] = "done"
            JOBS[jid]["progress"] = 1.0
        except Exception as e:  # surfaced to UI
            traceback.print_exc()
            JOBS[jid]["status"] = "error"
            JOBS[jid]["message"] = str(e)
            # only JobError carries a key; the text of any other exception is shown
            # as it is, which is better than nothing
            JOBS[jid]["key"] = getattr(e, "key", "")
            JOBS[jid]["args"] = getattr(e, "msg_args", [])

    threading.Thread(target=_run, daemon=True).start()
    return jid


def set_progress(jid: str, p: float, message: str = "", key: str = "",
                 args: tuple | list = ()):
    if jid in JOBS:
        JOBS[jid]["progress"] = round(p, 3)
        if message or key:
            JOBS[jid]["message"] = message
            JOBS[jid]["key"] = key
            JOBS[jid]["args"] = list(args)


def so_far(jid: str, result):
    """What a running job has done up to now, where its result will be."""
    if jid in JOBS:
        JOBS[jid]["result"] = result


def stop(jid: str):
    """Asks a job to end. Only the ones that look at stopping() do."""
    if jid in JOBS:
        JOBS[jid]["stop"] = True


def stopping(jid: str) -> bool:
    return bool(JOBS.get(jid, {}).get("stop"))


def bump(jid: str):
    """Bumps the job's revision: signals that something new has been saved."""
    if jid in JOBS:
        JOBS[jid]["rev"] += 1


def set_message(jid: str, message: str, key: str = "",
                args: tuple | list = ()):
    if jid in JOBS and (message or key):
        JOBS[jid]["message"] = message
        JOBS[jid]["key"] = key
        JOBS[jid]["args"] = list(args)


def get(jid: str) -> dict | None:
    return JOBS.get(jid)
