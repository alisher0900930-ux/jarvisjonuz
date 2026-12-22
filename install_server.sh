#!/usr/bin/env bash
# JARVIS — Ubuntu / Debian VPS Avtomatik O'rnatish Skripti
set -e

CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CURRENT_USER="$(whoami)"

echo "=============================================="
echo "   JARVIS TELEGRAM — VPS AVTO O'RNATISH"
echo "=============================================="
echo "Joriy papka: $CURRENT_DIR"
echo "Foydalanuvchi: $CURRENT_USER"

# 1. Tizim paketlarini yangilash va o'rnatish
echo "📦 Tizim paketlari o'rnatilmoqda..."
sudo apt-get update
sudo apt-get install -y python3 python3-pip python3-venv git curl ffmpeg tzdata

# 2. Virtual muhit (venv) yaratish
if [ ! -d "venv" ]; then
    echo "🐍 Python venv yaratilmoqda..."
    python3 -m venv venv
fi

# 3. Kutubxonalarni o'rnatish
echo "📥 Kutubxonalar o'rnatilmoqda..."
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements-server.txt

# 4. Papkalar va fayllar tayyorlash
mkdir -p logs
[ -f jarvis_memory.json ] || echo "{}" > jarvis_memory.json
[ -f jarvis_tasks.json ] || echo "[]" > jarvis_tasks.json

# 5. .env mavjudligini tekshirish
if [ ! -f .env ]; then
    echo "⚠️ DIQQAT: .env fayli topilmadi!"
    if [ -f .env.example ]; then
        cp .env.example .env
        echo "📝 .env.example dan yangi .env yaratildi. API kalitlaringizni kiriting: nano .env"
    fi
fi

# 6. Systemd xizmatini sozlash
SERVICE_PATH="/etc/systemd/system/jarvis.service"
echo "⚙️ Systemd xizmati sozlanmoqda: $SERVICE_PATH ..."

sudo bash -c "cat <<EOF > $SERVICE_PATH
[Unit]
Description=JARVIS AI Telegram Assistant (24/7 Service)
After=network.target

[Service]
Type=simple
User=$CURRENT_USER
WorkingDirectory=$CURRENT_DIR
Environment=PYTHONUNBUFFERED=1
Environment=TZ=Asia/Tashkent
ExecStart=$CURRENT_DIR/venv/bin/python telegram_service.py
Restart=always
RestartSec=5
KillSignal=SIGTERM
TimeoutStopSec=10

[Install]
WantedBy=multi-user.target
EOF"

# 7. Xizmatni qayta yuklash va yoqish
echo "🚀 Xizmat faollashtirilmoqda..."
sudo systemctl daemon-reload
sudo systemctl enable --now jarvis

echo ""
echo "=============================================="
echo "🎉 JARVIS 24/7 tizim xizmati sifatida ishga tushdi!"
echo "Holatni tekshirish:  sudo systemctl status jarvis"
echo "Loglarni kuzatish:   journalctl -u jarvis -f"
echo "Xizmatni to'xtatish: sudo systemctl stop jarvis"
echo "Qayta ishga tushirish: sudo systemctl restart jarvis"
echo "=============================================="
