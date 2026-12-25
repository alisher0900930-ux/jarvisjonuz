"""
JARVIS — Instagram Boshqaruv Xizmati (Dual-Mode: Official Graph API + instagrapi)
Imkoniyatlar:
  1. Kunlik dasturlash Reels videolarini joylash (Graph API yoki instagrapi).
  2. Instagram Direct (DM) xabarlariga Gemini AI bilan jonli javob yozish.
  3. Reels / post kommentlariga avtomatik aqlli javob qaytarish.
  4. Sessiya va holatni saqlash (Render & VPS bilan to'liq mos).
"""

import asyncio
import base64
import datetime
import hashlib
import hmac
import json
import os
import random
import struct
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

load_dotenv()

from config import MODEL
from logger import log
import instagram_video

BASE_DIR = Path(__file__).parent
STATE_FILE = BASE_DIR / "instagram_state.json"
SESSION_FILE = BASE_DIR / "ig_session.json"

GRAPH_BASE = "https://graph.facebook.com/v21.0"
TZ_TASHKENT = datetime.timezone(datetime.timedelta(hours=5))

_state_lock = threading.Lock()
_ig_lock = threading.Lock()
_cached_instagrapi_client = None
_last_alert_time = 0.0


def _now_str() -> str:
    return datetime.datetime.now(TZ_TASHKENT).strftime("%Y-%m-%d %H:%M:%S")


def _load_state() -> Dict[str, Any]:
    with _state_lock:
        if STATE_FILE.exists():
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {
            "replied_comment_ids": [],
            "replied_dm_ids": [],
            "dm_conversations": {},
            "last_post_result": {},
            "last_error": "",
            "stats": {"posts": 0, "dm_replies": 0, "comment_replies": 0},
        }


def _save_state(state: Dict[str, Any]):
    with _state_lock:
        try:
            state["replied_comment_ids"] = state.get("replied_comment_ids", [])[-600:]
            state["replied_dm_ids"] = state.get("replied_dm_ids", [])[-600:]
            # DM suhbatlari hajmini cheklash
            dm_conv = state.get("dm_conversations", {})
            if len(dm_conv) > 80:
                keys = list(dm_conv.keys())[-80:]
                state["dm_conversations"] = {k: dm_conv[k] for k in keys}
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log.warning(f"Instagram state saqlanmadi: {e}")


def get_public_base_url() -> str:
    return (
        os.getenv("PUBLIC_BASE_URL", "").strip()
        or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    ).rstrip("/")


def is_graph_configured() -> bool:
    return bool(
        os.getenv("IG_ACCESS_TOKEN", "").strip()
        and os.getenv("IG_USER_ID", "").strip()
    )


def is_instagrapi_configured() -> bool:
    has_creds = bool(os.getenv("IG_USERNAME", "").strip() and os.getenv("IG_PASSWORD", "").strip())
    has_session = (
        bool(os.getenv("IG_SESSION_JSON", "").strip())
        or bool(os.getenv("IG_SESSIONID", "").strip())
        or SESSION_FILE.exists()
    )
    return has_creds or has_session


def get_active_backends() -> List[str]:
    """Konfiguratsiyaga ko'ra qaysi Instagram API usullari tayyorligini aniqlash."""
    mode = os.getenv("IG_MODE", "auto").strip().lower()
    backends = []
    if mode == "graph":
        if is_graph_configured():
            backends.append("graph")
    elif mode == "instagrapi":
        if is_instagrapi_configured():
            backends.append("instagrapi")
    else:
        if is_graph_configured():
            backends.append("graph")
        if is_instagrapi_configured():
            backends.append("instagrapi")
    return backends


def _generate_totp(seed: str) -> str:
    """2FA TOTP kodini qo'shimcha kutubxonasiz hisoblash."""
    clean = seed.replace(" ", "").upper()
    pad = (-len(clean)) % 8
    secret = base64.b32decode(clean + "=" * pad)
    counter = int(time.time() // 30)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(secret, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def _ask_gemini_text(prompt: str, temperature: float = 0.65) -> str:
    """Ko'p kalitli va zaxira modelli Gemini so'rov."""
    try:
        from google import genai
        from google.genai import types
        import brain

        keys = brain.load_gemini_api_keys()
        for k in keys:
            client = genai.Client(api_key=k)
            for m_name in [MODEL, "gemini-2.5-flash"]:
                try:
                    resp = client.models.generate_content(
                        model=m_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(temperature=temperature),
                    )
                    txt = (resp.text or "").strip()
                    if txt:
                        return txt
                except Exception:
                    continue
    except Exception as e:
        log.warning(f"Gemini IG javob xatosi: {e}")
    return ""


def _generate_comment_reply(
    comment_text: str,
    username: str,
    post_caption: str = "",
    thread_history: str = "",
) -> str:
    hist_block = f"\nOldingi komment suhbati (kontekstni eslab qol):\n{thread_history}\n" if thread_history else ""
    prompt = f"""Sen Alisherning dasturlashga oid Instagram sahifasini yurituvchi JARVIS sun'iy intellekt yordamchisisan.
Foydalanuvchi (@{username}) Reels postiga komment (yoki javob) yozdi.

Post tavsifi:
{post_caption[:400]}
{hist_block}
Oxirgi komment:
"{comment_text}"

Vazifang:
- Komment egasi qaysi tilda yozgan bo'lsa (o'zbek, rus yoki ingliz), o'sha tilda samimiy, aqlli va qisqa (1-2 jumla) javob yoz.
- Agar bu suhbatning davomi bo'lsa, oldingi gaplarni takrorlamasdan, aynan uning yangi fikriga mos davom ettirib javob ber.
- Agar kod yoki viktorina (A/B/C) haqida so'ragan/yozgan bo'lsa, to'g'ri yoki yo'qligini xushmuomalalik bilan tushuntir.
- Agar maqtov yoki oddiy emoji yozgan bo'lsa, qisqa rahmat aytib, qiziqishini qo'llab-quvvatla.
- Boshida @{username} deb yozishing shart emas (kod o'zi qo'shadi). Qolip/robotcha gaplar yozma.
"""
    reply = _ask_gemini_text(prompt, temperature=0.75)
    return reply[:450] if reply else "Fikringiz uchun rahmat! Yana qaysi mavzuda video tayyorlaylik?"


def _generate_dm_reply(
    user_text: str,
    sender_name: str,
    history: List[Dict[str, str]],
) -> Tuple[str, bool]:
    hist_lines = []
    for item in history[-10:]:
        role = sender_name if item.get("role") == "user" else "JARVIS"
        hist_lines.append(f"{role}: {item.get('text', '')}")
    hist_str = "\n".join(hist_lines)

    prompt = f"""Sen JARVIS — Alisherning dasturlashga oid Instagram sahifasining aqlli va samimiy yordamchisisan.
Senga Instagram Direct (DM) orqali @{sender_name} yozmoqda.

Oldingi suhbat:
{hist_str}

Yangi xabar:
"{user_text}"

Qoidalar:
1. Foydalanuvchi qaysi tilda yozsa (o'zbek, rus, ingliz), o'sha tilda tabiiy, do'stona va qisqa (1-3 jumla) javob ber.
2. Agar dasturlash, kod, IT o'rganish yoki sahifadagi videolar haqida so'rasa, aniq va foydali yordam ber.
3. Agar Alisherning shaxsan o'zini so'rasa, buyurtma/hamkorlik taklif qilsa yoki jiddiy shaxsiy savol bersa, Alisherga yetkazishingni ayt va javobning ENG OXIRIGA `[NOTIFY_ALISHER]` tegini qo'sh.
4. "Men sun'iy intellektman" deb qolip gapirma, xuddi tirik yordamchidek gaplash.
"""
    reply = _ask_gemini_text(prompt, temperature=0.75)
    if not reply:
        return "Assalomu alaykum! Xabaringizni oldim, Alisherga ham yetkazib qo'yaman.", False
    notify = "[NOTIFY_ALISHER]" in reply
    clean_reply = reply.replace("[NOTIFY_ALISHER]", "").strip()
    return clean_reply[:900], notify


# ─── BACKEND 1: RASMIY INSTAGRAM GRAPH API ───

def _graph_publish_reel(video_path: Path, cover_path: Path, caption: str) -> Dict[str, Any]:
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    base_url = get_public_base_url()

    if not token or not ig_user_id:
        raise RuntimeError("IG_ACCESS_TOKEN yoki IG_USER_ID kiritilmagan.")
    if not base_url or not base_url.startswith("https://"):
        raise RuntimeError(
            "Rasmiy Graph API uchun ochiq HTTPS manzil kerak (PUBLIC_BASE_URL yoki RENDER_EXTERNAL_URL)."
        )

    video_url = f"{base_url}/ig_media/{video_path.name}"
    cover_url = f"{base_url}/ig_media/{cover_path.name}" if cover_path and cover_path.exists() else ""

    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption[:2200],
        "share_to_feed": "true",
        "access_token": token,
    }
    if cover_url:
        payload["cover_url"] = cover_url

    log.info(f"[Graph API] Reels yuklanmoqda: {video_url}")
    r = requests.post(f"{GRAPH_BASE}/{ig_user_id}/media", data=payload, timeout=30)
    data = r.json()
    if "id" not in data:
        raise RuntimeError(f"Graph API container xatosi: {data}")
    creation_id = data["id"]

    # Video qayta ishlanishini kutish (max 180s)
    deadline = time.time() + 180
    while time.time() < deadline:
        st = requests.get(
            f"{GRAPH_BASE}/{creation_id}",
            params={"fields": "status_code,status", "access_token": token},
            timeout=20,
        ).json()
        code = st.get("status_code", "")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Graph API video processing xatosi: {st}")
        time.sleep(5)
    else:
        raise RuntimeError("Graph API video processing vaqti tugadi (180s).")

    pub = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": token},
        timeout=30,
    ).json()
    if "id" not in pub:
        raise RuntimeError(f"Graph API publish xatosi: {pub}")

    media_id = pub["id"]
    permalink = ""
    try:
        info = requests.get(
            f"{GRAPH_BASE}/{media_id}",
            params={"fields": "id,permalink", "access_token": token},
            timeout=15,
        ).json()
        permalink = info.get("permalink", "")
    except Exception:
        pass

    return {"mode": "graph", "media_id": str(media_id), "permalink": permalink}


def _graph_poll_and_reply(state: Dict[str, Any]) -> Tuple[int, int, List[str]]:
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    if not token or not ig_user_id:
        return 0, 0, []

    auto_comment = os.getenv("IG_AUTO_REPLY_COMMENTS", "true").lower() == "true"
    auto_dm = os.getenv("IG_AUTO_REPLY_DM", "true").lower() == "true"

    c_replies = 0
    dm_replies = 0
    alerts: List[str] = []

    my_username = ""
    try:
        me_res = requests.get(
            f"{GRAPH_BASE}/{ig_user_id}",
            params={"fields": "username", "access_token": token},
            timeout=15,
        ).json()
        my_username = (me_res.get("username") or "").lower()
    except Exception:
        pass

    if auto_comment:
        max_thread_replies = max(1, int(os.getenv("IG_MAX_THREAD_REPLIES", "10")))
        try:
            medias = requests.get(
                f"{GRAPH_BASE}/{ig_user_id}/media",
                params={"fields": "id,caption", "limit": 5, "access_token": token},
                timeout=20,
            ).json().get("data", [])

            for m in medias:
                if c_replies >= 10:
                    break
                comments = requests.get(
                    f"{GRAPH_BASE}/{m['id']}/comments",
                    params={"fields": "id,text,username,timestamp,replies{id,text,username,timestamp}", "limit": 20, "access_token": token},
                    timeout=20,
                ).json().get("data", [])

                for cm in comments:
                    if c_replies >= 10:
                        break
                    cid = str(cm.get("id", ""))
                    uname = (cm.get("username") or "").lower()
                    ctext = (cm.get("text") or "").strip()
                    if not cid or not ctext:
                        continue

                    existing_replies = sorted(
                        cm.get("replies", {}).get("data", []),
                        key=lambda x: x.get("timestamp", ""),
                    )

                    if not existing_replies:
                        if (my_username and uname == my_username) or cid in state["replied_comment_ids"]:
                            continue
                        target_id = cid
                        target_text = ctext
                        target_user = uname or "do'st"
                        thread_hist = ""
                    else:
                        my_reply_count = sum(
                            1 for rp in existing_replies
                            if my_username and (rp.get("username") or "").lower() == my_username
                        )
                        last_rp = existing_replies[-1]
                        last_id = str(last_rp.get("id", ""))
                        last_user = (last_rp.get("username") or "").lower()
                        last_text = (last_rp.get("text") or "").strip()
                        if not last_id or not last_text:
                            continue
                        if my_username and last_user == my_username:
                            continue
                        if last_id in state["replied_comment_ids"] or my_reply_count >= max_thread_replies:
                            continue
                        hist_lines = [f"@{uname or 'user'}: {ctext}"]
                        for rp in existing_replies[-8:]:
                            hist_lines.append(f"@{rp.get('username') or 'user'}: {(rp.get('text') or '').strip()}")
                        target_id = last_id
                        target_text = last_text
                        target_user = last_user or "do'st"
                        thread_hist = "\n".join(hist_lines)

                    reply_txt = _generate_comment_reply(
                        target_text,
                        target_user,
                        m.get("caption", ""),
                        thread_history=thread_hist,
                    )
                    if thread_hist and target_user and not reply_txt.lstrip().startswith(f"@{target_user}"):
                        reply_txt = f"@{target_user} {reply_txt}"
                    res = requests.post(
                        f"{GRAPH_BASE}/{cid}/replies",
                        data={"message": reply_txt[:450], "access_token": token},
                        timeout=20,
                    ).json()
                    if "id" in res:
                        state["replied_comment_ids"].append(target_id)
                        c_replies += 1
                        time.sleep(random.uniform(1.5, 3.5))
        except Exception as ce:
            log.warning(f"[Graph API comment poll xatosi]: {ce}")

    if auto_dm:
        try:
            conv_res = requests.get(
                f"{GRAPH_BASE}/{ig_user_id}/conversations",
                params={
                    "platform": "instagram",
                    "fields": "id,messages.limit(5){id,message,from,created_time}",
                    "limit": 10,
                    "access_token": token,
                },
                timeout=20,
            ).json()
            for conv in conv_res.get("data", []):
                if dm_replies >= 5:
                    break
                msgs = conv.get("messages", {}).get("data", [])
                if not msgs:
                    continue
                latest = msgs[0]
                mid = str(latest.get("id", ""))
                sender = latest.get("from", {})
                sender_id = str(sender.get("id", ""))
                sender_name = sender.get("username") or sender.get("name") or "Foydalanuvchi"
                mtext = (latest.get("message") or "").strip()
                if not mid or not mtext or sender_id == ig_user_id or mid in state["replied_dm_ids"]:
                    continue

                conv_hist = state.setdefault("dm_conversations", {}).setdefault(sender_id, [])
                conv_hist.append({"role": "user", "text": mtext})
                reply_txt, notify = _generate_dm_reply(mtext, sender_name, conv_hist)

                send_res = requests.post(
                    f"{GRAPH_BASE}/{ig_user_id}/messages",
                    json={"recipient": {"id": sender_id}, "message": {"text": reply_txt}},
                    params={"access_token": token},
                    timeout=20,
                ).json()
                if "message_id" in send_res or "recipient_id" in send_res:
                    conv_hist.append({"role": "assistant", "text": reply_txt})
                    state["dm_conversations"][sender_id] = conv_hist[-12:]
                    state["replied_dm_ids"].append(mid)
                    dm_replies += 1
                    if notify:
                        alerts.append(
                            f"📩 **Instagram DM (@{sender_name}):**\n\"{mtext}\"\n🤖 **JARVIS javobi:** \"{reply_txt}\""
                        )
                    time.sleep(random.uniform(2.0, 4.0))
        except Exception as de:
            log.warning(f"[Graph API DM poll]: {de}")

    return dm_replies, c_replies, alerts


# ─── BACKEND 2: INSTAGRAPI PRIVATE API ───

def _decode_session_env() -> Optional[dict]:
    raw = os.getenv("IG_SESSION_JSON", "").strip()
    if not raw:
        return None
    try:
        if raw.startswith("{"):
            return json.loads(raw)
        decoded = base64.b64decode(raw).decode("utf-8")
        return json.loads(decoded)
    except Exception as e:
        log.warning(f"IG_SESSION_JSON o'qishda xato: {e}")
        return None


def _get_instagrapi_client():
    global _cached_instagrapi_client
    from urllib.parse import unquote
    from instagrapi import Client
    from instagrapi.exceptions import LoginRequired

    with _ig_lock:
        if _cached_instagrapi_client is not None:
            return _cached_instagrapi_client

        cl = Client()
        cl.delay_range = [2, 5]

        username = os.getenv("IG_USERNAME", "").strip()
        password = os.getenv("IG_PASSWORD", "").strip()
        seed = os.getenv("IG_2FA_SEED", "").strip()
        sessionid = unquote(os.getenv("IG_SESSIONID", "").strip())

        session_data = _decode_session_env()
        session_loaded = False
        if session_data:
            cl.set_settings(session_data)
            session_loaded = True
        elif SESSION_FILE.exists():
            try:
                cl.load_settings(SESSION_FILE)
                session_loaded = True
            except Exception as se:
                log.warning(f"ig_session.json yuklanmadi: {se}")

        logged_in = False

        # 1. Mavjud IG_SESSION_JSON yoki ig_session.json ni tekshirish
        if session_loaded and cl.user_id:
            try:
                print("[IG] Saqlangan sessiya tekshirilmoqda...", flush=True)
                cl.get_timeline_feed()
                logged_in = True
                print("[IG] Saqlangan sessiya bilan muvaffaqiyatli ulandi!", flush=True)
            except LoginRequired:
                print("[IG] Saqlangan sessiya eskirgan, yangilanmoqda...", flush=True)
                log.warning("Saqlangan Instagram sessiyasi eskirgan, yangilanmoqda...")
            except Exception as se:
                print(f"[IG] Session tekshirishda xato: {se}", flush=True)
                log.warning(f"Session tekshirishda ogohlantirish: {se}")

        # 2. Brauzerdan olingan IG_SESSIONID orqali kirish (USDID/checkpoint cheklovisiz)
        if not logged_in and sessionid:
            try:
                print("[IG] IG_SESSIONID orqali ulanilmoqda...", flush=True)
                cl = Client()
                cl.delay_range = [2, 5]
                cl.login_by_sessionid(sessionid)
                logged_in = True
                print("[IG] IG_SESSIONID orqali muvaffaqiyatli ulandi!", flush=True)
                log.info("Instagram IG_SESSIONID orqali muvaffaqiyatli ulandi.")
            except Exception as sid_err:
                print(f"[IG] IG_SESSIONID xatosi: {sid_err}", flush=True)
                log.warning(f"IG_SESSIONID orqali kirishda xato: {sid_err}")
                if not (username and password):
                    raise RuntimeError(
                        f"IG_SESSIONID yaroqsiz yoki muddati tugagan ({sid_err}). "
                        f"Brauzerdan yangi sessionid oling."
                    ) from sid_err

        # 3. Username + Parol orqali kirish
        if not logged_in:
            if username and password:
                code = _generate_totp(seed) if seed else ""
                try:
                    cl.login(username, password, verification_code=code)
                    logged_in = True
                except Exception as login_err:
                    err_s = str(login_err).lower()
                    if "usdid" in err_s or "upgrade" in err_s or "checkpoint" in err_s or "antiscripting" in err_s:
                        raise RuntimeError(
                            "Instagram parol bilan avtomatik kirishni vaqtincha chekladi (USDID/Checkpoint). "
                            "Yechim: brauzerda instagram.com ga kirib `sessionid` cookie ni oling va "
                            "`IG_SESSIONID` sifatida kiriting (yoki `python instagram_login.py` ishlating)."
                        ) from login_err
                    raise
            else:
                raise RuntimeError("IG_SESSIONID, IG_SESSION_JSON yoki IG_USERNAME/IG_PASSWORD kiritilmagan.")

        try:
            cl.dump_settings(SESSION_FILE)
        except Exception:
            pass

        _cached_instagrapi_client = cl
        return cl


def _reset_instagrapi_cache():
    global _cached_instagrapi_client
    with _ig_lock:
        _cached_instagrapi_client = None


def _instagrapi_publish_reel(video_path: Path, cover_path: Path, caption: str) -> Dict[str, Any]:
    cl = _get_instagrapi_client()
    try:
        media = cl.clip_upload(
            Path(video_path),
            caption=caption[:2200],
            thumbnail=Path(cover_path) if cover_path and cover_path.exists() else None,
        )
    except Exception as e:
        if "login_required" in str(e).lower():
            _reset_instagrapi_cache()
            cl = _get_instagrapi_client()
            media = cl.clip_upload(
                Path(video_path),
                caption=caption[:2200],
                thumbnail=Path(cover_path) if cover_path and cover_path.exists() else None,
            )
        else:
            raise

    code = getattr(media, "code", "") or ""
    media_id = str(getattr(media, "pk", "") or getattr(media, "id", ""))
    permalink = f"https://www.instagram.com/reel/{code}/" if code else ""
    try:
        cl.dump_settings(SESSION_FILE)
    except Exception:
        pass
    return {"mode": "instagrapi", "media_id": media_id, "permalink": permalink}


def _instagrapi_poll_and_reply(state: Dict[str, Any]) -> Tuple[int, int, List[str]]:
    cl = _get_instagrapi_client()
    auto_comment = os.getenv("IG_AUTO_REPLY_COMMENTS", "true").lower() == "true"
    auto_dm = os.getenv("IG_AUTO_REPLY_DM", "true").lower() == "true"

    dm_replies = 0
    c_replies = 0
    alerts: List[str] = []
    my_uid = str(cl.user_id)

    if auto_dm:
        try:
            # Primary inbox + Message Requests (begona obunachilardan kelgan so'rovlar)
            seen_th_ids = set()
            all_threads = []
            try:
                for th in (cl.direct_threads(amount=10) or []):
                    tid = str(th.id)
                    if tid not in seen_th_ids:
                        seen_th_ids.add(tid)
                        all_threads.append((th, False))
            except Exception as ie:
                log.warning(f"[instagrapi primary DM xatosi]: {ie}")

            try:
                for th in (cl.direct_pending_inbox(amount=10) or []):
                    tid = str(th.id)
                    if tid not in seen_th_ids:
                        seen_th_ids.add(tid)
                        all_threads.append((th, True))
            except Exception as pe:
                log.warning(f"[instagrapi pending DM xatosi]: {pe}")

            for th, is_pending in all_threads:
                if dm_replies >= 10:
                    break
                if not getattr(th, "messages", None):
                    continue
                latest = th.messages[0]
                mid = str(getattr(latest, "id", ""))
                sender_uid = str(getattr(latest, "user_id", ""))
                mtext = (getattr(latest, "text", None) or "").strip()
                if not mid or not mtext or sender_uid == my_uid or mid in state["replied_dm_ids"]:
                    continue

                sender_name = "Foydalanuvchi"
                for u in getattr(th, "users", []) or []:
                    if str(getattr(u, "pk", "")) == sender_uid:
                        sender_name = getattr(u, "username", None) or getattr(u, "full_name", None) or "Foydalanuvchi"
                        break

                th_id = str(th.id)
                conv_hist = state.setdefault("dm_conversations", {}).setdefault(th_id, [])
                # Render qayta ishga tushganda suhbat tarixini Instagramning o'zidan tiklash
                if not conv_hist:
                    for old_m in reversed(th.messages[:10]):
                        old_t = (getattr(old_m, "text", None) or "").strip()
                        if not old_t:
                            continue
                        old_role = "assistant" if str(getattr(old_m, "user_id", "")) == my_uid else "user"
                        conv_hist.append({"role": old_role, "text": old_t})
                if not conv_hist or conv_hist[-1].get("text") != mtext or conv_hist[-1].get("role") != "user":
                    conv_hist.append({"role": "user", "text": mtext})

                if is_pending:
                    try:
                        print(f"[IG DM] Message Request tasdiqlanmoqda: @{sender_name}...", flush=True)
                        cl.direct_pending_approve(th.id)
                    except Exception as ae:
                        log.warning(f"[instagrapi approve xatosi]: {ae}")

                print(f"[IG DM] @{sender_name} xabariga javob yozilmoqda...", flush=True)
                reply_txt, notify = _generate_dm_reply(mtext, sender_name, conv_hist)

                cl.direct_answer(th.id, reply_txt)
                conv_hist.append({"role": "assistant", "text": reply_txt})
                state["dm_conversations"][th_id] = conv_hist[-12:]
                state["replied_dm_ids"].append(mid)
                dm_replies += 1
                print(f"[IG DM] @{sender_name} ga javob yuborildi!", flush=True)

                if notify:
                    alerts.append(
                        f"📩 **Instagram DM (@{sender_name}):**\n\"{mtext}\"\n🤖 **JARVIS javobi:** \"{reply_txt}\""
                    )
                time.sleep(random.uniform(2.5, 5.0))
        except Exception as de:
            print(f"[IG DM] Xatolik: {de}", flush=True)
            log.warning(f"[instagrapi DM xatosi]: {de}")
            if "login_required" in str(de).lower():
                _reset_instagrapi_cache()

    if auto_comment:
        max_thread_replies = max(1, int(os.getenv("IG_MAX_THREAD_REPLIES", "10")))
        try:
            medias = cl.user_medias(cl.user_id, amount=5)
            for m in medias:
                if c_replies >= 10:
                    break
                comments = cl.media_comments(m.id, amount=20)
                caption_txt = getattr(m, "caption_text", "") or ""
                for cm in comments:
                    if c_replies >= 10:
                        break
                    cid = str(getattr(cm, "pk", ""))
                    c_user = getattr(cm, "user", None)
                    c_uid = str(getattr(c_user, "pk", "")) if c_user else ""
                    uname = getattr(c_user, "username", "do'st") if c_user else "do'st"
                    ctext = (getattr(cm, "text", None) or "").strip()
                    if not cid or not ctext:
                        continue

                    # Ichki javoblarni (thread replies) ham olish — davomiy suhbat uchun!
                    child_replies = []
                    try:
                        child_replies = cl.media_comment_replies(m.id, cm.pk, amount=20) or []
                    except Exception as re_err:
                        log.warning(f"[instagrapi comment replies xatosi ({cid})]: {re_err}")

                    if child_replies:
                        child_replies.sort(
                            key=lambda x: str(getattr(x, "created_at_utc", "") or getattr(x, "pk", ""))
                        )

                    if not child_replies:
                        if c_uid == my_uid or cid in state["replied_comment_ids"]:
                            continue
                        target_id = cid
                        target_user = uname
                        target_text = ctext
                        thread_hist = ""
                    else:
                        my_reply_count = sum(
                            1 for rp in child_replies
                            if str(getattr(getattr(rp, "user", None), "pk", "")) == my_uid
                        )
                        last_rp = child_replies[-1]
                        last_id = str(getattr(last_rp, "pk", ""))
                        last_user_obj = getattr(last_rp, "user", None)
                        last_uid = str(getattr(last_user_obj, "pk", "")) if last_user_obj else ""
                        last_uname = getattr(last_user_obj, "username", "do'st") if last_user_obj else "do'st"
                        last_text = (getattr(last_rp, "text", None) or "").strip()

                        if not last_id or not last_text:
                            continue
                        # Oxirgi javob o'zimizniki bo'lsa — qayta yozmaymiz (Render restartdan keyin ham!)
                        if last_uid == my_uid:
                            continue
                        if last_id in state["replied_comment_ids"] or my_reply_count >= max_thread_replies:
                            continue

                        hist_lines = [f"@{uname}: {ctext}"]
                        for rp in child_replies[-8:]:
                            r_u = getattr(getattr(rp, "user", None), "username", "user")
                            r_t = (getattr(rp, "text", None) or "").strip()
                            if r_t:
                                hist_lines.append(f"@{r_u}: {r_t}")
                        target_id = last_id
                        target_user = last_uname
                        target_text = last_text
                        thread_hist = "\n".join(hist_lines)

                    print(f"[IG COMMENT] @{target_user} kommentiga javob yozilmoqda (thread={cid})...", flush=True)
                    reply_txt = _generate_comment_reply(
                        target_text,
                        target_user,
                        caption_txt,
                        thread_history=thread_hist,
                    )
                    if thread_hist and target_user and not reply_txt.lstrip().startswith(f"@{target_user}"):
                        reply_txt = f"@{target_user} {reply_txt}"
                    cl.media_comment(m.id, reply_txt[:450], replied_to_comment_id=cm.pk)
                    state["replied_comment_ids"].append(target_id)
                    c_replies += 1
                    print(f"[IG COMMENT] @{target_user} ga javob yuborildi!", flush=True)
                    time.sleep(random.uniform(2.5, 5.0))
        except Exception as ce:
            print(f"[IG COMMENT] Xatolik: {ce}", flush=True)
            log.warning(f"[instagrapi comment xatosi]: {ce}")
            if "login_required" in str(ce).lower():
                _reset_instagrapi_cache()

    return dm_replies, c_replies, alerts


# ─── UMUMIY BOSHQARUV FUNKSIYALARI ───

def _to_tashkent_dt(raw_ts: Any) -> Optional[datetime.datetime]:
    """Instagram API dan kelgan vaqtni Toshkent vaqtiga (UTC+5) aylantirish."""
    if not raw_ts:
        return None
    if isinstance(raw_ts, datetime.datetime):
        dt = raw_ts if raw_ts.tzinfo else raw_ts.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(TZ_TASHKENT)
    s = str(raw_ts).strip()
    try:
        # Graph API format: 2026-12-25T14:00:00+0000
        if s.endswith("+0000") or s.endswith("-0000"):
            s = s[:-2] + ":" + s[-2:]
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(s)
        if not dt.tzinfo:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(TZ_TASHKENT)
    except Exception:
        return None


def fetch_recent_instagram_posts(limit: int = 20) -> List[Dict[str, Any]]:
    """
    Render disk tozalanganda ham haqiqiy Instagram postlarini bilish uchun
    oxirgi postlarning sana va captionlarini Instagramning o'zidan olish.
    """
    backends = get_active_backends()
    if not backends:
        return []
    primary = backends[0]
    results: List[Dict[str, Any]] = []
    try:
        if primary == "graph":
            token = os.getenv("IG_ACCESS_TOKEN", "").strip()
            ig_user_id = os.getenv("IG_USER_ID", "").strip()
            if not token or not ig_user_id:
                return []
            resp = requests.get(
                f"{GRAPH_BASE}/{ig_user_id}/media",
                params={"fields": "id,caption,timestamp,media_type,permalink", "limit": limit, "access_token": token},
                timeout=20,
            ).json()
            for m in resp.get("data", []):
                dt_tz = _to_tashkent_dt(m.get("timestamp"))
                results.append({
                    "id": str(m.get("id", "")),
                    "caption": (m.get("caption") or "").strip(),
                    "date_str": dt_tz.strftime("%Y-%m-%d") if dt_tz else "",
                    "time_str": dt_tz.strftime("%Y-%m-%d %H:%M:%S") if dt_tz else "",
                    "permalink": m.get("permalink", ""),
                })
        else:
            cl = _get_instagrapi_client()
            medias = cl.user_medias(cl.user_id, amount=limit) or []
            for m in medias:
                dt_tz = _to_tashkent_dt(getattr(m, "taken_at", None))
                code = getattr(m, "code", "") or ""
                results.append({
                    "id": str(getattr(m, "pk", "") or getattr(m, "id", "")),
                    "caption": (getattr(m, "caption_text", None) or "").strip(),
                    "date_str": dt_tz.strftime("%Y-%m-%d") if dt_tz else "",
                    "time_str": dt_tz.strftime("%Y-%m-%d %H:%M:%S") if dt_tz else "",
                    "permalink": f"https://www.instagram.com/reel/{code}/" if code else "",
                })
    except Exception as e:
        log.warning(f"Oldingi Instagram postlarini olishda xato ({primary}): {e}")
        print(f"[IG] Oldingi postlarni olishda ogohlantirish ({primary}): {e}", flush=True)
    return results


def has_posted_today_on_instagram(target_date_str: str = "") -> Tuple[bool, Optional[Dict[str, Any]]]:
    """Bugun (Toshkent vaqti) Instagramda post allaqachon joylanganini tekshirish."""
    if not get_active_backends():
        return False, None
    day_str = target_date_str or datetime.datetime.now(TZ_TASHKENT).strftime("%Y-%m-%d")
    recent = fetch_recent_instagram_posts(limit=6)
    for post in recent:
        if post.get("date_str") == day_str:
            return True, post
    return False, None


def create_and_publish_daily_video(
    topic: str = "",
    video_format: str = "auto",
    publish: bool = True,
) -> Dict[str, Any]:
    """
    1. Oldingi postlarni Instagramdan o'qib, takrorlanmaydigan yangi Reels videosini yaratadi.
    2. Agar Instagram ulangan bo'lsa va publish=True bo'lsa — joylaydi.
    3. Natija ma'lumotlarini qaytaradi (Telegramga yuborish uchun ham tayyor).
    """
    print("[IG] Video yaratish va joylash jarayoni boshlandi...", flush=True)
    existing_captions: List[str] = []
    if get_active_backends():
        recent_posts = fetch_recent_instagram_posts(limit=20)
        existing_captions = [p["caption"] for p in recent_posts if p.get("caption")]
        if existing_captions:
            print(f"[IG] Takrorlanmaslik uchun Instagramdagi {len(existing_captions)} ta post tekshirildi.", flush=True)

    gen = instagram_video.generate_programming_reel(
        custom_topic=topic,
        video_format=video_format,
        existing_captions=existing_captions,
    )
    video_path = gen["video_path"]
    cover_path = gen["cover_path"]
    topic_data = gen["topic"]
    caption = topic_data["caption"]

    state = _load_state()
    backends = get_active_backends() if publish else []
    print(f"[IG] Faol backendlar: {backends or 'yoq'}", flush=True)

    published = False
    used_mode = "telegram_only"
    media_id = ""
    permalink = ""
    errors: List[str] = []

    if publish and backends:
        for b in backends:
            try:
                print(f"[IG] '{b}' orqali Instagramga yuklanmoqda...", flush=True)
                if b == "graph":
                    pub_res = _graph_publish_reel(video_path, cover_path, caption)
                else:
                    pub_res = _instagrapi_publish_reel(video_path, cover_path, caption)

                published = True
                used_mode = pub_res.get("mode", b)
                media_id = pub_res.get("media_id", "")
                permalink = pub_res.get("permalink", "")
                print(f"[IG] MUVAFFAQIYATLI JOYLANDI ({used_mode}): {permalink or media_id}", flush=True)
                state["last_error"] = ""
                state.setdefault("stats", {"posts": 0, "dm_replies": 0, "comment_replies": 0})
                state["stats"]["posts"] = state["stats"].get("posts", 0) + 1
                break
            except Exception as e:
                err_msg = f"{b}: {e}"
                print(f"[IG] JOYLASH XATOSI ({b}): {e}", flush=True)
                log.error(f"Instagram joylash xatosi ({b}): {e}")
                errors.append(err_msg)
                state["last_error"] = err_msg

    instagram_video.record_post_in_history(topic_data, media_id=media_id, mode=used_mode)
    state["last_post_result"] = {
        "title": topic_data["title"],
        "format": topic_data["format"],
        "published": published,
        "mode": used_mode,
        "media_id": media_id,
        "permalink": permalink,
        "error": " | ".join(errors),
        "timestamp": _now_str(),
    }
    _save_state(state)

    return {
        "video_path": video_path,
        "cover_path": cover_path,
        "topic": topic_data,
        "duration": gen["duration"],
        "published": published,
        "mode": used_mode,
        "media_id": media_id,
        "permalink": permalink,
        "errors": errors,
        "configured": bool(backends),
    }


def poll_and_reply_instagram() -> Dict[str, Any]:
    """DM va kommentlarni tekshirib AI javob qaytarish."""
    backends = get_active_backends()
    if not backends:
        return {"configured": False, "dm_replies": 0, "comment_replies": 0, "alerts": [], "error": ""}

    state = _load_state()
    primary = backends[0]
    try:
        if primary == "graph":
            dm_r, c_r, alerts = _graph_poll_and_reply(state)
        else:
            dm_r, c_r, alerts = _instagrapi_poll_and_reply(state)

        stats = state.setdefault("stats", {"posts": 0, "dm_replies": 0, "comment_replies": 0})
        stats["dm_replies"] = stats.get("dm_replies", 0) + dm_r
        stats["comment_replies"] = stats.get("comment_replies", 0) + c_r
        if dm_r or c_r:
            state["last_error"] = ""
        _save_state(state)
        return {
            "configured": True,
            "mode": primary,
            "dm_replies": dm_r,
            "comment_replies": c_r,
            "alerts": alerts,
            "error": "",
        }
    except Exception as e:
        err = str(e)
        state["last_error"] = err
        _save_state(state)
        return {"configured": True, "mode": primary, "dm_replies": 0, "comment_replies": 0, "alerts": [], "error": err}


def get_status_report() -> str:
    """Instagram integratsiyasining joriy holati haqida chiroyli hisobot."""
    backends = get_active_backends()
    state = _load_state()
    stats = state.get("stats", {})
    last_post = state.get("last_post_result", {})
    history = instagram_video._load_history()
    post_time = os.getenv("IG_POST_TIME", "19:00")
    auto_dm = os.getenv("IG_AUTO_REPLY_DM", "true").lower() == "true"
    auto_cm = os.getenv("IG_AUTO_REPLY_COMMENTS", "true").lower() == "true"

    lines = ["📸 **INSTAGRAM BOSHQARUV HOLATI:**\n"]
    if backends:
        lines.append(f"🟢 Ulanish rejimi: `{', '.join(backends)}`")
    else:
        lines.append("🟡 Ulanish: Instagram kalitlari hali kiritilmagan (tayyor videolar hozircha Telegramga yuboriladi).")

    lines.append(f"⏰ Kunlik video vaqti: `{post_time}` (Toshkent vaqti)")
    lines.append(f"💬 DM avto-javob: {'🟢 Yoqilgan' if auto_dm else '🔴 Ochiq emas'} | Komment javob: {'🟢 Yoqilgan' if auto_cm else '🔴 Ochiq emas'}")
    lines.append(
        f"📊 Statistika: {stats.get('posts', 0)} ta post | "
        f"{stats.get('dm_replies', 0)} ta DM javob | "
        f"{stats.get('comment_replies', 0)} ta komment javob"
    )
    if last_post:
        st_icon = "✅" if last_post.get("published") else "🎬"
        lines.append(f"\n{st_icon} Oxirgi video: **{last_post.get('title', '-')}** ({last_post.get('timestamp', '')})")
        if last_post.get("permalink"):
            lines.append(f"🔗 Havola: {last_post['permalink']}")
        if last_post.get("error"):
            lines.append(f"⚠️ Oxirgi xabar: `{last_post['error'][:200]}`")
    else:
        if history.get("posts"):
            lines.append(f"\n📚 Yaratilgan videolar tarixi: {len(history['posts'])} ta")
        if state.get("last_error"):
            lines.append(f"\n⚠️ Oxirgi xatolik: `{state['last_error'][:250]}`")

    return "\n".join(lines)


async def send_video_report_to_telegram(tg_client, me, alisher_id: int, res: Dict[str, Any]):
    """Tayyorlangan/joylangan Reels videosi va hisobotini Alisherning Telegramiga yuborish."""
    notify_target = alisher_id if me.id != alisher_id else "me"
    topic_data = res["topic"]
    fmt_label = "Kod Viktorina (Quiz)" if topic_data["format"] == "quiz" else "Dasturlash Maslahati (Tip)"

    if res["published"]:
        header = "✅ **KUNLIK INSTAGRAM REELS JOYLANDI!**"
        status_line = f"📡 **Usul:** `{res['mode']}`"
        if res.get("permalink"):
            status_line += f"\n🔗 **Havola:** {res['permalink']}"
        elif res.get("media_id"):
            status_line += f"\n🆔 **Media ID:** `{res['media_id']}`"
    elif res.get("errors"):
        header = "⚠️ **VIDEO TAYYOR, LEKIN INSTAGRAMGA JOYLASHDA XATO!**"
        status_line = "❌ **Sabab:** `" + " | ".join(res["errors"])[:300] + "`"
    else:
        header = "🎬 **KUNLIK DASTURLASH REELS TAYYOR!**"
        status_line = (
            "ℹ️ *Instagram login/token `.env` (Render) da hali sozlanmaganligi uchun "
            "videoni hozircha Telegramingizga yubordim.*"
        )

    msg = (
        f"{header}\n\n"
        f"📌 **Mavzu:** {topic_data['title']}\n"
        f"🎯 **Format:** {fmt_label} (`{topic_data['language']}`)\n"
        f"⏱️ **Davomiyligi:** {res['duration']:.1f} soniya\n"
        f"{status_line}\n\n"
        f"📝 **Instagram Caption:**\n{topic_data['caption']}"
    )

    try:
        video_path = Path(res["video_path"])
        if video_path.exists():
            await tg_client.send_file(
                notify_target,
                str(video_path),
                caption=msg[:1024],
                supports_streaming=True,
            )
            if len(msg) > 1024:
                await tg_client.send_message(notify_target, msg)
        else:
            await tg_client.send_message(notify_target, msg)
    except Exception as e:
        log.error(f"Telegramga video yuborishda xato: {e}")
        try:
            await tg_client.send_message(notify_target, msg)
        except Exception:
            pass


async def run_instagram_monitor_loop(tg_client, me, alisher_id: int):
    """
    24/7 fonda Instagram DM va kommentlarni kuzatib AI javob beruvchi sikl.
    """
    global _last_alert_time
    await asyncio.sleep(20)
    backends = get_active_backends()
    print(f"📸 [INSTAGRAM MONITOR] Ishga tushdi. Faol rejimlar: {backends or 'yoq'}", flush=True)
    log.info("📸 [INSTAGRAM MONITOR] DM va komment kuzatuv xizmati ishga tushdi.")

    while True:
        poll_sec = 300
        try:
            poll_sec = max(60, int(os.getenv("IG_REPLY_POLL_SECONDS", "300")))
        except Exception:
            poll_sec = 300

        try:
            if get_active_backends():
                loop = asyncio.get_event_loop()
                res = await loop.run_in_executor(None, poll_and_reply_instagram)
                if res.get("error"):
                    print(f"[IG MONITOR] Xatolik: {res['error'][:200]}", flush=True)
                else:
                    print(
                        f"[IG MONITOR] Tekshirildi ({res.get('mode')}): DM={res.get('dm_replies', 0)}, komment={res.get('comment_replies', 0)}",
                        flush=True,
                    )
                notify_target = alisher_id if me.id != alisher_id else "me"

                for alert in res.get("alerts", []):
                    try:
                        await tg_client.send_message(
                            notify_target,
                            f"🔔 **INSTAGRAM MUHIM XABAR:**\n{alert}",
                        )
                    except Exception:
                        pass

                err = res.get("error", "")
                if err and any(k in err.lower() for k in ("challenge", "checkpoint", "login", "usdid", "190")):
                    if time.time() - _last_alert_time > 6 * 3600:
                        _last_alert_time = time.time()
                        try:
                            await tg_client.send_message(
                                notify_target,
                                f"⚠️ **Instagram ulanishida muammo:**\n`{err[:320]}`\n\n"
                                f"Sessiyani yangilash uchun `IG_SESSIONID` kiriting yoki `python instagram_login.py` dan foydalaning.",
                            )
                        except Exception:
                            pass
                    # Auth xatosida Instagramga qayta-qayta urinmaslik uchun kutish
                    await asyncio.sleep(3600)
                    continue
        except Exception as e:
            log.warning(f"[Instagram monitor loop xatosi]: {e}")

        await asyncio.sleep(poll_sec)
