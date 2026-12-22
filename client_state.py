"""
JARVIS — Telegram Client State Singleton
Ushbu modul Telethon client obyektini barcha modullar (telegram_service, tools, brain)
o'rtasida yagona nusxada bo'lishishini ta'minlaydi va 'database is locked' xatosini yo'qotadi.
"""

client = None
loop = None

def set_active(c, l):
    global client, loop
    client = c
    loop = l

def get_client():
    return client

def get_loop():
    return loop
