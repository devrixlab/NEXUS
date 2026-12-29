import os
import sys
import re
import types
import importlib
import importlib.util
import inspect
import traceback

import telethon
from telethon import TelegramClient
from importlib.machinery import SourceFileLoader
from .base import Module


PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULES_DIR = os.path.join(PROJECT_DIR, "modules")


class ModuleLoader:
    def __init__(self, client: TelegramClient):
        self.client = client
        self.modules = []

    @staticmethod
    def _normalize_path(filepath):
        return os.path.normcase(
            os.path.realpath(os.path.abspath(filepath))
        )

    def unload_hikka_module(self, filepath):
        """
        Выгрузить все экземпляры Hikka-модуля,
        зарегистрированные из указанного файла.

        Возвращает:
            количество выгруженных экземпляров;
            -1, если произошла ошибка очистки.
        """
        target_path = self._normalize_path(filepath)

        matches = [
            instance
            for instance in self.modules
            if getattr(instance, "_nexus_source_path", None)
            and self._normalize_path(
                instance._nexus_source_path
            ) == target_path
        ]

        unloaded = 0
        failed = False

        for instance in reversed(matches):
            try:
                unload = getattr(instance, "_unload_module", None)

                if callable(unload):
                    unload()

                self.modules.remove(instance)
                unloaded += 1

                print(
                    f"[Loader] ✅ Выгружен модуль: "
                    f"{getattr(instance, 'name', type(instance).__name__)}"
                )

            except Exception as error:
                failed = True

                print(
                    f"[Loader] ❌ Ошибка выгрузки "
                    f"{type(instance).__name__}: {error}"
                )
                traceback.print_exc()

        return -1 if failed else unloaded

    def load_all(self, prefix: str = "."):
        """Загрузить обычные и системные модули."""

        modules_dir = os.path.abspath(
            os.path.join(os.getcwd(), "modules")
        )

        if not os.path.isdir(modules_dir):
            modules_dir = MODULES_DIR

        if not os.path.isdir(modules_dir):
            print(
                f"[Loader] ❌ Папка модулей не найдена: "
                f"{modules_dir}"
            )
            return

        # Обычные модули.
        for filename in sorted(os.listdir(modules_dir)):
            if not filename.endswith(".py") or filename.startswith("__"):
                continue

            filepath = os.path.join(modules_dir, filename)

            try:
                with open(filepath, "r", encoding="utf-8") as file:
                    head = file.read(4000)
            except OSError as error:
                print(
                    f"[Loader] ❌ Не удалось прочитать "
                    f"{filename}: {error}"
                )
                continue

            is_hikka = bool(
                re.search(
                    r"^\s*from\s+\.\.\s+import\s+loader",
                    head,
                    re.MULTILINE,
                )
                or re.search(
                    r"^\s*import\s+hikka_compat",
                    head,
                    re.MULTILINE,
                )
                or re.search(
                    r"^\s*from\s+hikka_compat",
                    head,
                    re.MULTILINE,
                )
                or re.search(
                    r"^\s*from\s+hikka\b",
                    head,
                    re.MULTILINE,
                )
            )

            if is_hikka:
                self.load_hikka_module(filepath, prefix)
                continue

            module_name = f"modules.{filename[:-3]}"

            print(
                f"[Loader] Пытаюсь загрузить: {module_name}"
            )

            try:
                module = importlib.import_module(module_name)
            except Exception as error:
                print(
                    f"[Loader] ❌ Ошибка импорта "
                    f"{module_name}: {error}"
                )
                traceback.print_exc()
                continue

            found = False

            for name, obj in inspect.getmembers(
                module,
                inspect.isclass,
            ):
                if obj is Module or not issubclass(obj, Module):
                    continue

                if obj.__module__ != module.__name__:
                    continue

                found = True

                try:
                    instance = obj(
                        self.client,
                        prefix=prefix,
                    )

                    self.modules.append(instance)

                    print(
                        f"[Loader] ✅ Загружен модуль: "
                        f"{instance.name} "
                        f"(префикс: {prefix})"
                    )

                except Exception as error:
                    print(
                        f"[Loader] ❌ Ошибка создания "
                        f"{name}: {error}"
                    )
                    traceback.print_exc()

            if not found:
                print(
                    f"[Loader] ⚠️ В {module_name} "
                    f"не найден класс Module"
                )

        # Системные Hikka-модули.
        system_dir = os.path.join(
            modules_dir,
            "_system",
        )

        if os.path.isdir(system_dir):
            for filename in sorted(os.listdir(system_dir)):
                if (
                    not filename.endswith(".py")
                    or filename.startswith("__")
                ):
                    continue

                filepath = os.path.join(
                    system_dir,
                    filename,
                )

                self.load_hikka_module(
                    filepath,
                    prefix,
                )

    def load_hikka_module(
        self,
        filepath,
        prefix=".",
        module_file=None,
    ):
        """
        Загрузить Hikka-совместимый модуль.

        module_file позволяет указать конечный путь,
        если исходный filepath является временным файлом.
        """
        filepath = os.path.abspath(filepath)

        if not os.path.isfile(filepath):
            print(
                f"[Loader] ❌ Файл не найден: {filepath}"
            )
            return False

        source_path = os.path.abspath(
            module_file if module_file is not None else filepath
        )

        print(
            f"[Loader] Пытаюсь загрузить Hikka-модуль: "
            f"{source_path}"
        )

        module_name = os.path.basename(source_path)[:-3]

        fake_package_name = (
            f"hikka_compat.modules.{module_name}"
        )

        aliases = {
            "hikkatl": telethon,
            "hikkatl.types": telethon.tl.types,
            "hikkatl.tl.functions": telethon.tl.functions,
            "hikkatl.extensions": telethon.extensions,
        }

        missing = object()
        previous_aliases = {}

        fake_module_prefix = fake_package_name
        previous_fake_modules = {}

        try:
            # Сохраняем существующие алиасы.
            for alias, value in aliases.items():
                previous_aliases[alias] = sys.modules.get(
                    alias,
                    missing,
                )
                sys.modules[alias] = value

            # Сохраняем предыдущие записи временного пакета.
            for key, value in list(sys.modules.items()):
                if (
                    key == fake_module_prefix
                    or key.startswith(fake_module_prefix + ".")
                ):
                    previous_fake_modules[key] = value

            import hikka_compat.loader as hikka_loader
            import hikka_compat.utils as hikka_utils

            # Подготавливаем совместимый пакет.
            fake_package = types.ModuleType(
                fake_package_name
            )

            fake_package.__package__ = fake_package_name
            fake_package.__path__ = [
                os.path.dirname(filepath)
            ]

            sys.modules[fake_package_name] = fake_package

            sys.modules[
                f"{fake_package_name}.loader"
            ] = hikka_loader

            sys.modules[
                f"{fake_package_name}.utils"
            ] = hikka_utils

            spec = importlib.util.spec_from_file_location(
                fake_package_name,
                filepath,
                loader=SourceFileLoader(
                    fake_package_name,
                    filepath,
                ),
            )

            if spec is None or spec.loader is None:
                print(
                    "[Loader] ❌ Не удалось создать "
                    "спецификацию модуля"
                )
                return False

            module = importlib.util.module_from_spec(spec)

            # Указываем конечный путь до исполнения кода.
            if module_file is not None:
                module.__file__ = source_path
                module.__spec__.origin = source_path

            sys.modules[fake_package_name] = module

            spec.loader.exec_module(module)

            loaded_count = 0
            found_any = False

            for name, obj in inspect.getmembers(
                module,
                inspect.isclass,
            ):
                if name.startswith("_"):
                    continue

                if obj is hikka_loader.Module:
                    continue

                if not issubclass(obj, hikka_loader.Module):
                    continue

                # Не загружаем классы из импортированных модулей.
                if obj.__module__ != module.__name__:
                    continue

                found_any = True

                try:
                    signature = inspect.signature(
                        obj.__init__
                    )

                    params = [
                        parameter
                        for parameter in signature.parameters.values()
                        if parameter.name != "self"
                        and parameter.kind in (
                            parameter.POSITIONAL_ONLY,
                            parameter.POSITIONAL_OR_KEYWORD,
                        )
                    ]

                    if len(params) >= 2:
                        instance = obj(
                            self.client,
                            prefix=prefix,
                        )

                    elif len(params) == 1:
                        instance = obj(self.client)

                    else:
                        instance = obj()
                        instance.client = self.client

                        if not hasattr(instance, "prefix"):
                            instance.prefix = prefix

                        if hasattr(instance, "_setup_module"):
                            instance._setup_module()

                    # Запоминаем исходный файл экземпляра.
                    instance._nexus_source_path = source_path

                    self.modules.append(instance)
                    loaded_count += 1

                    print(
                        f"[Loader] ✅ Загружен Hikka-модуль: "
                        f"{getattr(instance, 'name', name)}"
                    )

                except Exception as error:
                    print(
                        f"[Loader] ❌ Ошибка создания "
                        f"{name}: {error}"
                    )
                    traceback.print_exc()

            if not found_any:
                print(
                    f"[Loader] ⚠️ В {module_name} "
                    f"не найдено ни одного класса Module"
                )

            return loaded_count > 0

        except Exception as error:
            print(
                f"[Loader] ❌ Ошибка загрузки "
                f"Hikka-модуля {module_name}: {error}"
            )
            traceback.print_exc()
            return False

        finally:
            # Удаляем временные записи этого модуля.
            for key in list(sys.modules.keys()):
                if (
                    key == fake_module_prefix
                    or key.startswith(fake_module_prefix + ".")
                ):
                    del sys.modules[key]

            # Восстанавливаем прежние записи.
            sys.modules.update(previous_fake_modules)

            # Восстанавливаем прежние hikkatl-алиасы.
            for alias, previous in previous_aliases.items():
                if previous is missing:
                    sys.modules.pop(alias, None)
                else:
                    sys.modules[alias] = previous