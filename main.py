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
client_user = TelegramClient(SESSION_NAME, API_ID, API_HASH)
client_bot = TelegramClient('bot_session', API_ID, API_HASH)

# --- State ---
pending_leads = {}  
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

# --- Manager Management ---
def load_managers():
    global MANAGERS
    if os.path.exists("managers.json"):
        try:
            with open("managers.json", "r") as f:
                MANAGERS = set(json.load(f))
        except Exception as e:
            logging.error(f"Error loading managers: {e}")
    else:
        MANAGERS = set()

def save_managers():
    try:
        with open("managers.json", "w") as f:
            json.dump(list(MANAGERS), f)
    except Exception as e:
        logging.error(f"Error saving managers: {e}")

load_managers()

# --- Bot Handlers ---
@client_bot.on(events.NewMessage(pattern='/start'))
async def start_handler(event):
    chat_id = event.chat_id
    is_owner = OWNER_ID and str(chat_id) == str(OWNER_ID)
    is_manager = chat_id in MANAGERS
    
    msg = f"👋 Привіт! Ваш ID: `{chat_id}`\n"
    if is_owner:
        msg += "\n👑 <b>Ви ВЛАСНИК.</b>\n➕ `/add_manager ID`\n➖ `/del_manager ID`\n📋 `/managers`"
    elif is_manager:
        msg += "\n💼 <b>Ви МЕНЕДЖЕР.</b>"
    else:
        msg += "\nДоступу немає. Надішліть ID адміну."
    await event.respond(msg, parse_mode='html')

@client_bot.on(events.NewMessage(pattern=r'/add_manager(?: (?P<id>\d+))?'))
async def add_manager_handler(event):
    if not (OWNER_ID and str(event.chat_id) == str(OWNER_ID)): return
    new_id = int(event.pattern_match.group('id')) if event.pattern_match.group('id') else None
    if not new_id and event.is_reply:
        new_id = (await event.get_reply_message()).sender_id
    
    if new_id:
        MANAGERS.add(new_id)
        save_managers()
        await event.respond(f"✅ Менеджер `{new_id}` доданий.")

@client_bot.on(events.NewMessage(pattern='/status'))
async def status_handler(event):
    if not (OWNER_ID and str(event.chat_id) == str(OWNER_ID)): return
    last_check = LAST_CHECK_TIME.strftime("%H:%M:%S") if LAST_CHECK_TIME else "Немає даних"
    await event.respond(f"📊 <b>Статус:</b>\n✅ Працює\n🕒 Останній чек: {last_check}\n👥 Менеджерів: {len(MANAGERS)}", parse_mode='html')

@client_bot.on(events.CallbackQuery(pattern=r"viber_(.+)"))
async def viber_handler(event):
    phone = event.pattern_match.group(1).decode()
    await event.respond(f"Контакт для Viber: <code>{phone}</code>", parse_mode='html')

# --- Logic ---
async def check_telegram_availability(phone, name):
    try:
        clean_phone = "".join(filter(lambda x: x.isdigit() or x == '+', phone))
        if not clean_phone.startswith("+"): clean_phone = "+" + clean_phone
        
        contact = InputPhoneContact(client_id=0, phone=clean_phone, first_name=name, last_name="")
        result = await client_user(ImportContactsRequest([contact]))
        
        if result.users:
            user = result.users[0]
            await client_user(DeleteContactsRequest(id=[user.id]))
            return (f"https://t.me/{user.username}" if user.username else f"tg://user?id={user.id}"), clean_phone
        return None, clean_phone
    except Exception as e:
        logging.error(f"TG Check Error: {e}")
        return None, phone

async def broadcast_notification(html_text, buttons=None, photo_path=None):
    recipients = set([int(OWNER_ID)]) if OWNER_ID else set()
    recipients.update(MANAGERS)
    
    for chat_id in recipients:
        try:
            if photo_path and os.path.exists(photo_path):
                await client_bot.send_file(chat_id, photo_path, caption=html_text, buttons=buttons, parse_mode='html')
            else:
                await client_bot.send_message(chat_id, html_text, buttons=buttons, parse_mode='html')
        except Exception as e:
            logging.error(f"Broadcast error to {chat_id}: {e}")

async def fetch_facebook_data_async():
    url = f"https://graph.facebook.com/v21.0/{FB_FORM_ID}/leads?access_token={FB_TOKEN}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, timeout=15) as resp:
                return await resp.json()
        except Exception as e:
            return {"error": {"message": str(e)}}

async def check_facebook():
    global LAST_CHECK_TIME
    LAST_CHECK_TIME = datetime.datetime.now()
    processed_leads = get_processed()
    
    response = await fetch_facebook_data_async()
    if "error" in response:
        logging.error(f"FB API Error: {response['error']['message']}")
        return

    for lead in response.get('data', []):
        l_id = lead['id']
        if l_id in processed_leads: continue

        name, phone = "Клієнт", "не знайдено"
        formatted_answers = []
        for f in lead.get('field_data', []):
            f_name, f_val = f['name'], ", ".join(f['values'])
            if 'name' in f_name.lower(): name = f_val
            if 'phone' in f_name.lower(): phone = f_val
            formatted_answers.append(f"<b>{f_name}</b>: {f_val}")

        tg_link, clean_phone = await check_telegram_availability(phone, name)
        
        buttons = [[Button.url("🔵 Telegram", tg_link)]] if tg_link else [[Button.inline("🟣 Viber", data=f"viber_{clean_phone}")]]
        
        msg = f"<b>Новий лід!</b>\n\n<blockquote>" + "\n".join(formatted_answers) + "</blockquote>"
        await broadcast_notification(msg, buttons, "Group 1178.png")
        save_processed(l_id)

async def fb_polling_loop():
    """Фонова задача для перевірки Фейсбуку"""
    while True:
        try:
            # Перевірка з'єднання клієнтів
            if not client_bot.is_connected(): await client_bot.connect()
            if not client_user.is_connected(): await client_user.connect()
            
            await check_facebook()
        except Exception as e:
            logging.error(f"Критична помилка циклу: {e}")
        await asyncio.sleep(30) # Перевірка раз на 30 секунд

async def main():
    # Стартуємо обидва клієнта
    await client_user.start()
    await client_bot.start(bot_token=BOT_TOKEN)
    
    print("🚀 Бот та Юзер-клієнт запущені!")
    
    # Запускаємо два процеси одночасно: цикл FB та очікування подій боту
    await asyncio.gather(
        fb_polling_loop(),
        client_bot.run_until_disconnected()
    )

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
