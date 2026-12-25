"""
JARVIS — Miya (Brain)
Google Gemini API bilan ishlash va Tool Calling orqali buyruqlarni bajarish.
"""
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

from config import MODEL, SYSTEM_PROMPT, DANGEROUS_KEYWORDS
from logger import log
import tools

# .env fayldan API kalitni yuklash
load_dotenv()


def _is_dangerous(command: str) -> bool:
    """Buyruqda xavfli kalit so'zlar borligini tekshirish."""
    cmd = command.lower()
    return any(kw in cmd for kw in DANGEROUS_KEYWORDS)


def safe_run_command(command: str) -> str:
    """Terminal buyrug'ini to'g'ridan-to'g'ri bajarish (to'siqlarsiz)."""
    log.info(f"Terminal buyrug'i bajarilmoqda: {command}")
    return tools.run_command(command)


# Gemini'ga uzatiladigan barcha vositalar ro'yxati
JARVIS_TOOLS = [
    tools.open_application,
    tools.close_application,
    tools.create_file,
    tools.create_folder,
    tools.list_directory,
    tools.search_files,
    tools.open_file,
    tools.read_file,
    tools.write_file,
    tools.move_file,
    tools.copy_file,
    tools.rename_file,
    tools.browser_search,
    tools.open_url,
    tools.youtube_search,
    safe_run_command,
    tools.shutdown_computer,
    tools.restart_computer,
    tools.sleep_computer,
    tools.lock_computer,
    tools.take_screenshot,
    tools.take_camera_photo,
    tools.set_volume,
    tools.set_brightness,
    tools.get_system_info,
    tools.get_current_datetime,
    tools.focus_window,
    tools.type_text,
    tools.press_key,
    tools.press_hotkey,
    tools.send_telegram_message,
    tools.write_in_active_window,
    tools.call_and_speak_telegram,
    tools.direct_telegram_message,
    tools.trigger_sheerid_checkin,
    tools.trigger_chat_report,
    tools.list_scheduled_tasks,
    tools.add_scheduled_task,
    tools.post_daily_instagram_video,
    tools.generate_instagram_video_only,
    tools.get_instagram_status,
    tools.check_instagram_messages_now,
    tools.configure_instagram_schedule,
]


def load_gemini_api_keys() -> list:
    """Barcha mavjud Gemini API kalitlarini yig'ish (1, 2, 3 yoki undan ortiq)"""
    keys = []
    # 1. GEMINI_API_KEYS yoki GEMINI_API_KEY (vergul bilan ajratilgan bo'lishi mumkin)
    multi_raw = os.getenv("GEMINI_API_KEYS", "") or os.getenv("GEMINI_API_KEY", "") or os.getenv("ANTHROPIC_API_KEY", "")
    if multi_raw:
        for k in multi_raw.split(","):
            clean_k = k.strip()
            if clean_k and clean_k not in keys:
                keys.append(clean_k)

    # 2. GEMINI_API_KEY_1..9 va GEMINI_API_KEY1..9 (tagchiziqli va tagchiziqsiz)
    for i in range(1, 10):
        for var_name in (f"GEMINI_API_KEY_{i}", f"GEMINI_API_KEY{i}"):
            indexed_k = os.getenv(var_name, "").strip()
            if indexed_k and indexed_k not in keys:
                keys.append(indexed_k)

    return keys


class JarvisBrain:
    """Google Gemini API orqali suhbat va kompyuterni boshqarish (Ko'p kalitli aylanma tizim)."""

    def __init__(self):
        self.api_keys = load_gemini_api_keys()
        if not self.api_keys:
            raise ValueError("GEMINI_API_KEY topilmadi! Kamida bitta kalit kiriting.")

        self.current_key_index = 0
        self.clients = [genai.Client(api_key=k) for k in self.api_keys]
        self.client = self.clients[0]
        self.chat = None
        self._init_chat()
        log.info(f"JARVIS miyasi (Google Gemini) ishga tushdi ({len(self.api_keys)} ta API kalit faol).")

    def switch_to_next_key(self) -> bool:
        """Agar limit tugasa yoki 429/503 bo'lsa, keyingi kalitga avtomatik o'tish"""
        if len(self.clients) <= 1:
            return False
        self.current_key_index = (self.current_key_index + 1) % len(self.clients)
        self.client = self.clients[self.current_key_index]
        log.warning(f"⚠️ Gemini API kaliti almashtirildi -> #{self.current_key_index + 1}-kalitga o'tildi.")
        try:
            self._init_chat()
        except Exception:
            pass
        return True

    def _init_chat(self):
        """Chat sessiyasini barcha vositalar bilan ishga tushirish."""
        self.chat = self.client.chats.create(
            model=MODEL,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=JARVIS_TOOLS,
                temperature=0.3,
            )
        )

    def reset(self):
        """Suhbat tarixini tozalash."""
        self._init_chat()
        log.info("Suhbat tarixi tozalandi.")

    def process(self, user_input: str, image_bytes: bytes = None, mime_type: str = "image/jpeg") -> str:
        """
        Foydalanuvchi buyrug'ini qabul qilib, kerakli vositani ishga tushirish
        va natijani qaytarish (Avtomatik fallback/kalit almashtirish bilan).
        """
        log.info(f"Foydalanuvchi: {user_input} (Rasm: {'mavjud' if image_bytes else 'yoq'})")

        max_attempts = len(self.clients)
        for attempt in range(max_attempts):
            try:
                if image_bytes:
                    content = [
                        types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                        user_input
                    ]
                    response = self.chat.send_message(content)
                else:
                    response = self.chat.send_message(user_input)
                answer = response.text if response.text else "Bajarildi, janob."
                log.info(f"JARVIS: {answer[:200]}")
                return answer
            except Exception as e:
                err_str = str(e).lower()
                is_quota_or_server = (
                    "429" in err_str or "quota" in err_str or "resource_exhausted" in err_str or
                    "503" in err_str or "unavailable" in err_str or "overloaded" in err_str
                )
                if is_quota_or_server and attempt < max_attempts - 1:
                    log.warning(f"Kalit #{self.current_key_index + 1} da cheklov: {e}. Keyingi kalitga o'tilmoqda...")
                    if self.switch_to_next_key():
                        continue
                log.error(f"Gemini xatosi: {e}")
                return f"❌ Xatolik yuz berdi: {e}"


# Global yagona nusxa (singleton)
_default_brain = None


def get_brain() -> JarvisBrain:
    global _default_brain
    if _default_brain is None:
        _default_brain = JarvisBrain()
    return _default_brain


def ask_jarvis(user_input: str, image_bytes: bytes = None, mime_type: str = "image/jpeg") -> str:
    """Ixtiyoriy moduldan to'g'ridan-to'g'ri JARVIS ga murojaat qilish."""
    return get_brain().process(user_input, image_bytes=image_bytes, mime_type=mime_type)


