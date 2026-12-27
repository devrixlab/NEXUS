# modules/currency.py
from core.base import Module, command
import aiohttp
import xml.etree.ElementTree as ET
from datetime import datetime

class CurrencyModule(Module):
    name = "Currency"
    version = "1.0.0"
    author = "Ты"
    description = "Курсы валют ЦБ РФ"

    @command("currency")
    async def currency_cmd(self, event):
        url = "https://www.cbr.ru/scripts/XML_daily.asp"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as resp:
                    text = await resp.text()
            
            root = ET.fromstring(text)
            rates = {}
            for valute in root.findall("Valute"):
                char_code = valute.find("CharCode").text
                if char_code in ("USD", "EUR", "CNY"):
                    value = float(valute.find("Value").text.replace(",", "."))
                    nominal = int(valute.find("Nominal").text)
                    rates[char_code] = value / nominal

            date_str = root.get("Date")
            text = f"💱 **Курсы ЦБ РФ** на {date_str}\n─────────────────\n"
            for code, rate in rates.items():
                text += f"• **{code}:** {rate:.2f} ₽\n"
            
            await event.reply(text)
        except Exception as e:
            await event.reply(f"❌ Ошибка получения курсов: {e}")