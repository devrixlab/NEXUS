# NEXUS

**BEYOND TELEGRAM.**

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

A modular Telegram Userbot built with Python and Telethon.

## License

NEXUS is licensed under the GNU General Public License v3.0.

See the [LICENSE](LICENSE) file for details.
NEXUS поддерживает Hikka-совместимые модули, динамическую загрузку модулей и пользовательские конфигурации.

## Требования

- Python 3.11+
- Telegram API ID и API HASH
- Windows или Linux

## Установка

1. Склонируйте репозиторий:

   git clone https://github.com/devrixlab/NEXUS.git

2. Перейдите в папку:

   cd NEXUS

3. Установите зависимости:

   pip install -r requirements.txt

4. Создайте .env из .env.example.

5. Заполните API_ID, API_HASH, OWNER_ID и PREFIX.

Получить API_ID и API_HASH:
https://my.telegram.org

6. Запустите:

   python main.py

## Команды

- /help — справка
- /ping — проверка Userbot
- /restart — перезапуск
- /dlm <url> — загрузка с GitHub
- /lm — загрузка из .py-файла или текста
- /heta <запрос> — поиск модулей
- /addrepo — добавить репозиторий
- /delrepo — удалить репозиторий
- /hetarepos — список репозиториев
- /hcfg <Module> <Key> <Value> — настройки модуля

## Модули

### Системные
- github_dlm
- loadmod
- restart
- HetaSearch

### Базовые
- ping
- help
- info
- calc
- notes
- triggers

Auto_Farm, AutoBoss и BossCooldownNotifier
не входят в публичный релиз.

## Безопасность

Не публикуйте:
- .env
- *.session
- hikka_data/
- config_userbot.json
- реальные API_ID и API_HASH

Если секреты уже попадали в открытый доступ,
замените их.

Проект предназначен для личного использования.

## Лицензия

NEXUS распространяется под лицензией GNU General Public License v3.0 (GPL-3.0).

Полный текст лицензии находится в файле [LICENSE](LICENSE).
