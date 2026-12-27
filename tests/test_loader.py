from types import ModuleType

from core.loader import ModuleLoader


class FakeClient:
    pass


def test_load_all_detects_hikka_module(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    modules_dir = tmp_path / "modules"
    modules_dir.mkdir()

    (modules_dir / "hikka_test.py").write_text(
        "from hikka_compat import loader\n",
        encoding="utf-8",
    )

    loader = ModuleLoader(FakeClient())
    loaded = []

    monkeypatch.setattr(
        loader,
        "load_hikka_module",
        lambda filepath, prefix: loaded.append(filepath),
    )

    loader.load_all(prefix="!")

    assert len(loaded) == 1
    assert loaded[0].endswith("hikka_test.py")


def test_load_all_detects_system_modules(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    modules_dir = tmp_path / "modules"
    system_dir = modules_dir / "_system"
    system_dir.mkdir(parents=True)

    (system_dir / "system_test.py").write_text(
        "class Example: pass\n",
        encoding="utf-8",
    )

    loader = ModuleLoader(FakeClient())
    loaded = []

    monkeypatch.setattr(
        loader,
        "load_hikka_module",
        lambda filepath, prefix: loaded.append(filepath),
    )

    loader.load_all()

    assert len(loaded) == 1
    assert loaded[0].endswith("system_test.py")