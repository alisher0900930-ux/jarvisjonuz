"""
JARVIS — Instagram Sessiya Yaratish Yordamchisi (Render / VPS uchun)
Ishga tushirish:
  python instagram_login.py

2 ta usulni qo'llab-quvvatlaydi:
  [1] Brauzer `sessionid` cookie orqali (Tavsiya etiladi — USDID/checkpoint cheklovisiz ishlaydi)
  [2] Username va parol orqali (instagrapi)
"""

import base64
import getpass
import json
import os
from pathlib import Path
from urllib.parse import unquote

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
SESSION_FILE = BASE_DIR / "ig_session.json"


def _save_env_vars(updates: dict):
    env_path = BASE_DIR / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    out_lines = [
        l for l in lines
        if not ("=" in l and not l.strip().startswith("#") and l.split("=", 1)[0].strip() in updates)
    ]
    for k, v in updates.items():
        out_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def main():
    from instagrapi import Client
    from instagrapi.exceptions import TwoFactorRequired, ChallengeRequired

    print("=" * 62)
    print("   JARVIS INSTAGRAM SESSIYA YARATUVCHISI")
    print("=" * 62)
    print(" [1] Brauzer sessionid cookie orqali (Tavsiya etiladi)")
    print(" [2] Username va parol orqali")
    print("=" * 62)
    choice = input("Usulni tanlang [1/2, standart 1]: ").strip() or "1"

    cl = Client()
    cl.delay_range = [2, 4]

    sessionid_val = ""
    username = os.getenv("IG_USERNAME", "").strip()

    if choice == "1":
        print("\n📌 Brauzerda instagram.com ga kiring:")
        print("   1. F12 bosing -> Application (Ilova) -> Cookies -> https://www.instagram.com")
        print("   2. `sessionid` qatoridagi uzun qiymatni nusxalang.\n")
        raw_sid = getpass.getpass("sessionid qiymatini kiriting (yashirin): ").strip()
        sessionid_val = unquote(raw_sid)
        if not sessionid_val:
            print("❌ sessionid bo'sh bo'lishi mumkin emas.")
            return
        print("\n🔐 sessionid tekshirilmoqda...")
        cl.login_by_sessionid(sessionid_val)
        info = cl.account_info()
        username = getattr(info, "username", "") or username
    else:
        username = username or input("Instagram username (@ siz): ").strip()
        password = os.getenv("IG_PASSWORD", "").strip() or getpass.getpass("Instagram parol (yashirin): ").strip()
        if not username or not password:
            print("❌ Username va parol bo'sh bo'lishi mumkin emas.")
            return
        try:
            print(f"\n🔐 @{username} akkauntiga kirilmoqda...")
            cl.login(username, password)
        except TwoFactorRequired:
            code = input("📲 2FA tasdiqlash kodini kiriting: ").strip()
            cl.login(username, password, verification_code=code)
        except ChallengeRequired:
            print("⚠️ Instagram xavfsizlik tasdiqlashini (email/SMS kod) so'radi.")
            cl.challenge_resolve(cl.last_json)

    cl.dump_settings(SESSION_FILE)
    settings_json = json.dumps(cl.get_settings(), separators=(",", ":"))
    b64_session = base64.b64encode(settings_json.encode("utf-8")).decode("utf-8")

    print(f"\n✅ MUVAFFAQIYATLI ULANDI! Akkaunt: @{username}")
    print(f"📁 Sessiya fayli saqlandi: {SESSION_FILE}")
    print("\n" + "─" * 62)
    print("Render.com -> Environment Variables bo'limiga quyidagilarni qo'shing:")
    print("─" * 62)
    print(f"IG_USERNAME={username}")
    if sessionid_val:
        print(f"IG_SESSIONID={sessionid_val}")
    print(f"IG_SESSION_JSON={b64_session}")
    print("─" * 62)

    save_env = input("\nShu kompyuterdagi .env fayliga ham saqlansinmi? [Y/n]: ").strip().lower()
    if save_env in ("", "y", "ha", "yes"):
        updates = {
            "IG_USERNAME": username,
            "IG_SESSION_JSON": b64_session,
        }
        if sessionid_val:
            updates["IG_SESSIONID"] = sessionid_val
        _save_env_vars(updates)
        print("✅ .env yangilandi!")


if __name__ == "__main__":
    main()
