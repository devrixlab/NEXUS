# core/loader.py
import os
import sys
import re
import importlib
import importlib.util
import inspect
import traceback
import telethon
from telethon import TelegramClient, events
from .base import Module


class ModuleLoader:
    def __init__(self, client: TelegramClient):
        self.client = client
        self.modules = []

    def load_all(self, prefix: str = "."):
        modules_dir = "modules"
        if not os.path.exists(modules_dir):
            return

        # 1. Обычные и Hikka модули из modules/
        for filename in os.listdir(modules_dir):
            if not filename.endswith(".py") or filename.startswith("__"):
                continue
            filepath = os.path.join(modules_dir, filename)

            try:
                with open(filepath, encoding="utf-8") as f:
                    head = f.read(2000)
            except Exception as e:
                print(f"[Loader] ❌ Не удалось прочитать {filename}: {e}")
                continue

            is_hikka = (
                re.search(r'^\s*from\s+\.\.\s+import\s+loader', head, re.MULTILINE)
                or re.search(r'^\s*import\s+hikka_compat', head, re.MULTILINE)
                or re.search(r'^\s*from\s+hikka_compat', head, re.MULTILINE)
                or re.search(r'^\s*from\s+hikka\b', head, re.MULTILINE)
            )

            if is_hikka:
                self.load_hikka_module(filepath, prefix)
            else:
                module_name = f"modules.{filename[:-3]}"
                print(f"[Loader] Пытаюсь загрузить: {module_name}")
                try:
                    module = importlib.import_module(module_name)
                except Exception as e:
                    print(f"[Loader] ❌ Ошибка импорта {module_name}: {e}")
                    traceback.print_exc()
                    continue

                found = False
                for name, obj in inspect.getmembers(module):
                    if inspect.isclass(obj) and issubclass(obj, Module) and obj is not Module:
                        try:
                            instance = obj(self.client, prefix=prefix)
                            self.modules.append(instance)
                            print(f"[Loader] ✅ Загружен модуль: {instance.name} (префикс: {prefix})")
                            found = True
                        except Exception as e:
                            print(f"[Loader] ❌ Ошибка создания {name}: {e}")
                            traceback.print_exc()
                if not found:
                    print(f"[Loader] ⚠️ В {module_name} не найден класс Module")

        # 2. Системные модули из modules/_system/
        system_dir = os.path.join(modules_dir, "_system")
        if os.path.exists(system_dir):
            for filename in os.listdir(system_dir):
                if not filename.endswith(".py") or filename.startswith("__"):
                    continue
                filepath = os.path.join(system_dir, filename)
                self.load_hikka_module(filepath, prefix)

    def load_hikka_module(self, filepath, prefix="."):
        print(f"[Loader] Пытаюсь загрузить Hikka-модуль: {filepath}")
        module_name = os.path.basename(filepath)[:-3]

        sys.modules['hikkatl'] = telethon
        sys.modules['hikkatl.types'] = telethon.tl.types
        sys.modules['hikkatl.tl.functions'] = telethon.tl.functions
        sys.modules['hikkatl.extensions'] = telethon.extensions

        import hikka_compat.loader as hikka_loader
        import hikka_compat.utils as hikka_utils

        fake_package_name = f"hikka_compat.modules.{module_name}"
        sys.modules[fake_package_name] = type(sys)(fake_package_name)
        sys.modules[f"hikka_compat.modules.{module_name}.loader"] = hikka_loader
        sys.modules[f"hikka_compat.modules.{module_name}.utils"] = hikka_utils

        try:
            spec = importlib.util.spec_from_file_location(fake_package_name, filepath)
            module = importlib.util.module_from_spec(spec)
            sys.modules[fake_package_name] = module
            spec.loader.exec_module(module)

            found_any = False
            for name, obj in inspect.getmembers(module):
                if name.startswith("_"):
                    continue
                if inspect.isclass(obj) and issubclass(obj, hikka_loader.Module) and obj is not hikka_loader.Module:
                    found_any = True
                    try:
                        sig = inspect.signature(obj.__init__)
                        params = [
                            p for n, p in sig.parameters.items()
                            if n != "self" and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
                        ]
                        if len(params) >= 2:
                            instance = obj(self.client, prefix=prefix)
                        elif len(params) == 1:
                            instance = obj(self.client)
                        else:
                            instance = obj()
                            instance.client = self.client
                            if not hasattr(instance, "prefix"):
                                instance.prefix = prefix
                            if hasattr(instance, "_setup_module"):
                                instance._setup_module()
                    except Exception as e:
                        print(f"[Loader] ❌ Ошибка создания {name}: {e}")
                        traceback.print_exc()
                        continue

                    self.modules.append(instance)
                    print(f"[Loader] ✅ Загружен Hikka-модуль: {getattr(instance, 'name', name)}")
                    return True

            if not found_any:
                print(f"[Loader] ⚠️ В {module_name} не найдено ни одного класса Module")
        except Exception as e:
            print(f"[Loader] ❌ Ошибка загрузки Hikka-модуля {module_name}: {e}")
            traceback.print_exc()
            return False
        finally:
            for key in list(sys.modules.keys()):
                if key.startswith(fake_package_name) or key.startswith('hikkatl'):
                    del sys.modules[key]
                