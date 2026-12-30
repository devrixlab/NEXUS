import os

from dotenv import load_dotenv

load_dotenv()

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
PREFIX = os.getenv("PREFIX", "/")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))

if not API_ID or not API_HASH:
    raise RuntimeError(
        "API_ID и API_HASH должны быть заданы в .env"
    )
