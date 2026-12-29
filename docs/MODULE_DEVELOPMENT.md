# NEXUS Module Development Guide

This guide explains how to develop native and Hikka-compatible modules for NEXUS.

## 1. Module Architecture

NEXUS supports two module categories:

| Category | Directory | Description |
|---|---|---|
| System | `modules/_system/` | Modules included in the NEXUS project |
| Downloaded | `modules/_downloaded/` | User-installed modules |

NEXUS currently supports two module APIs:

- Native NEXUS modules.
- Hikka-compatible modules through `hikka_compat`.

**Important:** Module category and module API are different concepts. Downloaded modules currently use the Hikka-compatible API. Native downloaded modules are not supported yet.

## 2. Creating a Native Module

Create a Python file inside:

```text
modules/_system/
```

Example: `example.py`

```python
from core.base import Module, command


class ExampleModule(Module):
    name = "Example"
    version = "1.0.0"
    author = "Developer"
    description = "Example NEXUS module"

    @command("hello")
    async def hello(self, message):
        await message.reply("Hello from NEXUS!")
```

### Module metadata

Every native module can define:

| Attribute | Description |
|---|---|
| `name` | Display name |
| `version` | Module version |
| `author` | Module author |
| `description` | Module description |

### Base class

Native modules must inherit from:

```python
from core.base import Module
```

The base class provides:

- `self.client` — Telethon client.
- `self.prefix` — command prefix.
- `self.config` — module configuration dictionary.
- `self.commands` — registered command patterns.

## 3. Commands

Use the `@command()` decorator to register commands.

```python
from core.base import Module, command


class ExampleModule(Module):

    @command("hello")
    async def hello(self, message):
        await message.reply("Hello!")
```

If the configured prefix is `.`, the command is:

```text
.hello
```

Commands are registered automatically when the module instance is created.

The command handler receives an `HtmlMessageProxy` object.

## 4. Message Handling

The message proxy forwards attributes and methods from the original Telethon event.

The following methods automatically use HTML parsing unless `parse_mode` is explicitly supplied:

- `reply()`
- `respond()`
- `edit()`
- `answer()`

Example:

```python
@command("info")
async def info(self, message):
    await message.reply(
        "<b>Example</b>\n"
        "<i>NEXUS module</i>"
    )
```

Other attributes and methods are forwarded to the original event.

## 5. Permissions

Import permission helpers from:

```python
from core.permissions import (
    is_owner,
    is_sudo,
    can_run,
)
```

Available functions:

| Function | Description |
|---|---|
| `is_owner(user_id)` | Checks whether the user is the owner |
| `is_sudo(user_id)` | Checks whether the user is the owner or a sudo user |
| `can_run(user_id)` | Checks whether the user can execute commands |
| `can_run(user_id, owner_only=True)` | Checks whether the user is the owner |

Example:

```python
from core.permissions import is_owner

@command("secret")
async def secret(self, message):
    if not is_owner(message.sender_id):
        return

    await message.reply("Owner-only command.")
```

Native command handlers already check `can_run()` before invoking the command. Additional permission checks can restrict commands further.

## 6. Native Module Configuration

Native modules can define an explicit `config_schema`.

Example:

```python
from core.base import Module, command


class ExampleModule(Module):
    name = "Example"
    version = "1.0.0"

    config_schema = {
        "enabled": {
            "type": "boolean",
            "default": True,
            "description": "Enable the module",
        },
        "message": {
            "type": "string",
            "default": "Hello!",
            "description": "Default response",
        },
        "mode": {
            "type": "choice",
            "default": "normal",
            "choices": ["normal", "advanced"],
            "description": "Module operating mode",
        },
        "limit": {
            "type": "integer",
            "default": 10,
            "description": "Maximum number of items",
        },
    }

    def __init__(self, client, prefix="."):
        super().__init__(client, prefix)

        self.config.update({
            key: definition.get("default")
            for key, definition in self.config_schema.items()
        })

    @command("example")
    async def example(self, message):
        if not self.config["enabled"]:
            await message.reply("Module is disabled.")
            return

        await message.reply(self.config["message"])
```

### Supported configuration types

| Type | Python value |
|---|---|
| `string` | `str` |
| `boolean` | `bool` |
| `integer` | `int` |
| `float` | `float` |
| `choice` | One of the allowed values |
| `list` | `list` |
| `dict` | `dict` |
| `any` | Any value |

Configuration is managed through CFG 2.0.

### Configuration persistence

Native module configuration is stored in:

```text
module_configs.json
```

The `ConfigManager` validates values and saves changes.

For native modules, use `self.config` as a dictionary and explicitly declare every configurable parameter in `config_schema`.

## 7. Hikka-Compatible Modules

NEXUS includes a compatibility layer for Hikka-style modules.

Import the API from:

```python
from hikka_compat.loader import (
    Module,
    command,
    ConfigValue,
    ModuleConfig,
    validators,
)
```

Example:

```python
from hikka_compat.loader import (
    Module,
    command,
    ConfigValue,
    validators,
)


class ExampleModule(Module):
    strings = {
        "name": "Example",
    }

    greeting = ConfigValue(
        "Hello!",
        doc="Default greeting",
        validator=validators.String(),
    )

    @command()
    async def hello(self, message):
        await message.reply(self.config["greeting"])
```

Hikka-compatible modules support configuration descriptors and selected decorators.

### Supported compatibility features

- `Module`
- `ConfigValue`
- `ModuleConfig`
- `validators`
- `@command()`
- `@watcher()`
- `@callback_handler()`
- SQLite-backed module storage
- Basic command, watcher and callback registration

The compatibility layer does not implement the complete Hikka API. Features such as inline handlers and loops are not fully implemented by the current adapter.

## 8. Module Storage

Hikka-compatible modules receive a SQLite database:

```text
hikka_data/ModuleClassName.db
```

The adapter provides:

```python
self.get("key", default=None)
self.set("key", value)
```

Example:

```python
@command()
async def counter(self, message):
    count = self.get("counter", 0) + 1
    self.set("counter", count)

    await message.reply(f"Counter: {count}")
```

The database is closed when the module is unloaded.

## 9. Installing Downloaded Modules

Downloaded modules are installed into:

```text
modules/_downloaded/
```

The current loader supports downloaded Hikka-compatible modules.

To install a module:

1. Send a `.py` file to your NEXUS account.
2. Reply to that file with `.lm`.
3. NEXUS validates the Python syntax and processes dependencies.
4. The module is loaded and saved in the downloaded modules directory.

Example:

```text
.lm
```

To request automatic dependency installation:

```text
.lm --install-deps
```

Automatic dependency installation executes `pip install` for detected missing imports. Only use modules from trusted sources.

### Updating a downloaded module

Send the updated `.py` file and repeat the `.lm` command.

NEXUS attempts to unload the previous instance, load the replacement and restore the previous version if loading fails.

### Unloading a downloaded module

```text
.unloadmod example.py
```

The filename must include the `.py` extension.

## 10. Development Guidelines

- Use descriptive module and class names.
- Define module metadata.
- Keep commands asynchronous.
- Validate user input.
- Check permissions for sensitive operations.
- Avoid unnecessary global state.
- Close external resources when unloading.
- Declare native configuration through `config_schema`.
- Do not assume complete Hikka compatibility.
- Test modules before distributing them.

## 11. Testing

Before publishing a module:

1. Check Python syntax.
2. Verify imports and dependencies.
3. Test every command.
4. Test permission restrictions.
5. Test configuration changes.
6. Verify that unloading removes registered handlers.

---

For core architecture and compatibility details, see the NEXUS source code and the other documents in the `docs/` directory.