import os
import asyncio
import requests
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
    level=logging.ERROR,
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
OWNER_ID = os.getenv("MANAGER_CHAT_ID") # Treat the original ID as the Owner

# --- Clients ---
client_user = TelegramClient(SESSION_NAME, API_ID, API_HASH)
client_bot = TelegramClient('bot_session', API_ID, API_HASH).start(bot_token=BOT_TOKEN)

# --- State ---
pending_leads = {}  # Store lead data: {lead_id: lead_data}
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
            print(f"Error loading managers: {e}")
            MANAGERS = set()
    else:
        MANAGERS = set()

def save_managers():
    try:
        with open("managers.json", "w") as f:
            json.dump(list(MANAGERS), f)
    except Exception as e:
        print(f"Error saving managers: {e}")

# Load managers on startup
load_managers()

# --- Bot Handlers ---
@client_bot.on(events.NewMessage(pattern='/start'))
async def start_handler(event):
    chat_id = event.chat_id
    
    msg = f"👋 Привіт! Ваш ID: `{chat_id}`\n"
    
    is_owner = OWNER_ID and str(chat_id) == str(OWNER_ID)
    is_manager = chat_id in MANAGERS
    
    if is_owner:
        msg += "\n👑 <b>Ви ВЛАСНИК бота.</b>\n\n"
        msg += "<b>Команди адміна:</b>\n"
        msg += "➕ Додати менеджера: `/add_manager ID`\n"
        msg += "➖ Видалити менеджера: `/del_manager ID`\n"
        msg += "📋 Список менеджерів: `/managers`\n"
    elif is_manager:
        msg += "\n💼 <b>Ви МЕНЕДЖЕР.</b>\nВи будете отримувати повідомлення про нові ліди."
    else:
        msg += "\nСкопіюйте ID і надішліть власнику для надання доступу."

    await event.respond(msg, parse_mode='html')

@client_bot.on(events.NewMessage(pattern=r'/add_manager(?: (?P<id>\d+))?'))
async def add_manager_handler(event):
    chat_id = event.chat_id
    if not (OWNER_ID and str(chat_id) == str(OWNER_ID)):
        return # Ignore non-owners
        
    new_manager_id = None
    
    # Check if ID provided in command
    if event.pattern_match.group('id'):
        new_manager_id = int(event.pattern_match.group('id'))
    # Check if reply
    elif event.is_reply:
        reply = await event.get_reply_message()
        new_manager_id = reply.sender_id
        
    if not new_manager_id:
        await event.respond("⚠️ Будь ласка, вкажіть ID або зробіть реплаєм на повідомлення.\nПриклад: `/add_manager 123456`")
        return
    
    if new_manager_id in MANAGERS:
        await event.respond(f"⚠️ Користувач `{new_manager_id}` вже є менеджером.")
    else:
        MANAGERS.add(new_manager_id)
        save_managers()
        await event.respond(f"✅ Користувача `{new_manager_id}` додано до списку менеджерів.")

@client_bot.on(events.NewMessage(pattern=r'/del_manager(?: (?P<id>\d+))?'))
async def del_manager_handler(event):
    chat_id = event.chat_id
    if not (OWNER_ID and str(chat_id) == str(OWNER_ID)):
        return
        
    manager_id = None
    
    if event.pattern_match.group('id'):
        manager_id = int(event.pattern_match.group('id'))
    elif event.is_reply:
        reply = await event.get_reply_message()
        manager_id = reply.sender_id
        
    if not manager_id:
        await event.respond("⚠️ Вкажіть ID для видалення.\nПриклад: `/del_manager 123456`")
        return
    
    if manager_id in MANAGERS:
        MANAGERS.remove(manager_id)
        save_managers()
        await event.respond(f"🗑️ Користувача `{manager_id}` видалено.")
    else:
        await event.respond(f"⚠️ Користувача `{manager_id}` немає в списку менеджерів.")

@client_bot.on(events.NewMessage(pattern='/status'))
async def status_handler(event):
    chat_id = event.chat_id
    if not (OWNER_ID and str(chat_id) == str(OWNER_ID)):
        return

    # Read last few errors
    errors = "Немає помилок."
    if os.path.exists("bot_errors.log"):
        try:
            with open("bot_errors.log", "r") as f:
                lines = f.readlines()
                if lines:
                    errors = "".join(lines[-5:])
        except:
            errors = "Не вдалося прочитати лог."

    last_check = LAST_CHECK_TIME.strftime("%H:%M:%S") if LAST_CHECK_TIME else "Ще не перевірялось"
    
    msg = (
        f"📊 <b>Статус Бота</b>\n\n"
        f"✅ Бот працює\n"
        f"🕒 Остання перевірка FB: <code>{last_check}</code>\n"
        f"📂 Оброблено лідів: <code>{len(get_processed())}</code>\n"
        f"👥 Менеджерів: <code>{len(MANAGERS)}</code>\n\n"
        f"<b>📝 Останні помилки:</b>\n<pre>{errors}</pre>"
    )
    await event.respond(msg, parse_mode='html')

@client_bot.on(events.NewMessage(pattern='/managers'))
async def list_managers_handler(event):
    chat_id = event.chat_id
    if not (OWNER_ID and str(chat_id) == str(OWNER_ID)):
        return

    if not MANAGERS:
        await event.respond("📋 Список менеджерів порожній.")
    else:
        msg = "<b>📋 Список менеджерів:</b>\n"
        for mid in MANAGERS:
            msg += f"- <code>{mid}</code>\n"
        await event.respond(msg, parse_mode='html')

@client_bot.on(events.CallbackQuery(pattern=r"approve_(.+)"))
async def approve_handler(event):
    lead_id = event.pattern_match.group(1).decode()
    
    if lead_id not in pending_leads:
        # Check if already processed
        if lead_id in get_processed():
            await event.answer("✅ Цей лід вже був успішно оброблений.", alert=True)
            await event.edit("✅ Лід вже оброблений.")
        else:
            await event.answer("⚠️ Цей лід вже застарів або не знайдений.", alert=True)
        return

    lead_data = pending_leads.pop(lead_id)
    await event.edit(f"✅ Лід {lead_data['name']} ПІДТВЕРДЖЕНО. Обробка...")
    
    # Process the lead using user client
    try:
        await process_lead_user(lead_data)
        await event.respond(f"✅ Повідомлення для {lead_data['name']} успішно відправлено!")
    except Exception as e:
        await event.respond(f"❌ Помилка при відправці: {e}")

@client_bot.on(events.CallbackQuery(pattern=r"reject_(.+)"))
async def reject_handler(event):
    lead_id = event.pattern_match.group(1).decode()
    if lead_id in pending_leads:
        del pending_leads[lead_id]
        save_processed(lead_id)
    await event.edit("❌ Лід ВІДХИЛЕНО.")

@client_bot.on(events.CallbackQuery(pattern=r"viber_(.+)"))
async def viber_handler(event):
    phone = event.pattern_match.group(1).decode()
    await event.answer("Номер скопійовано!", alert=False)
    await event.respond(f"<code>{phone}</code>", parse_mode='html')

# --- Logic ---
async def check_telegram_availability(phone, name):
    try:
        clean_phone = phone.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
        if not clean_phone.startswith("+"):
            clean_phone = "+" + clean_phone
            
        contact = InputPhoneContact(client_id=0, phone=clean_phone, first_name=name, last_name="")
        result = await client_user(ImportContactsRequest([contact]))
        
        user_info = None
        if result.users:
            user = result.users[0]
            # Clean up contact list
            await client_user(DeleteContactsRequest(id=[user.id]))
            
            if user.username:
                user_info = f"https://t.me/{user.username}"
            else:
                user_info = f"tg://user?id={user.id}"
                
        return user_info, clean_phone
    except Exception as e:
        print(f"Check TG Error: {e}")
        return None, phone

async def process_lead_user(lead_data):
    target_phone = TEST_PHONE if TEST_MODE else lead_data['phone']
    name = lead_data['name']
    
    # Add contact
    contact = InputPhoneContact(client_id=0, phone=target_phone, first_name=name, last_name="TEST" if TEST_MODE else "")
    await client_user(ImportContactsRequest([contact]))
    await asyncio.sleep(1)

    # Message
    message = (
        f"Вітаю!\n"
        f"Мене звати Анастасія, ви залишали заявку на просування бізнесу в TikTok.\n\n"
        f"Маю кілька запитань, які допоможуть краще зрозуміти ваш бізнес і подбирати найбільш результативний формат співпраці 😊\n\n"
        f"Будь ласка, надішліть посилання на ваші актуальні соціальні мережі."
    )

    if TEST_MODE:
        message += f"\n\n--- ТЕСТОВА ІНФО ---\nСправжній номер ліда: {lead_data['phone']}"

    await client_user.send_message(target_phone, message)
    save_processed(lead_data['id'])
    print(f"✅ Message sent to {target_phone}")

async def broadcast_notification(html_text, buttons=None, photo_path=None):
    """Sends notification to Owner and all Managers"""
    recipients = set()
    if OWNER_ID:
        recipients.add(int(OWNER_ID))
    recipients.update(MANAGERS)
    
    if not recipients:
        print("⚠️ No recipients for notification!")
        return

    print(f"📢 Broadcasting to {len(recipients)} recipients...")
    
    for chat_id in recipients:
        try:
            if photo_path and os.path.exists(photo_path):
                await client_bot.send_file(
                    chat_id, 
                    photo_path, 
                    caption=html_text, 
                    buttons=buttons,
                    parse_mode='html'
                )
            else:
                await client_bot.send_message(
                    chat_id, 
                    html_text, 
                    buttons=buttons, 
                    parse_mode='html'
                )
        except Exception as e:
            print(f"❌ Failed to send to {chat_id}: {e}")

def fetch_facebook_data():
    try:
        url = f"https://graph.facebook.com/v21.0/{FB_FORM_ID}/leads?access_token={FB_TOKEN}"
        return requests.get(url, timeout=15).json()
    except Exception as e:
        logging.error(f"Network error fetching FB data: {e}")
        return {"error": {"message": str(e)}}

async def check_facebook():
    global LAST_CHECK_TIME
    LAST_CHECK_TIME = datetime.datetime.now()
    
    processed_leads = get_processed()
    print(f"Checking Facebook... Processed count: {len(processed_leads)}")
    
    try:
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(None, fetch_facebook_data)
        
        if "error" in response:
            print(f"FB Error: {response['error']['message']}")
            return

        field_mapping = {
            "як_з_вами_зв'язатись?": "Як з вами зв'язатись?",
            "у_якій_ніші_працює_ваш_бізнес?": "У якій ніші працює ваш бізнес?",
            "що_вам_потрібно:_зйомка/монтаж/ведення/під_ключ?": "Що вам потрібно: зйомка/монтаж/ведення/під ключ?",
            "first_name": "Як вас звати?",
            "phone_number": "Номер телефону?"
        }

        for lead in response.get('data', []):
            l_id = lead['id']
            if l_id in processed_leads or l_id in pending_leads:
                continue

            # Parse data
            name = "Клієнт"
            phone = "не знайдено"
            formatted_answers = []
            for f in lead.get('field_data', []):
                f_name = f['name']
                f_values = ", ".join(f['values'])
                
                if 'name' in f_name.lower() and name == "Клієнт":
                    name = f_values
                if 'phone' in f_name.lower() and phone == "не знайдено":
                    phone = f_values
                
                # Use mapping or fallback to original field name
                display_name = field_mapping.get(f_name, f_name.replace("_", " ").capitalize())
                formatted_answers.append(f"<b>{display_name}</b> - {f_values}")
            
            # Prepare lead data
            lead_data = {
                'id': l_id,
                'name': name,
                'phone': phone,
                'raw': lead
            }
            
            # Use HTML for blockquote support in Telegram
            answers_text = "\n\n".join(formatted_answers)
            html_text = (
                f"<b>Отримали нового ліда 🧡</b>\n\n"
                f"<blockquote>{answers_text}</blockquote>\n\n"
                f"🆔 ID: <code>{l_id}</code>"
            )
            
            # Check Telegram availability
            tg_link, clean_phone = await check_telegram_availability(phone, name)
            buttons = []
            
            if tg_link:
                buttons.append([Button.url("🔵 Написати до Телеграм", tg_link)])
            else:
                buttons.append([Button.inline("🟣 Написати до Viber", data=f"viber_{clean_phone}")])

            # Broadcast to all managers
            await broadcast_notification(html_text, buttons, "Group 1178.png")
            
            print(f"Sent notification for {l_id}")
            save_processed(l_id)

    except Exception as e:
        print(f"FB Check Error: {e}")
        logging.error(f"FB Check Error: {e}")

async def main():
    # Re-verify connection
    if not client_user.is_connected():
        await client_user.connect()
    
    if not await client_user.is_user_authorized():
        print("❌ User client not authorized! Please run setup first.")
        return

    print("✅ User Client Started")
    print("✅ Bot Client Started (background)")
    
    # Send startup message to owner
    if OWNER_ID:
        try:
            await client_bot.send_message(int(OWNER_ID), "🤖 Бот запущено! Адмін-панель активна.\nЛогування помилок у 'bot_errors.log'")
        except:
            pass

    while True:
        try:
            await check_facebook()
        except Exception as e:
            print(f"⚠️ Critical Error in Main Loop: {e}")
            logging.error(f"Critical Error in Main Loop: {e}")
            
        await asyncio.sleep(10)

if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.create_task(main())
    client_bot.run_until_disconnected()
