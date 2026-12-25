"""
JARVIS Telegram Userbot Service (Telethon)
Akkaunt: Alisher (@Alisher_09_30) [ID: 7561580911]

Imkoniyatlar:
1. "Saqlangan xabarlar" (Saved Messages) orqali kompyuterni boshqarish.
2. Boshqalar yozganda jonli va uzluksiz suhbat qura olish (to'liq kontekstli dialog).
3. AYAM FILTERI: Ayam (+998 97 955 12 78) yozganda UMUMAN aralashmaslik!
"""

import os
import sys
import time
import asyncio
from pathlib import Path
from dotenv import load_dotenv

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass
else:
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:
        pass

load_dotenv()

API_ID = int(os.getenv("TELEGRAM_API_ID", "34966695"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "e3f9fec1fc95991d807608a3a1bca711")
SESSION_NAME = str(Path(__file__).parent / "jarvis_user")
ALISHER_ID = int(os.getenv("ALISHER_TELEGRAM_ID", "7561580911"))

# ─── AYAM XAVFSIZLIK FILTRI ───
EXCLUDED_NAMES = ["ayam", "onam", "oyim", "mama", "mami", "ona"]
EXCLUDED_PHONES = ["998979551278", "979551278"]

# ─── ERKIN / RASMIYATCHILIKSIZ "OG'AYNI" REJIMI ───
FREE_STYLE_USERNAMES = {"mrruzmatov"}

# Har bir foydalanuvchi uchun alohida suhbat sessiyasi (sender_id -> chat_session)
user_chat_sessions = {}
# Foydalanuvchi oxirgi marta Alisherni so'ragan vaqti (sender_id -> timestamp)
user_last_alisher_ask = {}

active_client = None
active_loop = None

try:
    from telethon import TelegramClient, events
    from telethon.tl.types import (
        UpdatePhoneCall,
        PhoneCallRequested,
        InputPhoneCall,
        PhoneCallDiscardReasonBusy,
        Updates,
    )
    from telethon.tl.functions.phone import DiscardCallRequest
except ImportError:
    TelegramClient = None
    events = None


def get_client():
    if not TelegramClient:
        raise RuntimeError("Telethon o'rnatilmagan! `pip install telethon` bajaring.")
    
    session_str = os.getenv("TELEGRAM_SESSION_STRING", "") or os.getenv("TELEGRAM_SESSION", "")
    if session_str:
        clean_str = "".join(session_str.split()).strip("\"'")
        try:
            from telethon.sessions import StringSession
            session_target = StringSession(clean_str)
            print(f"🔑 [TELEGRAM] StringSession yuklandi (len={len(clean_str)}).", flush=True)
        except Exception as se:
            print(f"⚠️ [TELEGRAM] StringSession xato (len={len(clean_str)}): {type(se).__name__} — fayl sessiyaga o'tilmoqda.", flush=True)
            session_target = SESSION_NAME
    else:
        print("⚠️ [TELEGRAM] TELEGRAM_SESSION_STRING bo'sh — fayl sessiyaga o'tilmoqda.", flush=True)
        session_target = SESSION_NAME

    return TelegramClient(
        session_target,
        API_ID,
        API_HASH,
        connection_retries=15,
        retry_delay=3,
        timeout=25,
        auto_reconnect=True
    )


import client_state


async def transcribe_audio_file(audio_path: str, brain_instance) -> str:
    """Ovozli xabarni (ogg/mp3) Gemini orqali o'zbek tilidagi aniq matnga o'girish (Ko'p kalitli)"""
    try:
        from google.genai import types
        loop = asyncio.get_event_loop()
        def _call():
            max_attempts = len(getattr(brain_instance, "clients", [1]))
            for attempt in range(max_attempts):
                try:
                    with open(audio_path, "rb") as f:
                        v_bytes = f.read()
                    res = brain_instance.client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=[
                            types.Part.from_bytes(data=v_bytes, mime_type="audio/ogg"),
                            "Ushbu audio xabarda inson aytgan gapni to'liq va aniq matnga o'girib ber (o'zbek yoki rus tilida). Faqat aytilgan gapni o'zini yoz, hech qanday qo'shimcha so'z, tushuntirish yoki kirish so'z qo'shma."
                        ]
                    )
                    return res.text.strip() if res and res.text else ""
                except Exception as ex:
                    err_s = str(ex).lower()
                    if ("429" in err_s or "quota" in err_s or "503" in err_s) and attempt < max_attempts - 1:
                        if hasattr(brain_instance, "switch_to_next_key"):
                            brain_instance.switch_to_next_key()
                        continue
                    print(f"[Ovozni tanishda xatolik]: {ex}")
                    break
            return ""
        return await loop.run_in_executor(None, _call)
    except Exception as e:
        print(f"[Ovozni tanishda xatolik]: {e}")
        return ""


async def async_send_voice_note(recipient: str, message: str) -> str:
    """Kontaktga Jarvisning haqiqiy erkak ovozida audio qo'ng'iroq/xabar yuborish"""
    import edge_tts
    c = client_state.get_client()
    if not c or not c.is_connected():
        raise RuntimeError("Telegram mijozi hozirda faol emas yoki ulanmagan.")

    speech_text = f"Assalomu alaykum! Men Alisherning shaxsiy sun'iy intellekt yordamchisi Jarvisman. Alisher sizga quyidagini yetkazishimni so'radi: {message}"
    voice_path = Path(__file__).parent / "jarvis_voice_call.mp3"
    comm = edge_tts.Communicate(speech_text, "uz-UZ-SardorNeural", pitch="-6Hz")
    await comm.save(str(voice_path))

    target = None
    clean = recipient.strip()
    clean_search = clean.replace("@", "").lower()

    # 1. Dialoglar ichidan kontaktni ism yoki username bo'yicha qidirish
    async for d in c.iter_dialogs(limit=150):
        d_name = (d.name or "").lower()
        d_user = (getattr(d.entity, "username", "") or "").lower()
        if clean_search in d_name or (d_user and clean_search == d_user):
            target = d.entity
            clean = d.name
            break

    # 2. Agar dialoglarda topilmasa, get_entity orqali topish
    if not target:
        try:
            target = await c.get_entity(clean)
        except Exception:
            target = clean

    await c.send_file(target, str(voice_path), voice_note=True)
    return f"'{clean}' ga Jarvisning o'zbekcha erkak ovozida ovozli qo'ng'iroq/xabar muvaffaqiyatli yetkazildi."


async def async_send_direct_message(recipient: str, message: str) -> str:
    """Kontaktga to'g'ridan-to'g'ri (grafik oynasiz) Telegram xabarini yuborish"""
    c = client_state.get_client()
    if not c or not c.is_connected():
        raise RuntimeError("Telegram mijozi hozirda faol emas yoki ulanmagan.")

    target = None
    clean = recipient.strip()
    clean_search = clean.replace("@", "").lower()

    async for d in c.iter_dialogs(limit=150):
        d_name = (d.name or "").lower()
        d_user = (getattr(d.entity, "username", "") or "").lower()
        if clean_search in d_name or (d_user and clean_search == d_user):
            target = d.entity
            clean = d.name
            break

    if not target:
        try:
            target = await c.get_entity(clean)
        except Exception:
            target = clean

    await c.send_message(target, message)
    return f"'{clean}' chatiga Telegram xabari muvaffaqiyatli yuborildi: '{message}'"


def is_ayam(sender) -> bool:
    """Ayam ekanligini 100% aniqlikda tekshirish (telefon, ism, familiya)"""
    if not sender:
        return False

    phone = getattr(sender, "phone", "") or ""
    clean_phone = "".join(filter(str.isdigit, str(phone)))
    for p in EXCLUDED_PHONES:
        if p in clean_phone:
            return True

    first_name = (getattr(sender, "first_name", "") or "").lower()
    last_name = (getattr(sender, "last_name", "") or "").lower()
    username = (getattr(sender, "username", "") or "").lower()
    full_text = f"{first_name} {last_name} {username}"

    for word in EXCLUDED_NAMES:
        if word in full_text:
            return True

    return False


def get_or_create_user_chat(
    sender_id: int,
    sender_name: str,
    brain_instance,
    birthday_info: str = "",
    force_new: bool = False,
    sender_username: str = "",
):
    """Har bir inson bilan doimiy xotiraga ega alohida suhbat xonasi yaratish"""
    if sender_id in user_chat_sessions and not force_new:
        return user_chat_sessions[sender_id]

    from google.genai import types
    clean_username = (sender_username or "").lstrip("@").lower()
    is_free_style = clean_username in FREE_STYLE_USERNAMES

    if is_free_style:
        sys_prompt = f"""Sening isming — JARVIS. Sen Alisherning (@Alisher_09_30) yaqin do'sti, o'ta aqlli, betakalluf va hazilkash sherigisan.
Senga hozir Alisherning yaqin tanishi/do'sti {sender_name} (@{clean_username}) yozmoqda.

GAPLASHISH USLUBING (RASMIYATCHILIKSIZ, ERKIN, "OG'AYNI" TILIDA):
- "Siz", "janob", "hurmatli", "marhamat", "uzr", "kechirasiz" degan rasmiy/odob-axloq qoliplarini UMUMAN ishlatma!
- To'g'ridan-to'g'ri "sen"lab, ko'cha/do'stlar orasidagi tirik, jonli, hazilomuz, yengil kinoyali va qisqa (1-2 jumla) tilda gaplash.
- Har xabarning boshiga "🤖 [JARVIS]" deb yozma.
- O'sha savolni qayta-qayta so'rab yopishib olma, darhol yangi gapiga moslash.
- Kimsan deb so'rasa: "Jarvisman, Alisherning sherigi" deb oddiy ayt.
- Alisher haqida so'rasa: "Alisher hozir bandroq, zarur gap bo'lsa ayt, yetkazib qo'yaman" deb o'rtoqlarcha ayt.
- Qaysi tilda yozsa (o'zbekcha, ruscha), o'sha tilda javob ber.
- Og'ir haqorat, tahdid, noqonuniy narsalar yoki Alisherning maxfiy ma'lumotlarini (parol, token, API kalitlar) aslo chiqarma; qolgan hamma gapda erkin hazil va qochirim bilan gaplash.
"""
        temp = 0.85
    else:
        sys_prompt = f"""Sening isming — JARVIS. Sen Alisherning (@Alisher_09_30) yaqin do'sti, erkin va o'ta aqlli shaxsiy yordamchisisan.
Senga hozir Alisherning tanishi yoki do'sti {sender_name} yozmoqda.

ISMI VA SHAXSIYATI:
- Isming: JARVIS (Jarvis). Agar kimdir "Isming nima?", "Kimsan?" deb so'rasa, "Men Jarvisman — Alisherning shaxsiy yordamchisi va do'stiman" deb tirik insondek tabiiy ayt.
- Har xabarning boshiga "🤖 [JARVIS]" deb belgi qo'yma! Shunchaki o'zing oddiy samimiy odamdek matn yoz.

GAPLASHISH USLUBING (XUDDI HAQIQIY INSONDEK):
- SAVOLNI QAYTA-QAYTA SO'RASH QAT'IYAN TAQIQLANADI: Agar suhbatdosh biron savolingga javob bermasa yoki boshqa gap aytsa — ASLO o'sha savolni qayta so'rama, unga yopishib olma! Darhol uning aytgan yangi gapiga moslash.
- Suhbatdoshning ismini ("{sender_name}") har bir gapda qaytarma!
- Quruq, kitobiy, cho'zma gaplar yo'q. Haqiqiy do'stona, qisqa, tabiiy va samimiy yoz (odatda 1-2 jumla).
- Hech kimni tergov qilma, shaxsiy gaplarni yoki mish-mishlarni kovlama!
- Agar suhbatdosh Alisher haqida hazillashsa yoki oddiy gap aytsa ("Alisher seni do'stim demadi", "Alisher shunaqa dedi"): xotirjam, hazilomuz va do'stona qisqa javob ber (masalan: "Ha, Alisher doim hazillashib turadi, unga o'rganib qolganmiz) O'zingizda nima gaplar?").
- Agar Alisherning o'zini qidirishsa yoki qayerdaligini so'rashsa: "Alisher hozir sal bandroq edi, lekin zarur gap bo'lsa aytishingiz mumkin, yetkazib qo'yaman" deb tabiiy tushuntir.
- Suhbatdosh qaysi tilda yozsa (o'zbekcha, ruscha), o'sha tilda erkin javob ber.
"""
        temp = 0.75

    chat = brain_instance.client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction=sys_prompt,
            temperature=temp,
        )
    )
    user_chat_sessions[sender_id] = chat
    return chat


def check_is_asking_for_alisher(text: str) -> bool:
    """
    Faqat va faqat suhbatdosh Alisherning o'zini qidirganda, uni so'raganda,
    unga xabar yetkazishni so'raganda yoki u bilan bog'lanmoqchi bo'lgandagina True qaytaradi.
    100% lokal ishlaydi, hech qanday tashqi API xatolariga (503) bog'liq emas.
    """
    if not text:
        return False

    t = text.lower().strip()
    for ch in ["‘", "’", "`", "ʻ", "ʼ"]:
        t = t.replace(ch, "'")

    # 1. Alisher yoki rahbar tilga olinganmi? (har qanday qo'shimcha bilan: alishergan, alisherga, alisherdan...)
    name_keywords = ["alisher", "alish", "xo'jayin", "xojayin", "boshliq", "egasi", "shef", "admin"]
    if not any(k in t for k in name_keywords):
        return False

    # 2. Aniq so'rash / chaqirish / talab / surishtirish harakatlari
    asking_verbs = [
        # So'rash va surishtirish
        "so'ra", "sora", "sorav", "so'rav", "sorachi", "so'rachi", "sorash", "so'rash", "sorab", "so'rab",
        # Chaqirish
        "chaqir", "chaqirvor", "chaqirib", "chaqirchi", "chaqiring",
        # Xabar aytish / yetkazish
        "aytib", "aytvor", "aytgin", "aytvoring", "yetkaz", "etib", "etvor", "aytsin", "etvorchi", 
        "ga ayt", "gan ayt", "dan ayt", "deb ayt", "aytib qo'y", "etib qo'y", "etib qoy", "aytib qoy",
        # Bor-yo'qligini surishtirish
        "bormi", "bomi", "yo'qmi", "yoqmi", "qani", "qayerda", "qatda", "qatta", 
        "keldimi", "keldilami", "uydami", "ishdami", "bandmi", "bo'shmi", "boshmi",
        # Bog'lanish / gaplashish
        "gaplash", "gapim bor", "bog'la", "ula", "ulab", "aloqa", 
        "tel qilsin", "telefon qilsin", "yozsin", "qo'ng'iroq", "qongiroq",
        # Aloqa vositalari
        "nomer", "raqam", "kontakt",
        # Zaruriyat
        "kerak", "kere", "zarur", "topib ber", "topvor",
        # Ruscha
        "gde", "doma", "na meste", "pozovi", "pereday", "sprosi", "skaji", "zanyat", "svoboden"
    ]

    for v in asking_verbs:
        if v in t:
            return True

    return False


async def update_profile_avatar(client):
    """Jarvisning profili uchun yaratilgan yangi avatarni Telegram akkauntiga o'rnatish"""
    avatar_path = Path(__file__).parent / "jarvis_avatar.jpg"
    done_marker = Path(__file__).parent / "avatar_set.done"
    if not avatar_path.exists():
        return

    avatar_mtime = avatar_path.stat().st_mtime
    last_mtime = 0
    if done_marker.exists():
        try:
            last_mtime = float(done_marker.read_text().strip())
        except Exception:
            pass

    if avatar_mtime > last_mtime:
        print("🖼️ [AVATAR] Yangi profil rasmi Telegram akkauntiga yuklanmoqda...")
        try:
            from telethon.tl.functions.photos import UploadProfilePhotoRequest
            uploaded_file = await client.upload_file(str(avatar_path))
            await client(UploadProfilePhotoRequest(file=uploaded_file))
            done_marker.write_text(str(avatar_mtime))
            print("✅ [AVATAR] Profil rasmi muvaffaqiyatli yangilandi!")
        except Exception as e:
            print(f"❌ [AVATAR xatosi]: {e}")



async def auto_qr_login(client) -> bool:
    """Telegram akkaunt ulanmagan bo'lsa, avtomatik QR kod orqali tezkor ulash"""
    import webbrowser
    import base64
    from io import BytesIO
    from telethon.sessions import StringSession
    from telethon.errors import SessionPasswordNeededError

    try:
        import qrcode
    except ImportError:
        print("❌ QR kod yaratish uchun 'qrcode' kutubxonasi o'rnatilmagan! `pip install qrcode pillow` bajaring.")
        return False

    print("\n" + "=" * 60)
    print("   ⚡ JARVIS TELEGRAM AVTORIZATSIYA (QR KOD)")
    print("=" * 60)
    print("1. Telefoningizda Telegram ilovasini oching")
    print("2. Sozlamalar -> Qurilmalar -> Qurilmani ulash (Scan QR)")
    print("3. Ekranga chiqqan QR kodni telefoningiz orqali skanerlang\n")

    qr_path = os.path.abspath("telegram_qr.html")
    qr_png_path = os.path.abspath("telegram_qr.png")
    first_open = False

    while True:
        try:
            qr = await client.qr_login()
            qr_img = qrcode.make(qr.url)
            qr_img.save(qr_png_path)

            # Antigravity artifacts papkasiga ham nusxalash
            conv_artifact = r"C:\Users\ADMIN\.gemini\antigravity\brain\60415852-ef3e-47ae-9419-75646beaec3f\telegram_qr.png"
            try:
                qr_img.save(conv_artifact)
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
    <script>setTimeout(() => location.reload(), 45000);</script>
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
        <div class="note">✓ Skanerlashingiz bilan JARVIS avtomatik ishga tushadi!</div>
    </div>
</body>
</html>
"""
            with open(qr_path, "w", encoding="utf-8") as f:
                f.write(html_content)

            if not first_open:
                try:
                    os.startfile(qr_png_path)
                except Exception:
                    pass
                webbrowser.open(f"file:///{qr_path}")
                first_open = True
                print("🖼️ Ekranda va brauzerda QR kod ochildi. Telefoningiz orqali skanerlang...")

            user = await qr.wait(timeout=45)
            print(f"\n[OK] QR skanerlandi! Foydalanuvchi: {user.first_name} (@{user.username})")
            break

        except TimeoutError:
            print("⏳ QR kod yangilandi, skanerlash kutilmoqda...")
            continue
        except SessionPasswordNeededError:
            print("\n🔐 2FA parol so'ralmoqda, avtomatik kiritilmoqda...")
            pwd = os.getenv("TELEGRAM_PASSWORD", "011209270518")
            try:
                user = await client.sign_in(password=pwd)
                print(f"[OK] 2FA orqali muvaffaqiyatli ulandi: {user.first_name} (@{user.username})")
                break
            except Exception as pe:
                print(f"❌ [2FA XATOSI]: {pe}")
                return False
        except Exception as e:
            print(f"❌ [QR Xatolik]: {e}")
            await asyncio.sleep(3)

    if await client.is_user_authorized():
        # TELEGRAM_SESSION_STRING ni .env ga saqlash
        try:
            s_str = StringSession.save(client.session)
            env_file = Path(__file__).parent / ".env"
            if env_file.exists():
                txt = env_file.read_text(encoding="utf-8")
                if "TELEGRAM_SESSION_STRING=" in txt:
                    import re
                    txt = re.sub(r'TELEGRAM_SESSION_STRING=.*', f'TELEGRAM_SESSION_STRING="{s_str}"', txt)
                else:
                    txt += f'\nTELEGRAM_SESSION_STRING="{s_str}"\n'
                env_file.write_text(txt, encoding="utf-8")
                print("🔑 TELEGRAM_SESSION_STRING muvaffaqiyatli .env ga saqlandi!")
        except Exception as se:
            print(f"[Session string saqlashda ogohlantirish]: {se}")
        return True

    return False


async def _start_render_web_server():
    """Render Web Service portini (health + /ig_media) Telegramdan OLDIN ishga tushirish."""
    render_port = os.getenv("PORT")
    if not render_port:
        return None
    try:
        from aiohttp import web

        async def handle_ping(request):
            return web.Response(text="JARVIS AI Telegram & Instagram Bot is running 24/7 on Render! 🚀")

        async def handle_ig_media(request):
            safe_name = Path(request.match_info["filename"]).name
            allowed_dir = (Path(__file__).parent / "generated_videos").resolve()
            file_path = (allowed_dir / safe_name).resolve()
            if file_path.parent != allowed_dir or not file_path.is_file():
                return web.Response(status=404, text="Not found")
            return web.FileResponse(file_path)

        web_app = web.Application()
        web_app.router.add_get("/", handle_ping)
        web_app.router.add_get("/health", handle_ping)
        web_app.router.add_get("/ig_media/{filename}", handle_ig_media)
        runner = web.AppRunner(web_app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", int(render_port))
        await site.start()
        print(f"🌐 [RENDER WEB] Port {render_port} da health va /ig_media server ishga tushdi.")
        return runner
    except Exception as we:
        print(f"[Render web server xatosi]: {we}")
        return None


async def run_listener():
    """Doimiy fonda tinglash xizmati"""
    global active_client, active_loop

    active_loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    # ─── 0. RENDER PORTNI OLDIN YOQISH (Deploy vaqtida AuthKeyDuplicatedError ni oldini olish) ───
    web_runner = await _start_render_web_server()
    if web_runner is not None:
        delay_sec = int(os.getenv("TELEGRAM_CONNECT_DELAY", "12"))
        if delay_sec > 0:
            print(f"⏳ [RENDER DEPLOY] Eski konteyner Telegramdan uzilishi uchun {delay_sec}s kutilmoqda...")
            await asyncio.sleep(delay_sec)

    client = get_client()

    def _request_shutdown():
        stop_event.set()
        if client.is_connected():
            asyncio.ensure_future(client.disconnect())

    # Serverda to'xtatish (SIGTERM/SIGINT) signallarini toza ushlab olish
    try:
        import signal
        for sig in (signal.SIGTERM, signal.SIGINT):
            active_loop.add_signal_handler(sig, _request_shutdown)
    except (NotImplementedError, AttributeError):
        pass

    try:
        await client.connect()
        authorized = await client.is_user_authorized()
        if not authorized:
            if os.getenv("PORT") and not sys.stdin.isatty():
                raw_len = len((os.getenv("TELEGRAM_SESSION_STRING", "") or os.getenv("TELEGRAM_SESSION", "")).strip())
                print(f"❌ [TELEGRAM]: Serverda avtorizatsiya yo'q (env len={raw_len}). Yangi TELEGRAM_SESSION_STRING kiriting va Deploy qiling.", flush=True)
                await stop_event.wait()
                return
            auth_success = await auto_qr_login(client)
            if not auth_success:
                print("\n❌ Avtorizatsiya muvaffaqiyatsiz bo'ldi.")
                await client.disconnect()
                return
        me = await client.get_me()
    except Exception as ce:
        err_msg = str(ce)
        is_dup = (
            "AuthKeyDuplicatedError" in type(ce).__name__
            or "AuthKeyDuplicatedError" in err_msg
            or "two different ip" in err_msg.lower()
            or "authorization key" in err_msg.lower()
        )
        if is_dup:
            print("\n" + "!" * 65, flush=True)
            print("❌ [TELEGRAM SESSIYA XATOSI]: AuthKeyDuplicatedError!", flush=True)
            # Eski buzilgan clientni majburiy uzish (fonda qayta-qayta reconnect qilmasligi uchun!)
            try:
                await client.disconnect()
            except Exception:
                pass
            session_str = os.getenv("TELEGRAM_SESSION_STRING", "") or os.getenv("TELEGRAM_SESSION", "")
            if session_str.strip():
                print("TELEGRAM_SESSION_STRING bir vaqtda 2 ta IP da ishlatilgani uchun bekor qilindi.", flush=True)
                print("Yechim: Kompyuteringizda qr_login.py bilan yangi TELEGRAM_SESSION_STRING olib, Render Environment ga qo'ying.", flush=True)
                print("!" * 65 + "\n", flush=True)
                await stop_event.wait()
                return
            if os.getenv("PORT") and not sys.stdin.isatty():
                print("Serverda TELEGRAM_SESSION_STRING kiritilmagan va *.session fayl bekor qilingan!", flush=True)
                print("Yechim: Render -> Environment ga yangi TELEGRAM_SESSION_STRING qo'ying va GitHub'dan jarvis_user.session ni o'chiring.", flush=True)
                print("!" * 65 + "\n", flush=True)
                await stop_event.wait()
                return
            print("Eski sessiya fayli o'chirildi. Qaytadan ulanmoqda...", flush=True)
            print("!" * 65 + "\n", flush=True)
            session_file = Path(__file__).parent / "jarvis_user.session"
            if session_file.exists():
                try:
                    session_file.unlink()
                except Exception:
                    pass
            client = get_client()
            await client.connect()
            if not await client.is_user_authorized():
                if not await auto_qr_login(client):
                    await client.disconnect()
                    return
            me = await client.get_me()
        else:
            print(f"❌ [Telegram ulanish xatosi]: {ce}")
            raise ce

    active_client = client
    client_state.set_active(client, active_loop)
    print("\n" + "=" * 55)
    print("   ★ JARVIS TELEGRAM TIZIMI ISHGA TUSHDI ★")
    print("=" * 55)
    print(f"Egasi: {me.first_name} (@{me.username}) [ID: {me.id}]")
    print("Holat: FAOL VA TINGLAMOQDA 🟢")
    print("Rejim: Boshqalar bilan CHEKSIZ va ERKIN jonli suhbat!")
    print("Himoya: Ayam (+998 97 955 12 78) uchun avto-javob butunlay bloklangan!")
    print("=" * 55 + "\n")

    # Profil rasmini yangilash (agar yangi rasm bo'lsa)
    await update_profile_avatar(client)

    import brain
    import database

    # ─── 1. SAQLANGAN XABARLAR VA XO'JAYIN (ALISHER) BUYRUQLARI ───
    @client.on(events.NewMessage(chats="me"))
    async def handle_saved_message(event):
        text = event.raw_text.strip()
        voice_file = None
        is_voice_cmd = False
        target_chat = event.chat_id

        # ─── 1. OVOZLI XABARLAR (AUDIO / VOICE) ───
        if not text and (event.voice or event.audio):
            is_voice_cmd = True
            voice_file = str(Path(__file__).parent / f"saved_voice_{event.id}.ogg")
            await event.download_media(file=voice_file)
            brain_instance = brain.get_brain()
            text = await transcribe_audio_file(voice_file, brain_instance)
            if voice_file and os.path.exists(voice_file):
                try:
                    os.remove(voice_file)
                except Exception:
                    pass

        # ─── 2. RASMLAR VA FOTOLAR (MULTIMODAL VISION) ───
        is_photo = bool(event.photo) or bool(event.document and getattr(event.document, 'mime_type', '').startswith('image/'))
        photo_bytes = None
        if is_photo:
            photo_file = str(Path(__file__).parent / f"saved_photo_{event.id}.jpg")
            await event.download_media(file=photo_file)
            if os.path.exists(photo_file):
                try:
                    with open(photo_file, "rb") as pf:
                        photo_bytes = pf.read()
                    os.remove(photo_file)
                except Exception:
                    pass
            if not text:
                text = "Ushbu rasmda nima tasvirlangan? To'liq tahlil qilib, tushuntirib ber, janob."

        if not text and not photo_bytes:
            return

        # JARVIS yuborgan bildirishnomalarni qayta ishlamaslik
        if text.startswith("⚡") or text.startswith("🤖") or text.startswith("📩") or text.startswith("💬") or text.startswith("📞") or "KIRUVCHI QO'NG'IROQ" in text:
            return

        print(f"[Telegram Buyruq]: {text} {'(Rasm bilan)' if photo_bytes else ''}", flush=True)
        if photo_bytes:
            status_prompt = "🖼️ Rasmni ko'ryapman..."
        elif is_voice_cmd:
            status_prompt = f"🎤 Eshitdim: \"{text}\"\n⚡ Hozir qilaman..."
        else:
            status_prompt = "⚡ Hozir qilaman..."

        status_msg = await event.reply(status_prompt)

        try:
            screenshot_path = Path(__file__).parent / "screenshot.png"
            camera_path = Path(__file__).parent / "camera_shot.png"
            ig_video_path = Path(__file__).parent / "generated_videos" / "latest_reel.mp4"
            ig_meta_path = Path(__file__).parent / "generated_videos" / "latest_meta.json"
            old_screen_mtime = screenshot_path.stat().st_mtime if screenshot_path.exists() else 0
            old_cam_mtime = camera_path.stat().st_mtime if camera_path.exists() else 0
            old_ig_mtime = ig_video_path.stat().st_mtime if ig_video_path.exists() else 0

            loop = asyncio.get_event_loop()
            response = await asyncio.wait_for(
                loop.run_in_executor(None, lambda: brain.ask_jarvis(text, image_bytes=photo_bytes)),
                timeout=180,
            )

            reply_text = f"🤖 [JARVIS]:\n{response}"
            await status_msg.edit(reply_text[:4000])

            # Agar ovozli buyruq bo'lsa, javobni ham ovozli qilib qaytaramiz
            if is_voice_cmd:
                cmd_reply_voice = Path(__file__).parent / f"cmd_reply_{event.id}.mp3"
                try:
                    import edge_tts
                    comm = edge_tts.Communicate(response, "uz-UZ-SardorNeural", pitch="-6Hz")
                    await comm.save(str(cmd_reply_voice))
                    await client.send_file(target_chat, str(cmd_reply_voice), voice_note=True)
                    if cmd_reply_voice.exists():
                        try:
                            os.remove(cmd_reply_voice)
                        except Exception:
                            pass
                except Exception as ve:
                    print(f"[Voice reply cmd error]: {ve}")

            # MongoDB Atlasga buyruqni qayd etish
            try:
                database.log_command(me.id, text, response)
            except Exception:
                pass

            if screenshot_path.exists() and screenshot_path.stat().st_mtime > old_screen_mtime:
                await client.send_file(target_chat, str(screenshot_path), caption="📸 Ekran skrinshoti, janob.")

            if camera_path.exists() and camera_path.stat().st_mtime > old_cam_mtime:
                await client.send_file(target_chat, str(camera_path), caption="📷 Kameradan olingan rasm, janob.")

            if ig_video_path.exists() and ig_video_path.stat().st_mtime > old_ig_mtime:
                vid_caption = "🎬 Yangi dasturlash Reels videosi, janob."
                if ig_meta_path.exists():
                    try:
                        import json
                        m = json.loads(ig_meta_path.read_text(encoding="utf-8"))
                        vid_caption = f"🎬 {m.get('title', 'Dasturlash Reels')} ({m.get('duration', '')}s)"
                    except Exception:
                        pass
                await client.send_file(
                    target_chat,
                    str(ig_video_path),
                    caption=vid_caption[:1024],
                    supports_streaming=True,
                )

        except Exception as e:
            err_msg = f"❌ Xatolik yuz berdi: {str(e)}"
            await status_msg.edit(err_msg)

    # ─── 2. BOSHQALAR YOZGAN CHATLAR: UZLUKSIZ SUHBATDOSH (AYAM FILTRI BILAN) ───
    @client.on(events.NewMessage(incoming=True))
    async def handle_incoming_private(event):
        # Faqat shaxsiy chatlar (guruhlar va o'zimiz emas)
        if not event.is_private or event.chat_id == me.id:
            return

        # AGAR BU XO'JAYIN (ALISHER) BO'LSA — BUYRUQ SIFATIDA BAJARISH
        if event.sender_id == ALISHER_ID:
            await handle_saved_message(event)
            return

        sender = await event.get_sender()

        # @sheeridverifier_bot dan javob kelsa — Alisherga darhol yetkazish
        sender_username = (getattr(sender, 'username', '') or '').lower()
        if sender_username == "sheeridverifier_bot":
            notify_target = ALISHER_ID if me.id != ALISHER_ID else "me"
            bot_text = event.raw_text.strip()
            print(f"📩 [@sheeridverifier_bot javobi]: {bot_text}")
            try:
                await client.send_message(
                    notify_target,
                    f"🤖 **@sheeridverifier_bot natijasi:**\n\n{bot_text}"
                )
            except Exception:
                pass
            return

        # 1. BOTLAR VA XIZMAT CHATLARIGA ASLO JAVOB BERMASLIK
        if getattr(sender, 'bot', False):
            return
        username = sender_username
        if username.endswith('bot'):
            return
        if getattr(sender, 'support', False):
            return
        if event.sender_id in (777000, 42777):
            return

        # 2. AYAM TEKSHIRUVI: Agar ayam bo'lsa, UMUMAN tegilmaydi!
        if is_ayam(sender):
            print(f"🔒 [AYAM YOZDI] Avto-javob butunlay to'xtatildi. Foydalanuvchi: {getattr(sender, 'first_name', '')}")
            return

        text = event.raw_text.strip()
        voice_file = None
        is_voice_msg = False

        if not text and (event.voice or event.audio):
            is_voice_msg = True
            voice_file = str(Path(__file__).parent / f"incoming_voice_{event.id}.ogg")
            await event.download_media(file=voice_file)
            brain_instance = brain.get_brain()
            text = await transcribe_audio_file(voice_file, brain_instance)
            if voice_file and os.path.exists(voice_file):
                try:
                    os.remove(voice_file)
                except Exception:
                    pass

        # ─── 2. RASMLAR VA FOTOLAR (MULTIMODAL VISION) ───
        is_photo = bool(event.photo) or bool(event.document and getattr(event.document, 'mime_type', '').startswith('image/'))
        photo_bytes = None
        if is_photo:
            photo_file = str(Path(__file__).parent / f"incoming_photo_{event.id}.jpg")
            await event.download_media(file=photo_file)
            if os.path.exists(photo_file):
                try:
                    with open(photo_file, "rb") as pf:
                        photo_bytes = pf.read()
                    os.remove(photo_file)
                except Exception:
                    pass
            if not text:
                text = "Mana bu rasmga qara. Rasmda nima borligini ko'rib, samimiy va do'stona munosabat bildir."

        if not text and not photo_bytes:
            return

        sender_id = event.sender_id
        sender_name = getattr(sender, 'first_name', '') or 'Qadrdon'
        media_label = 'Rasm' if photo_bytes else ('Ovozli' if is_voice_msg else 'Matn')
        print(f"💬 [Suhbatdoshingiz {sender_name} ({media_label})]: {text}")

        # MongoDBga do'stingizning xabarini saqlash
        try:
            database.save_message(sender_id, sender_name, "user", text)
        except Exception:
            pass

        # Action: ovozli bo'lsa 'record-audio', matn bo'lsa 'typing'
        action_type = 'record-audio' if is_voice_msg else 'typing'
        async with client.action(event.chat_id, action_type):
            await asyncio.sleep(1)

        try:
            loop = asyncio.get_event_loop()
            brain_instance = brain.get_brain()

            # Tug'ilgan sanasini xotiradan olish
            bday = database.get_birthday(sender_id)
            birthday_info = ""
            if bday:
                age = database.calculate_age(bday["day"], bday["month"], bday["year"])
                birthday_info = f"{bday['day']}.{bday['month']:02d}.{bday['year']} — hozir {age} yosh"

            # Har bir odam bilan alohida eslab qoluvchi suhbat
            chat_session = get_or_create_user_chat(
                sender_id,
                sender_name,
                brain_instance,
                birthday_info,
                sender_username=sender_username,
            )

            def _chat():
                nonlocal chat_session
                max_attempts = len(getattr(brain_instance, "clients", [1]))
                for attempt in range(max_attempts):
                    try:
                        from google.genai import types
                        if photo_bytes:
                            msg_content = [
                                types.Part.from_bytes(data=photo_bytes, mime_type="image/jpeg"),
                                text
                            ]
                            res = chat_session.send_message(msg_content)
                        else:
                            res = chat_session.send_message(text)
                        return res.text.strip() if res and res.text else "Eshitaman!"
                    except Exception as err:
                        err_str = str(err).lower()
                        is_quota_or_server = (
                            "429" in err_str or "quota" in err_str or "resource_exhausted" in err_str or
                            "503" in err_str or "unavailable" in err_str or "overloaded" in err_str
                        )
                        if is_quota_or_server and attempt < max_attempts - 1:
                            if hasattr(brain_instance, "switch_to_next_key"):
                                brain_instance.switch_to_next_key()
                                chat_session = get_or_create_user_chat(
                                    sender_id,
                                    sender_name,
                                    brain_instance,
                                    birthday_info,
                                    force_new=True,
                                    sender_username=sender_username,
                                )
                                continue
                        print(f"[Chat xatosi]: {err}")
                        break
                return "Eshitaman!"

            reply_text = await loop.run_in_executor(None, _chat)

            # ─── BIRTHDAY_DETECTED parser ───
            if "BIRTHDAY_DETECTED:" in reply_text:
                import re
                match = re.search(r"BIRTHDAY_DETECTED:(\d{1,2})\.(\d{1,2})\.(\d{4})", reply_text)
                if match:
                    d, m, y = int(match.group(1)), int(match.group(2)), int(match.group(3))
                    try:
                        database.save_birthday(sender_id, sender_name, d, m, y)
                        age = database.calculate_age(d, m, y)
                        print(f"🎂 [{sender_name}] tug'ilgan sanasi saqlandi: {d}.{m:02d}.{y} → {age} yosh")
                        if sender_id in user_chat_sessions:
                            del user_chat_sessions[sender_id]
                    except Exception as bde:
                        print(f"Birthday save xatosi: {bde}")
                reply_text = re.sub(r"BIRTHDAY_DETECTED:\d{1,2}\.\d{1,2}\.\d{4}", "", reply_text).strip()

            # ─── ALISHERNI SO'RAGANINI ANIQLASH (FAQAT VA FAQAT SO'RAGANDAGINA) ───
            is_direct_ask = check_is_asking_for_alisher(text)
            asks_alisher = False

            if is_direct_ask:
                asks_alisher = True
                user_last_alisher_ask[sender_id] = time.time()
            elif sender_id in user_last_alisher_ask and (time.time() - user_last_alisher_ask[sender_id] < 180):
                # Yaqindagina (3 daqiqa ichida) Alisher so'ralgan va suhbatdosh qo'shimcha savol/xabar bermoqda
                lower_t = text.lower().strip()
                skip_followups = ["rahmat", "spasibo", "ok", "hop", "xop", "mayli", "boldi", "bo'ldi", "xayr", "poka"]
                if not any(lower_t == s for s in skip_followups):
                    asks_alisher = True
                    user_last_alisher_ask[sender_id] = time.time()

            # Agar u ovozli yuborgan bo'lsa -> OVOZLI ERKAK OVOZIDA QAYTARAMIZ!
            if is_voice_msg:
                reply_voice_path = Path(__file__).parent / f"reply_voice_{event.id}.mp3"
                try:
                    import edge_tts
                    comm = edge_tts.Communicate(reply_text, "uz-UZ-SardorNeural", pitch="-6Hz")
                    await comm.save(str(reply_voice_path))
                    await client.send_file(event.chat_id, str(reply_voice_path), voice_note=True)
                    if reply_voice_path.exists():
                        try:
                            os.remove(reply_voice_path)
                        except Exception:
                            pass
                except Exception as ve:
                    print(f"[Ovozli javob yuborishda xato]: {ve}")
                    await event.reply(reply_text)
            else:
                await event.reply(reply_text)

            # MongoDBga JARVIS javobini saqlash
            try:
                database.save_message(sender_id, sender_name, "assistant", reply_text)
            except Exception:
                pass

            # 1. BARCHA ODDIY SUHBATLAR FAQAT "SAQLANGAN XABARLAR" (Saved Messages) GA TUSHADI
            bday_str = f" | 🎂 {birthday_info}" if birthday_info else ""
            username_str = f"@{sender.username}" if getattr(sender, 'username', None) else "username yo'q"
            msg_type_str = "🖼️ Rasm bilan" if photo_bytes else ("🎤 Ovozli xabar" if is_voice_msg else "👤 U")
            try:
                await client.send_message(
                    "me",
                    f"💬 **Suhbat:** {sender_name} ({username_str}){bday_str}\n"
                    f"{msg_type_str}: {text}\n"
                    f"🤖 JARVIS ({'Ovozli' if is_voice_msg else 'Matnli'} javob): {reply_text}"
                )
            except Exception:
                pass

            # 2. FAQAT VA FAQAT ALISHERNI SO'RAGANDAGINA — ALISHERNING SHAXSIY TELEGRAMIGA XABAR BORADI
            if asks_alisher and ALISHER_ID and me.id != ALISHER_ID:
                try:
                    await client.send_message(
                        ALISHER_ID,
                        f"🔔 **SIZNI SO'RASHMOQDA, XO'JAYIN!**\n"
                        f"👤 Kim: {sender_name} ({username_str})\n"
                        f"{msg_type_str}: \"{text}\"\n"
                        f"🤖 JARVIS javobi: \"{reply_text}\""
                    )
                    print(f"🔔 [ALISHERNI SO'RASHDI]: {sender_name} sizni so'radi, Alisherga yetkazildi.")
                except Exception as ne:
                    print(f"[Alisherga yuborishda xato]: {ne}")
        except Exception as e:
            print(f"[Suhbat xatosi]: {e}")

    # ─── 3. TELEGRAM ORQALI QO'NG'IROQ BO'LGANDA (INCOMING PHONE CALL) ───
    handled_call_ids = set()

    async def handle_incoming_call(call):
        call_id = getattr(call, "id", None)
        if not call_id or call_id in handled_call_ids:
            return
        handled_call_ids.add(call_id)

        caller_id = getattr(call, "admin_id", None) or getattr(call, "participant_id", None)
        if not caller_id or caller_id == me.id or caller_id == ALISHER_ID:
            return

        try:
            caller = await client.get_entity(caller_id)
        except Exception:
            caller = None

        if is_ayam(caller):
            print("🔒 [AYAM QO'NG'IROQ QILDI] Qo'ng'iroqqa tegilmaydi.")
            return

        caller_name = getattr(caller, "first_name", "") or "Qadrdon"
        caller_username = f"@{caller.username}" if getattr(caller, "username", None) else "username yo'q"
        print(f"📞 [KIRUVCHI QO'NG'IROQ]: {caller_name} ({caller_username}) qo'ng'iroq qilmoqda!")

        # 1. Qo'ng'iroqni band (busy) deb tugatish
        try:
            await client(DiscardCallRequest(
                peer=InputPhoneCall(id=call.id, access_hash=call.access_hash),
                duration=0,
                reason=PhoneCallDiscardReasonBusy(),
                connection_id=0,
                video=False
            ))
        except Exception as d_err:
            print(f"[Discard Call xatosi]: {d_err}")

        # 2. Qo'ng'iroq qilgan odamga darhol Jarvisning erkak ovozida ovozli xabar yetkazish!
        speech = (
            f"Assalomu alaykum, {caller_name}! Men Alisherning shaxsiy sun'iy intellekt yordamchisi Jarvisman. "
            f"Alisher hozir qo'ng'iroqqa javob bera olmadi. Qanday zarur xabaringiz yoki topshirig'ingiz bor edi? "
            f"Menga ovozli xabar qilib aytib yuborsangiz yoki yozsangiz, darhol Alisherga yetkazaman yoki sizga hoziroq yordam berishim mumkin."
        )
        call_voice_file = Path(__file__).parent / f"call_answer_{call_id}.mp3"
        try:
            import edge_tts
            comm = edge_tts.Communicate(speech, "uz-UZ-SardorNeural", pitch="-6Hz")
            await comm.save(str(call_voice_file))
            await client.send_file(caller_id, str(call_voice_file), voice_note=True)
            if call_voice_file.exists():
                try:
                    os.remove(call_voice_file)
                except Exception:
                    pass
            print(f"📞 Ovozli javob {caller_name} ga muvaffaqiyatli yetkazildi.")
        except Exception as v_err:
            print(f"[Ovozli javob yuborishda xato]: {v_err}")

        # 3. Alisherning shaxsiy chatiga to'liq hisobot berish
        notify_target = ALISHER_ID if me.id != ALISHER_ID else "me"
        try:
            await client.send_message(
                notify_target,
                f"📞 **KIRUVCHI QO'NG'IROQ!**\n"
                f"👤 Qo'ng'iroq qildi: {caller_name} ({caller_username})\n"
                f"🤖 JARVIS: Qo'ng'iroqni qabul qilib, unga Alisher bandligini o'zbekcha erkak ovozimda ovozli xabar bilan tushuntirdim va xabarini so'radim."
            )
        except Exception:
            pass

    @client.on(events.Raw)
    async def raw_call_listener(update):
        try:
            if isinstance(update, UpdatePhoneCall) and isinstance(update.phone_call, PhoneCallRequested):
                await handle_incoming_call(update.phone_call)
            elif isinstance(update, Updates):
                for u in update.updates:
                    if isinstance(u, UpdatePhoneCall) and isinstance(u.phone_call, PhoneCallRequested):
                        await handle_incoming_call(u.phone_call)
        except Exception as raw_e:
            print(f"[Raw update xatosi]: {raw_e}")

    # ─── 4. KUNLIK AVTO-CHECKIN, SUHBATLAR HISOBOTI VA INSTAGRAM SCHEDULER (24/7) ───
    # Python 3.14 da fon tasklari GC bo'lib ketmasligi uchun kuchli havola saqlanadi
    bg_tasks = set()

    def _track_bg_task(coro, label: str):
        t = asyncio.create_task(coro)
        bg_tasks.add(t)

        def _on_done(done_task):
            bg_tasks.discard(done_task)
            if not done_task.cancelled():
                exc = done_task.exception()
                if exc is not None:
                    print(f"❌ [{label} TO'XTADI]: {type(exc).__name__}: {exc}", flush=True)

        t.add_done_callback(_on_done)
        return t

    import scheduler
    _track_bg_task(scheduler.run_scheduler_loop(client, me, ALISHER_ID), "SCHEDULER")
    try:
        import instagram_service
        _track_bg_task(instagram_service.run_instagram_monitor_loop(client, me, ALISHER_ID), "IG_MONITOR")
    except Exception as ig_e:
        print(f"[Instagram monitor ishga tushmadi, Telegram davom etadi]: {ig_e}", flush=True)

    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(run_listener())
    except KeyboardInterrupt:
        print("\n👋 JARVIS to'xtatildi.")
    except Exception as fatal_e:
        import traceback
        print("\n❌ [JARVIS FATAL CRASH]:", fatal_e)
        traceback.print_exc()
        sys.exit(1)
