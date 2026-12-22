"""
JARVIS Xotira Tizimi — JSON Fayl Bazasi
Hech qanday tashqi xizmat kerak emas. Barcha ma'lumotlar jarvis_memory.json faylida saqlanadi.
Server qayta ishga tushsa ham xotira saqlanib qoladi.
"""

import os
import json
import time
import threading
from pathlib import Path

DATA_FILE = Path(__file__).parent / "jarvis_memory.json"

_lock = threading.Lock()

# ─── Xotirani yuklash / saqlash ───
def _load() -> dict:
    """JSON fayldan barcha ma'lumotlarni o'qish"""
    if DATA_FILE.exists():
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "conversations": {},
        "commands": [],
        "birthdays": {},
        "settings": {
            "excluded_phones": ["998979551278", "979551278"],
            "excluded_names": ["ayam", "onam", "oyim", "mama", "mami", "ona"]
        }
    }


def _save(data: dict):
    """Barcha ma'lumotlarni JSON faylga yozish"""
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Xotira saqlash xatosi]: {e}")


# ─── Suhbat xotiralari ───
def save_message(sender_id: int, sender_name: str, role: str, text: str):
    """Suhbatdosh xabarini faylga yozish"""
    with _lock:
        data = _load()
        key = str(sender_id)
        if key not in data["conversations"]:
            data["conversations"][key] = {
                "sender_name": sender_name,
                "messages": []
            }
        data["conversations"][key]["sender_name"] = sender_name
        data["conversations"][key]["messages"].append({
            "role": role,
            "text": text,
            "timestamp": time.time(),
            "time_str": time.strftime("%Y-%m-%d %H:%M:%S")
        })
        # Oxirgi 100 ta xabarni saqlash (fayl kattalashib ketmasligi uchun)
        data["conversations"][key]["messages"] = data["conversations"][key]["messages"][-100:]
        _save(data)


def get_recent_history(sender_id: int, limit: int = 10) -> list:
    """Foydalanuvchining oxirgi suhbat tarixini olish"""
    data = _load()
    key = str(sender_id)
    if key in data["conversations"]:
        return data["conversations"][key]["messages"][-limit:]
    return []


# ─── Buyruqlar jurnali ───
def log_command(user_id: int, command: str, result: str):
    """Alisher tomonidan berilgan buyruqlar tarixini saqlash"""
    with _lock:
        data = _load()
        data["commands"].append({
            "user_id": user_id,
            "command": command,
            "result": result[:500],
            "timestamp": time.time(),
            "time_str": time.strftime("%Y-%m-%d %H:%M:%S")
        })
        # Oxirgi 200 ta buyruqni saqlash
        data["commands"] = data["commands"][-200:]
        _save(data)


# ─── Ayam filtri ───
def get_excluded_filters():
    """Himoyalangan kontaktlar ro'yxatini olish"""
    data = _load()
    s = data.get("settings", {})
    return s.get("excluded_phones", []), s.get("excluded_names", [])


# ─── Tug'ilgan sanalar ───
def save_birthday(sender_id: int, sender_name: str, day: int, month: int, year: int):
    """Suhbatdoshning tug'ilgan sanasini saqlash"""
    with _lock:
        data = _load()
        data["birthdays"][str(sender_id)] = {
            "sender_name": sender_name,
            "day": day,
            "month": month,
            "year": year,
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        _save(data)


def get_birthday(sender_id: int) -> dict | None:
    """Suhbatdoshning tug'ilgan sanasini olish"""
    data = _load()
    entry = data["birthdays"].get(str(sender_id))
    if entry:
        return {"day": entry["day"], "month": entry["month"], "year": entry["year"]}
    return None


def calculate_age(day: int, month: int, year: int) -> int:
    """Tug'ilgan sanadan hozirgi yoshni hisoblash"""
    import datetime
    today = datetime.date.today()
    age = today.year - year
    if (today.month, today.day) < (month, day):
        age -= 1
    return max(age, 0)
