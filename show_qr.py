import os
import sys
import asyncio
from pathlib import Path
from dotenv import load_dotenv

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

load_dotenv()

API_ID = int(os.getenv("TELEGRAM_API_ID", "34966695"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "e3f9fec1fc95991d807608a3a1bca711")
PASSWORD = os.getenv("TELEGRAM_PASSWORD", "011209270518")
SESSION_NAME = str(Path(__file__).parent / "jarvis_user")

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError
import qrcode
import base64
from io import BytesIO
import webbrowser

ARTIFACT_DIR = Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\60415852-ef3e-47ae-9419-75646beaec3f")
QR_PNG_LOCAL = Path(__file__).parent / "telegram_qr.png"
QR_HTML_LOCAL = Path(__file__).parent / "telegram_qr.html"
QR_PNG_ARTIFACT = ARTIFACT_DIR / "telegram_qr.png"


def save_session_string_to_env(session_string: str):
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        txt = env_path.read_text(encoding="utf-8")
        if "TELEGRAM_SESSION_STRING=" in txt:
            import re
            txt = re.sub(r'TELEGRAM_SESSION_STRING=.*', f'TELEGRAM_SESSION_STRING="{session_string}"', txt)
        else:
            txt += f'\nTELEGRAM_SESSION_STRING="{session_string}"\n'
        env_path.write_text(txt, encoding="utf-8")
        print("🔑 TELEGRAM_SESSION_STRING .env fayliga saqlandi.")


async def main():
    # Eski o'lik sessiyani tozalash
    dead_sess = Path(__file__).parent / "jarvis_user.session"
    if dead_sess.exists() and dead_sess.stat().st_size < 100:
        try:
            dead_sess.unlink()
        except Exception:
            pass

    client = TelegramClient(SESSION_NAME, API_ID, API_HASH, connection_retries=10, timeout=25)
    await client.connect()

    if await client.is_user_authorized():
        me = await client.get_me()
        print(f"ALLAQACHON_ULANGAN: {me.first_name} (@{me.username}) ID: {me.id}")
        s_str = StringSession.save(client.session)
        save_session_string_to_env(s_str)
        await client.disconnect()
        return

    print("QR_KOD_YARATILMOQDA...")
    first_popup = False

    while True:
        try:
            qr = await client.qr_login()
            qr_img = qrcode.make(qr.url)
            qr_img.save(str(QR_PNG_LOCAL))

            try:
                ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
                qr_img.save(str(QR_PNG_ARTIFACT))
            except Exception:
                pass

            buf = BytesIO()
            qr_img.save(buf, format="PNG")
            b64_qr = base64.b64encode(buf.getvalue()).decode("utf-8")
            qr_img_src = f"data:image/png;base64,{b64_qr}"

            html_content = f"""<!DOCTYPE html>
<html lang="uz">
<head>
    <meta charset="utf-8">
    <title>JARVIS Telegram QR Login</title>
    <style>
        body {{
            background: #020b14;
            color: #00e5ff;
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            display: flex;
            align-items: center;
            justify-content: center;
            height: 100vh;
            margin: 0;
        }}
        .card {{
            background: rgba(4, 20, 36, 0.95);
            border: 2px solid #00e5ff;
            box-shadow: 0 0 35px rgba(0, 229, 255, 0.45);
            padding: 30px 40px;
            border-radius: 12px;
            text-align: center;
            max-width: 420px;
        }}
        h2 {{ margin: 0 0 10px 0; letter-spacing: 3px; color: #00e5ff; text-shadow: 0 0 10px #00e5ff; }}
        .sub {{ font-size: 13px; color: #78909c; margin-bottom: 20px; }}
        .qr-box {{
            background: #fff;
            padding: 12px;
            border-radius: 8px;
            display: inline-block;
            box-shadow: 0 0 20px rgba(0, 229, 255, 0.3);
        }}
        img {{ display: block; }}
        ol {{
            text-align: left;
            color: #e0f7fa;
            font-size: 13px;
            line-height: 1.8;
            margin: 20px 0 10px 0;
            padding-left: 20px;
        }}
        li b {{ color: #00e5ff; }}
        .note {{ font-size: 13px; color: #00e676; margin-top: 15px; font-weight: bold; }}
    </style>
    <script>setTimeout(() => location.reload(), 40000);</script>
</head>
<body>
    <div class="card">
        <h2>⚡ J.A.R.V.I.S TELEGRAM</h2>
        <div class="sub">SMS VA KODLARSIZ TEZKOR ULASH</div>
        <div class="qr-box">
            <img src="{qr_img_src}" alt="Telegram QR Code" width="280" height="280" />
        </div>
        <ol>
            <li>Telefoningizda <b>Telegram</b> ilovasini oching</li>
            <li><b>Sozlamalar (Настройки)</b> bo'limiga kiring</li>
            <li><b>Qurilmalar (Устройства)</b> bandini tanlang</li>
            <li><b>Qurilmani ulash (Подключить устройство)</b> tugmasini bosing va ushbu QR kodni skanerlang!</li>
        </ol>
        <div class="note">✓ Skanerlashingiz bilan JARVIS avtomatik ulanadi!</div>
    </div>
</body>
</html>
"""
            QR_HTML_LOCAL.write_text(html_content, encoding="utf-8")

            if not first_popup:
                try:
                    os.startfile(str(QR_PNG_LOCAL))
                except Exception:
                    pass
                webbrowser.open(f"file:///{QR_HTML_LOCAL}")
                first_popup = True
                print("QR_OCHILDI: Ekranda va brauzerda ochildi.")

            print("SKANERLASH_KUTILMOQDA...")
            user = await qr.wait(timeout=45)
            print(f"MUVAFFAQIYATLI_ULANDI: {user.first_name} (@{user.username}) ID: {user.id}")
            break

        except TimeoutError:
            print("QR_YANGILANDI: Yangi QR kod kutilmoqda...")
            continue
        except SessionPasswordNeededError:
            print("2FA_PAROL_SO'RALMOQDA...")
            try:
                user = await client.sign_in(password=PASSWORD)
                print(f"2FA_ORQALI_ULANDI: {user.first_name} (@{user.username}) ID: {user.id}")
                break
            except Exception as pe:
                print(f"2FA_XATOSI: {pe}")
                break
        except Exception as e:
            print(f"QR_XATOSI: {type(e).__name__} - {e}")
            await asyncio.sleep(3)

    if await client.is_user_authorized():
        me = await client.get_me()
        print(f"ULANGAN_FOYDALANUVCHI: {me.first_name} (@{me.username}) ID: {me.id}")
        s_str = StringSession.save(client.session)
        save_session_string_to_env(s_str)

    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
