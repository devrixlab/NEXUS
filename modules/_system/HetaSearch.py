# modules/_system/HetaSearch.py
import asyncio
import json
import re
import time
import aiohttp
from .. import loader, utils


DEFAULT_REPOS = [
    "https://github.com/ame-repo/ame_repo",
    "https://github.com/FajoX1/FAmods",
    "https://github.com/Ksenon1337/MyHikkaModules",
    "https://github.com/vsecoder/hikka_modules",
]


class HetaSearchMod(loader.Module):
    """Поиск модулей по Hikka-репозиториям (аналог Heta)."""

    strings = {
        "name": "HetaSearch",
        "no_query": "❌ Использование: <code>.heta &lt;запрос&gt;</code>",
        "not_found": "❌ По запросу <code>{q}</code> ничего не найдено.",
        "found": "🔎 Найдено модулей: <b>{n}</b> (показаны первые {m}):",
        "repos": "📚 <b>Репозитории:</b>\n{list}",
        "repo_added": "✅ Репозиторий добавлен: <code>{url}</code>",
        "repo_removed": "🗑 Репозиторий удалён: <code>{url}</code>",
        "repo_exists": "⚠️ Репозиторий уже есть: <code>{url}</code>",
        "repo_not_found": "⚠️ Репозиторий не найден: <code>{url}</code>",
        "invalid_repo": "❌ Некорректный URL репозитория.",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)
        self.config = loader.ModuleConfig(
            loader.ConfigValue("CacheTTL", 3600, "Время кэша списка модулей (сек)"),
            loader.ConfigValue("MaxResults", 30, "Максимум результатов"),
        )
        self._cache = {}
        repos = self.get("repos", None)
        self._repos = repos if isinstance(repos, list) else list(DEFAULT_REPOS)

    # -------- репозитории --------

    def _save_repos(self):
        self.set("repos", self._repos)

    @staticmethod
    def _normalize_repo(url):
        url = url.strip().rstrip("/")
        if not url.startswith("http"):
            url = "https://github.com/" + url.lstrip("/")
        return url

    @staticmethod
    def _repo_raw(url, path, branch="main"):
        m = re.match(r"https?://github\.com/([^/]+)/([^/]+)", url)
        if not m:
            return None
        user, repo = m.groups()
        return f"https://raw.githubusercontent.com/{user}/{repo}/{branch}/{path}"

    # -------- загрузка --------

    async def _fetch_text(self, url):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=15) as resp:
                    if resp.status != 200:
                        return None
                    return await resp.text()
        except Exception:
            return None

    async def _get_repo_lines(self, repo_url):
        now = time.time()
        cached = self._cache.get(repo_url)
        ttl = max(60, int(self.config["CacheTTL"]))
        if cached and now - cached[0] < ttl:
            return cached[1]

        lines = []
        for branch in ("main", "master"):
            for path in ("full.txt", "modules.txt"):
                full_url = self._repo_raw(repo_url, path, branch)
                if not full_url:
                    continue
                text = await self._fetch_text(full_url)
                if text:
                    lines = [l.strip() for l in text.splitlines() if l.strip()]
                    if lines:
                        break
            if lines:
                break

        if not lines:
            for branch in ("main", "master"):
                mod_url = self._repo_raw(repo_url, "modules.json", branch)
                if not mod_url:
                    continue
                text = await self._fetch_text(mod_url)
                if text:
                    try:
                        data = json.loads(text)
                        if isinstance(data, list):
                            lines = [str(x) for x in data]
                        elif isinstance(data, dict):
                            lines = [str(k) for k in data.keys()]
                    except Exception:
                        pass
                if lines:
                    break

        self._cache[repo_url] = (now, lines)
        return lines

    # -------- команды --------

    @loader.command()
    async def heta(self, message):
        """[запрос] — поиск модулей по репозиториям."""
        args = utils.get_args_raw(message).strip()
        if not args:
            await utils.answer(message, self.strings["no_query"])
            return

        q = args.lower()
        results = []
        seen = set()

        for repo in self._repos:
            lines = await self._get_repo_lines(repo)
            for line in lines:
                low = line.lower()
                if q not in low:
                    continue
                name = line.split("|")[0].strip()
                file_name = name if name.endswith(".py") else name + ".py"
                file_url = self._repo_raw(repo, file_name, "main") or self._repo_raw(repo, file_name, "master")
                if not file_url or file_url in seen:
                    continue
                seen.add(file_url)
                results.append((line, file_url))

        if not results:
            await utils.answer(message, self.strings["not_found"].format(q=args))
            return

        max_n = max(1, int(self.config["MaxResults"]))
        shown = results[:max_n]
        out = [self.strings["found"].format(n=len(results), m=len(shown))]
        for line, url in shown:
            out.append(f"• <code>{line}</code>\n<code>.dlm {url}</code>")

        await utils.answer(message, "\n".join(out))

    @loader.command()
    async def addrepo(self, message):
        """[url] — добавить репозиторий."""
        args = utils.get_args_raw(message).strip()
        if not args:
            await utils.answer(message, self.strings["invalid_repo"])
            return
        url = self._normalize_repo(args)
        if url in self._repos:
            await utils.answer(message, self.strings["repo_exists"].format(url=url))
            return
        self._repos.append(url)
        self._save_repos()
        await utils.answer(message, self.strings["repo_added"].format(url=url))

    @loader.command()
    async def delrepo(self, message):
        """[url] — удалить репозиторий."""
        args = utils.get_args_raw(message).strip()
        if not args:
            await utils.answer(message, self.strings["invalid_repo"])
            return
        url = self._normalize_repo(args)
        if url not in self._repos:
            await utils.answer(message, self.strings["repo_not_found"].format(url=url))
            return
        self._repos.remove(url)
        self._cache.pop(url, None)
        self._save_repos()
        await utils.answer(message, self.strings["repo_removed"].format(url=url))

    @loader.command()
    async def hetarepos(self, message):
        """Показать подключённые репозитории."""
        lst = "\n".join(f"• <code>{r}</code>" for r in self._repos)
        await utils.answer(message, self.strings["repos"].format(list=lst))