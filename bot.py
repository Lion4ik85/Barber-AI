# region 🇷🇺 Русский — о файле  (нажми стрелку ▸ слева, чтобы свернуть)
"""
Эталонный бот-консультант (барбершоп «Бритва»)
==============================================
Готовый пример для задания PRACTICE.md — несколько паттернов в одном боте:
RAG (knowledge.txt) + Router (тип вопроса) + Tool Calling (record_lead) +
Structured Output (extract_booking) + Memory (история) + Judge (опц.) + Gradio.

МОДЕЛЬ — переключатель PROVIDER ниже:
  "ollama" — локально, бесплатно (для разработки на своём компьютере).
             Нужна скачанная модель:  ollama pull qwen2.5  (или llama3.2)
  "gemini" — облако Google (для ДЕПЛОЯ на сервер, где Ollama нет). Нужен GOOGLE_API_KEY.

ЗАПИСИ клиентов (см. record_lead): локально — в файл leads.json; на хостинге с
Postgres (задан DATABASE_URL) — в базу, которая переживает перезапуск. Так один и
тот же бот «помнит» записи и на компьютере, и на сервере (Render/Railway).

Запуск локально:  uv run bot.py
"""
# endregion

# region 🇬🇧 English — about this file  (click the ▸ arrow to collapse)
"""
A reference consultant bot (the 'Britva' barbershop)
==============================================
A ready example for the PRACTICE.md assignment — several patterns in one bot:
RAG (knowledge.txt) + Router (question type) + Tool Calling (record_lead) +
Structured Output (extract_booking) + Memory (history) + Judge (opt.) + Gradio.

MODEL — the PROVIDER switch below:
  "ollama" — local, free (for development on your own computer).
             Needs a downloaded model:  ollama pull qwen2.5  (or llama3.2)
  "gemini" — Google cloud (for DEPLOYING to a server, where there's no Ollama). Needs GOOGLE_API_KEY.

Client BOOKINGS (see record_lead): locally — to a leads.json file; on a host with
Postgres (DATABASE_URL is set) — to a database that survives restarts. So the same
bot "remembers" bookings both on your computer and on a server (Render/Railway).

Run locally:  uv run bot.py
"""
# endregion

import os
import sys
import json
import datetime
import threading
from zoneinfo import ZoneInfo

# RU: предохранители
# EN: guards
try:
    import gradio as gr
except ImportError:
    print("\n⚠️  Нет Gradio. Установи:  uv pip install gradio\n")
    sys.exit(1)
try:
    import ollama
except ImportError:
    print("\n⚠️  Нет ollama. Установи:  uv pip install ollama\n")
    sys.exit(1)
from openai import OpenAI       # RU: для облачного Gemini / EN: for the cloud Gemini
from dotenv import load_dotenv

load_dotenv()  # RU: подгружаем ключи из .env / EN: load keys from .env


# ⬇️ РУБИЛЬНИК: "ollama" (локально) | "gemini" (облако — для деплоя на сервер)
# ⬇️ SWITCH: "ollama" (local) | "gemini" (cloud — for deploying to a server)
# RU: стоит "gemini" — так бот готов к деплою (на сервере Ollama нет). Для локальной
#     бесплатной разработки переключи обратно на "ollama".
# EN: set to "gemini" so the bot is deploy-ready (no Ollama on a server). For free
#     local development switch it back to "ollama".
PROVIDER = "gemini"

OLLAMA_MODEL = "qwen2.5"          # RU: локальная модель (ollama pull qwen2.5) / EN: local model
# RU: облачная модель. "lite" — быстрая (доли секунды) и реже перегружена; полная
#     "gemini-flash-latest" умнее, но бывает перегружена (ошибка 503) и отвечает минутами.
# EN: cloud model. "lite" is fast (a fraction of a second) and less often overloaded; the full
#     "gemini-flash-latest" is smarter but gets overloaded (error 503) and can take minutes.
GEMINI_MODEL = "gemini-flash-lite-latest"
# RU: сколько секунд ждать ответа модели, прежде чем сдаться / EN: seconds to wait for the model
GEMINI_TIMEOUT = 30
USE_JUDGE = False                  # RU: включить проверку судьёй (медленнее) / EN: enable judge check (slower)

# RU: база знаний (RAG): факты из файла рядом со скриптом
# EN: knowledge base (RAG): facts from the file next to the script
KNOWLEDGE = open(os.path.join(os.path.dirname(__file__), "knowledge.txt"), encoding="utf-8").read()

# RU: файл, где «помнятся» записи клиентов ЛОКАЛЬНО
# EN: the file where client bookings are "remembered" LOCALLY
LEADS_FILE = os.path.join(os.path.dirname(__file__), "leads.json")

# RU: адрес базы Postgres — хостинг (Render/Railway) задаёт его сам при подключении
#     базы. Есть переменная → пишем в базу (переживёт перезапуск); нет → в файл выше.
# EN: the Postgres address — the host (Render/Railway) sets it automatically when a DB
#     is attached. If present → write to the DB (survives restarts); if not → to the file above.
DATABASE_URL = os.getenv("DATABASE_URL")

# RU: РАСПИСАНИЕ — по нему бот проверяет, свободен ли мастер. Совпадает с knowledge.txt.
#     Часовой пояс салона: сервер (Render) живёт по UTC, а «завтра в 15:00» — по местному.
# EN: SCHEDULE — the bot checks whether a barber is free against it. Matches knowledge.txt.
#     The shop's time zone: the server (Render) runs on UTC, but "tomorrow at 15:00" is local.
SHOP_TZ = ZoneInfo(os.getenv("SHOP_TZ", "Europe/Kyiv"))
MASTERS = ["Артём", "Денис", "Игорь"]
# RU: как имя мастера может прийти от клиента (падежи, украинский, латиница) → каноническое имя
# EN: how a barber's name may come from the client (cases, Ukrainian, Latin) → canonical name
MASTER_STEMS = {
    "артём": "Артём", "артем": "Артём", "artem": "Артём", "artyom": "Артём",
    "денис": "Денис", "denis": "Денис",
    "игор": "Игорь", "ігор": "Игорь", "igor": "Игорь",
}
OPEN_HOUR, CLOSE_HOUR = 10, 21     # RU: пн–сб 10:00–21:00 / EN: Mon–Sat 10:00–21:00
SLOT = datetime.timedelta(minutes=60)  # RU: сколько длится один визит / EN: how long one visit takes
_file_lock = threading.Lock()      # RU: два клиента одновременно не запишутся в один слот / EN: no two clients in one slot at once


def call_model(messages: list[dict]) -> str:
    """
    RU: отправить список сообщений выбранной модели (ollama или gemini) и вернуть текст.
    EN: send a message list to the chosen model (ollama or gemini) and return the text.
    """
    try:
        # ── RU: локально — Ollama / EN: local — Ollama ──
        if PROVIDER == "ollama":
            return ollama.chat(model=OLLAMA_MODEL, messages=messages).message.content

        # ── RU: облако — Gemini (для деплоя) / EN: cloud — Gemini (for deploy) ──
        key = os.getenv("GOOGLE_API_KEY")
        if not key or "..." in key:
            return "⚠️ Нет GOOGLE_API_KEY в .env (нужен для PROVIDER='gemini' / деплоя)."
        # RU: timeout — не ждать вечно; max_retries — пара повторов, если Google перегружен (503)
        # EN: timeout — don't wait forever; max_retries — a couple of retries if Google is overloaded (503)
        client = OpenAI(
            api_key=key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            timeout=GEMINI_TIMEOUT,
            max_retries=2,
        )
        return client.chat.completions.create(model=GEMINI_MODEL, messages=messages).choices[0].message.content
    except Exception as e:
        # RU: пишем ошибку в лог хостинга (Render → Logs), чтобы было видно причину
        # EN: write the error to the host's log (Render → Logs) so the cause is visible
        print(f"[model error] {type(e).__name__}: {e}", flush=True)
        return f"⚠️ Модель не отвечает (PROVIDER={PROVIDER}): {e}"


def to_plain_text(content) -> str:
    """
    RU: Gradio 6 отдаёт content не строкой, а списком блоков вида
        [{"type": "text", "text": "..."}]. Модель ждёт обычную строку —
        эта функция достаёт текст из блоков.
    EN: Gradio 6 gives content not as a string but as a list of blocks like
        [{"type": "text", "text": "..."}]. The model expects a plain string —
        this function pulls the text out of the blocks.
    """
    if isinstance(content, list):
        return "".join(block.get("text", "") for block in content if block.get("type") == "text")
    return content


def ask(prompt: str, system: str = "Ты — помощник.") -> str:
    """
    RU: один вызов модели (вопрос → ответ).
    EN: one model call (question → answer).
    """
    return call_model([
        {"role": "system", "content": system},
        {"role": "user", "content": prompt},
    ])


# RU: ROUTER — определяем тип вопроса
# EN: ROUTER — figure out the question type
def classify(message: str) -> str:
    cat = ask(
        "Определи тип вопроса ОДНИМ словом из списка: цена, запись, общее. "
        f"Верни только слово.\n\nВопрос: {message}"
    ).strip().lower()
    for key in ("цена", "запись", "общее"):
        if key in cat:
            return key
    return "общее"


# RU: TOOL CALLING — реальное действие: СОХРАНЯЕМ запись клиента.
#     Две ветки: локально — в файл leads.json; на хостинге с Postgres — в базу.
# EN: TOOL CALLING — a real action: SAVE the client's booking.
#     Two branches: locally — to leads.json; on a host with Postgres — to the DB.

def now_local() -> datetime.datetime:
    """RU: текущее время салона (без tz, как в базе) / EN: the shop's current time (naive, like in the DB)."""
    return datetime.datetime.now(SHOP_TZ).replace(tzinfo=None, second=0, microsecond=0)


def normalize_master(raw) -> str | None:
    """
    RU: «Артёму», «Ігоря», «Denis» → каноническое имя мастера; не узнали — None.
    EN: 'Артёму', 'Ігоря', 'Denis' → the canonical barber name; not recognised — None.
    """
    s = str(raw or "").strip().lower()
    for stem, master in MASTER_STEMS.items():
        if stem in s:
            return master
    return None


def parse_slot(date_str, time_str) -> datetime.datetime | None:
    """RU: "2026-12-21" + "15:00" → datetime; мусор → None / EN: date + time strings → datetime; junk → None."""
    try:
        return datetime.datetime.strptime(f"{date_str} {time_str}".strip(), "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None


def slot_problem(dt: datetime.datetime) -> str | None:
    """
    RU: можно ли вообще записаться на это время (выходной, нерабочие часы, прошлое). None — можно.
    EN: whether this time is bookable at all (day off, outside hours, in the past). None — it is.
    """
    if dt.weekday() == 6:
        return "в воскресенье салон не работает"
    opens = dt.replace(hour=OPEN_HOUR, minute=0)
    closes = dt.replace(hour=CLOSE_HOUR, minute=0)
    if dt < opens or dt + SLOT > closes:
        return f"это нерабочее время (запись с {OPEN_HOUR}:00 до {CLOSE_HOUR - 1}:00)"
    if dt <= now_local():
        return "это время уже прошло"
    return None


def _overlaps(a: datetime.datetime, b: datetime.datetime) -> bool:
    """RU: два визита по SLOT минут пересекаются / EN: two SLOT-long visits overlap."""
    return abs(a - b) < SLOT


def _decide(existing: list, master_pref: str | None, dt: datetime.datetime) -> dict:
    """
    RU: ГЛАВНАЯ ПРОВЕРКА. existing — записи этого дня [(мастер, время)].
        Свободен нужный мастер (или любой, если клиенту всё равно) → {"ok": True, "master": ...};
        занято → {"ok": False, "free": [свободное время в этот день]}.
    EN: THE MAIN CHECK. existing — that day's bookings [(barber, time)].
        The wanted barber (or any, if the client doesn't mind) is free → {"ok": True, "master": ...};
        taken → {"ok": False, "free": [free times that day]}.
    """
    candidates = [master_pref] if master_pref else MASTERS

    def free_master(t):
        for m in candidates:
            if not any(em == m and et and _overlaps(et, t) for em, et in existing):
                return m
        return None

    master = free_master(dt)
    if master:
        return {"ok": True, "master": master}
    # RU: подсказываем клиенту свободное время в тот же день (по часу) / EN: suggest free times that day (hourly)
    free = []
    t = dt.replace(hour=OPEN_HOUR, minute=0)
    while t + SLOT <= dt.replace(hour=CLOSE_HOUR, minute=0):
        if t > now_local() and free_master(t):
            free.append(t.strftime("%H:%M"))
        t += SLOT
    return {"ok": False, "free": free}


def _book_in_file(name, service, master_pref, dt) -> dict:
    """
    RU: проверить слот и записать в leads.json (локальная разработка).
    EN: check the slot and save to leads.json (local dev).
    """
    with _file_lock:
        leads = []
        if os.path.exists(LEADS_FILE):
            try:
                leads = json.load(open(LEADS_FILE, encoding="utf-8"))
            except Exception:
                leads = []
        existing = [(l.get("master"), parse_slot(*(l.get("appointment_at") or " ").split(" ", 1)))
                    for l in leads]
        decision = _decide([(m, t) for m, t in existing if t and t.date() == dt.date()], master_pref, dt)
        if decision["ok"]:
            leads.append({
                "name": name,
                "service": service,
                "master": decision["master"],
                "appointment_at": dt.strftime("%Y-%m-%d %H:%M"),
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            })
            json.dump(leads, open(LEADS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        return decision


def _book_in_db(name, service, master_pref, dt) -> dict:
    """
    RU: проверить слот и записать в Postgres. Всё в ОДНОЙ транзакции под блокировкой таблицы:
        иначе два клиента одновременно увидят «свободно» и оба запишутся.
    EN: check the slot and save to Postgres. All in ONE transaction under a table lock:
        otherwise two clients at the same moment both see "free" and both get booked.
    """
    import psycopg2  # RU: клиент Postgres (из requirements.txt) / EN: Postgres client (from requirements.txt)
    conn = psycopg2.connect(DATABASE_URL)
    try:
        # RU: with conn — сам зафиксирует изменения (commit) при успехе
        # EN: with conn — auto-commits the changes on success
        with conn, conn.cursor() as cur:
            # RU: таблица создаётся один раз; старой таблице добавляем колонки мастера и времени
            # EN: the table is created once; an older table gets the barber and time columns
            cur.execute(
                "CREATE TABLE IF NOT EXISTS leads ("
                "id SERIAL PRIMARY KEY, name TEXT, service TEXT, "
                "created_at TIMESTAMP DEFAULT NOW())"
            )
            cur.execute("ALTER TABLE leads ADD COLUMN IF NOT EXISTS master TEXT, "
                        "ADD COLUMN IF NOT EXISTS appointment_at TIMESTAMP")
            # RU: второй замок на уровне базы: один мастер — одно начало визита
            # EN: a second lock at the DB level: one barber — one visit start time
            cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS leads_master_slot_uniq "
                        "ON leads (master, appointment_at)")
            # RU: пока мы проверяем и пишем, другие записи ждут своей очереди
            # EN: while we check and write, other bookings wait their turn
            cur.execute("LOCK TABLE leads IN SHARE ROW EXCLUSIVE MODE")
            # RU: %s — безопасная подстановка (защита от SQL-инъекций), НЕ f-строка
            # EN: %s — safe parameter substitution (SQL-injection safe), NOT an f-string
            cur.execute("SELECT master, appointment_at FROM leads WHERE appointment_at::date = %s",
                        (dt.date(),))
            decision = _decide(cur.fetchall(), master_pref, dt)
            if decision["ok"]:
                cur.execute(
                    "INSERT INTO leads (name, service, master, appointment_at) VALUES (%s, %s, %s, %s)",
                    (name, service, decision["master"], dt),
                )
        return decision
    finally:
        conn.close()


# RU: метка успешной записи в ответе бота — по ней видно, что в этом разговоре клиент уже записан
# EN: the successful-booking mark in the bot's reply — shows the client is already booked in this conversation
BOOKED_MARK = "✅ Готово! Записал:"


def record_lead(name: str, service: str, master_pref: str | None, dt: datetime.datetime) -> dict:
    """
    RU: записать клиента, ТОЛЬКО если мастер свободен. Возвращает решение _decide.
    EN: book the client ONLY if the barber is free. Returns the _decide decision.
    """
    # RU: есть база (на хостинге) — пишем в неё; иначе — в файл (локально)
    # EN: a DB is present (on the host) — write to it; otherwise — to a file (locally)
    if DATABASE_URL:
        decision = _book_in_db(name, service, master_pref, dt)
        where = "базу Postgres / Postgres DB"
    else:
        decision = _book_in_file(name, service, master_pref, dt)
        where = "файл leads.json / the leads.json file"
    if decision["ok"]:
        print(f"   📒 [CRM] Записан клиент: {name} — {service}, мастер {decision['master']}, "
              f"{dt:%Y-%m-%d %H:%M} (хранилище: {where})")
    else:
        print(f"   📒 [CRM] Занято: {master_pref or 'все мастера'} на {dt:%Y-%m-%d %H:%M}")
    return decision


# RU: STRUCTURED OUTPUT — достаём имя+услугу строгим JSON.
#     Смотрим ВСЕ сообщения клиента: имя он часто называет не в том же сообщении, что и услугу.
# EN: STRUCTURED OUTPUT — pull name+service as strict JSON.
#     We look at ALL the client's messages: the name often comes in a different message than the service.
def extract_booking(text: str) -> dict:
    # RU: модели нужна сегодняшняя дата, чтобы понять «завтра» и «в пятницу»
    # EN: the model needs today's date to understand "tomorrow" and "on Friday"
    today = now_local()
    raw = ask(
        "Извлеки из сообщений клиента данные для записи в барбершоп. Верни СТРОГО JSON вида "
        '{"name": "...", "service": "...", "master": "...", "date": "YYYY-MM-DD", "time": "HH:MM"}. '
        f"Сегодня {today:%Y-%m-%d}, {['понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота', 'воскресенье'][today.weekday()]}, "
        f"сейчас {today:%H:%M}. Относительные даты («завтра», «в пятницу») переведи в YYYY-MM-DD, "
        "время — в 24-часовой формат HH:MM. master — имя мастера, если клиент его назвал; "
        "если мастер любой или не назван — null. Если клиент менял дату, время или мастера — "
        "бери ПОСЛЕДНИЙ вариант. Бери только то, что сказал сам клиент; если чего-то нет — поставь null. "
        f"Только JSON.\n\nСообщения клиента:\n{text}"
    )
    start, end = raw.find("{"), raw.rfind("}")
    try:
        return json.loads(raw[start:end + 1])
    except Exception:
        return {}


# RU: JUDGE — проверка ответа (опционально)
# EN: JUDGE — check the answer (optional)
def judge(question: str, answer: str) -> bool:
    verdict = ask(
        "Ответ вежливый и по делу? Первой строкой строго ДА или НЕТ.\n"
        f"Вопрос: {question}\nОтвет: {answer}"
    )
    first = verdict.strip().upper()
    return first.startswith("ДА") or first.startswith("YES")


# RU: главная функция чата (Gradio вызывает её на каждое сообщение)
# EN: the main chat function (Gradio calls it on every message)
def chat(message, history):
    # RU: 1) Router — тип вопроса / EN: 1) Router — the question type
    category = classify(message)

    # RU: 2) RAG + роль — системный промпт с фактами
    # EN: 2) RAG + role — system prompt with the facts
    # RU: язык ответа просим зеркалить явно и настойчиво (мягкой фразы слабой
    #     модели не хватает — она сваливается в русский на английский вопрос).
    # EN: we ask to mirror the reply language firmly (a soft line isn't enough
    #     for a weak model — it slips into Russian on an English question).
    system = (
        "Ты — вежливый администратор барбершопа «Бритва». "
        "ВАЖНОЕ ПРАВИЛО: всегда отвечай СТРОГО на языке последнего сообщения клиента. "
        "Украинский вопрос — украинский ответ. Английский вопрос — английский ответ. "
        "Русский вопрос — русский ответ. Отвечай на любом языке клиента, никогда не отказывай из-за языка. "
        "Отвечай ТОЛЬКО по фактам ниже; если факта нет — честно скажи. "
        "Будь краток и дружелюбен.\n\nФАКТЫ:\n" + KNOWLEDGE
    )
    # RU: 3) Memory — история разговора (нормализуем формат Gradio 6 в простые строки)
    # EN: 3) Memory — the conversation history (normalize Gradio 6 format to plain strings)
    normalized_history = [{"role": m["role"], "content": to_plain_text(m["content"])} for m in history]

    # RU: 4) Tool Calling — СОХРАНЯЕМ клиента, как только за весь разговор набрались имя и услуга.
    #     Записываемся, если клиент просит записать сейчас ИЛИ просил раньше в этом разговоре
    #     (имя часто приходит отдельным сообщением). Уже записали в этом разговоре — второй раз не пишем.
    #     Сохраняем ДО ответа модели, чтобы она знала, что запись уже сделана.
    # EN: 4) Tool Calling — SAVE the client as soon as the whole conversation has a name and a service.
    #     We book if the client asks now OR asked earlier in this conversation (the name often
    #     comes in a separate message). Already booked in this conversation — don't write again.
    #     We save BEFORE the model answers, so it knows the booking is done.
    user_texts = [m["content"] for m in normalized_history if m["role"] == "user"] + [message]
    wants_booking = category == "запись" or any(
        w in t.lower() for t in user_texts for w in ("запис", "book", "appointment")
    )
    already_booked = any(
        m["role"] == "assistant" and BOOKED_MARK in m["content"] for m in normalized_history
    )
    booked_line = ""
    if wants_booking and not already_booked:
        data = extract_booking("\n".join(user_texts))
        # RU: без имени, услуги, даты и времени записывать нельзя — нечего проверять на занятость
        # EN: no booking without a name, service, date and time — there'd be nothing to check for conflicts
        missing = [label for key, label in (("name", "имя"), ("service", "услуга"),
                                            ("date", "дата"), ("time", "время")) if not data.get(key)]
        master_pref = normalize_master(data.get("master"))
        dt = parse_slot(data.get("date"), data.get("time")) if not missing else None
        if missing:
            system += (f"\n\nКлиент хочет записаться. Не хватает: {', '.join(missing)}. Вежливо уточни "
                       f"именно это. Мастера: {', '.join(MASTERS)} (можно к любому свободному). "
                       "НЕ говори, что клиент записан, — записи ещё нет.")
        elif data.get("master") and not master_pref:
            system += (f"\n\nКлиент назвал мастера «{data['master']}», такого у нас нет. НЕ записывай. "
                       f"Предложи выбрать из: {', '.join(MASTERS)} — или любого свободного.")
        elif not dt or slot_problem(dt):
            reason = slot_problem(dt) if dt else "не удалось понять дату и время"
            system += (f"\n\nНа это время записать нельзя: {reason}. НЕ записывай и НЕ говори, что клиент "
                       "записан. Объясни причину и попроси выбрать другое время "
                       f"(пн–сб {OPEN_HOUR}:00–{CLOSE_HOUR}:00).")
        else:
            try:
                decision = record_lead(data["name"], data["service"], master_pref, dt)
                when = dt.strftime("%d.%m.%Y %H:%M")
                if decision["ok"]:
                    booked_line = (f"{BOOKED_MARK} {data['name']} — {data['service']}, "
                                   f"мастер {decision['master']}, {when}.")
                    # RU: формулируем как задание, а не как готовую фразу — иначе слабая модель
                    #     копирует её клиенту дословно (и по-русски)
                    # EN: phrase it as a task, not a ready sentence — otherwise a weak model
                    #     copies it to the client verbatim (and in Russian)
                    system += (f"\n\nСЛУЖЕБНО (не цитируй): клиент {data['name']} успешно записан на услугу "
                               f"«{data['service']}» к мастеру {decision['master']} на {when}. Своими словами, "
                               "на языке клиента, коротко и тепло поблагодари и подтверди запись. "
                               "Данные больше не спрашивай.")
                else:
                    who = f"мастер {master_pref} занят" if master_pref else "все мастера заняты"
                    free = ", ".join(decision["free"]) or "свободного времени в этот день нет"
                    system += (f"\n\nСЛУЖЕБНО (не цитируй): на {when} {who}. Запись НЕ сделана — НЕ говори, "
                               f"что клиент записан. Извинись и предложи свободное время в этот день: {free}"
                               ", или другой день"
                               + (", или другого мастера." if master_pref else "."))
            except Exception as e:
                # RU: база недоступна — пишем причину в лог и честно говорим клиенту
                # EN: the DB is unavailable — log the cause and tell the client honestly
                print(f"[booking error] {type(e).__name__}: {e}", flush=True)
                system += ("\n\nЗапись НЕ удалось сохранить из-за технического сбоя. "
                           "Извинись и предложи записаться по телефону или повторить позже.")
    elif already_booked:
        system += "\n\nКлиент уже записан в этом разговоре — повторно не записывай и не переспрашивай данные."

    messages = [{"role": "system", "content": system}] + normalized_history + [{"role": "user", "content": message}]
    answer = call_model(messages)
    # RU: страховка — если модель всё же скопировала служебную пометку, убираем эти строки
    # EN: a safety net — if the model still copied the internal note, drop those lines
    answer = "\n".join(
        line for line in answer.splitlines() if "СЛУЖЕБНО" not in line and "СОХРАНЕН" not in line
    ).strip()
    if booked_line:
        answer = (answer + "\n\n" + booked_line).strip()

    # RU: 5) Judge (опц.) — при провале переписываем ответ
    # EN: 5) Judge (opt.) — rewrite the answer if it fails
    if USE_JUDGE and not judge(message, answer):
        answer = ask(f"Перепиши вежливее и по делу:\n{answer}", system=system)

    return answer


if __name__ == "__main__":
    # RU: server_name/server_port — чтобы работало и локально, и на хостинге:
    #     хостинг (Render/Railway) сам передаёт порт в переменной PORT; локально её нет → 7860.
    # EN: server_name/server_port — so it works both locally and on a host:
    #     the host (Render/Railway) passes the port in the PORT env var; locally it's absent → 7860.
    gr.ChatInterface(
        chat,
        title="Барбершоп «Бритва» — AI-администратор  /  'Britva' Barbershop — AI receptionist",
        description="Спросите про услуги, цены или запишитесь.  /  Ask about services, prices, or make a booking.",
    ).launch(
        server_name="0.0.0.0",
        server_port=int(os.environ.get("PORT", 7860)),
    )
