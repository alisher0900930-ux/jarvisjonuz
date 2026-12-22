#!/usr/bin/env bash
# JARVIS — Docker orqali 1 buyruq bilan serverda ishga tushirish skripti
set -e

echo "=============================================="
echo "   JARVIS TELEGRAM — DOCKER DEPLOY SCRIPT"
echo "=============================================="

# 1. Docker fayllarni papka qilib olmasligi uchun oldindan mavjudligini ta'minlash
[ -f jarvis_memory.json ] || echo "{}" > jarvis_memory.json
[ -f jarvis_tasks.json ] || echo "[]" > jarvis_tasks.json
[ -f jarvis_user.session ] || touch jarvis_user.session
mkdir -p logs

# 2. .env faylini tekshirish
if [ ! -f .env ]; then
    echo "⚠️ DIQQAT: .env fayli topilmadi!"
    if [ -f .env.example ]; then
        cp .env.example .env
        echo "📝 .env.example dan yangi .env yaratildi. Iltimos, unga API kalitlaringizni kiriting: nano .env"
        exit 1
    fi
fi

# 3. Docker compose orqali fon rejimida qurish va ishga tushirish
echo "🚀 Docker konteyner qurilmoqda va ishga tushirilmoqda..."
docker compose up -d --build

echo ""
echo "=============================================="
echo "✅ JARVIS 24/7 rejimda muvaffaqiyatli ishga tushdi!"
echo "📋 Jonli loglarni kuzatish uchun buyruq:"
echo "   docker compose logs -f"
echo "⏹️ To'xtatish uchun: docker compose down"
echo "🔄 Qayta ishga tushirish: docker compose restart"
echo "=============================================="
