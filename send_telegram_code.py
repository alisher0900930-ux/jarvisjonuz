import asyncio
import os
import sys
import json
from dotenv import load_dotenv
from telethon import TelegramClient

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

load_dotenv()
API_ID = int(os.getenv("TELEGRAM_API_ID", "34966695"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "e3f9fec1fc95991d807608a3a1bca711")
PHONE = "+998779623830"
SESSION_NAME = "jarvis_user"

async def send_code():
    client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
    await client.connect()
    
    try:
        sent = await client.send_code_request(PHONE)
        data = {
            "phone": PHONE,
            "phone_code_hash": sent.phone_code_hash
        }
        with open("telegram_auth_state.json", "w", encoding="utf-8") as f:
            json.dump(data, f)
        print(f"KOD_YUBORILDI: {PHONE}")
        print(f"HASH: {sent.phone_code_hash}")
    except Exception as e:
        print(f"XATOLIK: {type(e).__name__} - {e}")
    finally:
        await client.disconnect()

if __name__ == "__main__":
    asyncio.run(send_code())
