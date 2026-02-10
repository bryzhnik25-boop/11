import requests
import os
from dotenv import load_dotenv
import json

load_dotenv()

ACCESS_TOKEN = os.getenv('FB_ACCESS_TOKEN')
FORM_ID = os.getenv('FB_FORM_ID')
PAGE_ID = os.getenv('FB_PAGE_ID')

print(f"Токен: {ACCESS_TOKEN[:15]}...")
print(f"ID Формы (из .env): {FORM_ID}")
print(f"ID Страницы (из .env): {PAGE_ID}")

def get_fb(endpoint, params=None):
    if params is None:
        params = {}
    params['access_token'] = ACCESS_TOKEN
    url = f"https://graph.facebook.com/v21.0/{endpoint}"
    print(f"\n--- Запрос: {endpoint} ---")
    try:
        r = requests.get(url, params=params)
        print(f"Статус: {r.status_code}")
        try:
            data = r.json()
            if 'error' in data:
                print(f"ОШИБКА FB: {data['error']['message']}")
            return data
        except:
            print(r.text)
    except Exception as e:
        print(f"Ошибка запроса: {e}")

# 1. Проверяем, чей это токен
me_data = get_fb("me", {"fields": "id,name"})
if me_data and 'id' in me_data:
    print(f"Подключено как: {me_data.get('name')} (ID: {me_data.get('id')})")
    current_id = me_data.get('id')
else:
    print("Не удалось получить данные 'me'. Токен невалиден.")
    exit()

# 2. Пробуем получить список форм (если это токен Страницы)
print(f"\n--- Получение лид-форм для {current_id} ---")
forms_data = get_fb(f"{current_id}/leadgen_forms", {"fields": "id,name,status,created_time", "limit": 100})

if forms_data and 'data' in forms_data:
    print(f"Найдено форм: {len(forms_data['data'])}")
    for form in forms_data['data']:
        print(f" - [{form['status']}] {form['name']} (ID: {form['id']})")
else:
    print("Формы не найдены или ошибка доступа (403 = нет прав leads_retrieval).")

# 3. Если это токен Пользователя, пробуем получить список Страниц
if 'accounts' not in me_data: # Простая проверка, вдруг это уже Страница
    print(f"\n--- Проверка связанных Страниц (если это User Token) ---")
    accounts_data = get_fb("me/accounts", {"fields": "id,name,access_token,tasks"})
    if accounts_data and 'data' in accounts_data:
        print(f"Найдено страниц: {len(accounts_data['data'])}")
        for page in accounts_data['data']:
            print(f" - {page['name']} (ID: {page['id']})")
            # Если нашли нужную страницу, можно попробовать использовать ее токен
            if str(page['id']) == PAGE_ID:
                print(f"   >>> НАЙДЕНА ЦЕЛЕВАЯ СТРАНИЦА! Пробуем ее токен...")
                page_token = page['access_token']
                # Пробуем получить формы с токеном этой страницы
                url = f"https://graph.facebook.com/v21.0/{page['id']}/leadgen_forms?access_token={page_token}"
                try:
                    pf_r = requests.get(url)
                    print(f"   Статус запроса форм с токеном страницы: {pf_r.status_code}")
                    if pf_r.status_code == 200:
                        pf_data = pf_r.json()
                        print(f"   Формы (через токен страницы): {len(pf_data.get('data', []))}")
                except Exception as e:
                    print(f"   Ошибка: {e}")
