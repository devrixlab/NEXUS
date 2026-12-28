from core.loader import ModuleLoader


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


def test_unload_hikka_module_removes_instance(tmp_path):
    loader = ModuleLoader(FakeClient())

    source = tmp_path / "example.py"
    source.write_text("class Example: pass\n", encoding="utf-8")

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