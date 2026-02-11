import os
import asyncio
import aiohttp
import json
import logging
import datetime
from telethon import TelegramClient, events, Button
from telethon.tl.functions.contacts import ImportContactsRequest, DeleteContactsRequest
from telethon.tl.types import InputPhoneContact
from dotenv import load_dotenv

load_dotenv()

# --- LOGGING ---
logging.basicConfig(
    filename='bot_errors.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# --- CONFIG ---
TEST_MODE = True
TEST_PHONE = "+380665066688"
API_ID = int(os.getenv("TG_API_ID", 30771920))
API_HASH = os.getenv("TG_API_HASH", "463d0ff9a5e80cb81b521dcc334d9867")
SESSION_NAME = 'final_universal_session'
BOT_TOKEN = os.getenv("BOT_TOKEN")
FB_TOKEN = (os.getenv("FB_ACCESS_TOKEN") or "").strip()
FB_FORM_ID = (os.getenv("FB_FORM_ID") or "").strip()
OWNER_ID = os.getenv("MANAGER_CHAT_ID")

# --- Clients ---
# Добавлены параметры для стабильного соединения
client_user = TelegramClient(SESSION_NAME, API_ID, API_HASH, connection_retries=None)
client_bot = TelegramClient('bot_session', API_ID, API_HASH).start(bot_token=BOT_TOKEN)

# --- State ---
MANAGERS = set()
LAST_CHECK_TIME = None

def get_processed():
    if os.path.exists("processed.txt"):
        with open("processed.txt", "r") as f:
            return set(line.strip() for line in f)
    return set()

def save_processed(lead_id):
    with open("processed.txt", "a") as f:
        f.write(f"{lead_id}\n")

def load_managers():
    global MANAGERS
    if os.path.exists("managers.json"):
        try:
            with open("managers.json", "r") as f:
                MANAGERS = set(json.load(f))
        except: MANAGERS = set()

def save_managers():
    with open("managers.json", "w") as f:
        json.dump(list(MANAGERS), f)

load_managers()

# --- Handlers ---
@client_bot.on(events.NewMessage(pattern='/start'))
async def start_handler(event):
    chat_id = event.chat_id
    is_owner = OWNER_ID and str(chat_id) == str(OWNER_ID)
    msg = f"👋 Ваш ID: `{chat_id}`\n"
    if is_owner:
        msg += "\n👑 Ви Адмін. Команди:\n`/add_manager ID`\n`/status`"
    await event.respond(msg, parse_mode='html')

@client_bot.on(events.NewMessage(pattern=r'/add_manager (\d+)'))
async def add_manager(event):
    if str(event.chat_id) != str(OWNER_ID): return
    mid = int(event.pattern_match.group(1))
    MANAGERS.add(mid)
    save_managers()
    await event.respond(f"✅ Менеджер {mid} доданий")

@client_bot.on(events.NewMessage(pattern='/status'))
async def status(event):
    processed = len(get_processed())
    last = LAST_CHECK_TIME.strftime("%H:%M:%S") if LAST_CHECK_TIME else "---"
    await event.respond(f"📊 Стан: OK\n🕒 Останній чек: {last}\n📩 Оброблено: {processed}")

@client_bot.on(events.CallbackQuery(pattern=r"copy_viber_(.+)"))
async def copy_viber(event):
    phone = event.pattern_match.group(1).decode()
    await event.respond(f"Номер для Viber: <code>{phone}</code>", parse_mode='html')

# --- Logic ---
async def check_tg(phone, name):
    """Перевірка наявності ТГ та отримання посилання"""
    try:
        clean = "".join(filter(lambda x: x.isdigit() or x == '+', phone))
        if not clean.startswith("+"): clean = "+" + clean
        
        contact = InputPhoneContact(client_id=0, phone=clean, first_name=name, last_name="")
        result = await client_user(ImportContactsRequest([contact]))
        
        if result.users:
            u = result.users[0]
            await client_user(DeleteContactsRequest(id=[u.id]))
            link = f"https://t.me/{u.username}" if u.username else f"tg://user?id={u.id}"
            return link, clean
        return None, clean
    except Exception as e:
        logging.error(f"TG Check Error: {e}")
        return None, phone

async def fetch_fb():
    url = f"https://graph.facebook.com/v21.0/{FB_FORM_ID}/leads?access_token={FB_TOKEN}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, timeout=10) as r:
                return await r.json()
        except Exception as e:
            logging.error(f"FB Request Error: {e}")
            return None

async def check_facebook_loop():
    global LAST_CHECK_TIME
    while True:
        LAST_CHECK_TIME = datetime.datetime.now()
        data = await fetch_fb()
        processed = get_processed()

        if data and 'data' in data:
            for lead in data['data']:
                l_id = lead['id']
                if l_id in processed: continue

                # Парсинг даних
                name, phone, details = "Клієнт", "немає", []
                for f in lead.get('field_data', []):
                    fn, fv = f['name'], ", ".join(f['values'])
                    if 'phone' in fn.lower(): phone = fv
                    if 'name' in fn.lower(): name = fv
                    details.append(f"<b>{fn}</b>: {fv}")

                # Перевірка ТГ
                tg_link, clean_phone = await check_tg(phone, name)
                
                # Кнопки
                buttons = []
                if tg_link:
                    buttons.append([Button.url("🔵 Написати в Telegram", tg_link)])
                buttons.append([Button.inline("🟣 Номер для Viber", data=f"copy_viber_{clean_phone}")])

                # Розсилка
                msg = f"🔥 <b>Новий лід!</b>\n\n" + "\n".join(details)
                recipients = set([int(OWNER_ID)]) if OWNER_ID else set()
                recipients.update(MANAGERS)

                for cid in recipients:
                    try:
                        await client_bot.send_message(cid, msg, buttons=buttons, parse_mode='html')
                    except Exception as e:
                        logging.error(f"Send error to {cid}: {e}")

                save_processed(l_id)
        
        await asyncio.sleep(40) # Пауза між перевірками

async def main():
    print("✅ Бот запущений")
    if not await client_user.is_user_authorized():
        print("⚠️ Юзер-клієнт не авторизований!")
        return
    
    # Запускаємо перевірку ФБ паралельно з ботом
    await asyncio.gather(
        check_facebook_loop(),
        client_bot.run_until_disconnected()
    )

if __name__ == '__main__':
    asyncio.run(main())
