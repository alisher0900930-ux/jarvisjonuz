"""
JARVIS — Avtomatlashtirilgan Vazifalar Jadvali (Scheduler)
1. Har kuni soat 07:50 da @sheeridverifier_bot ga /checkin yuborish.
2. Har kuni soat 08:00, 16:00 va 18:17 da Alisherga suhbatlar hisobotini yuborish.
3. Serverda (Render / VPS) qayta ishga tushsa ham barcha vazifalarni jarvis_tasks.json da eslab qolish.
"""

import os
import sys
import json
import time
import asyncio
import datetime
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Toshkent vaqt mintaqasi (UTC+5)
TZ_TASHKENT = datetime.timezone(datetime.timedelta(hours=5))

TASKS_FILE = Path(__file__).parent / "jarvis_tasks.json"
MEMORY_FILE = Path(__file__).parent / "jarvis_memory.json"

DEFAULT_TASKS = [
    {
        "id": "sheerid_checkin_0750",
        "title": "@sheeridverifier_bot kunlik /checkin",
        "type": "checkin",
        "time": "07:50",
        "target": "@sheeridverifier_bot",
        "message": "/checkin",
        "enabled": True,
        "last_run_date": "",
        "last_run_time": ""
    },
    {
        "id": "chat_report_0800",
        "title": "Ertalabki suhbatlar hisoboti",
        "type": "chat_report",
        "time": "08:00",
        "enabled": True,
        "last_run_date": "",
        "last_run_time": ""
    },
    {
        "id": "chat_report_1600",
        "title": "Kunduzgi suhbatlar hisoboti",
        "type": "chat_report",
        "time": "16:00",
        "enabled": True,
        "last_run_date": "",
        "last_run_time": ""
    },
    {
        "id": "chat_report_1817",
        "title": "Kechki suhbatlar hisoboti",
        "type": "chat_report",
        "time": "18:17",
        "enabled": True,
        "last_run_date": "",
        "last_run_time": ""
    },
    {
        "id": "instagram_daily_video_1900",
        "title": "Kunlik dasturlash Instagram Reels videosi",
        "type": "instagram_daily_video",
        "time": os.getenv("IG_POST_TIME", "19:00").strip() or "19:00",
        "enabled": True,
        "last_run_date": "",
        "last_run_time": ""
    }
]


def get_tashkent_now() -> datetime.datetime:
    """Toshkent vaqti bo'yicha hozirgi vaqtni olish (Server qayerda bo'lishidan qat'iy nazar)"""
    return datetime.datetime.now(TZ_TASHKENT)


def load_tasks_data() -> dict:
    """Vazifalar faylidan ma'lumotlarni o'qish (yo'q bo'lsa defaultlarni yaratish)"""
    ig_env_time = os.getenv("IG_POST_TIME", "").strip()
    if TASKS_FILE.exists():
        try:
            with open(TASKS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "tasks" in data and isinstance(data["tasks"], list):
                    # Default vazifalar tushib qolmaganini tekshirib birlashtirish
                    existing_ids = {t["id"] for t in data["tasks"]}
                    for dt in DEFAULT_TASKS:
                        if dt["id"] not in existing_ids:
                            data["tasks"].append(dict(dt))
                    if ig_env_time:
                        for t in data["tasks"]:
                            if t.get("id") == "instagram_daily_video_1900":
                                t["time"] = ig_env_time
                    return data
        except Exception as e:
            print(f"[Scheduler load xatosi]: {e}")

    # Agar fayl bo'lmasa yoki buzilgan bo'lsa
    initial_data = {
        "tasks": [dict(dt) for dt in DEFAULT_TASKS],
        "last_report_timestamp": time.time() - 3600  # oxirgi 1 soatdan boshlab
    }
    save_tasks_data(initial_data)
    return initial_data


def save_tasks_data(data: dict):
    """Vazifalar fayliga xavfsiz yozish"""
    try:
        with open(TASKS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Scheduler save xatosi]: {e}")


def add_custom_task(task_type: str, time_str: str, target: str = "", message: str = "", title: str = "") -> str:
    """Yangi vazifani ro'yxatga qo'shish va eslab qolish"""
    data = load_tasks_data()
    task_id = f"custom_{int(time.time())}"
    new_task = {
        "id": task_id,
        "title": title or f"{time_str} da {task_type}",
        "type": task_type,
        "time": time_str.strip(),
        "target": target.strip(),
        "message": message.strip(),
        "enabled": True,
        "last_run_date": "",
        "last_run_time": ""
    }
    data["tasks"].append(new_task)
    save_tasks_data(data)
    return f"Vazifa muvaffaqiyatli saqlandi va rejalashtirildi: {new_task['title']} (Soat {time_str})"


def list_all_tasks() -> str:
    """Barcha rejalashtirilgan vazifalar ro'yxatini matn ko'rinishida berish"""
    data = load_tasks_data()
    tasks = data.get("tasks", [])
    if not tasks:
        return "Hozircha hech qanday rejalashtirilgan vazifa yo'q."

    lines = ["📅 **REJALASHTIRILGAN KUNLIK VAZIFALAR:**\n"]
    for i, t in enumerate(tasks, 1):
        status = "🟢 Faol" if t.get("enabled", True) else "🔴 O'chirilgan"
        last = t.get("last_run_time") or "hali bajarilmadi"
        lines.append(f"{i}. **{t.get('title')}**")
        lines.append(f"   ⏰ Vaqt: `{t.get('time')}` (Toshkent vaqti) | Holat: {status}")
        lines.append(f"   🕒 Oxirgi bajarildi: {last}\n")
    return "\n".join(lines)


async def execute_checkin(client, me, task: dict, alisher_id: int):
    """@sheeridverifier_bot ga /checkin yuborish va Alisherga hisobot berish"""
    target = task.get("target", "@sheeridverifier_bot")
    message = task.get("message", "/checkin")
    print(f"🤖 [{target}] ga avto-xabar yuborilmoqda: {message}")

    try:
        await client.send_message(target, message)
        now_str = get_tashkent_now().strftime("%Y-%m-%d %H:%M:%S")

        notify_target = alisher_id if me.id != alisher_id else "me"
        await client.send_message(
            notify_target,
            f"⚡ **KUNLIK AVTO-CHECKIN BAJARILDI!**\n\n"
            f"🤖 **Bot:** {target}\n"
            f"📩 **Yuborilgan buyruq:** `{message}`\n"
            f"🕒 **Vaqt:** {now_str} (Toshkent vaqti)\n"
            f"💡 *Javob kelishi bilan sizga avtomatik yetkazaman.*"
        )
        print(f"✅ [{target}] ga {message} muvaffaqiyatli yetkazildi.")
    except Exception as e:
        print(f"❌ [Checkin yuborishda xatolik]: {e}")
        try:
            notify_target = alisher_id if me.id != alisher_id else "me"
            await client.send_message(
                notify_target,
                f"⚠️ **AVTO-CHECKIN XATOLIK BERDI!**\n"
                f"Bot: {target}\nXato: {e}"
            )
        except Exception:
            pass


async def generate_and_send_chat_report(client, me, time_label: str, alisher_id: int):
    """Boshqalar bilan bo'lgan suhbatlar hisobotini tuzish va Alisherga jo'natish"""
    print(f"📊 [Hisobot] Soat {time_label} uchun suhbatlar tahlili boshlandi...")
    now_dt = get_tashkent_now()
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    # 1. jarvis_memory.json dan suhbatlarni o'qish
    conversations = {}
    if MEMORY_FILE.exists():
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                mem_data = json.load(f)
                conversations = mem_data.get("conversations", {})
        except Exception as e:
            print(f"[Memory o'qish xatosi]: {e}")

    # Oxirgi 12 soat ichidagi yoki oxirgi davrdagi xabarlarni saralash
    cutoff_time = time.time() - (12 * 3600)
    recent_dialogs = []

    for uid, cdata in conversations.items():
        s_name = cdata.get("sender_name", "Noma'lum")
        messages = cdata.get("messages", [])
        
        # Oxirgi cutoff_time dan keyingi xabarlarni filtrlash
        relevant_msgs = [m for m in messages if m.get("timestamp", 0) >= cutoff_time]
        if relevant_msgs:
            dialog_text = []
            for m in relevant_msgs[-10:]:  # har bir kishidan oxirgi 10 ta xabar
                r_name = s_name if m.get("role") == "user" else "JARVIS"
                dialog_text.append(f"{r_name}: {m.get('text', '')}")
            
            recent_dialogs.append({
                "name": s_name,
                "user_id": uid,
                "count": len(relevant_msgs),
                "dialog": "\n".join(dialog_text)
            })

    notify_target = alisher_id if me.id != alisher_id else "me"

    # Agar hech kim bilan gaplashilmagan bo'lsa
    if not recent_dialogs:
        report_msg = (
            f"📊 **KUNLIK SUHBATLAR HISOBOTI (Soat {time_label})**\n\n"
            f"🕒 Vaqt: {now_str}\n"
            f"ℹ️ Oxirgi vaqt oralig'ida boshqalar bilan yangi suhbatlar qayd etilmadi, janob.\n"
            f"Tizim to'liq barqaror ishlamoqda. 🟢"
        )
        try:
            await client.send_message(notify_target, report_msg)
        except Exception as e:
            print(f"[Bo'sh hisobot yuborishda xato]: {e}")
        return

    # 2. Agar suhbatlar bo'lsa — Gemini orqali aniq va chiroyli tahlil xulosa tuzish
    prompt = f"""Quyida Telegramda Alisher yo'qligida boshqa odamlarning JARVIS yordamchisi bilan qilgan suhbatlari berilgan.
Vaqt: {now_str} (Hisobot vaqti: {time_label}).

Suhbatlar:
"""
    for d in recent_dialogs:
        prompt += f"\n--- {d['name']} bilan suhbat ---\n{d['dialog']}\n"

    prompt += """
Vazifang:
Ushbu suhbatlarni tahlil qilib, Alisher uchun o'ta ixcham, tushunarli va professional KUNLIK HISOBOT tayyorlab ber (O'zbek tilida).
Formati quyidagicha bo'lsin:
📊 **KUNLIK SUHBATLAR HISOBOTI (Soat {time_label})**
🕒 Vaqt: {now_str}
👥 Jami suhbatlashganlar: [soni] kishi

Har bir inson bo'yicha qisqacha:
👤 **[Ismi]**:
• Mavzu: [Nima haqida gaplashildi?]
• So'ralgan narsa: [Alisherni so'radimi yoki biror narsa talab qildimi?]
• JARVIS javobi: [Nima deb javob berildi?]

💡 **Umumiy xulosa:**
[Alisher shaxsan o'zi javob berishi yoki e'tibor qaratishi kerak bo'lgan biror muhim masala bormi yoki yo'q?]

Faqat tayyor hisobot matnini ber, ortiqcha izohsiz.
"""

    summary_text = ""
    try:
        import brain
        brain_instance = brain.get_brain()
        loop = asyncio.get_event_loop()

        def _call_gemini():
            last_err = None
            clients_list = getattr(brain_instance, "clients", None) or [brain_instance.client]
            for cl_i in clients_list:
                for m_name in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
                    try:
                        resp = cl_i.models.generate_content(model=m_name, contents=prompt)
                        txt = (resp.text or "").strip()
                        if txt:
                            return txt
                    except Exception as ge_inner:
                        last_err = ge_inner
                        continue
            raise last_err or RuntimeError("Gemini javob bermadi")

        summary_text = await asyncio.get_running_loop().run_in_executor(None, _call_gemini)
    except Exception as ge:
        print(f"[Gemini hisobot generatsiyasida xato]: {ge}")
        # Zaxira oddiy matn
        summary_text = f"📊 **KUNLIK SUHBATLAR HISOBOTI (Soat {time_label})**\n🕒 Vaqt: {now_str}\n\n"
        for d in recent_dialogs:
            summary_text += f"👤 **{d['name']}** ({d['count']} ta xabar)\n"

    try:
        await client.send_message(notify_target, summary_text)
        print(f"✅ Soat {time_label} suhbatlar hisoboti Alisherga muvaffaqiyatli jo'natildi!")
    except Exception as se:
        print(f"[Hisobotni Telegramga yuborishda xato]: {se}")


def update_instagram_schedule(time_str: str = "19:00", enabled: bool = True) -> str:
    """Kunlik Instagram video joylash vaqti va holatini yangilash."""
    data = load_tasks_data()
    found = False
    for t in data.get("tasks", []):
        if t.get("id") == "instagram_daily_video_1900" or t.get("type") == "instagram_daily_video":
            t["time"] = time_str.strip()
            t["enabled"] = bool(enabled)
            found = True
            break
    if not found:
        data.setdefault("tasks", []).append({
            "id": "instagram_daily_video_1900",
            "title": "Kunlik dasturlash Instagram Reels videosi",
            "type": "instagram_daily_video",
            "time": time_str.strip(),
            "enabled": bool(enabled),
            "last_run_date": "",
            "last_run_time": "",
        })
    save_tasks_data(data)
    st = "faol" if enabled else "o'chirilgan"
    return f"Instagram kunlik video jadvali yangilandi: har kuni soat `{time_str}` (Toshkent vaqti), holat: {st}."


async def execute_instagram_daily_video(
    client,
    me,
    alisher_id: int,
    topic: str = "",
    video_format: str = "auto",
):
    """Kunlik dasturlash Reels videosini yaratish, Instagramga joylash va Telegramga hisobot yuborish."""
    import instagram_service

    print("🎬 [INSTAGRAM SCHEDULER] Kunlik dasturlash Reels videosi tayyorlanmoqda...")
    try:
        loop = asyncio.get_event_loop()
        res = await loop.run_in_executor(
            None,
            lambda: instagram_service.create_and_publish_daily_video(
                topic=topic,
                video_format=video_format,
                publish=True,
            ),
        )
        await instagram_service.send_video_report_to_telegram(client, me, alisher_id, res)
        print("✅ [INSTAGRAM SCHEDULER] Kunlik video jarayoni yakunlandi.")
        return res
    except Exception as e:
        print(f"❌ [INSTAGRAM SCHEDULER XATOSI]: {e}")
        try:
            notify_target = alisher_id if me.id != alisher_id else "me"
            await client.send_message(
                notify_target,
                f"⚠️ **KUNLIK INSTAGRAM VIDEO XATOLIK BERDI!**\nXato: `{e}`",
            )
        except Exception:
            pass
        return None


_ig_retry_state = {
    "date": "",
    "attempts": 0,
    "next_retry_ts": 0.0,
    "running": False,
}
_bg_job_tasks = set()


def _parse_hhmm(time_str: str):
    """'HH:MM' (yoki 'HH.MM') vaqt satrini kun boshidan o'tgan daqiqalarga (0..1439) aylantirish."""
    try:
        normalized = (time_str or "").strip().replace(".", ":")
        parts = normalized.split(":")
        if len(parts) != 2:
            return None
        hh, mm = int(parts[0]), int(parts[1])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return hh * 60 + mm
    except Exception:
        pass
    return None


def _mark_task_run(task_id: str, today_str: str, now_dt: datetime.datetime):
    """Yangi ma'lumotlar bilan vazifaning bajarilgan sanasini saqlash."""
    data = load_tasks_data()
    for t in data.get("tasks", []):
        if t.get("id") == task_id:
            t["last_run_date"] = today_str
            t["last_run_time"] = now_dt.strftime("%Y-%m-%d %H:%M:%S")
            break
    save_tasks_data(data)


async def _run_instagram_scheduled_job(client, me, alisher_id: int, task_id: str, today_str: str):
    """
    Kunlik Instagram video vazifasini alohida fon taskida bajarish:
    - Render restartdan keyin dublikat post bo'lmasligi uchun avval Instagramni tekshiradi.
    - Agar yuklash vaqtincha xato bersa, 15 daqiqadan keyin qayta urinadi (kuniga max 3 marta).
    """
    global _ig_retry_state
    _ig_retry_state["running"] = True
    try:
        import instagram_service
        loop = asyncio.get_event_loop()

        already_posted, post_info = await loop.run_in_executor(
            None,
            lambda: instagram_service.has_posted_today_on_instagram(today_str),
        )
        if already_posted:
            now_dt = get_tashkent_now()
            _mark_task_run(task_id, today_str, now_dt)
            _ig_retry_state["attempts"] = 0
            _ig_retry_state["next_retry_ts"] = 0.0
            link = (post_info or {}).get("permalink") or (post_info or {}).get("id") or ""
            print(
                f"⏭️ [INSTAGRAM SCHEDULER] Bugun ({today_str}) Instagramga video allaqachon joylangan ({link}) — o'tkazib yuborildi.",
                flush=True,
            )
            return

        now_dt = get_tashkent_now()
        res = await execute_instagram_daily_video(client, me, alisher_id)

        if res and (res.get("published") or not res.get("configured")):
            _mark_task_run(task_id, today_str, now_dt)
            _ig_retry_state["attempts"] = 0
            _ig_retry_state["next_retry_ts"] = 0.0
        else:
            _ig_retry_state["attempts"] = _ig_retry_state.get("attempts", 0) + 1
            if _ig_retry_state["attempts"] < 3:
                _ig_retry_state["next_retry_ts"] = time.time() + 15 * 60
                print(
                    f"🔁 [INSTAGRAM SCHEDULER] Urinish #{_ig_retry_state['attempts']} muvaffaqiyatsiz — 15 daqiqadan keyin qayta uriniladi.",
                    flush=True,
                )
            else:
                _mark_task_run(task_id, today_str, now_dt)
                print(
                    f"⚠️ [INSTAGRAM SCHEDULER] Bugun ({today_str}) 3 ta urinish muvaffaqiyatsiz tugadi — ertaga davom etadi.",
                    flush=True,
                )
    except Exception as e:
        print(f"❌ [INSTAGRAM SCHEDULER JOB XATOSI]: {e}", flush=True)
        _ig_retry_state["attempts"] = _ig_retry_state.get("attempts", 0) + 1
        if _ig_retry_state["attempts"] < 3:
            _ig_retry_state["next_retry_ts"] = time.time() + 15 * 60
    finally:
        _ig_retry_state["running"] = False


async def run_scheduler_loop(client, me, alisher_id: int):
    """
    Doimiy fonda ishlovchi 24/7 scheduler tsikli.
    Har 25 soniyada Toshkent vaqtini tekshiradi.
    Render uxlab/qayta ishga tushib aniq daqiqani o'tkazib yuborsa, catch-up oynasida bajaradi.
    """
    print("⏰ [SCHEDULER] 24/7 Avtomatlashtirilgan vazifalar tizimi ishga tushdi (Toshkent UTC+5).", flush=True)
    try:
        boot_tasks = load_tasks_data().get("tasks", [])
        boot_list = ", ".join(
            f"{t.get('time')} ({t.get('type')})" for t in boot_tasks if t.get("enabled", True)
        )
        print(
            f"⏰ [SCHEDULER] Hozir: {get_tashkent_now().strftime('%Y-%m-%d %H:%M:%S')} | Faol: {boot_list or 'yoq'}",
            flush=True,
        )
    except Exception:
        pass
    await asyncio.sleep(10)  # Telegram ulanishi to'liq barqarorlashishini kutish

    try:
        ig_catchup_min = max(30, int(os.getenv("IG_CATCHUP_MINUTES", "300")))
    except Exception:
        ig_catchup_min = 300
    last_heartbeat_ts = time.time()

    while True:
        try:
            now_dt = get_tashkent_now()
            today_str = now_dt.strftime("%Y-%m-%d")
            current_hm = now_dt.strftime("%H:%M")
            now_minutes = now_dt.hour * 60 + now_dt.minute

            if time.time() - last_heartbeat_ts >= 1800:
                last_heartbeat_ts = time.time()
                print(f"⏰ [SCHEDULER] Tirik | Toshkent vaqti: {now_dt.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)

            if _ig_retry_state["date"] != today_str:
                _ig_retry_state["date"] = today_str
                _ig_retry_state["attempts"] = 0
                _ig_retry_state["next_retry_ts"] = 0.0

            data = load_tasks_data()
            tasks = data.get("tasks", [])

            for task in tasks:
                if not task.get("enabled", True):
                    continue

                task_id = task.get("id", "")
                task_time = task.get("time", "").strip()
                last_run_date = task.get("last_run_date", "")
                t_type = task.get("type")

                if last_run_date == today_str:
                    continue

                task_minutes = _parse_hhmm(task_time)
                if task_minutes is None:
                    continue

                diff_min = now_minutes - task_minutes
                if diff_min < 0:
                    continue

                if t_type == "instagram_daily_video":
                    # Server uxlab/restart bo'lib 19:00 dan o'tib ketsa ham kechiktirib joylaydi
                    if diff_min > ig_catchup_min:
                        continue
                    if _ig_retry_state["running"] or time.time() < _ig_retry_state["next_retry_ts"]:
                        continue
                    _ig_retry_state["running"] = True
                    print(
                        f"⚡ [SCHEDULER] Instagram video vaqti ({task_time}, hozir {current_hm}): ishga tushirilmoqda...",
                        flush=True,
                    )
                    job = asyncio.create_task(
                        _run_instagram_scheduled_job(client, me, alisher_id, task_id, today_str)
                    )
                    _bg_job_tasks.add(job)
                    job.add_done_callback(_bg_job_tasks.discard)
                    continue

                # Boshqa vazifalar uchun 15 daqiqalik catch-up oynasi
                if diff_min > 15:
                    continue

                print(f"⚡ [SCHEDULER] Vazifa vaqti keldi ({task_time}, hozir {current_hm}): {task.get('title')}", flush=True)
                _mark_task_run(task_id, today_str, now_dt)

                if t_type == "checkin":
                    await execute_checkin(client, me, task, alisher_id)
                elif t_type == "chat_report":
                    await generate_and_send_chat_report(client, me, task_time, alisher_id)
                elif t_type == "custom_message":
                    target = task.get("target")
                    msg = task.get("message")
                    if target and msg:
                        try:
                            await client.send_message(target, msg)
                        except Exception as c_err:
                            print(f"[Custom task send error]: {c_err}", flush=True)

        except Exception as loop_e:
            print(f"[Scheduler loop xatosi]: {loop_e}", flush=True)

        # Har 25 soniyada qayta tekshirish
        await asyncio.sleep(25)
