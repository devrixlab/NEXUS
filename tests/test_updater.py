
import asyncio
import sys
from types import SimpleNamespace

import hikka_compat.loader as compat_loader
import hikka_compat.utils as compat_utils

# Алиасы для прямого импорта Hikka-модуля в тестах.
sys.modules.setdefault("modules.loader", compat_loader)
sys.modules.setdefault("modules.utils", compat_utils)

from modules._system.updater import UpdaterMod


def make_updater():
    updater = UpdaterMod.__new__(UpdaterMod)
    updater.strings = UpdaterMod.strings
    return updater


def test_is_git_repo_true(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()

    updater = make_updater()

    assert updater._is_git_repo() is True


def test_is_git_repo_false(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    updater = make_updater()

    assert updater._is_git_repo() is False


def test_run_git_success(monkeypatch):
    updater = make_updater()

    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout="abc123\n",
            stderr="",
        )

    monkeypatch.setattr(
        "modules._system.updater.subprocess.run",
        fake_run,
    )

    code, out, err = updater._run_git(["rev-parse", "HEAD"])

    assert code == 0
    assert out == "abc123"
    assert err == ""


def test_run_git_failure(monkeypatch):
    updater = make_updater()

    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="fatal: not a git repository",
        )

    monkeypatch.setattr(
        "modules._system.updater.subprocess.run",
        fake_run,
    )

    code, out, err = updater._run_git(["fetch", "--all"])

    assert code == 1
    assert out == ""
    assert "not a git repository" in err


def test_run_git_handles_exception(monkeypatch):
    updater = make_updater()

    def fake_run(*args, **kwargs):
        raise OSError("Git executable not found")

    monkeypatch.setattr(
        "modules._system.updater.subprocess.run",
        fake_run,
    )

    code, out, err = updater._run_git(["fetch"])

    assert code == 1
    assert out == ""
    assert "Git executable not found" in err


def test_escape_html():
    updater = make_updater()

    result = updater._escape("<script>&test</script>")

    assert result == "&lt;script&gt;&amp;test&lt;/script&gt;"


def test_dirty_repository_stops_update(monkeypatch):
    updater = make_updater()
    updater._is_git_repo = lambda: True

    git_calls = []

    def fake_git(args, timeout=60):
        git_calls.append(args)
        return 0, " M config.py", ""

    updater._run_git = fake_git

    answers = []

    async def fake_answer(message, text, **kwargs):
        answers.append(text)

    monkeypatch.setattr(compat_utils, "answer", fake_answer)
    monkeypatch.setattr(
        compat_utils,
        "get_args_raw",
        lambda message: "",
    )

    asyncio.run(updater.update(SimpleNamespace()))

    assert git_calls == [["status", "--porcelain"]]
    assert answers == [updater.strings["checking"], updater.strings["dirty"]]


def test_restart_requests_main_process_restart():
    updater = make_updater()
    disconnected = []

    updater.client = SimpleNamespace(
        disconnect=lambda: disconnected.append(True)
    )

    asyncio.run(updater._restart())

    assert updater.client._nexus_restart_requested is True
    assert disconnected == [True]
