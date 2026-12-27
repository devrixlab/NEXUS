# core/banner.py
import os
import platform
import sys
import time

VERSION = "0.1.0"

def get_banner():
    """Возвращает красивую ASCII-заставку."""
    # Цвета для терминала (ANSI)
    CYAN = "\033[96m"
    PURPLE = "\033[95m"
    RESET = "\033[0m"
    BOLD = "\033[1m"
    
    # Если терминал не поддерживает цвета (например, при перенаправлении в файл)
    if not sys.stdout.isatty():
        CYAN = PURPLE = RESET = BOLD = ""

    banner = f"""
{PURPLE}{BOLD}╔══════════════════════════╗
║       N E X U S          ║
║   Modular Userbot Core   ║
║                          ║
║   Version: {VERSION:<12} ║
║   Status: Development    ║
╚══════════════════════════╝{RESET}

{CYAN}▸ Python:{RESET}   {platform.python_version()}
{CYAN}▸ OS:{RESET}       {platform.system()} {platform.release()}
{CYAN}▸ PID:{RESET}      {os.getpid()}
{CYAN}▸ Time:{RESET}     {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
    return banner

def print_banner():
    print(get_banner())