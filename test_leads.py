import requests
import os
from dotenv import load_dotenv
import json

load_dotenv()

ACCESS_TOKEN = os.getenv('FB_ACCESS_TOKEN')
FORM_ID = os.getenv('FB_FORM_ID')

print(f"Токен: {ACCESS_TOKEN[:15]}...")
print(f"ID Формы: {FORM_ID}")

# Получаем лиды из формы
url = f"https://graph.facebook.com/v21.0/{FORM_ID}/leads"
params = {
    'access_token': ACCESS_TOKEN,
    'limit': 5  # Получаем последние 5 лидов для теста
}

print(f"\n--- Запрос лидов из формы {FORM_ID} ---")
try:
    response = requests.get(url, params=params)
    print(f"Статус: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        leads = data.get('data', [])
        print(f"\nНайдено лидов: {len(leads)}")
        
        if leads:
            print("\n=== ПРИМЕР ЛИДА ===")
            lead = leads[0]
            print(json.dumps(lead, indent=2, ensure_ascii=False))
            
            # Парсим данные
            print("\n=== РАСПАРСЕННЫЕ ДАННЫЕ ===")
            print(f"ID лида: {lead['id']}")
            print(f"Дата создания: {lead.get('created_time', 'N/A')}")
            
            for field in lead.get('field_data', []):
                print(f"{field['name']}: {', '.join(field['values'])}")
        else:
            print("\nЛидов пока нет в этой форме.")
    else:
        error_data = response.json()
        print(f"ОШИБКА: {error_data.get('error', {}).get('message', 'Unknown error')}")
        
except Exception as e:
    print(f"Ошибка: {e}")
