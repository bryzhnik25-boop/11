import os
import time
import webbrowser
import pyautogui
import pyperclip

def send_viber_message(phone, message):
    """
    Автоматизация отправки сообщения через Viber Desktop.
    Использует URI схему для открытия чата и pyautogui для отправки.
    """
    try:
        # Убеждаемся, что номер в правильном формате (без + для URI, но с кодом страны)
        clean_phone = "".join(filter(str.isdigit, phone))
        
        print(f"Opening Viber chat for: {clean_phone}")
        viber_url = f"viber://chat?number={clean_phone}"
        webbrowser.open(viber_url)
        
        # Даем время Viber открыться и сфокусироваться
        # Можно увеличить время, если компьютер медленный
        time.sleep(4) 
        
        # Копируем сообщение в буфер обмена (безопаснее для кириллицы и эмодзи)
        pyperclip.copy(message)
        
        # Вставляем сообщение (Ctrl+V)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.5)
        
        # Нажимаем Enter для отправки
        pyautogui.press('enter')
        
        print("Viber automation completed.")
        return True
    except Exception as e:
        print(f"Viber automation error: {e}")
        return False

if __name__ == "__main__":
    # Тестовый запуск
    test_msg = "Вітаю! Це тестове повідомлення через Viber автоматизацію."
    send_viber_message("+380665066688", test_msg)
