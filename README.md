# NEXUS

**BEYOND TELEGRAM.**

A modular Telegram Userbot built with Python and Telethon, featuring dynamic module loading, Hikka compatibility, and a flexible configuration system.

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

## Overview

NEXUS is an extensible Telegram Userbot designed around a modular architecture.

### Features

- Modular architecture.
- Dynamic module loading and unloading.
- Hikka-compatible module support.
- GitHub module downloader.
- Universal configuration interface (CFG 2.0).
- Separate system and downloaded module categories.
- Inline Engine and Inline Manager.
- Module management commands.
- Automated test suite.

## Requirements

- Python 3.11 or newer.
- Telegram API ID and API HASH.
- Windows or Linux.
- Docker support for containerized deployments.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/devrixlab/NEXUS.git
cd NEXUS
```

### 2. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 3. Configure environment variables

Create a `.env` file based on `.env.example`.

Configure the following variables:

| Variable | Description |
|---|---|
| `API_ID` | Telegram API ID |
| `API_HASH` | Telegram API Hash |
| `OWNER_ID` | Telegram user ID of the owner |
| `PREFIX` | Command prefix |
| `CONFIG_BOT_TOKEN` | Configuration bot token |
| `CONFIG_BOT_USERNAME` | Configuration bot username |
| `NEXUS_MASTER_KEY` | Master key used by NEXUS |

Obtain your Telegram API credentials at [my.telegram.org](https://my.telegram.org).

Replace placeholder values with your own credentials. Do not publish your `.env` file.

### 4. Start NEXUS

```bash
python main.py
```

Complete the Telegram authorization process if prompted.

## Commands

Commands use the configured prefix. The default prefix in the example configuration is `.`.

| Command | Description |
|---|---|
| `.help` | Display available commands |
| `.ping` | Check Userbot responsiveness |
| `.restart` | Restart NEXUS |
| `.modules` | Display loaded modules |
| `.cfg` | Open the module configuration interface |
| `.dlm` | Download a module from GitHub |
| `.lm` | Load a module from a Python file or source code |
| `.unload` | Unload a loaded module |

**Note:** Until the next update, `.unload` requires the `.py` extension in the module name.

Example:

```text
.unload Auto_Farm.py
```

Shorter syntax without `.py` is planned for a future update.

## Module System

NEXUS organizes modules into two categories.

### System Modules

Modules maintained and included by the NEXUS developers.

Location:

```text
modules/_system/
```

### Downloaded Modules

User-installed modules managed through the module loader.

Location:

```text
modules/_downloaded/
```

Module categories are independent of their API type. NEXUS supports native modules and compatible Hikka modules through the appropriate loading mechanisms.

## Configuration — CFG 2.0

NEXUS includes a universal module configuration interface.

Open it using:

```text
.cfg
```

CFG 2.0 provides:

- Separate system and downloaded module categories.
- Module selection.
- Configuration options based on module-defined schemas.
- Parameter editing.
- Configuration saving and application.

Modules without a declared configuration schema can still appear in the module list, but their runtime attributes are not automatically treated as configuration options.

## Hikka Compatibility

NEXUS provides a compatibility layer for Hikka modules.

Compatibility depends on the APIs and features used by each individual module. Not every Hikka module is guaranteed to work without modifications.

## Development

Contributions and improvements are welcome.

Clone the repository and install dependencies:

```bash
git clone https://github.com/devrixlab/NEXUS.git
cd NEXUS
python -m pip install -r requirements.txt
```

Run the test suite:

```bash
python -m pytest -q
```

Check Python syntax:

```bash
python -m compileall -q main.py core hikka_compat modules
```

## Security

Never publish or commit sensitive files, including:

- `.env`
- `*.session`
- `hikka_data/`
- `config_userbot.json`
- Telegram API credentials.
- Configuration bot tokens.
- Master encryption keys.

Downloaded Python modules can execute code with the permissions of the running process. Only install modules from sources you trust.

If credentials become publicly exposed, revoke or replace them as appropriate.

## License

NEXUS is licensed under the **GNU General Public License v3.0 (GPL-3.0)**.

See the [LICENSE](https://github.com/devrixlab/NEXUS/blob/main/LICENSE) file for the full license text.

## Links

- [GitHub Repository](https://github.com/devrixlab/NEXUS)
- [GNU GPL v3.0](https://www.gnu.org/licenses/gpl-3.0)

---

**NEXUS — BEYOND TELEGRAM.**