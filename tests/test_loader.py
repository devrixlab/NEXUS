
from core.loader import (
    DOWNLOADED_CATEGORY,
    SYSTEM_CATEGORY,
    ModuleLoader,
)


class FakeClient:
    pass


class FakeModule:
    def __init__(self, source_path, fail=False):
        self._nexus_source_path = str(source_path)
        self.fail = fail
        self.unloaded = False

    def _unload_module(self):
        if self.fail:
            raise RuntimeError("Unload failed")

        self.unloaded = True


def create_module_file(directory, filename, content=None):
    directory.mkdir(parents=True, exist_ok=True)

    filepath = directory / filename
    filepath.write_text(
        content or "from hikka_compat import loader\n",
        encoding="utf-8",
    )

    return filepath


def configure_modules_dir(monkeypatch, modules_dir):
    monkeypatch.setattr(
        "core.loader.MODULES_DIR",
        str(modules_dir),
    )


def test_load_all_detects_system_modules(monkeypatch, tmp_path):
    modules_dir = tmp_path / "modules"
    system_dir = modules_dir / "_system"

    configure_modules_dir(monkeypatch, modules_dir)

    filepath = create_module_file(
        system_dir,
        "system_test.py",
    )

    loader = ModuleLoader(FakeClient())
    loaded = []

    monkeypatch.setattr(
        loader,
        "load_hikka_module",
        lambda filepath, prefix, **kwargs: loaded.append(
            (filepath, kwargs.get("category"))
        ),
    )

    loader.load_all(prefix="!")

    assert len(loaded) == 1
    assert loaded[0][0] == str(filepath)
    assert loaded[0][1] == SYSTEM_CATEGORY


def test_load_all_detects_downloaded_modules(monkeypatch, tmp_path):
    modules_dir = tmp_path / "modules"
    downloaded_dir = modules_dir / "_downloaded"

    configure_modules_dir(monkeypatch, modules_dir)

    filepath = create_module_file(
        downloaded_dir,
        "user_test.py",
    )

    loader = ModuleLoader(FakeClient())
    loaded = []

    monkeypatch.setattr(
        loader,
        "load_hikka_module",
        lambda filepath, prefix, **kwargs: loaded.append(
            (filepath, kwargs.get("category"))
        ),
    )

    loader.load_all()

    assert len(loaded) == 1
    assert loaded[0][0] == str(filepath)
    assert loaded[0][1] == DOWNLOADED_CATEGORY


def test_load_all_detects_both_categories(monkeypatch, tmp_path):
    modules_dir = tmp_path / "modules"
    system_dir = modules_dir / "_system"
    downloaded_dir = modules_dir / "_downloaded"

    configure_modules_dir(monkeypatch, modules_dir)

    system_file = create_module_file(
        system_dir,
        "system_test.py",
    )
    downloaded_file = create_module_file(
        downloaded_dir,
        "downloaded_test.py",
    )

    loader = ModuleLoader(FakeClient())
    loaded = []

    monkeypatch.setattr(
        loader,
        "load_hikka_module",
        lambda filepath, prefix, **kwargs: loaded.append(
            (filepath, kwargs.get("category"))
        ),
    )

    loader.load_all()

    assert len(loaded) == 2
    assert (
        str(system_file),
        SYSTEM_CATEGORY,
    ) in loaded
    assert (
        str(downloaded_file),
        DOWNLOADED_CATEGORY,
    ) in loaded


def test_load_all_ignores_modules_in_root(monkeypatch, tmp_path):
    modules_dir = tmp_path / "modules"

    configure_modules_dir(monkeypatch, modules_dir)

    create_module_file(
        modules_dir,
        "old_module.py",
    )

    create_module_file(
        modules_dir / "_system",
        "system_test.py",
    )

    loader = ModuleLoader(FakeClient())
    loaded = []

    monkeypatch.setattr(
        loader,
        "load_hikka_module",
        lambda filepath, prefix, **kwargs: loaded.append(
            filepath
        ),
    )

    loader.load_all()

    assert len(loaded) == 1
    assert loaded[0].endswith("system_test.py")


def test_load_all_ignores_init_files(monkeypatch, tmp_path):
    modules_dir = tmp_path / "modules"

    configure_modules_dir(monkeypatch, modules_dir)

    create_module_file(
        modules_dir / "_system",
        "__init__.py",
        "SYSTEM_PACKAGE = True\n",
    )

    create_module_file(
        modules_dir / "_downloaded",
        "__init__.py",
        "DOWNLOADED_PACKAGE = True\n",
    )

    loader = ModuleLoader(FakeClient())
    loaded = []

    monkeypatch.setattr(
        loader,
        "load_hikka_module",
        lambda filepath, prefix, **kwargs: loaded.append(filepath),
    )

    loader.load_all()

    assert loaded == []


def test_load_all_handles_missing_module_directories(
    monkeypatch,
    tmp_path,
):
    modules_dir = tmp_path / "modules"

    configure_modules_dir(monkeypatch, modules_dir)

    modules_dir.mkdir()

    loader = ModuleLoader(FakeClient())

    loader.load_all()

    assert loader.modules == []


def test_unload_hikka_module_removes_instance(tmp_path):
    loader = ModuleLoader(FakeClient())

    source = tmp_path / "example.py"
    source.write_text(
        "class Example: pass\n",
        encoding="utf-8",
    )

    instance = FakeModule(source)
    loader.modules.append(instance)

    result = loader.unload_hikka_module(source)

    assert result == 1
    assert instance.unloaded is True
    assert instance not in loader.modules


def test_unload_hikka_module_removes_all_matching_instances(tmp_path):
    loader = ModuleLoader(FakeClient())

    source = tmp_path / "example.py"
    other_source = tmp_path / "other.py"

    first = FakeModule(source)
    second = FakeModule(source)
    other = FakeModule(other_source)

    loader.modules.extend([first, second, other])

    result = loader.unload_hikka_module(source)

    assert result == 2
    assert first.unloaded
    assert second.unloaded
    assert not other.unloaded

    assert first not in loader.modules
    assert second not in loader.modules
    assert other in loader.modules


def test_unload_hikka_module_preserves_instance_on_error(tmp_path):
    loader = ModuleLoader(FakeClient())

    source = tmp_path / "example.py"
    instance = FakeModule(source, fail=True)

    loader.modules.append(instance)

    result = loader.unload_hikka_module(source)

    assert result == -1
    assert instance in loader.modules
    assert instance.unloaded is False


def test_unload_hikka_module_ignores_unrelated_instances(tmp_path):
    loader = ModuleLoader(FakeClient())

    first = FakeModule(tmp_path / "first.py")
    second = FakeModule(tmp_path / "second.py")

    loader.modules.extend([first, second])

    result = loader.unload_hikka_module(
        tmp_path / "third.py"
    )

    assert result == 0
    assert len(loader.modules) == 2
