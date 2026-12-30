
import asyncio
import sys
from types import SimpleNamespace

import hikka_compat.loader as compat_loader
import hikka_compat.utils as compat_utils

# Алиасы для прямого импорта Hikka-модуля в тестах.
sys.modules.setdefault("modules.loader", compat_loader)
sys.modules.setdefault("modules.utils", compat_utils)

from modules._system.updater import UpdaterMod # noqa: E402, I001

def make_updater():
    updater = UpdaterMod.__new__(UpdaterMod)
    updater.strings = UpdaterMod.strings
    return updater


def test_is_git_repo_true(monkeypatch):
    updater = make_updater()

    def fake_git(args, timeout=60):
        assert args == ["rev-parse", "--is-inside-work-tree"]
        return 0, "true", ""

    monkeypatch.setattr(updater, "_run_git", fake_git)

    assert updater._is_git_repo() is True


def test_is_git_repo_false(monkeypatch):
    updater = make_updater()

    def fake_git(args, timeout=60):
        return 128, "", "fatal: not a git repository"

    monkeypatch.setattr(updater, "_run_git", fake_git)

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

def test_update_rolls_back_when_pip_fails(
    monkeypatch,
    tmp_path,
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / "requirements.txt").write_text(
        "new-package==1.0\n",
        encoding="utf-8",
    )

    updater = make_updater()
    updater.config = {"AutoRestart": True}
    updater.client = SimpleNamespace(
    disconnect=lambda: None
)

    git_calls = []
    git_responses = iter([
        (0, "true", ""),  # проверка git-репозитория
        (0, "", ""),                 # status
        (0, "", ""),                 # fetch
        (0, "old-commit", ""),       # local hash
        (0, "origin/main", ""),      # upstream
        (0, "new-commit", ""),       # remote hash
        (0, "", ""),                 # pull
        (0, "", ""),                 # rollback
    ])

    def fake_git(args, timeout=60):
        git_calls.append(args)

        if args == ["merge", "--ff-only", "@{u}"]:
            (tmp_path / "requirements.txt").write_text(
            "new-package==2.0\n",
            encoding="utf-8",
        )

        return next(git_responses)

    monkeypatch.setattr(updater, "_run_git", fake_git)

    pip_calls = []

    def fake_run(*args, **kwargs):
        pip_calls.append(args)
        return SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="pip installation failed",
        )

    monkeypatch.setattr(
        "modules._system.updater.subprocess.run",
        fake_run,
    )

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

    assert git_calls[-1] == [
        "reset", "--hard", "old-commit"
    ]
    assert len(pip_calls) == 1
    assert updater.strings["rollback_success"] in answers
    assert updater.strings["pulled"] not in answers


def test_update_successfully_installs_requirements(
    monkeypatch,
    tmp_path,
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / "requirements.txt").write_text(
        "new-package==1.0\n",
        encoding="utf-8",
    )

    updater = make_updater()
    updater.config = {"AutoRestart": True}

    git_responses = iter([
        (0, "true", ""),  # проверка git-репозитория
        (0, "", ""),
        (0, "", ""),
        (0, "old-commit", ""),
        (0, "origin/main", ""),
        (0, "new-commit", ""),
        (0, "", ""),
    ])

    git_calls = []

    def fake_git(args, timeout=60):
        git_calls.append(args)

        if args == ["merge", "--ff-only", "@{u}"]:
            (tmp_path / "requirements.txt").write_text(
            "new-package==2.0\n",
            encoding="utf-8",
        )

        return next(git_responses)
    monkeypatch.setattr(updater, "_run_git", fake_git)

    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout="Successfully installed",
            stderr="",
        )

    monkeypatch.setattr(
        "modules._system.updater.subprocess.run",
        fake_run,
    )

    answers = []
    restarts = []

    async def fake_answer(message, text, **kwargs):
        answers.append(text)

    async def fake_sleep(seconds):
        pass

    async def fake_restart():
        restarts.append(True)

    monkeypatch.setattr(compat_utils, "answer", fake_answer)
    monkeypatch.setattr(
        compat_utils,
        "get_args_raw",
        lambda message: "",
    )
    monkeypatch.setattr(
        "modules._system.updater.asyncio.sleep",
        fake_sleep,
    )
    monkeypatch.setattr(updater, "_restart", fake_restart)

    asyncio.run(updater.update(SimpleNamespace()))

    assert updater.strings["req_installed"] in answers
    assert updater.strings["pulled"] in answers
    assert restarts == [True]
    assert not any(
        call[:2] == ["reset", "--hard"]
        for call in git_calls
    )


def test_update_rolls_back_when_requirements_become_empty(
    monkeypatch,
    tmp_path,
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / "requirements.txt").write_text(
        "old-package==1.0\n",
        encoding="utf-8",
    )

    updater = make_updater()
    updater.config = {"AutoRestart": True}

    git_responses = iter([
        (0, "true", ""),  # проверка git-репозитория
        (0, "", ""),
        (0, "", ""),
        (0, "old-commit", ""),
        (0, "origin/main", ""),
        (0, "new-commit", ""),
        (0, "", ""),
        (0, "", ""),
    ])

    git_calls = []

    def fake_git(args, timeout=60):
        git_calls.append(args)

        if args == ["merge", "--ff-only", "@{u}"]:
            (tmp_path / "requirements.txt").write_text(
                "",
                encoding="utf-8",
            )

        return next(git_responses)

    monkeypatch.setattr(updater, "_run_git", fake_git)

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

    assert git_calls[-1] == [
        "reset", "--hard", "old-commit"
    ]
    assert updater.strings["rollback_success"] in answers
    assert updater.strings["pulled"] not in answers


def test_update_rolls_back_when_requirements_read_fails(
    monkeypatch,
    tmp_path,
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / "requirements.txt").write_text(
        "old-package==1.0\n",
        encoding="utf-8",
    )

    updater = make_updater()
    updater.config = {"AutoRestart": True}

    git_responses = iter([
        (0, "true", ""),  # проверка git-репозитория
        (0, "", ""),
        (0, "", ""),
        (0, "old-commit", ""),
        (0, "origin/main", ""),
        (0, "new-commit", ""),
        (0, "", ""),
        (0, "", ""),
    ])

    git_calls = []

    def fake_git(args, timeout=60):
        git_calls.append(args)
        return next(git_responses)

    monkeypatch.setattr(updater, "_run_git", fake_git)

    # Первое чтение успешно, второе после pull вызывает ошибку.
    real_open = open
    read_count = 0

    def fake_open(file, *args, **kwargs):
        nonlocal read_count

        if file == "requirements.txt":
            read_count += 1

            if read_count == 2:
                raise OSError("permission denied")

        return real_open(file, *args, **kwargs)

    monkeypatch.setattr("builtins.open", fake_open)

    answers = []
    restart_calls = []

    async def fake_answer(message, text, **kwargs):
        answers.append(text)

    async def fake_restart(message):
        restart_calls.append(message)

    monkeypatch.setattr(compat_utils, "answer", fake_answer)
    monkeypatch.setattr(
        compat_utils,
        "get_args_raw",
        lambda message: "",
    )
    monkeypatch.setattr(updater, "_restart", fake_restart)

    asyncio.run(updater.update(SimpleNamespace()))

    assert read_count == 2
    assert git_calls[-1] == [
        "reset", "--hard", "old-commit"
    ]
    assert updater.strings["rollback_success"] in answers
    assert updater.strings["pulled"] not in answers
    assert restart_calls == []
