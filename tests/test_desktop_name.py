"""On the Mac, the app's menu says «LinguaMiner», not «python»."""
import sys
from types import SimpleNamespace

from app import desktop


def _appkit(info):
    names = []
    bundle = SimpleNamespace(localizedInfoDictionary=lambda: None, infoDictionary=lambda: info)
    proc = SimpleNamespace(setProcessName_=names.append)
    return SimpleNamespace(NSBundle=SimpleNamespace(mainBundle=lambda: bundle),
                           NSProcessInfo=SimpleNamespace(processInfo=lambda: proc)), names


def test_the_mac_menu_has_the_app_name(monkeypatch):
    info = {}
    mod, names = _appkit(info)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "Foundation", mod)
    desktop._name_the_app()
    assert info["CFBundleName"] == "LinguaMiner" and names == ["LinguaMiner"]


def test_other_systems_and_failures_do_not_stop_the_app(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "Foundation", None)    # importing it would fail
    desktop._name_the_app()
    monkeypatch.setattr(sys, "platform", "darwin")
    desktop._name_the_app()


def test_the_name_is_set_before_the_window_library_reads_it():
    import inspect
    src = inspect.getsource(desktop.main)
    assert src.index("_name_the_app()") < src.index("import webview")
