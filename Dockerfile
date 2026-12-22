FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Tashkent

# Tizim paketlari: audio (ffmpeg), vaqt mintaqasi (tzdata) va tarmoq vositalari
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    ffmpeg \
    fonts-dejavu-core \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Talab qilinadigan python kutubxonalari
COPY requirements-server.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Loyiha fayllarini nusxalash
COPY . .

# Loglar papkasini yaratish
RUN mkdir -p /app/logs

# Telegram 24/7 xizmatini ishga tushirish
CMD ["python", "telegram_service.py"]
