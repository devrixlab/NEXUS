
import os

import pytest

from modules._system import github_dlm


def test_convert_github_blob_url():
    assert github_dlm.convert_to_raw(
        "https://github.com/user/repo/blob/main/modules/test.py"
    ) == (
        "https://raw.githubusercontent.com/"
        "user/repo/main/modules/test.py"
    )


def test_convert_github_raw_url():
    assert github_dlm.convert_to_raw(
        "https://raw.githubusercontent.com/user/repo/main/test.py"
    ) == (
        "https://raw.githubusercontent.com/"
        "user/repo/main/test.py"
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/user/repo/blob/main/test.py",
        "https://example.com/user/repo/blob/main/test.py",
        "https://github.com/user/repo/blob/main/test.txt",
        "https://github.com/user/repo/blob/main/test.py?download=1",
        "https://github.com/user/repo/blob/main/test.py#fragment",
        "https://user:password@github.com/user/repo/blob/main/test.py",
        "https://github.com:443/user/repo/blob/main/test.py",
        "https://github.com/user/repo/",
    ],
)
def test_convert_rejects_invalid_urls(url):
    assert github_dlm.convert_to_raw(url) is None


def test_convert_rejects_invalid_port():
    assert github_dlm.convert_to_raw(
        "https://github.com:invalid/user/repo/blob/main/test.py"
    ) is None


def test_safe_filename():
    assert github_dlm.safe_filename(
        "https://raw.githubusercontent.com/user/repo/main/test.py"
    ) == "test.py"


@pytest.mark.parametrize(
    "url",
    [
        "https://raw.githubusercontent.com/user/repo/main/.hidden.py",
        "https://raw.githubusercontent.com/user/repo/main/../test.py",
        "https://raw.githubusercontent.com/user/repo/main/test.txt",
        "https://raw.githubusercontent.com/user/repo/main/",
        "https://raw.githubusercontent.com/user/repo/main/bad%20name.py",
    ],
)
def test_safe_filename_rejects_invalid_names(url):
    assert github_dlm.safe_filename(url) is None


def test_validate_python_valid():
    valid, error = github_dlm.validate_python(
        "class Test:\n    pass\n"
    )

    assert valid is True
    assert error is None


def test_validate_python_invalid():
    valid, error = github_dlm.validate_python(
        "def broken(:\n    pass\n"
    )

    assert valid is False
    assert "Синтаксическая ошибка" in error


class FakeMessage:
    def __init__(self):
        self.text = None
        self.parse_mode = None

    async def edit(self, text, **kwargs):
        self.text = text
        self.parse_mode = kwargs.get("parse_mode")
        return self


class FakeEvent(FakeMessage):
    def __init__(self, raw_text):
        super().__init__()
        self.raw_text = raw_text
        self.sender_id = 1


class FakeLoader:
    def __init__(self, result=True):
        self.result = result
        self.modules = []
        self.calls = []

    def load_hikka_module(
        self,
        filepath,
        prefix,
        module_file=None,
        category="system",
    ):
        self.calls.append(
            {
                "filepath": filepath,
                "prefix": prefix,
                "module_file": module_file,
                "category": category,
            }
        )
        return self.result


class FakeClient:
    def __init__(self, loader=None):
        self.loader = loader


def make_module(client=None):
    module = github_dlm.GithubDlm.__new__(
        github_dlm.GithubDlm
    )
    module.client = client or FakeClient()
    module.prefix = "."
    module._is_owner = lambda event: True
    return module


@pytest.mark.asyncio
async def test_dlm_requires_url():
    module = make_module()
    event = FakeEvent(".dlm")

    await module.dlm(event)

    assert "Использование" in event.text


@pytest.mark.asyncio
async def test_dlm_rejects_invalid_url():
    module = make_module()
    event = FakeEvent(
        ".dlm https://example.com/test.py"
    )

    await module.dlm(event)

    assert "Неверная ссылка" in event.text


@pytest.mark.asyncio
async def test_dlm_rejects_existing_file_without_force(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        github_dlm,
        "MODULES_DIR",
        str(tmp_path),
    )

    (tmp_path / "test.py").write_text(
        "print('old')",
        encoding="utf-8",
    )

    module = make_module()
    event = FakeEvent(
        ".dlm https://github.com/user/repo/blob/main/test.py"
    )

    await module.dlm(event)

    assert "уже существует" in event.text


@pytest.mark.asyncio
async def test_dlm_saves_to_downloaded_and_sets_category(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        github_dlm,
        "MODULES_DIR",
        str(tmp_path),
    )

    async def fake_download(url):
        return "class Test:\n    pass\n"

    monkeypatch.setattr(
        github_dlm,
        "download_python_file",
        fake_download,
    )

    loader = FakeLoader(result=True)
    client = FakeClient(loader)
    module = make_module(client)

    event = FakeEvent(
        ".dlm https://github.com/user/repo/blob/main/test.py"
    )

    await module.dlm(event)

    saved_path = tmp_path / "test.py"

    assert saved_path.is_file()
    assert saved_path.read_text(encoding="utf-8") == (
        "class Test:\n    pass\n"
    )

    assert len(loader.calls) == 1

    call = loader.calls[0]

    assert call["filepath"] == str(saved_path)
    assert call["category"] == "downloaded"
    assert call["prefix"] == "."

    assert "загружен и сохранён" in event.text
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.asyncio
async def test_dlm_removes_file_when_loader_fails(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        github_dlm,
        "MODULES_DIR",
        str(tmp_path),
    )

    async def fake_download(url):
        return "class Test:\n    pass\n"

    monkeypatch.setattr(
        github_dlm,
        "download_python_file",
        fake_download,
    )

    module = make_module(
        FakeClient(FakeLoader(result=False))
    )

    event = FakeEvent(
        ".dlm https://github.com/user/repo/blob/main/test.py"
    )

    await module.dlm(event)

    assert not (tmp_path / "test.py").exists()
    assert "не удалось загрузить" in event.text.lower()


@pytest.mark.asyncio
async def test_dlm_force_updates_existing_file(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        github_dlm,
        "MODULES_DIR",
        str(tmp_path),
    )

    target = tmp_path / "test.py"
    target.write_text(
        "print('old')",
        encoding="utf-8",
    )

    async def fake_download(url):
        return "print('new')\n"

    monkeypatch.setattr(
        github_dlm,
        "download_python_file",
        fake_download,
    )

    loader = FakeLoader()
    module = make_module(FakeClient(loader))

    event = FakeEvent(
        ".dlm https://github.com/user/repo/blob/main/test.py --force"
    )

    await module.dlm(event)

    assert target.read_text(encoding="utf-8") == (
        "print('new')\n"
    )

    # При обновлении работающий экземпляр не перезагружается.
    assert loader.calls == []
    assert "обновлён" in event.text


@pytest.mark.asyncio
async def test_dlm_does_not_save_invalid_python(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        github_dlm,
        "MODULES_DIR",
        str(tmp_path),
    )

    async def fake_download(url):
        return "def broken(:\n"

    monkeypatch.setattr(
        github_dlm,
        "download_python_file",
        fake_download,
    )

    module = make_module()
    event = FakeEvent(
        ".dlm https://github.com/user/repo/blob/main/test.py"
    )

    await module.dlm(event)

    assert not (tmp_path / "test.py").exists()
    assert "не прошёл проверку" in event.text


@pytest.mark.asyncio
async def test_dlm_denies_non_owner(monkeypatch):
    module = make_module()
    module._is_owner = lambda event: False

    event = FakeEvent(
        ".dlm https://github.com/user/repo/blob/main/test.py"
    )

    await module.dlm(event)

    assert event.text is None


@pytest.mark.asyncio
async def test_modules_reports_missing_loader():
    module = make_module()
    event = FakeEvent(".modules")

    await module.modules(event)

    assert "Loader не найден" in event.text


@pytest.mark.asyncio
async def test_modules_reports_empty_list():
    module = make_module(
        FakeClient(FakeLoader())
    )
    event = FakeEvent(".modules")

    await module.modules(event)

    assert "Нет загруженных модулей" in event.text


@pytest.mark.asyncio
async def test_unload_reports_missing_module():
    module = make_module(
        FakeClient(FakeLoader())
    )
    event = FakeEvent(".unload missing")

    await module.unload(event)

    assert "не найден" in event.text.lower()

@pytest.mark.asyncio
async def test_dlm_removes_file_when_loader_raises(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        github_dlm,
        "MODULES_DIR",
        str(tmp_path),
    )

    async def fake_download(url):
        return "class Test:\n    pass\n"

    monkeypatch.setattr(
        github_dlm,
        "download_python_file",
        fake_download,
    )

    class RaisingLoader:
        modules = []

        def load_hikka_module(self, *args, **kwargs):
            raise RuntimeError("Loader failure")

    module = make_module(
        FakeClient(RaisingLoader())
    )

    event = FakeEvent(
        ".dlm https://github.com/user/repo/blob/main/test.py"
    )

    await module.dlm(event)

    assert not (tmp_path / "test.py").exists()
    assert not list(tmp_path.glob("*.tmp"))
    assert "Loader failure" in event.text