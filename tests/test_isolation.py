"""The tests never open the data folder of whoever runs them: importing
app.main already opens the database, migrates it and makes the day's backup."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from app import config

ROOT = Path(__file__).resolve().parent.parent


def test_the_suite_has_its_own_data_folder():
    tmp = Path(tempfile.gettempdir()).resolve()
    assert tmp in config.APP_DIR.resolve().parents
    assert config.DB_PATH.parent == config.APP_DIR
    assert os.environ["LINGUAMINER_DIR"] == str(config.APP_DIR)


def test_a_folder_set_by_hand_is_not_touched(tmp_path):
    """Neither the usual one nor LINGUAMINER_DIR's: only their models are read."""
    mine = tmp_path / "mine"
    (mine / "models").mkdir(parents=True)
    code = ("import runpy; runpy.run_path('tests/conftest.py');"
            "from app import config, main;"
            "print(config.APP_DIR); print((config.APP_DIR / 'models').resolve())")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, text=True,
                         capture_output=True, check=True, encoding="utf-8",
                         env={**os.environ, "LINGUAMINER_DIR": str(mine),
                              "PYTHONIOENCODING": "utf-8"}).stdout.splitlines()
    assert Path(out[-2]) != mine
    assert [p.name for p in mine.iterdir()] == ["models"]
    if sys.platform != "win32":             # linking there needs permissions
        assert Path(out[-1]) == (mine / "models").resolve()
        assert not Path(out[-2]).exists()   # and it is deleted at the end: Windows doesn't let go of an open file
    assert (mine / "models").is_dir()       # without taking the models with it
