"""
JARVIS — Kunlik Dasturlash Reels Video Generatori (9:16, 1080x1920 MP4)
Formatlar:
  1. "tip"  — Dasturlash maslahati (Animatsiyali IDE kod + terminal natija + ovoz + subtitr)
  2. "quiz" — "Bu kod nima chiqaradi?" viktorinasi (5 soniyalik taymer + javob + tushuntirish)

Render Free Tier (512 MB RAM) va Windows uchun optimallashtirilgan:
- Kadrlar xotirada yig'ilmaydi, to'g'ridan-to'g'ri ffmpeg stdin oqimiga uzatiladi.
- ffmpeg imageio-ffmpeg orqali avtomatik topiladi (alohida o'rnatish shart emas).
- edge-tts ishlamasa, Gemini TTS va musiqali ovozsiz rejimga avtomatik o'tadi.
"""

import ast
import asyncio
import datetime
import gc
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pygments import lex
from pygments.lexers import get_lexer_by_name, TextLexer
from pygments.token import Token

from config import MODEL
from logger import log

BASE_DIR = Path(__file__).parent
VIDEOS_DIR = BASE_DIR / "generated_videos"
HISTORY_FILE = BASE_DIR / "instagram_history.json"
LATEST_VIDEO_PATH = VIDEOS_DIR / "latest_reel.mp4"
LATEST_COVER_PATH = VIDEOS_DIR / "latest_cover.jpg"
LATEST_META_PATH = VIDEOS_DIR / "latest_meta.json"

WIDTH = 1080
HEIGHT = 1920
FPS = 24
SAMPLE_RATE = 44100

TZ_TASHKENT = datetime.timezone(datetime.timedelta(hours=5))

# ─── Mavzu toifalari (xilma-xillik uchun) ───
TOPIC_CATEGORIES = [
    "Python sirlari va foydali usullari",
    "JavaScript / TypeScript hiylalari",
    "Algoritm va mantiqiy fikrlash",
    "Git va Linux terminal buyruqlari",
    "SQL va ma'lumotlar bazasi",
    "Clean Code va dasturlash xatolaridan qochish",
    "Backend, API va Web dasturlash",
    "Sun'iy intellekt va Python avtomatlashtirish",
]

# ─── Zaxira (offline/quota tugaganda) yuqori sifatli mavzular banki ───
FALLBACK_TOPICS: List[Dict[str, Any]] = [
    {
        "format": "tip",
        "language": "python",
        "badge": "PYTHON PRO TIP",
        "title": "Ro'yxatdan dublikatlarni 1 qatorda o'chirish",
        "filename": "unique_list.py",
        "code": (
            "nums = [3, 1, 2, 3, 2, 4, 1]\n\n"
            "# Tartibni saqlagan holda:\n"
            "unique = list(dict.fromkeys(nums))\n\n"
            "print(unique)"
        ),
        "output": "[3, 1, 2, 4]",
        "quiz_options": [],
        "correct_index": 0,
        "script_hook": "Pythonda ro'yxatdan takroriy elementlarni tartibini buzmasdan o'chirishni bilasizmi?",
        "script_body": (
            "Ko'pchilik set ishlatadi, lekin set tartibni aralashtirib yuboradi. "
            "Buning o'rniga dict nuqta fromkeys funksiyasidan foydalaning. "
            "U bir qatorda ham dublikatlarni olib tashlaydi, ham asl tartibni saqlab qoladi!"
        ),
        "script_outro": "Foydali bo'lgan bo'lsa videoni saqlab qo'ying va obuna bo'ling!",
        "caption": (
            "Pythonda ro'yxatdan dublikatlarni tartibni buzmasdan 1 qatorda o'chirish usuli!\n\n"
            "set() ishlatilsa tartib o'zgarib ketishi mumkin, lekin dict.fromkeys() tartibni saqlaydi.\n\n"
            "Siz odatda qaysi usuldan foydalanasiz? Izohda yozing!\n\n"
            "#python #dasturlash #coding #uzbekistan #programming #it #developer #pythontips"
        ),
    },
    {
        "format": "quiz",
        "language": "python",
        "badge": "KOD VIKTORINA",
        "title": "Bu Python kodi nima chiqaradi?",
        "filename": "quiz_01.py",
        "code": (
            "def add_item(item, box=[]):\n"
            "    box.append(item)\n"
            "    return box\n\n"
            "print(add_item(1))\n"
            "print(add_item(2))"
        ),
        "output": "[1]\n[1, 2]",
        "quiz_options": [
            "A) [1] va [2]",
            "B) [1] va [1, 2]",
            "C) Xatolik beradi",
        ],
        "correct_index": 1,
        "script_hook": "Diqqat! Bu Python kodi ekranga nima chiqaradi? Sizda 5 soniya vaqt bor!",
        "script_body": (
            "To'g'ri javob B! Birinchi chaqiruvda 1, ikkinchisida esa 1 va 2 chiqadi. "
            "Chunki Pythonda standart bo'sh ro'yxat funksiya e'lon qilinganda bir marta yaratiladi "
            "va har chaqiruvda o'sha bitta ro'yxat ishlatiladi. Buning oldini olish uchun box teng None deb yozish kerak."
        ),
        "script_outro": "To'g'ri topdingizmi? Javobingizni izohda qoldiring!",
        "caption": (
            "Python intervyularida eng ko'p tushadigan savollardan biri!\n\n"
            "Mutable default argument tuzog'iga tushib qolmaslik uchun parametrni `None` qilib belgilang.\n\n"
            "5 soniyada to'g'ri topa oldingizmi? Izohda yozing!\n\n"
            "#python #quiz #dasturlash #coding #interview #uzbekdeveloper #it"
        ),
    },
    {
        "format": "tip",
        "language": "javascript",
        "badge": "JAVASCRIPT SIRI",
        "title": "Obyektdan ma'lumotni oson ajratish",
        "filename": "destructure.js",
        "code": (
            "const user = {\n"
            "  name: 'Alisher',\n"
            "  role: 'Backend Dev'\n"
            "};\n\n"
            "const { name, role = 'Guest' } = user;\n"
            "console.log(name, '-', role);"
        ),
        "output": "Alisher - Backend Dev",
        "quiz_options": [],
        "correct_index": 0,
        "script_hook": "JavaScriptda obyekt maydonlarini chiroyli va qisqa qilib olishni ko'ramiz!",
        "script_body": (
            "Har safar user nuqta name deb yozish shart emas. "
            "Destructuring usuli bilan o'zgaruvchilarni bir qatorda ajratib olishingiz "
            "va hatto qiymat bo'lmaganda standart qiymat ham berishingiz mumkin. Kod ancha toza ko'rinadi!"
        ),
        "script_outro": "Kundalik dasturlash maslahatlari uchun sahifamizga obuna bo'ling!",
        "caption": (
            "JavaScript Destructuring — kodingizni bir necha barobar toza qiladigan usul!\n\n"
            "Standart (default) qiymat berish orqali `undefined` xatolaridan ham himoyalanasiz.\n\n"
            "#javascript #webdev #frontend #dasturlash #coding #uzbekistan #reactjs"
        ),
    },
    {
        "format": "quiz",
        "language": "javascript",
        "badge": "JS VIKTORINA",
        "title": "JavaScript natijasini toping!",
        "filename": "quiz_js.js",
        "code": (
            "console.log(typeof null);\n"
            "console.log([] == false);\n"
            "console.log(0.1 + 0.2 === 0.3);"
        ),
        "output": "object\ntrue\nfalse",
        "quiz_options": [
            "A) null, false, true",
            "B) object, true, false",
            "C) object, false, true",
        ],
        "correct_index": 1,
        "script_hook": "JavaScriptning eng mashhur g'alati jihatlari! Natija nima bo'ladi? 5 soniya o'ylang!",
        "script_body": (
            "Javob B! Birinchisi object chiqaradi — bu JavaScriptdagi tarixiy xato. "
            "Ikkinchisi true, chunki bo'sh massiv solishtirishda bo'sh satrga aylanadi. "
            "Uchinchisi esa false, chunki kompyuterda o'nlik kasrlar ikkilik sanoq tizimida yaxlitlanadi."
        ),
        "script_outro": "Nechtasini to'g'ri topdingiz? Izohga yozing!",
        "caption": (
            "JavaScript nega bunday ishlaydi?\n\n"
            "1) `typeof null === 'object'` — 1995-yildan qolgan mashhur bug.\n"
            "2) `[] == false` — type coercion sababli true.\n"
            "3) `0.1 + 0.2 === 0.30000000000000004` (IEEE 754).\n\n"
            "Nechtasini topdingiz?\n\n"
            "#javascript #js #quiz #programming #dasturlash #uzbekistan #frontend"
        ),
    },
    {
        "format": "tip",
        "language": "python",
        "badge": "PYTHON PRO TIP",
        "title": "Counter bilan eng ko'p elementni topish",
        "filename": "counter_tip.py",
        "code": (
            "from collections import Counter\n\n"
            "tags = ['py', 'js', 'py', 'sql', 'py', 'js']\n"
            "top = Counter(tags).most_common(2)\n\n"
            "print(top)"
        ),
        "output": "[('py', 3), ('js', 2)]",
        "quiz_options": [],
        "correct_index": 0,
        "script_hook": "Ro'yxatda qaysi element eng ko'p uchrashini ikki qatorda topishni ko'rasizmi?",
        "script_body": (
            "Uzun sikl va lug'at yozish shart emas. collections modulidan Counter ni chaqirasiz "
            "va most_common funksiyasini ishlatasiz. U elementlarni sanab, eng ko'p uchraganlarini tayyor chiqaradi."
        ),
        "script_outro": "Foydali bo'lsa saqlab qo'ying va sahifamizga obuna bo'ling!",
        "caption": (
            "Counter — Pythonda sanash va tahlil qilish uchun eng qulay vosita!\n\n"
            "`most_common(2)` darhol eng ko'p takrorlangan 2 ta elementni qaytaradi.\n\n"
            "#python #collections #dasturlash #coding #uzbekistan #it #developer"
        ),
    },
    {
        "format": "tip",
        "language": "python",
        "badge": "PYTHON SIRI",
        "title": "zip() bilan ikki ro'yxatni birlashtirish",
        "filename": "zip_dict.py",
        "code": (
            "names = ['Ali', 'Vali', 'Hasan']\n"
            "scores = [95, 88, 92]\n\n"
            "result = dict(zip(names, scores))\n"
            "print(result)"
        ),
        "output": "{'Ali': 95, 'Vali': 88, 'Hasan': 92}",
        "quiz_options": [],
        "correct_index": 0,
        "script_hook": "Ikki ro'yxatni indekslarsiz toza lug'atga aylantirish usulini bilasizmi?",
        "script_body": (
            "Range va len ishlatish o'rniga zip funksiyasidan foydalaning. "
            "U ismlar va ballarni juft-juft qilib ulaydi, dict esa bitta qatorda tayyor lug'at yaratadi."
        ),
        "script_outro": "Kodingizni toza tuting! Obuna bo'lishni unutmang!",
        "caption": (
            "`dict(zip(keys, values))` — ikki ro'yxatdan bitta qatorda lug'at tuzish!\n\n"
            "Sikl va indeks xatolaridan qutulishning eng toza usuli.\n\n"
            "#python #cleancode #dasturlash #coding #uzbekdev #programming"
        ),
    },
    {
        "format": "tip",
        "language": "sql",
        "badge": "SQL PRO TIP",
        "title": "COALESCE bilan NULL qiymatni almashtirish",
        "filename": "query.sql",
        "code": (
            "SELECT name,\n"
            "  COALESCE(phone, 'Kiritilmagan')\n"
            "  AS contact\n"
            "FROM users\n"
            "LIMIT 5;"
        ),
        "output": "Ali | Kiritilmagan\nVali | +998901234567",
        "quiz_options": [],
        "correct_index": 0,
        "script_hook": "Ma'lumotlar bazasida bo'sh NULL qiymatlar chiqishidan charchadingizmi?",
        "script_body": (
            "SQL da COALESCE funksiyasi birinchi bo'sh bo'lmagan qiymatni oladi. "
            "Agar telefon raqam NULL bo'lsa, u avtomatik ravishda Kiritilmagan degan chiroyli matnni chiqarib beradi."
        ),
        "script_outro": "Backend intervyularida juda kerak bo'ladi, saqlab qo'ying!",
        "caption": (
            "SQL `COALESCE()` — `NULL` qiymatlar bilan ishlashning eng toza usuli!\n\n"
            "Hisobotlar va API javoblarida `NULL` o'rniga standart qiymat berishda qo'l keladi.\n\n"
            "#sql #database #backend #dasturlash #uzbekistan #postgresql #it"
        ),
    },
    {
        "format": "tip",
        "language": "bash",
        "badge": "GIT HIYLASI",
        "title": "Oxirgi Git commitni kodni buzmay qaytarish",
        "filename": "terminal.sh",
        "code": (
            "# Oxirgi commitni bekor qilish:\n"
            "git reset --soft HEAD~1\n\n"
            "# O'zgargan fayllarni ko'rish:\n"
            "git status"
        ),
        "output": "Changes to be committed:\n  modified: app.py",
        "quiz_options": [],
        "correct_index": 0,
        "script_hook": "Adashib xato xabar bilan commit qilib yubordingizmi? Qo'rqmang, yechimi bor!",
        "script_body": (
            "git reset tire tire soft HEAD tilde bir buyrug'i oxirgi commitni orqaga qaytaradi, "
            "lekin yozgan kodingizga umuman tegmaydi. Barcha fayllar saqlanib, qayta commit qilishga tayyor turadi."
        ),
        "script_outro": "Kerakli paytda qutqarib qoladi, videoni saqlab oling!",
        "caption": (
            "Eng foydali Git buyruqlardan biri: `git reset --soft HEAD~1`\n\n"
            "Commit bekor bo'ladi, lekin yozgan kodingiz 100% joyida qoladi (`--hard` dan ehtiyot bo'ling!).\n\n"
            "#git #linux #terminal #dasturlash #developer #uzbekistan #coding"
        ),
    },
    {
        "format": "quiz",
        "language": "python",
        "badge": "PYTHON VIKTORINA",
        "title": "True + True * 3 natijasi nima?",
        "filename": "bool_math.py",
        "code": (
            "x = True + True * 3\n"
            "print(x)\n"
            "print(isinstance(True, int))"
        ),
        "output": "4\nTrue",
        "quiz_options": [
            "A) TypeError beradi",
            "B) 6 va False",
            "C) 4 va True",
        ],
        "correct_index": 2,
        "script_hook": "Bu Python kodi xato beradimi yoki son chiqaradimi? Sizda 5 soniya vaqt bor!",
        "script_body": (
            "To'g'ri javob C! To'rt va True chiqadi. "
            "Chunki Pythonda bool turi int sinfining merosxo'ri hisoblanadi, "
            "True birga teng. Ko'paytirish oldin bajarilgani uchun bir qo'shish uch teng to'rt!"
        ),
        "script_outro": "Buni bilarmidingiz? Izohga yozib qoldiring!",
        "caption": (
            "Pythonda `bool` aslida `int` ning vorisi (`True == 1`, `False == 0`)!\n\n"
            "Shuning uchun `True + True * 3` natijasi `4` bo'ladi.\n\n"
            "To'g'ri topdingizmi?\n\n"
            "#python #quiz #dasturlash #interview #coding #uzbekistan #it"
        ),
    },
    {
        "format": "quiz",
        "language": "python",
        "badge": "KOD VIKTORINA",
        "title": "Ro'yxat nusxasidagi yashirin tuzoq!",
        "filename": "ref_trap.py",
        "code": (
            "a = [1, 2, 3]\n"
            "b = a\n"
            "b.append(4)\n\n"
            "print(len(a), a is b)"
        ),
        "output": "4 True",
        "quiz_options": [
            "A) 3 False",
            "B) 4 True",
            "C) 4 False",
        ],
        "correct_index": 1,
        "script_hook": "b ro'yxatiga element qo'shsak, a ham o'zgaradimi? Sizda 5 soniya vaqt bor!",
        "script_body": (
            "To'g'ri javob B! To'rt va True chiqadi. "
            "Chunki b teng a deganimizda yangi nusxa emas, xotiradagi o'sha bitta ro'yxatga havola olinadi. "
            "Alohida nusxa uchun a nuqta copy yozish kerak."
        ),
        "script_outro": "Qaysi variantni tanlagan edingiz? Izohda yozing!",
        "caption": (
            "Pythonda `b = a` yangi ro'yxat yaratmaydi — ikkalasi bitta obyektga qaraydi!\n\n"
            "Haqiqiy nusxa uchun `b = a.copy()` yoki `b = a[:]` ishlating.\n\n"
            "#python #quiz #dasturlash #coding #uzbekdev #programming #it"
        ),
    },
    {
        "format": "quiz",
        "language": "python",
        "badge": "PYTHON VIKTORINA",
        "title": "Python slicing: 'JARVIS'[::-2] nima?",
        "filename": "slice_quiz.py",
        "code": (
            "s = 'JARVIS'\n"
            "print(s[::-2])\n"
            "print(len(s[::-2]))"
        ),
        "output": "SVA\n3",
        "quiz_options": [
            "A) SVA va 3",
            "B) SIR va 3",
            "C) JRV va 3",
        ],
        "correct_index": 0,
        "script_hook": "Diqqat! JARVIS so'zini minus ikki qadam bilan kessak nima chiqadi? Sizda 5 soniya vaqt bor!",
        "script_body": (
            "To'g'ri javob A! S V A va uch chiqadi. "
            "Minus ikki oxiridan boshlab har ikkinchi harfni oladi: S, keyin bitta sakrab V, keyin A."
        ),
        "script_outro": "To'g'ri topganlar izohda plyus qoldiring!",
        "caption": (
            "Python slicing `[::-2]` — matnni oxiridan ikki qadamlab o'qiydi!\n\n"
            "`'JARVIS'` -> `S` (5), `V` (3), `A` (1) -> `'SVA'`.\n\n"
            "#python #slicing #quiz #dasturlash #coding #uzbekistan #it"
        ),
    },
    {
        "format": "quiz",
        "language": "python",
        "badge": "KOD VIKTORINA",
        "title": "for ... else bloki ishlaydimi?",
        "filename": "for_else.py",
        "code": (
            "for i in range(3):\n"
            "    if i == 5:\n"
            "        break\n"
            "else:\n"
            "    print('Bajarildi')"
        ),
        "output": "Bajarildi",
        "quiz_options": [
            "A) Hech narsa chiqmaydi",
            "B) SyntaxError beradi",
            "C) Bajarildi",
        ],
        "correct_index": 2,
        "script_hook": "Pythonda for dan keyin else yozish mumkinmi va u ishlaydimi? Sizda 5 soniya vaqt bor!",
        "script_body": (
            "To'g'ri javob C! Bajarildi chiqadi. "
            "Pythonda for else bloki sikl break bilan uzilmasdan oxirigacha tugasa ishga tushadi. "
            "i hech qachon beshga teng bo'lmagani uchun else ishladi!"
        ),
        "script_outro": "Yana shunday qiziq savollar uchun obuna bo'ling!",
        "caption": (
            "Pythondagi eng kam ishlatiladigan qulay xususiyat: `for ... else`!\n\n"
            "`else` bloki sikl `break` bilan to'xtatilmasdan to'liq tugasa bajariladi.\n\n"
            "#python #quiz #dasturlash #coding #programming #uzbekistan"
        ),
    },
]

# ─── Pygments sintaksis ranglari (Tokyo Night / VS Code Dark+) ───
TOKEN_COLORS = {
    Token.Keyword: "#ff7b72",
    Token.Keyword.Constant: "#79c0ff",
    Token.Keyword.Declaration: "#ff7b72",
    Token.Keyword.Namespace: "#ff7b72",
    Token.Keyword.Type: "#ffa657",
    Token.Name.Builtin: "#ffa657",
    Token.Name.Builtin.Pseudo: "#79c0ff",
    Token.Name.Function: "#d2a8ff",
    Token.Name.Function.Magic: "#d2a8ff",
    Token.Name.Class: "#ffa657",
    Token.Name.Decorator: "#d2a8ff",
    Token.Name.Variable: "#e6edf3",
    Token.Name.Attribute: "#79c0ff",
    Token.Name.Tag: "#7ee787",
    Token.Literal.String: "#a5d6ff",
    Token.Literal.String.Doc: "#8b949e",
    Token.Literal.Number: "#79c0ff",
    Token.Operator: "#ff7b72",
    Token.Operator.Word: "#ff7b72",
    Token.Punctuation: "#c9d1d9",
    Token.Comment: "#8b949e",
}


def _hex_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _token_color(tok_type) -> Tuple[int, int, int]:
    t = tok_type
    while t:
        if t in TOKEN_COLORS:
            return _hex_rgb(TOKEN_COLORS[t])
        t = t.parent
    return (230, 237, 243)


def get_ffmpeg_exe() -> str:
    """System ffmpeg yoki imageio-ffmpeg orqali ffmpeg yo'lini olish."""
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        raise RuntimeError(
            "ffmpeg topilmadi! `pip install imageio-ffmpeg` bajaring yoki ffmpeg o'rnating."
        ) from e


def _clean_pil_text(text: str) -> str:
    """
    PIL shriftlarida kvadrat (□) chiqmasligi uchun o'zbekcha tutuq belgilarini
    standart ASCII apostrofga o'girish va color emojilarni tozalash.
    """
    if not text:
        return ""
    replacements = {
        "\u02bb": "'",  # oʻ / gʻ
        "\u02bc": "'",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "`": "'",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    # Faqat BMP ichidagi xavfsiz belgilar (emojilar PIL slim shriftlarida buziladi)
    cleaned = []
    for ch in text:
        code = ord(ch)
        if code < 0x2000 or ch in "→←↑↓•✓✗":
            cleaned.append(ch)
    return "".join(cleaned)


def _find_font(font_candidates: List[str], size: int) -> ImageFont.FreeTypeFont:
    for path in font_candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def get_mono_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\lucon.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ]
    return _find_font(candidates, size)


def get_sans_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    if bold:
        candidates = [
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    else:
        candidates = [
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    return _find_font(candidates, size)


def _load_history() -> Dict[str, Any]:
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {"posts": [], "last_format": "quiz"}


def _save_history(history: Dict[str, Any]):
    try:
        history["posts"] = history.get("posts", [])[-60:]
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.warning(f"Instagram history saqlanmadi: {e}")


def record_post_in_history(topic_data: Dict[str, Any], media_id: str = "", mode: str = ""):
    history = _load_history()
    code_hash = hashlib.md5(topic_data.get("code", "").encode("utf-8")).hexdigest()[:10]
    history.setdefault("posts", []).append({
        "title": topic_data.get("title", ""),
        "format": topic_data.get("format", "tip"),
        "language": topic_data.get("language", "python"),
        "code_hash": code_hash,
        "media_id": str(media_id),
        "mode": mode,
        "created_at": datetime.datetime.now(TZ_TASHKENT).strftime("%Y-%m-%d %H:%M:%S"),
    })
    history["last_format"] = topic_data.get("format", "tip")
    _save_history(history)


def _normalize_topic_data(raw: Dict[str, Any], desired_format: str) -> Dict[str, Any]:
    fmt = raw.get("format", desired_format).strip().lower()
    if fmt not in ("tip", "quiz"):
        fmt = desired_format if desired_format in ("tip", "quiz") else "tip"

    lang = str(raw.get("language", "python")).strip().lower() or "python"
    code = str(raw.get("code", "")).strip("\n")
    # Uzun kod qatorlarini telefonda ko'rinadigan qilib cheklash
    lines = code.splitlines()[:13]
    wrapped_lines = []
    for ln in lines:
        if len(ln) <= 44:
            wrapped_lines.append(ln)
        else:
            wrapped_lines.append(ln[:44])
    code = "\n".join(wrapped_lines)

    options = raw.get("quiz_options") or []
    if fmt == "quiz":
        if not isinstance(options, list) or len(options) < 3:
            options = ["A) To'g'ri natija", "B) Xatolik beradi", "C) None / undefined"]
        options = [str(o)[:42] for o in options[:3]]
        try:
            c_idx = int(raw.get("correct_index", 0))
        except Exception:
            c_idx = 0
        c_idx = max(0, min(2, c_idx))
    else:
        options = []
        c_idx = 0

    return {
        "format": fmt,
        "language": lang,
        "badge": str(raw.get("badge") or (f"{lang.upper()} VIKTORINA" if fmt == "quiz" else f"{lang.upper()} PRO TIP"))[:26],
        "title": str(raw.get("title") or "Kunlik dasturlash siri")[:64],
        "filename": str(raw.get("filename") or ("quiz.py" if lang == "python" else f"main.{lang[:3]}"))[:24],
        "code": code,
        "output": str(raw.get("output") or "OK").strip()[:160],
        "quiz_options": options,
        "correct_index": c_idx,
        "script_hook": str(raw.get("script_hook") or "Bugun foydali dasturlash usulini ko'ramiz!").strip(),
        "script_body": str(raw.get("script_body") or "Bu kodni diqqat bilan tahlil qilamiz va natijasini ko'ramiz.").strip(),
        "script_outro": str(raw.get("script_outro") or "Saqlab qo'ying va obuna bo'ling!").strip(),
        "caption": str(raw.get("caption") or "#dasturlash #coding #python #uzbekistan #it").strip(),
    }


def _validate_topic_data(data: Dict[str, Any]) -> bool:
    if not data.get("code") or len(data["code"].splitlines()) < 2:
        return False
    if data.get("language") == "python":
        try:
            ast.parse(data["code"])
        except SyntaxError:
            return False
    if data.get("format") == "quiz":
        if len(data.get("quiz_options", [])) != 3:
            return False
    return True


def _norm_text(text: str) -> str:
    """Taqqoslash uchun matnni kichik harf va oddiy so'zlarga keltirish."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return " ".join(cleaned.split())


def _is_duplicate_topic(
    topic_data: Dict[str, Any],
    posts: List[Dict[str, Any]],
    existing_captions: List[str],
) -> bool:
    """Yangi mavzu local tarixda yoki Instagramdagi oldingi postlarda bormi?"""
    code = topic_data.get("code", "")
    code_hash = hashlib.md5(code.encode("utf-8")).hexdigest()[:10]
    used_hashes = {p.get("code_hash") for p in posts if p.get("code_hash")}
    if code_hash in used_hashes:
        return True

    norm_title = _norm_text(topic_data.get("title", ""))
    used_titles = {_norm_text(p.get("title", "")) for p in posts if p.get("title")}
    if norm_title and norm_title in used_titles:
        return True

    title_words = {w for w in norm_title.split() if len(w) >= 4}
    cap_first = _norm_text((topic_data.get("caption", "") or "").splitlines()[0]) if topic_data.get("caption") else ""
    cap_words = {w for w in cap_first.split() if len(w) >= 4}

    for ec in existing_captions:
        norm_ec = _norm_text(ec)
        if not norm_ec:
            continue
        if len(norm_title) >= 14 and norm_title in norm_ec:
            return True
        if len(cap_first) >= 18 and cap_first in norm_ec:
            return True
        ec_first = _norm_text(ec.splitlines()[0]) if ec else ""
        ec_words = {w for w in ec_first.split() if len(w) >= 4}
        if len(title_words) >= 3 and len(ec_words) >= 3:
            overlap = len(title_words & ec_words) / float(len(title_words | ec_words))
            if overlap >= 0.65:
                return True
        if len(cap_words) >= 4 and len(ec_words) >= 4:
            overlap_c = len(cap_words & ec_words) / float(len(cap_words | ec_words))
            if overlap_c >= 0.65:
                return True
    return False


def generate_programming_topic(
    custom_topic: str = "",
    video_format: str = "auto",
    existing_captions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Gemini AI orqali takrorlanmas o'zbek tilidagi dasturlash Reels ssenariysi yaratish.
    Render disk tozalanganda ham takrorlanmaslik uchun Instagramdagi oldingi post
    captionlari (existing_captions) va Toshkent sanasi bo'yicha aylanish ishlatiladi.
    """
    history = _load_history()
    posts = history.get("posts", [])
    last_fmt = history.get("last_format", "")
    ext_caps = [c.strip() for c in (existing_captions or []) if c and c.strip()]
    now_dt = datetime.datetime.now(TZ_TASHKENT)
    day_seed = now_dt.toordinal()

    if video_format in ("tip", "quiz"):
        target_fmt = video_format
    elif posts and last_fmt in ("tip", "quiz"):
        target_fmt = "tip" if last_fmt == "quiz" else "quiz"
    elif ext_caps:
        newest_cap = ext_caps[0].lower()
        looks_quiz = any(k in newest_cap for k in ("viktorina", "quiz", "nima chiqaradi", "5 soniya", "a)", "b)"))
        target_fmt = "tip" if looks_quiz else "quiz"
    else:
        target_fmt = "tip" if (day_seed % 2 == 0) else "quiz"

    category = (
        custom_topic.strip()
        if custom_topic.strip()
        else TOPIC_CATEGORIES[(day_seed + len(posts) + len(ext_caps)) % len(TOPIC_CATEGORIES)]
    )

    seen_labels: List[str] = []
    for p in posts[-20:]:
        t = (p.get("title") or "").strip()
        if t and t not in seen_labels:
            seen_labels.append(t)
    for c in ext_caps[:20]:
        first_ln = c.splitlines()[0].strip()[:120]
        if first_ln and first_ln not in seen_labels:
            seen_labels.append(first_ln)
    recent_titles = seen_labels[-25:]

    format_rules = (
        'FORMAT = "quiz" ("Bu kod nima chiqaradi?" viktorinasi): '
        'qiziqarli, chalg\'ituvchi yoki intervyuda ko\'p tushadigan 4-10 qatorli kod yoz. '
        '"quiz_options" da aniq 3 ta variant bo\'lsin ("A) ...", "B) ...", "C) ..."), "correct_index" (0, 1 yoki 2) to\'g\'ri variant indeksi bo\'lsin. '
        '"script_hook" oxirida "Sizda 5 soniya vaqt bor!" deb tugat. '
        '"script_body" esa to\'g\'ridan-to\'g\'ri "To\'g\'ri javob ..." deb boshlanib, NEGA shunday chiqishini oddiy o\'zbek tilida tushuntirsin.'
        if target_fmt == "quiz"
        else
        'FORMAT = "tip" (Dasturlash maslahati / kod siri): '
        'amaliy, foydali 4-11 qatorli kod va uning terminal natijasini ("output") yoz. '
        '"quiz_options" bo\'sh massiv [] bo\'lsin. '
        '"script_hook" qisqa e\'tiborni tortuvchi savol yoki gap (1 jumla). '
        '"script_body" kod qanday ishlashini va nega foydali ekanini jonli o\'zbek tilida tushuntirsin (2-3 jumla).'
    )

    prompt = f"""Sen O'zbekistondagi mashhur dasturlash Instagram Reels muallifisan.
Vazifa: Bugun uchun 1 ta YANGI, qiziqarli va aniq ishlaydigan dasturlash videosi (9:16 Reels) ssenariysini JSON formatida yarat.

Yo'nalish / Mavzu: {category}
{format_rules}

Avval chiqarilgan mavzular (BULARNI TAKRORLAMA):
{json.dumps(recent_titles, ensure_ascii=False)}

QAT'IY TALABLAR:
1. "code": ko'pi bilan 11 qator, har bir qator ko'pi bilan 38 ta belgi (telefonda katta va aniq ko'rinishi uchun!). Python bo'lsa sintaksisi 100% to'g'ri va ishlaydigan bo'lsin!
2. "output": kod bajarilganda chiqadigan HAQIQIY natija (1-3 qator).
3. Ovozli matnlar ("script_hook", "script_body", "script_outro") toza, tabiiy, jonli o'zbek tilida bo'lsin, kod belgilarini og'zaki o'qishga qulay yoz (masalan "list", "dict", "funksiya"). Umuman emoji ishlatma.
4. "title": qisqa va qiziq sarlavha (ko'pi bilan 48 belgi, o'zbekcha).
5. "caption": Instagram posti uchun jalb qiluvchi o'zbekcha matn, qisqa izoh, kommentariyaga savol va 6-8 ta tegishli xeshteglar (#dasturlash #python #coding #uzbekistan ...).

Faqat quyidagi kalitlardan iborat JSON qaytar:
{{
  "format": "{target_fmt}",
  "language": "python",
  "badge": "PYTHON PRO TIP",
  "title": "...",
  "filename": "app.py",
  "code": "...",
  "output": "...",
  "quiz_options": [],
  "correct_index": 0,
  "script_hook": "...",
  "script_body": "...",
  "script_outro": "...",
  "caption": "..."
}}
"""

    try:
        from google.genai import types
        import brain

        keys = brain.load_gemini_api_keys()
        if keys:
            from google import genai
            models_to_try = [MODEL, "gemini-2.5-flash"]
            for api_key in keys:
                client = genai.Client(api_key=api_key)
                for m_name in models_to_try:
                    for temp in (0.8, 1.0):
                        try:
                            resp = client.models.generate_content(
                                model=m_name,
                                contents=prompt,
                                config=types.GenerateContentConfig(
                                    response_mime_type="application/json",
                                    temperature=temp,
                                ),
                            )
                            raw_text = (resp.text or "").strip()
                            if raw_text.startswith("```"):
                                raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.DOTALL)
                            parsed = json.loads(raw_text)
                            normalized = _normalize_topic_data(parsed, target_fmt)
                            if not _validate_topic_data(normalized):
                                break
                            if _is_duplicate_topic(normalized, posts, ext_caps):
                                log.warning(f"Takroriy mavzu rad etildi ({m_name}): {normalized['title']}")
                                continue
                            log.info(f"Instagram Reels mavzusi yaratildi ({m_name}): {normalized['title']}")
                            return normalized
                        except Exception as me:
                            log.warning(f"Gemini ({m_name}) video mavzusi xatosi: {me}")
                            break
    except Exception as e:
        log.warning(f"Gemini mavzu yaratishda umumiy xato: {e}")

    # Zaxira bankdan takrorlanmagan mavzu tanlash (sana + tarix + Instagram captionlari bo'yicha)
    candidates = [t for t in FALLBACK_TOPICS if t.get("format") == target_fmt] or FALLBACK_TOPICS
    unused = [
        t for t in candidates
        if not _is_duplicate_topic(_normalize_topic_data(t, t.get("format", target_fmt)), posts, ext_caps)
    ]
    if not unused:
        unused = [
            t for t in FALLBACK_TOPICS
            if not _is_duplicate_topic(_normalize_topic_data(t, t.get("format", target_fmt)), posts, ext_caps)
        ] or candidates
    chosen = unused[(day_seed + len(posts) + len(ext_caps)) % len(unused)]
    print(f"[IG VIDEO] Zaxira mavzu tanlandi: {chosen['title']}", flush=True)
    return _normalize_topic_data(chosen, chosen.get("format", target_fmt))


# ─── Audio Sintezi (edge-tts -> Gemini TTS fallback -> Silent) ───

def _convert_to_wav(input_path: Path, output_wav: Path, ffmpeg_exe: str) -> float:
    """Audio faylni standart 44.1kHz stereo WAV ga aylantirib, aniq davomiyligini qaytarish."""
    subprocess.run(
        [
            ffmpeg_exe, "-y", "-loglevel", "error", "-nostats", "-i", str(input_path),
            "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le",
            str(output_wav),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    with wave.open(str(output_wav), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return frames / float(rate)


async def _synthesize_edge_tts(text: str, out_mp3: Path) -> bool:
    import edge_tts
    comm = edge_tts.Communicate(text, "uz-UZ-SardorNeural", rate="+6%", pitch="-4Hz")
    await asyncio.wait_for(comm.save(str(out_mp3)), timeout=25)
    return out_mp3.exists() and out_mp3.stat().st_size > 200


def _synthesize_gemini_tts(text: str, out_wav: Path) -> bool:
    try:
        from google import genai
        from google.genai import types
        import brain

        keys = brain.load_gemini_api_keys()
        for k in keys:
            try:
                client = genai.Client(api_key=k)
                resp = client.models.generate_content(
                    model="gemini-2.5-flash-preview-tts",
                    contents=f"Read clearly and naturally in Uzbek: {text}",
                    config=types.GenerateContentConfig(response_modalities=["AUDIO"]),
                )
                for cand in resp.candidates or []:
                    for part in (cand.content.parts if cand.content else []):
                        if part.inline_data and part.inline_data.data:
                            pcm = part.inline_data.data
                            raw_wav = out_wav.with_suffix(".raw.wav")
                            with wave.open(str(raw_wav), "wb") as wf:
                                wf.setnchannels(1)
                                wf.setsampwidth(2)
                                wf.setframerate(24000)
                                wf.writeframes(pcm)
                            _convert_to_wav(raw_wav, out_wav, get_ffmpeg_exe())
                            try:
                                raw_wav.unlink(missing_ok=True)
                            except Exception:
                                pass
                            return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _generate_silence_wav(out_wav: Path, duration_sec: float):
    n_samples = int(max(0.5, duration_sec) * SAMPLE_RATE)
    silence = np.zeros((n_samples, 2), dtype=np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(silence.tobytes())


async def _synthesize_segment(text: str, work_dir: Path, name: str, ffmpeg_exe: str) -> Tuple[Path, float]:
    wav_path = work_dir / f"{name}.wav"
    mp3_path = work_dir / f"{name}.mp3"
    clean = _clean_pil_text(text).strip()
    if not clean:
        _generate_silence_wav(wav_path, 2.0)
        return wav_path, 2.0

    # 1. Edge TTS (eng sifatli o'zbekcha ovoz)
    try:
        ok = await _synthesize_edge_tts(clean, mp3_path)
        if ok:
            dur = _convert_to_wav(mp3_path, wav_path, ffmpeg_exe)
            mp3_path.unlink(missing_ok=True)
            return wav_path, dur
    except Exception as e:
        log.warning(f"edge-tts ({name}) xatosi: {e}")

    # 2. Gemini TTS zaxira
    if _synthesize_gemini_tts(clean, wav_path):
        with wave.open(str(wav_path), "rb") as wf:
            dur = wf.getnframes() / float(wf.getframerate())
        return wav_path, dur

    # 3. Ovoz API ishlamasa — o'qish vaqtiga mos sokin audio
    est_dur = max(3.5, min(14.0, len(clean.split()) * 0.45))
    _generate_silence_wav(wav_path, est_dur)
    return wav_path, est_dur


def _read_wav_int16(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    arr = np.frombuffer(raw, dtype=np.int16)
    return arr.reshape(-1, 2)


def _build_ambient_bed(
    total_samples: int,
    countdown_start_sec: Optional[float] = None,
    countdown_duration_sec: float = 5.0,
) -> np.ndarray:
    """Mualliflik huquqisiz mayin lo-fi fon musiqasi va Quiz taymer signali."""
    t = np.arange(total_samples, dtype=np.float32) / SAMPLE_RATE

    # Yumshoq akkord progressiyasi (Am - F - C - G) 4 soniyalik sikl
    chord_freqs = [
        (220.0, 261.63, 329.63),
        (174.61, 220.0, 261.63),
        (130.81, 196.00, 261.63),
        (196.00, 246.94, 293.66),
    ]
    bar_idx = (t // 3.5).astype(np.int32) % 4
    local_t = t % 3.5
    env = np.minimum(local_t / 0.25, 1.0) * np.exp(-local_t * 0.35)

    bed = np.zeros(total_samples, dtype=np.float32)
    for i, (f1, f2, f3) in enumerate(chord_freqs):
        mask = (bar_idx == i)
        if np.any(mask):
            tm = t[mask]
            tone = (
                0.45 * np.sin(2 * np.pi * f1 * tm)
                + 0.30 * np.sin(2 * np.pi * f2 * tm)
                + 0.25 * np.sin(2 * np.pi * f3 * tm)
            )
            bed[mask] = tone * env[mask]

    # Yumshoq past darajada fon balandligi
    bed *= 1400.0

    # Quiz 5 soniyalik taymer tik-tak signali
    if countdown_start_sec is not None:
        for sec in range(int(countdown_duration_sec)):
            tick_t = countdown_start_sec + sec
            start_idx = int(tick_t * SAMPLE_RATE)
            tick_len = int(0.08 * SAMPLE_RATE)
            if start_idx + tick_len < total_samples:
                tt = np.arange(tick_len, dtype=np.float32) / SAMPLE_RATE
                freq = 880.0 if sec < 4 else 1174.66
                tick_wave = np.sin(2 * np.pi * freq * tt) * np.exp(-tt * 35.0) * 4200.0
                bed[start_idx : start_idx + tick_len] += tick_wave

    # Fade in & out
    fade = min(int(0.4 * SAMPLE_RATE), total_samples // 4)
    if fade > 0:
        bed[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        bed[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)

    stereo = np.stack([bed, bed], axis=1)
    return stereo


def _assemble_audio_timeline(
    topic_data: Dict[str, Any],
    work_dir: Path,
    ffmpeg_exe: str,
) -> Dict[str, Any]:
    """
    Ovoz segmentlarini yig'ib, aniq taymlayn (hook, pause/typing, body, outro)
    hamda tayyor final_audio.wav faylini yaratish.
    """
    loop = asyncio.new_event_loop()
    try:
        hook_wav, hook_dur = loop.run_until_complete(
            _synthesize_segment(topic_data["script_hook"], work_dir, "hook", ffmpeg_exe)
        )
        body_wav, body_dur = loop.run_until_complete(
            _synthesize_segment(topic_data["script_body"], work_dir, "body", ffmpeg_exe)
        )
        outro_wav, outro_dur = loop.run_until_complete(
            _synthesize_segment(topic_data["script_outro"], work_dir, "outro", ffmpeg_exe)
        )
    finally:
        loop.close()

    is_quiz = topic_data["format"] == "quiz"
    gap_after_hook = 5.0 if is_quiz else 0.45
    gap_before_outro = 0.45
    tail_pad = 1.0

    hook_arr = _read_wav_int16(hook_wav).astype(np.float32)
    body_arr = _read_wav_int16(body_wav).astype(np.float32)
    outro_arr = _read_wav_int16(outro_wav).astype(np.float32)

    t_hook_start = 0.25
    t_hook_end = t_hook_start + hook_dur
    t_body_start = t_hook_end + gap_after_hook
    t_body_end = t_body_start + body_dur
    t_outro_start = t_body_end + gap_before_outro
    t_outro_end = t_outro_start + outro_dur
    total_dur = max(14.0, t_outro_end + tail_pad)
    total_samples = int(total_dur * SAMPLE_RATE)

    voice_track = np.zeros((total_samples, 2), dtype=np.float32)

    def _place(arr: np.ndarray, start_s: float):
        idx = int(start_s * SAMPLE_RATE)
        end_idx = min(total_samples, idx + len(arr))
        if end_idx > idx:
            voice_track[idx:end_idx] += arr[: end_idx - idx]

    _place(hook_arr, t_hook_start)
    _place(body_arr, t_body_start)
    _place(outro_arr, t_outro_start)

    bed = _build_ambient_bed(
        total_samples,
        countdown_start_sec=t_hook_end if is_quiz else None,
        countdown_duration_sec=gap_after_hook,
    )

    mixed = np.clip(voice_track + bed, -32767, 32767).astype(np.int16)
    del hook_arr, body_arr, outro_arr, bed, voice_track
    final_wav = work_dir / "final_audio.wav"
    with wave.open(str(final_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(mixed.tobytes())
    del mixed
    gc.collect()

    # Subtitr bo'laklarini vaqt bilan taqsimlash
    subtitles = []
    subtitles.extend(_split_subtitle_chunks(topic_data["script_hook"], t_hook_start, t_hook_end))
    if is_quiz:
        subtitles.append((t_hook_end, t_body_start, "O'ylab ko'ring... Javobni izohga yozishga tayyormisiz?"))
    subtitles.extend(_split_subtitle_chunks(topic_data["script_body"], t_body_start, t_body_end))
    subtitles.extend(_split_subtitle_chunks(topic_data["script_outro"], t_outro_start, t_outro_end))

    return {
        "audio_path": final_wav,
        "total_dur": total_dur,
        "t_hook_start": t_hook_start,
        "t_hook_end": t_hook_end,
        "t_body_start": t_body_start,
        "t_body_end": t_body_end,
        "t_outro_start": t_outro_start,
        "subtitles": subtitles,
    }


def _split_subtitle_chunks(text: str, start_s: float, end_s: float) -> List[Tuple[float, float, str]]:
    clean = _clean_pil_text(text).strip()
    if not clean or end_s <= start_s:
        return []
    words = clean.split()
    if not words:
        return []
    chunks = []
    cur = []
    for w in words:
        cur.append(w)
        if len(" ".join(cur)) >= 40 or w.endswith((".", "!", "?", ",")):
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))

    total_chars = sum(max(1, len(c)) for c in chunks)
    dur = end_s - start_s
    t = start_s
    out = []
    for c in chunks:
        frac = max(1, len(c)) / total_chars
        c_dur = dur * frac
        out.append((t, t + c_dur, c))
        t += c_dur
    return out


# ─── Vizual Kadr Chizish (1080x1920) ───

def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> List[str]:
    words = _clean_pil_text(text).split()
    if not words:
        return [""]
    lines = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _tokenize_code(code: str, language: str) -> List[List[Tuple[str, Tuple[int, int, int]]]]:
    try:
        lexer = get_lexer_by_name(language)
    except Exception:
        lexer = TextLexer()

    lines_tokens: List[List[Tuple[str, Tuple[int, int, int]]]] = [[]]
    for tok_type, val in lex(code, lexer):
        color = _token_color(tok_type)
        parts = val.split("\n")
        for idx, p in enumerate(parts):
            if p:
                lines_tokens[-1].append((_clean_pil_text(p), color))
            if idx < len(parts) - 1:
                lines_tokens.append([])
    while lines_tokens and not lines_tokens[-1]:
        lines_tokens.pop()
    return lines_tokens


def _create_base_canvas(topic_data: Dict[str, Any]) -> Tuple[Image.Image, int]:
    """Statik fon, brend headeri va sarlavhani bir marta chizish."""
    # Gradient fon (#070b14 -> #0f172a)
    y_grad = np.linspace(0.0, 1.0, HEIGHT, dtype=np.float32)[:, None]
    r = (7 + (15 - 7) * y_grad).astype(np.uint8)
    g = (11 + (23 - 11) * y_grad).astype(np.uint8)
    b = (20 + (46 - 20) * y_grad).astype(np.uint8)
    bg_row = np.concatenate([r, g, b], axis=1)  # (HEIGHT, 3)
    bg_arr = np.broadcast_to(bg_row[:, None, :], (HEIGHT, WIDTH, 3)).copy()
    img = Image.fromarray(bg_arr, mode="RGB")
    draw = ImageDraw.Draw(img)

    # Nozik to'r (tech grid)
    grid_col = (24, 34, 56)
    for gx in range(0, WIDTH, 90):
        draw.line([(gx, 0), (gx, HEIGHT)], fill=grid_col, width=1)
    for gy in range(0, HEIGHT, 90):
        draw.line([(0, gy), (WIDTH, gy)], fill=grid_col, width=1)

    # Yuqori brend va toifa belgisi (y = 110)
    ig_handle = os.getenv("IG_USERNAME", "jarvisjon_uz").strip() or "jarvisjon_uz"
    brand_label = f"@{ig_handle}"
    badge_label = _clean_pil_text(topic_data["badge"]).upper()
    is_quiz = topic_data["format"] == "quiz"

    f_badge = get_sans_font(28, bold=True)
    accent = (245, 158, 11) if is_quiz else (56, 189, 248)  # Amber (Quiz) / Cyan (Tip)

    # Brand pill chapda, Category badge o'ngda
    draw.rounded_rectangle([60, 115, 420, 175], radius=30, fill=(18, 28, 48), outline=(51, 65, 85), width=2)
    draw.text((88, 129), _clean_pil_text(brand_label[:20]), font=f_badge, fill=(226, 232, 240))

    b_box = draw.textbbox((0, 0), badge_label, font=f_badge)
    bw = (b_box[2] - b_box[0]) + 54
    bx1 = max(440, WIDTH - 60 - bw)
    draw.rounded_rectangle([bx1, 115, WIDTH - 60, 175], radius=30, fill=(24, 36, 60), outline=accent, width=2)
    draw.text((bx1 + 27, 129), badge_label, font=f_badge, fill=accent)

    # Asosiy sarlavha (y = 205..340)
    f_title = get_sans_font(50, bold=True)
    title_lines = _wrap_text(draw, topic_data["title"], f_title, WIDTH - 130)[:2]
    ty = 212
    for tl in title_lines:
        tb = draw.textbbox((0, 0), tl, font=f_title)
        tw = tb[2] - tb[0]
        tx = (WIDTH - tw) // 2
        draw.text((tx + 2, ty + 3), tl, font=f_title, fill=(5, 8, 16))
        draw.text((tx, ty), tl, font=f_title, fill=(248, 250, 252))
        ty += 62

    editor_top = max(355, ty + 24)
    return img, editor_top


def _render_frame(
    base_img: Image.Image,
    editor_top: int,
    topic_data: Dict[str, Any],
    code_lines: List[List[Tuple[str, Tuple[int, int, int]]]],
    visible_chars: int,
    show_cursor: bool,
    show_output: bool,
    countdown_remaining: Optional[int],
    countdown_frac: float,
    quiz_revealed: bool,
    subtitle_text: str,
    progress_frac: float,
) -> Image.Image:
    frame = base_img.copy()
    draw = ImageDraw.Draw(frame)

    is_quiz = topic_data["format"] == "quiz"
    accent = (245, 158, 11) if is_quiz else (56, 189, 248)
    card_left = 60
    card_right = WIDTH - 60
    card_w = card_right - card_left

    # Kod uzunligiga qarab shrift va qator balandligini moslash
    n_lines = max(3, len(code_lines))
    max_line_len = max((sum(len(t[0]) for t in ln) for ln in code_lines), default=20)
    if n_lines <= 7 and max_line_len <= 32:
        code_size, line_h = 33, 52
    elif n_lines <= 10 and max_line_len <= 38:
        code_size, line_h = 28, 44
    else:
        code_size, line_h = 24, 38

    f_code = get_mono_font(code_size)
    f_lnum = get_mono_font(max(20, code_size - 5))
    f_header = get_sans_font(25, bold=True)

    header_h = 58
    code_pad_y = 26
    editor_h = header_h + code_pad_y * 2 + n_lines * line_h
    editor_bottom = min(1150, editor_top + editor_h)

    # ─── 1. IDE Kod Oynasi ───
    draw.rounded_rectangle(
        [card_left, editor_top, card_right, editor_bottom],
        radius=26,
        fill=(13, 17, 23),
        outline=(48, 54, 61),
        width=3,
    )
    # Oyna sarlavha paneli
    draw.rounded_rectangle(
        [card_left, editor_top, card_right, editor_top + header_h],
        radius=26,
        fill=(22, 27, 34),
    )
    draw.rectangle(
        [card_left, editor_top + header_h - 18, card_right, editor_top + header_h],
        fill=(22, 27, 34),
    )
    draw.line([(card_left, editor_top + header_h), (card_right, editor_top + header_h)], fill=(48, 54, 61), width=2)

    # macOS nuqtalari
    dot_y = editor_top + header_h // 2
    for di, dc in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx = card_left + 34 + di * 28
        draw.ellipse([cx - 8, dot_y - 8, cx + 8, dot_y + 8], fill=dc)

    fname = _clean_pil_text(topic_data["filename"])
    draw.text((card_left + 130, editor_top + 15), fname, font=f_header, fill=(180, 192, 210))

    lang_tag = _clean_pil_text(topic_data["language"]).upper()
    lb = draw.textbbox((0, 0), lang_tag, font=f_header)
    draw.text((card_right - 30 - (lb[2] - lb[0]), editor_top + 15), lang_tag, font=f_header, fill=accent)

    # Kod qatorlarini yozish (belgi bo'yicha animatsiya)
    chars_left = visible_chars
    cur_y = editor_top + header_h + code_pad_y
    code_start_x = card_left + 84

    for idx, tok_line in enumerate(code_lines, 1):
        if cur_y + line_h > editor_bottom - 10:
            break

        # Qator raqami
        lnum_str = f"{idx:2d}"
        draw.text((card_left + 22, cur_y + 2), lnum_str, font=f_lnum, fill=(72, 79, 88))

        if chars_left <= 0 and not is_quiz:
            cur_y += line_h
            continue

        cur_x = code_start_x
        line_completed = True
        for seg_text, seg_color in tok_line:
            if not is_quiz and chars_left <= 0:
                line_completed = False
                break
            draw_str = seg_text if is_quiz else seg_text[:chars_left]
            if not is_quiz:
                chars_left -= len(draw_str)
            if draw_str:
                draw.text((cur_x, cur_y), draw_str, font=f_code, fill=seg_color)
                sb = draw.textbbox((0, 0), draw_str, font=f_code)
                cur_x += (sb[2] - sb[0])
            if not is_quiz and len(draw_str) < len(seg_text):
                line_completed = False
                break

        # Yozilayotgan joyda kursor
        if not is_quiz and show_cursor and (not line_completed or (chars_left == 0 and idx == len(code_lines))):
            draw.rectangle([cur_x + 3, cur_y + 4, cur_x + 7, cur_y + line_h - 10], fill=accent)
            show_cursor = False

        cur_y += line_h

    # ─── 2. Pastki panel: Quiz variantlari YOKI Terminal natijasi ───
    panel_top = editor_bottom + 28
    if is_quiz:
        f_opt = get_sans_font(31, bold=True)
        # Taymer paneli (agar 5s kutish bosqichida bo'lsa)
        if countdown_remaining is not None and not quiz_revealed:
            timer_h = 68
            draw.rounded_rectangle(
                [card_left, panel_top, card_right, panel_top + timer_h],
                radius=18,
                fill=(30, 27, 18),
                outline=(245, 158, 11),
                width=2,
            )
            t_txt = f"O'ylab ko'ring: {countdown_remaining} soniya"
            draw.text((card_left + 28, panel_top + 16), t_txt, font=f_opt, fill=(253, 224, 71))

            bar_x0 = card_left + 430
            bar_x1 = card_right - 28
            bar_y0 = panel_top + 26
            bar_y1 = panel_top + 42
            draw.rounded_rectangle([bar_x0, bar_y0, bar_x1, bar_y1], radius=8, fill=(55, 48, 30))
            fill_w = max(10, int((bar_x1 - bar_x0) * max(0.0, min(1.0, countdown_frac))))
            draw.rounded_rectangle([bar_x0, bar_y0, bar_x0 + fill_w, bar_y1], radius=8, fill=(245, 158, 11))
            panel_top += timer_h + 18

        # 3 ta javob varianti
        opt_h = 74
        correct_idx = topic_data.get("correct_index", 0)
        for oi, opt_text in enumerate(topic_data.get("quiz_options", [])[:3]):
            oy0 = panel_top + oi * (opt_h + 14)
            oy1 = oy0 + opt_h
            if oy1 > 1430:
                break
            if quiz_revealed:
                if oi == correct_idx:
                    bg_c = (16, 68, 42)
                    bd_c = (34, 197, 94)
                    tx_c = (134, 239, 172)
                else:
                    bg_c = (17, 24, 39)
                    bd_c = (51, 65, 85)
                    tx_c = (100, 116, 139)
            else:
                bg_c = (17, 24, 39)
                bd_c = (56, 70, 96)
                tx_c = (226, 232, 240)

            draw.rounded_rectangle([card_left, oy0, card_right, oy1], radius=18, fill=bg_c, outline=bd_c, width=3)
            draw.text((card_left + 28, oy0 + 20), _clean_pil_text(opt_text), font=f_opt, fill=tx_c)

            if quiz_revealed and oi == correct_idx:
                ok_lbl = "TO'G'RI"
                ob = draw.textbbox((0, 0), ok_lbl, font=f_header)
                draw.rounded_rectangle(
                    [card_right - 165, oy0 + 16, card_right - 22, oy1 - 16],
                    radius=12,
                    fill=(34, 197, 94),
                )
                draw.text((card_right - 144, oy0 + 22), ok_lbl, font=f_header, fill=(9, 13, 20))

    elif show_output:
        # Terminal natija oynasi
        out_lines = _clean_pil_text(topic_data["output"]).splitlines()[:4]
        out_h = 64 + len(out_lines) * 42
        out_bottom = min(1410, panel_top + out_h)
        draw.rounded_rectangle(
            [card_left, panel_top, card_right, out_bottom],
            radius=22,
            fill=(9, 18, 16),
            outline=(34, 197, 94),
            width=3,
        )
        draw.text((card_left + 26, panel_top + 16), ">_ NATIJA (OUTPUT):", font=f_header, fill=(74, 222, 128))
        f_out = get_mono_font(28)
        oy = panel_top + 54
        for ol in out_lines:
            if oy + 36 > out_bottom:
                break
            draw.text((card_left + 28, oy), ol[:44], font=f_out, fill=(220, 252, 231))
            oy += 40

    # ─── 3. Subtitrlar (Instagram UI xavfsiz zonasi: y = 1440..1620) ───
    if subtitle_text:
        f_sub = get_sans_font(34, bold=True)
        sub_lines = _wrap_text(draw, subtitle_text, f_sub, WIDTH - 180)[:2]
        sub_h = 34 + len(sub_lines) * 46
        sub_y0 = 1455
        sub_y1 = sub_y0 + sub_h
        draw.rounded_rectangle(
            [70, sub_y0, WIDTH - 70, sub_y1],
            radius=22,
            fill=(15, 23, 42),
            outline=(51, 65, 85),
            width=2,
        )
        sy = sub_y0 + 18
        for sl in sub_lines:
            sb = draw.textbbox((0, 0), sl, font=f_sub)
            sx = (WIDTH - (sb[2] - sb[0])) // 2
            draw.text((sx, sy), sl, font=f_sub, fill=(248, 250, 252))
            sy += 46

    # ─── 4. Pastki Progress Bar va CTA (y = 1650..1720) ───
    f_cta = get_sans_font(24, bold=False)
    cta_txt = "Saqlab qo'ying • Kunlik dasturlash kontenti"
    cb = draw.textbbox((0, 0), cta_txt, font=f_cta)
    draw.text(((WIDTH - (cb[2] - cb[0])) // 2, 1648), cta_txt, font=f_cta, fill=(148, 163, 184))

    pb_y0, pb_y1 = 1696, 1708
    draw.rounded_rectangle([120, pb_y0, WIDTH - 120, pb_y1], radius=6, fill=(30, 41, 59))
    pw = max(16, int((WIDTH - 240) * max(0.0, min(1.0, progress_frac))))
    draw.rounded_rectangle([120, pb_y0, 120 + pw, pb_y1], radius=6, fill=accent)

    return frame


def _find_active_subtitle(subtitles: List[Tuple[float, float, str]], t: float) -> str:
    for s, e, txt in subtitles:
        if s <= t <= e:
            return txt
    return ""


def generate_programming_reel(
    custom_topic: str = "",
    video_format: str = "auto",
    existing_captions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    To'liq 1080x1920 dasturlash Reels videosi (.mp4) va muqova rasmini (.jpg) yaratish.
    Qaytaradi:
      {
        "video_path": Path,
        "cover_path": Path,
        "topic": dict,
        "duration": float,
      }
    """
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = get_ffmpeg_exe()

    print("[IG VIDEO] 1/4 Mavzu va ssenariy tayyorlanmoqda...", flush=True)
    topic_data = generate_programming_topic(
        custom_topic=custom_topic,
        video_format=video_format,
        existing_captions=existing_captions,
    )
    stamp = datetime.datetime.now(TZ_TASHKENT).strftime("%Y%m%d_%H%M%S")
    work_dir = VIDEOS_DIR / f"work_{stamp}"
    work_dir.mkdir(parents=True, exist_ok=True)

    out_video = VIDEOS_DIR / f"reel_{stamp}.mp4"
    out_cover = VIDEOS_DIR / f"cover_{stamp}.jpg"

    try:
        print(f"[IG VIDEO] 2/4 Ovoz va musiqa tayyorlanmoqda ({topic_data['title']})...", flush=True)
        timeline = _assemble_audio_timeline(topic_data, work_dir, ffmpeg_exe)
        total_dur = timeline["total_dur"]

        code_lines = _tokenize_code(topic_data["code"], topic_data["language"])
        total_code_chars = sum(sum(len(seg[0]) for seg in ln) for ln in code_lines)
        base_img, editor_top = _create_base_canvas(topic_data)

        # Muqova rasmi (Cover / Thumbnail): kod to'liq ko'rinadigan holatda
        cover_img = _render_frame(
            base_img=base_img,
            editor_top=editor_top,
            topic_data=topic_data,
            code_lines=code_lines,
            visible_chars=total_code_chars,
            show_cursor=False,
            show_output=(topic_data["format"] == "tip"),
            countdown_remaining=None,
            countdown_frac=0.0,
            quiz_revealed=False,
            subtitle_text="",
            progress_frac=0.0,
        )
        cover_img.save(out_cover, format="JPEG", quality=92)
        del cover_img
        shutil.copy2(out_cover, LATEST_COVER_PATH)

        # Render Free Tier (512 MB RAM, 0.1 CPU) uchun kam xotirali va deadlocksiz
        # ffmpeg concat demuxer: faqat o'zgargan noyob slaydlar saqlanadi!
        print(f"[IG VIDEO] 3/4 Slaydlar yig'ilmoqda ({total_dur:.1f}s)...", flush=True)
        is_quiz = topic_data["format"] == "quiz"
        t_hook_end = timeline["t_hook_end"]
        t_body_start = timeline["t_body_start"]
        t_body_end = timeline["t_body_end"]
        type_start = timeline["t_hook_start"] + 0.4
        type_end = max(type_start + 2.0, t_body_start + (t_body_end - t_body_start) * 0.65)

        # Muhim vaqt nuqtalarini yig'ish (har 0.5s + subtitr + taymer + kod chiqish nuqtalari)
        pts = {0.0, round(total_dur, 3)}
        cur = 0.5
        while cur < total_dur:
            pts.add(round(cur, 3))
            cur += 0.5
        for s_t, e_t, _ in timeline["subtitles"]:
            pts.add(round(max(0.0, min(total_dur, s_t)), 3))
            pts.add(round(max(0.0, min(total_dur, e_t)), 3))
        if is_quiz:
            pts.add(round(t_hook_end, 3))
            pts.add(round(t_body_start, 3))
            for sec in range(1, 6):
                tk = t_hook_end + sec
                if tk < t_body_start:
                    pts.add(round(tk, 3))
        else:
            pts.add(round(min(total_dur, type_start), 3))
            pts.add(round(min(total_dur, type_end), 3))

        sorted_pts = sorted(pts)
        slides_txt_lines = ["ffconcat version 1.0"]
        last_key = None
        last_slide_name = ""
        slide_idx = 0

        for i in range(len(sorted_pts) - 1):
            t0 = sorted_pts[i]
            t1 = sorted_pts[i + 1]
            dur = t1 - t0
            if dur <= 0.02:
                continue
            t = t0

            if is_quiz:
                vis_chars = total_code_chars
                show_cursor = False
                show_out = False
                if t < t_hook_end:
                    cd_rem = None
                    cd_frac = 0.0
                    revealed = False
                elif t < t_body_start:
                    rem_f = max(0.0, t_body_start - t)
                    cd_rem = max(1, min(5, math.ceil(rem_f)))
                    cd_frac = rem_f / max(0.1, (t_body_start - t_hook_end))
                    revealed = False
                else:
                    cd_rem = None
                    cd_frac = 0.0
                    revealed = True
            else:
                if t <= type_start:
                    vis_chars = 0
                elif t >= type_end:
                    vis_chars = total_code_chars
                else:
                    frac = (t - type_start) / (type_end - type_start)
                    # Qadam-baqadam yengil animatsiya (~12-18 noyob slayd)
                    vis_chars = max(1, min(total_code_chars, int(round(total_code_chars * frac / 8.0) * 8)))
                show_cursor = (vis_chars < total_code_chars) and (i % 2 == 0)
                show_out = t >= type_end
                cd_rem = None
                cd_frac = 0.0
                revealed = False

            sub_txt = _find_active_subtitle(timeline["subtitles"], t + min(0.05, dur / 2.0))
            progress_step = int((t / total_dur) * 20)
            cd_bucket = int(cd_frac * 5) if cd_rem is not None else -1
            state_key = (vis_chars, show_cursor, show_out, cd_rem, cd_bucket, revealed, sub_txt, progress_step)

            if state_key != last_key:
                last_slide_name = f"slide_{slide_idx:03d}.jpg"
                slide_idx += 1
                frame = _render_frame(
                    base_img=base_img,
                    editor_top=editor_top,
                    topic_data=topic_data,
                    code_lines=code_lines,
                    visible_chars=vis_chars,
                    show_cursor=show_cursor,
                    show_output=show_out,
                    countdown_remaining=cd_rem,
                    countdown_frac=cd_frac,
                    quiz_revealed=revealed,
                    subtitle_text=sub_txt,
                    progress_frac=t / total_dur,
                )
                frame.save(work_dir / last_slide_name, format="JPEG", quality=90)
                del frame
                last_key = state_key

            slides_txt_lines.append(f"file '{last_slide_name}'")
            slides_txt_lines.append(f"duration {dur:.3f}")

        if last_slide_name:
            slides_txt_lines.append(f"file '{last_slide_name}'")

        del base_img
        gc.collect()

        slides_file = work_dir / "slides.txt"
        slides_file.write_text("\n".join(slides_txt_lines) + "\n", encoding="utf-8")

        ffmpeg_log = work_dir / "ffmpeg.log"
        cmd = [
            ffmpeg_exe, "-y",
            "-loglevel", "error",
            "-nostats",
            "-f", "concat",
            "-safe", "0",
            "-i", str(slides_file.name),
            "-i", str(timeline["audio_path"].name),
            "-vf", "scale=in_range=full:out_range=limited,format=yuv420p",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-tune", "stillimage",
            "-profile:v", "main",
            "-level", "4.0",
            "-pix_fmt", "yuv420p",
            "-color_range", "tv",
            "-colorspace", "bt709",
            "-color_primaries", "bt709",
            "-color_trc", "bt709",
            "-r", "24",
            "-threads", "1",
            "-x264-params", "sync-lookahead=0:rc-lookahead=0:bframes=0:ref=1",
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", str(SAMPLE_RATE),
            "-ac", "2",
            "-movflags", "+faststart",
            "-shortest",
            str(out_video.resolve()),
        ]

        print(f"[IG VIDEO] 4/4 ffmpeg kodlash ({slide_idx} slayd, {total_dur:.1f}s)...", flush=True)
        with open(ffmpeg_log, "wb") as err_fp:
            res_ff = subprocess.run(
                cmd,
                cwd=str(work_dir),
                stdout=subprocess.DEVNULL,
                stderr=err_fp,
                timeout=120,
            )

        if res_ff.returncode != 0 or not out_video.exists():
            stderr_data = ffmpeg_log.read_text(encoding="utf-8", errors="replace") if ffmpeg_log.exists() else ""
            raise RuntimeError(f"ffmpeg xatosi (kod {res_ff.returncode}): {stderr_data[-800:]}")

        shutil.copy2(out_video, LATEST_VIDEO_PATH)
        meta = {
            "video_filename": out_video.name,
            "cover_filename": out_cover.name,
            "title": topic_data["title"],
            "format": topic_data["format"],
            "language": topic_data["language"],
            "caption": topic_data["caption"],
            "duration": round(total_dur, 2),
            "created_at": datetime.datetime.now(TZ_TASHKENT).strftime("%Y-%m-%d %H:%M:%S"),
        }
        LATEST_META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        _cleanup_old_videos(keep_count=5)
        log.info(f"Reels video tayyor: {out_video.name} ({out_video.stat().st_size // 1024} KB)")
        print(f"[IG VIDEO] TAYYOR: {out_video.name} ({out_video.stat().st_size // 1024} KB)", flush=True)
        return {
            "video_path": out_video,
            "cover_path": out_cover,
            "topic": topic_data,
            "duration": total_dur,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def _cleanup_old_videos(keep_count: int = 5):
    """Disk to'lib qolmasligi uchun eski video va muqovalarni tozalash."""
    try:
        reels = sorted(VIDEOS_DIR.glob("reel_*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in reels[keep_count:]:
            old.unlink(missing_ok=True)
        covers = sorted(VIDEOS_DIR.glob("cover_*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in covers[keep_count:]:
            old.unlink(missing_ok=True)
    except Exception:
        pass
