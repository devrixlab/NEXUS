
import asyncio
import os

from modules._system import loadmod


def test_validate_python_ok():
    ok, err = loadmod.validate_python("x = 1\n")
    assert ok and err is None


def test_validate_python_bad():
    ok, err = loadmod.validate_python("def broken(:\n")
    assert not ok and err


def test_extract_imports():
    imports = loadmod.extract_imports(
        "import os\n"
        "import requests\n"
        "from aiohttp import ClientSession\n"
    )

    assert "os" in imports
    assert "requests" in imports
    assert "aiohttp" in imports


def test_resolve_pip_names_no_stdlib():
    names = loadmod.resolve_pip_names({"os", "sys"})
    assert names == []


def test_extract_imports_ignores_comments():
    imports = loadmod.extract_imports(
        "# import fake_package\n"
        "import os\n"
    )

    assert "os" in imports
    assert "fake_package" not in imports


def test_extract_imports_handles_aliases():
    imports = loadmod.extract_imports(
        "import requests as req\n"
        "from aiohttp import ClientSession\n"
    )

    assert "requests" in imports
    assert "aiohttp" in imports


def test_resolve_pip_names_is_deterministic(monkeypatch):
    monkeypatch.setattr(
        loadmod,
        "is_module_available",
        lambda name: False,
    )

    imports = {
        "requests",
        "some_missing_package",
        "another_missing_package",
    }

    first = loadmod.resolve_pip_names(imports)
    second = loadmod.resolve_pip_names(imports)

    assert first == second
    assert first == sorted(first)


class FakeEvent:
    def __init__(self, raw_text=""):
        self.raw_text = raw_text
        self.responses = []
        self.sender_id = 123

    async def edit(self, text, **kwargs):
        self.responses.append(text)

    async def get_reply_message(self):
        return self.reply


class FakeLoader:
    def __init__(
        self,
        unload_result=1,
        load_results=None,
    ):
        self.unload_result = unload_result
        self.load_results = list(load_results or [])
        self.unloaded_paths = []
        self.loaded = []

    def unload_hikka_module(self, path):
        self.unloaded_paths.append(path)

        if isinstance(self.unload_result, list):
            return self.unload_result.pop(0)

        return self.unload_result

    def load_hikka_module(self, *args, **kwargs):
        self.loaded.append((args, kwargs))

        if self.load_results:
            return self.load_results.pop(0)

        return True


def make_loadmod(client=None):
    module = loadmod.LoadMod.__new__(loadmod.LoadMod)
    module.client = client
    module.prefix = "/"
    return module


def prepare_lm_test(
    monkeypatch,
    tmp_path,
    loader,
    content="class TestModule:\n    pass\n",
):
    downloaded_dir = tmp_path / "_downloaded"

    monkeypatch.setattr(
        loadmod,
        "DOWNLOADED_DIR",
        str(downloaded_dir),
    )
    monkeypatch.setattr(
        loadmod,
        "is_owner",
        lambda sender_id: True,
    )
    monkeypatch.setattr(
        loadmod,
        "resolve_pip_names",
        lambda imports: [],
    )

    client = type(
        "Client",
        (),
        {"loader": loader},
    )()

    module = make_loadmod(client)

    event = FakeEvent("/lm")
    event.reply = type(
        "Reply",
        (),
        {
            "document": None,
            "raw_text": content,
        },
    )()

    return module, event, downloaded_dir


def test_unloadmod_uses_downloaded_directory(monkeypatch):
    loader = FakeLoader(unload_result=1)
    module = make_loadmod(
        type("Client", (), {"loader": loader})()
    )
    event = FakeEvent("/unloadmod example.py")

    monkeypatch.setattr(
        loadmod,
        "is_owner",
        lambda sender_id: True,
    )
    monkeypatch.setattr(
        loadmod,
        "DOWNLOADED_DIR",
        "/fake/modules/_downloaded",
    )

    asyncio.run(module.unloadmod(event))

    assert loader.unloaded_paths == [
        os.path.join(
            "/fake/modules/_downloaded",
            "example.py",
        )
    ]
    assert "выгружен" in event.responses[-1]


def test_unloadmod_rejects_invalid_filename(monkeypatch):
    loader = FakeLoader()
    module = make_loadmod(
        type("Client", (), {"loader": loader})()
    )
    event = FakeEvent("/unloadmod ../example.py")

    monkeypatch.setattr(
        loadmod,
        "is_owner",
        lambda sender_id: True,
    )

    asyncio.run(module.unloadmod(event))

    assert loader.unloaded_paths == []
    assert "Недопустимое имя файла" in event.responses[-1]


def test_unloadmod_handles_missing_loader(monkeypatch):
    module = make_loadmod(
        type("Client", (), {})()
    )
    event = FakeEvent("/unloadmod example.py")

    monkeypatch.setattr(
        loadmod,
        "is_owner",
        lambda sender_id: True,
    )

    asyncio.run(module.unloadmod(event))

    assert "Загрузчик модулей не найден" in event.responses[-1]


def test_unloadmod_handles_missing_module(monkeypatch):
    loader = FakeLoader(unload_result=0)
    module = make_loadmod(
        type("Client", (), {"loader": loader})()
    )
    event = FakeEvent("/unloadmod example.py")

    monkeypatch.setattr(
        loadmod,
        "is_owner",
        lambda sender_id: True,
    )
    monkeypatch.setattr(
        loadmod,
        "DOWNLOADED_DIR",
        "/fake/modules/_downloaded",
    )

    asyncio.run(module.unloadmod(event))

    assert loader.unloaded_paths
    assert "не найден" in event.responses[-1]


def test_restore_old_module_uses_downloaded_category():
    loader = FakeLoader()
    module = make_loadmod()

    result = asyncio.run(
        module._restore_old_module(
            loader,
            "/fake/modules/_downloaded/example.py",
            True,
        )
    )

    assert result is True
    assert len(loader.loaded) == 1

    args, kwargs = loader.loaded[0]

    assert args[0] == "/fake/modules/_downloaded/example.py"
    assert args[1] == "/"
    assert kwargs["category"] == loadmod.DOWNLOADED_CATEGORY


def test_restore_old_module_skips_when_not_unloaded():
    loader = FakeLoader()
    module = make_loadmod()

    result = asyncio.run(
        module._restore_old_module(
            loader,
            "/fake/modules/_downloaded/example.py",
            False,
        )
    )

    assert result is True
    assert loader.loaded == []


def test_restore_old_module_handles_loader_error():
    class BrokenLoader:
        def load_hikka_module(self, *args, **kwargs):
            raise RuntimeError("load failed")

    module = make_loadmod()

    result = asyncio.run(
        module._restore_old_module(
            BrokenLoader(),
            "/fake/modules/_downloaded/example.py",
            True,
        )
    )

    assert result is False


def test_lm_loads_new_module_into_downloaded_directory(
    monkeypatch,
    tmp_path,
):
    loader = FakeLoader(unload_result=0)

    module, event, downloaded_dir = prepare_lm_test(
        monkeypatch,
        tmp_path,
        loader,
    )

    asyncio.run(module.lm(event))

    saved_file = downloaded_dir / "loaded_mod.py"

    assert saved_file.is_file()
    assert saved_file.read_text(encoding="utf-8") == (
        "class TestModule:\n"
        "    pass\n"
    )

    assert len(loader.loaded) == 1

    args, kwargs = loader.loaded[0]

    assert args[1] == "/"
    assert kwargs["module_file"] == str(saved_file)
    assert kwargs["category"] == loadmod.DOWNLOADED_CATEGORY

    assert "успешно загружен" in event.responses[-1]

    assert not (downloaded_dir / "loaded_mod.py.tmp").exists()
    assert not (downloaded_dir / "loaded_mod.py.bak").exists()


def test_lm_updates_existing_module(
    monkeypatch,
    tmp_path,
):
    loader = FakeLoader(
        unload_result=1,
        load_results=[True],
    )

    module, event, downloaded_dir = prepare_lm_test(
        monkeypatch,
        tmp_path,
        loader,
        content="class NewModule:\n    value = 2\n",
    )

    downloaded_dir.mkdir(parents=True)

    saved_file = downloaded_dir / "loaded_mod.py"
    saved_file.write_text(
        "class OldModule:\n    value = 1\n",
        encoding="utf-8",
    )

    asyncio.run(module.lm(event))

    assert saved_file.read_text(encoding="utf-8") == (
        "class NewModule:\n"
        "    value = 2\n"
    )

    assert loader.unloaded_paths == [str(saved_file)]
    assert len(loader.loaded) == 1

    assert not (downloaded_dir / "loaded_mod.py.tmp").exists()
    assert not (downloaded_dir / "loaded_mod.py.bak").exists()

    assert "успешно загружен" in event.responses[-1]


def test_lm_restores_old_module_after_update_failure(
    monkeypatch,
    tmp_path,
):
    loader = FakeLoader(
        unload_result=1,
        load_results=[False, True],
    )

    module, event, downloaded_dir = prepare_lm_test(
        monkeypatch,
        tmp_path,
        loader,
        content="class BrokenReplacement:\n    pass\n",
    )

    downloaded_dir.mkdir(parents=True)

    saved_file = downloaded_dir / "loaded_mod.py"
    old_content = "class OldModule:\n    value = 1\n"

    saved_file.write_text(
        old_content,
        encoding="utf-8",
    )

    asyncio.run(module.lm(event))

    assert saved_file.read_text(encoding="utf-8") == old_content

    assert len(loader.loaded) == 2

    restore_args, restore_kwargs = loader.loaded[1]

    assert restore_args[0] == str(saved_file)
    assert restore_kwargs["category"] == loadmod.DOWNLOADED_CATEGORY

    assert not (downloaded_dir / "loaded_mod.py.tmp").exists()
    assert not (downloaded_dir / "loaded_mod.py.bak").exists()

    assert "Обновление отменено" in event.responses[-1]


def test_lm_removes_new_file_after_load_failure(
    monkeypatch,
    tmp_path,
):
    loader = FakeLoader(
        unload_result=0,
        load_results=[False],
    )

    module, event, downloaded_dir = prepare_lm_test(
        monkeypatch,
        tmp_path,
        loader,
    )

    asyncio.run(module.lm(event))

    assert not (downloaded_dir / "loaded_mod.py").exists()
    assert not (downloaded_dir / "loaded_mod.py.tmp").exists()
    assert not (downloaded_dir / "loaded_mod.py.bak").exists()

    assert "Обновление отменено" in event.responses[-1]
