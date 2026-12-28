
# tests/test_loadmod.py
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
