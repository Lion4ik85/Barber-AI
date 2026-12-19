# Docker-образ бота для Render (Language = Docker, Dockerfile Path = ./Dockerfile),
# Railway або будь-якого VPS. Ключі (GOOGLE_API_KEY, DATABASE_URL) задаються
# в Environment на хостингу, а НЕ в цьому файлі.
# Docker image of the bot for Render (Language = Docker, Dockerfile Path = ./Dockerfile),
# Railway or any VPS. Keys (GOOGLE_API_KEY, DATABASE_URL) go in the host's Environment,
# NOT in this file.

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Спершу бібліотеки (кешуються між збірками) / libraries first (cached between builds)
COPY requirements.txt .
RUN pip install -r requirements.txt

# Потім сам бот / then the bot itself
COPY . .

# Render сам передає порт у PORT; 7860 — для локального запуску
# Render passes the port in PORT; 7860 is for running locally
ENV PORT=7860
EXPOSE 7860

CMD ["python", "bot.py"]
