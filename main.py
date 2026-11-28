import time
import requests
from datetime import datetime
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID
from database import (
    init_db,
    generate_hash,
    is_already_published,
    is_post_already_published,
    mark_as_published,
)
from templates import build_telegram_post, filter_unique_trades
from scraper import fetch_player_news

def send_telegram_message(text: str, retries: int = 3) -> bool:
    """Отправляет готовый пост в Telegram с 3 попытками при сбое сети"""
    if not text:
        return False

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHANNEL_ID:
        print("[!] Не задан TELEGRAM_BOT_TOKEN или TELEGRAM_CHANNEL_ID!")
        return False
        
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    
    for attempt in range(1, retries + 1):
        try:
            resp = requests.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                return True
            print(f"[!] Telegram вернул статус {resp.status_code}: {resp.text}")
        except Exception as e:
            print(f"[!] Попытка {attempt}/{retries}: сбой связи с Telegram ({e})")
            time.sleep(2)
            
    return False

def is_too_old(source_date_str: str, max_days: int = 3) -> bool:
    """Проверяет, не является ли новость устаревшей (старше 3 дней)."""
    if not source_date_str:
        return False
    try:
        post_dt = datetime.strptime(source_date_str, "%b %d, %Y")
        return (datetime.utcnow() - post_dt).days > max_days
    except Exception:
        return False

def main():
    print("[*] Инициализация базы данных...")
    init_db()

    print("[*] Сканирование DailyFaceoff...")
    raw_news = fetch_player_news()
    
    news_list = filter_unique_trades(raw_news)
    print(f"[*] Найдено новостей на странице: {len(news_list)}")

    today_str = datetime.utcnow().strftime("%b %d, %Y")

    for item in reversed(news_list):
        source_date = item.get("source") or today_str

        # Пропускаем старые новости (старше 3 дней)
        if item.get("source") and is_too_old(item["source"], max_days=3):
            continue

        # Уникальный хеш с привязкой к дате публикации на сайте
        if item.get("category") == "Goalie Start":
            n_hash = generate_hash(item["player"], "Goalie Start", source_date)
        else:
            n_hash = generate_hash(item["player"], item["category"], item["text"], source_date)

        if is_already_published(n_hash):
            continue

        post_text = build_telegram_post(
            player=item["player"],
            pos_en=item["position"],
            team=item["team"],
            category=item["category"],
            text=item["text"],
            source=source_date
        )

        if not post_text:
            print(f"[-] Пропущено (не подошло под формат): {item['player']} ({item['category']})")
            continue

        # Вторая проверка: если точно такой же текст поста уже выходил в последние 7 дней — пропускаем
        if is_post_already_published(post_text, days_window=7):
            print(f"[-] Пропущен дубль (уже выходил за последние 7 дней): {item['player']}")
            mark_as_published(n_hash, item["player"], item["category"], post_text)
            continue

        print(f"[+] Публикация новости: {item['player']} ({item['category']})")
        success = send_telegram_message(post_text)

        if success:
            mark_as_published(n_hash, item["player"], item["category"], post_text)
            print(f"[✓] Опубликовано в Telegram: {item['player']}")
            time.sleep(2)
        else:
            print(f"[!] Не удалось опубликовать в Telegram: {item['player']}")

if __name__ == "__main__":
    main()
