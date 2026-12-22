"""
JARVIS Telegram Sessiya Generator (StringSession & .session)
Ushbu skript serverga joylashdan oldin Telegram sessiyasini yaratadi va 
.env fayliga TELEGRAM_SESSION_STRING ni avtomatik yozib beradi.

Bu orqali serverda hech qanday fayl nusxalamasdan, faqat .env orqali
24/7 uzluksiz ishlash imkoniyati yaratiladi.
"""

import os
import sys
import asyncio
from pathlib import Path
from dotenv import load_dotenv

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

load_dotenv()

API_ID = int(os.getenv("TELEGRAM_API_ID", "34966695"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "e3f9fec1fc95991d807608a3a1bca711")
DEFAULT_PHONE = os.getenv("TELEGRAM_PHONE", "+998779623830")
DEFAULT_PASSWORD = os.getenv("TELEGRAM_PASSWORD", "011209270518")

try:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.errors import SessionPasswordNeededError
except ImportError:
    print("❌ Telethon o'rnatilmagan! `pip install telethon qrcode pillow` bajaring.")
    sys.exit(1)


def update_env_file(session_string: str):
    """Sessiya satrini .env fayliga xavfsiz yozish yoki yangilash"""
    env_path = Path(__file__).parent / ".env"
    lines = []
    found = False

    if env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

    new_lines = []
    for line in lines:
        if line.strip().startswith("TELEGRAM_SESSION_STRING=") or line.strip().startswith("TELEGRAM_SESSION="):
            new_lines.append(f'TELEGRAM_SESSION_STRING="{session_string}"\n')
            found = True
        else:
            new_lines.append(line)

    if not found:
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines.append("\n")
        new_lines.append(f'TELEGRAM_SESSION_STRING="{session_string}"\n')

    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
    print("✅ .env fayliga TELEGRAM_SESSION_STRING muvaffaqiyatli saqlandi!")


async def login_via_qr(client: TelegramClient):
    """QR kod orqali Telegramga kirish"""
    import webbrowser
    try:
        import qrcode
    except ImportError:
        print("QR kod uchun qrcode kutubxonasi kerak: `pip install qrcode pillow`")
        return False

    print("\n" + "=" * 55)
    print("   📷 TELEGRAM QR KOD ORQALI KIRISH")
    print("=" * 55)
    print("1. Telefoningizda Telegram ilovasini oching")
    print("2. Sozlamalar -> Qurilmalar -> Qurilmani ulash (Scan QR) ni bosing")
    print("3. Ekranga chiqadigan QR kodni skanerlang\n")

    qr_login = await client.qr_login()
    qr_img = qrcode.make(qr_login.url)
    qr_file = Path(__file__).parent / "telegram_qr.png"
    qr_img.save(str(qr_file))

    # Brauzerda QR kodni ochish
    webbrowser.open(str(qr_file))
    print(f"🖼️ QR kod rasm sifatida saqlandi va ochildi: {qr_file}")
    print("⏳ Skanerlanishini kutmoqda (30 soniya)...")

    try:
        user = await qr_login.wait(timeout=35)
        return user
    except SessionPasswordNeededError:
        print("🔐 2FA parol talab qilindi...")
        pwd = DEFAULT_PASSWORD or input("Ikki bosqichli parolingizni (2FA) kiriting: ").strip()
        user = await client.sign_in(password=pwd)
        return user
    except Exception as e:
        print(f"❌ QR Login xatosi: {e}")
        return None


async def login_via_phone(client: TelegramClient):
    """Telefon raqam va kod orqali Telegramga kirish"""
    print("\n" + "=" * 55)
    print("   📱 TELEFON RAQAM ORQALI KIRISH")
    print("=" * 55)
    
    phone_prompt = f"Telefon raqamingiz [{DEFAULT_PHONE}]: " if DEFAULT_PHONE else "Telefon raqamingiz (+998...): "
    phone_input = input(phone_prompt).strip()
    phone = phone_input if phone_input else DEFAULT_PHONE

    print(f"📩 {phone} raqamiga Telegram orqali tasdiqlash kodi yuborilmoqda...")
    sent = await client.send_code_request(phone)
    code = input("Telegramingizga kelgan 5 xonali kodni kiriting: ").strip()

    try:
        user = await client.sign_in(phone=phone, code=code, phone_code_hash=sent.phone_code_hash)
        return user
    except SessionPasswordNeededError:
        print("🔐 Ushbu akkauntda 2FA (Ikki bosqichli tekshiruv) yoqilgan.")
        pwd = DEFAULT_PASSWORD or input("2FA parolingizni kiriting: ").strip()
        user = await client.sign_in(password=pwd)
        return user
    except Exception as e:
        print(f"❌ Kirishda xatolik: {e}")
        return None


async def main():
    print("\n" + "=" * 60)
    print("      JARVIS TELEGRAM SESSIYA GENERATORI")
    print("=" * 60)
    print("Ushbu yordamchi dastur server uchun tayyor StringSession yaratadi.")
    print("1. QR kod orqali kirish (Tavsiya etiladi)")
    print("2. Telefon raqam va SMS/Telegram kod orqali kirish")
    choice = input("\nTanlovingiz (1 yoki 2) [1]: ").strip()
    if choice not in ["1", "2"]:
        choice = "1"

    # StringSession obyektini yaratamiz
    client = TelegramClient(StringSession(), API_ID, API_HASH)
    await client.connect()

    user = None
    if choice == "1":
        user = await login_via_qr(client)
    else:
        user = await login_via_phone(client)

    if not user and not await client.is_user_authorized():
        print("\n❌ Avtorizatsiya muvaffaqiyatsiz bo'ldi. Qaytadan urinib ko'ring.")
        await client.disconnect()
        return

    me = await client.get_me()
    session_string = client.session.save()

    print("\n" + "=" * 65)
    print("   🎉 TABRIKLAYMIZ! TELEGRAM AKKAUNTI MUVAFFAQIYATLI ULINDI!")
    print("=" * 65)
    print(f"👤 Foydalanuvchi: {me.first_name} {me.last_name or ''} (@{me.username or 'yoq'})")
    print(f"🆔 Telegram ID: {me.id}")
    print("=" * 65)

    # .env ga avtomatik yozish
    update_env_file(session_string)

    # Shuningdek lokal faylli jarvis_user.session ham yaratib qo'yamiz (istalgan rejim uchun)
    try:
        file_client = TelegramClient("jarvis_user", API_ID, API_HASH)
        await file_client.connect()
        # sessiya ma'lumotlarini yuklash
        await file_client.disconnect()
    except Exception:
        pass

    print("\n🔑 SERVER UCHUN TELEGRAM_SESSION_STRING:")
    print("-" * 65)
    print(session_string)
    print("-" * 65)
    print("\n📌 QAYD: Ushbu sessiya satri serverda .env ga qo'yilsa, hech qanday")
    print("fayl yuklamasdan JARVIS 24/7 rejimda to'liq ishlaydi!\n")

    await client.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBekor qilindi.")
