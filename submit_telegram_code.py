import asyncio
import os
import sys
import json
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

load_dotenv()
API_ID = int(os.getenv("TELEGRAM_API_ID", "34966695"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "e3f9fec1fc95991d807608a3a1bca711")
PASSWORD = os.getenv("TELEGRAM_PASSWORD", "011209270518")
SESSION_NAME = "jarvis_user"

async def login(code: str):
    if not os.path.exists("telegram_auth_state.json"):
        print("XATOLIK: Avval kod yuborilishi kerak!")
        return

    with open("telegram_auth_state.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    
    phone = data["phone"]
    phone_code_hash = data["phone_code_hash"]

    client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
    await client.connect()

    try:
        user = await client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
        print(f"MUVAFFAQIYATLI_ULANDI: {user.first_name} (@{user.username}) ID: {user.id}")
    except SessionPasswordNeededError:
        print("2FA parol kiritilmoqda...")
        user = await client.sign_in(password=PASSWORD)
        print(f"2FA_ORQALI_ULANDI: {user.first_name} (@{user.username}) ID: {user.id}")
    except Exception as e:
        print(f"KOD_XATOSI: {type(e).__name__} - {e}")
    finally:
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"TIZIM_FAOL: {me.first_name} (@{me.username}) ID: {me.id}")
        await client.disconnect()

if __name__ == "__main__":
    if len(sys.argv) > 1:
        code_input = sys.argv[1].strip()
        asyncio.run(login(code_input))
    else:
        print("XATOLIK: Kod berilmadi!")
