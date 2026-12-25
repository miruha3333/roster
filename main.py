import os
import time
import html
import requests
from datetime import datetime
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID
from database import (
    init_db,
    generate_hash,
    is_already_published,
    is_post_already_published,
    mark_as_published,
    is_skip_alerted,
    mark_skip_alerted,
)
from templates import build_telegram_post, filter_unique_trades
from scraper import fetch_player_news

TELEGRAM_ADMIN_ID = os.getenv("TELEGRAM_ADMIN_ID", "")

def send_telegram_message(text: str, chat_id: str = TELEGRAM_CHANNEL_ID, retries: int = 3) -> bool:
    """Отправляет сообщение в указанный чат Telegram с 3 попытками при сбое сети"""
    if not text or not TELEGRAM_BOT_TOKEN or not chat_id:
        return False
        
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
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

def is_too_old(source_date_str: str, max_days: int = 2) -> bool:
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

    skipped_notifications = []

    for item in reversed(news_list):
        real_source_date = item.get("source", "")

        # Пропускаем новости старше 2 дней (если дата с сайта определена)
        if real_source_date and is_too_old(real_source_date, max_days=2):
            continue

        # ВАЖНО: Никогда не подставляем today_str в хеш!
        # Иначе в 00:00 UTC (02:00 по Киеву) хеш меняется и старые посты выходят заново.
        if item.get("category") == "Goalie Start" and real_source_date:
            n_hash = generate_hash(item["player"], "Goalie Start", real_source_date)
        elif real_source_date:
            n_hash = generate_hash(item["player"], item["category"], item["text"], real_source_date)
        else:
            n_hash = generate_hash(item["player"], item["category"], item["text"])

        if is_already_published(n_hash):
            continue

        post_text, ai_name = build_telegram_post(
            player=item["player"],
            pos_en=item["position"],
            team=item["team"],
            category=item["category"],
            text=item["text"],
            source=real_source_date,
            return_meta=True
        )

        if not post_text:
            if ai_name == "DUPLICATE":
                print(f"[-] Пропущен дубль внутри ленты: {item['player']} ({item['category']})")
                mark_as_published(n_hash, item["player"], item["category"], "")
                continue

            print(f"[-] Пропущено (не подошло под формат): {item['player']} ({item['category']})")
            if not is_skip_alerted(n_hash):
                p_safe = html.escape(item["player"], quote=False)
                c_safe = html.escape(item["category"], quote=False)
                t_safe = html.escape(item["text"], quote=False)
                skipped_notifications.append((n_hash, f"• <b>{p_safe}</b> ({c_safe}):\n<code>{t_safe}</code>"))
            continue

        dup_hours = 18 if item.get("category") in ["Goalie Start", "Line Change"] else 168

        if is_post_already_published(post_text, hours_window=dup_hours):
            print(f"[-] Пропущен дубль (за {dup_hours} ч., дата на сайте '{real_source_date or 'нет'}'): {item['player']} | {item['text']}")
            mark_as_published(n_hash, item["player"], item["category"], post_text)
            continue

        tag = f" [AI: {ai_name}]" if ai_name else ""
        print(f"[+] Публикация новости{tag}: {item['player']} ({item['category']})")
        success = send_telegram_message(post_text, chat_id=TELEGRAM_CHANNEL_ID)

        if success:
            mark_as_published(n_hash, item["player"], item["category"], post_text)
            print(f"[✓] Опубликовано в Telegram{tag}: {item['player']}")

            if ai_name and TELEGRAM_ADMIN_ID:
                p_safe = html.escape(item["player"], quote=False)
                pos_safe = html.escape(item["position"], quote=False)
                team_safe = html.escape(item["team"], quote=False)
                cat_safe = html.escape(item["category"], quote=False)
                raw_safe = html.escape(item["text"], quote=False)
                ai_notice = (
                    f"🤖 <b>Переведено нейросетью ({ai_name}) — нужен шаблон:</b>\n\n"
                    f"<b>Данные:</b> {p_safe} ({pos_safe}) | {team_safe} | {cat_safe}\n"
                    f"<b>Оригинал:</b>\n<code>{raw_safe}</code>\n\n"
                    f"<b>Вышло в канал:</b>\n{post_text}"
                )
                send_telegram_message(ai_notice, chat_id=TELEGRAM_ADMIN_ID)

            time.sleep(2)
        else:
            print(f"[!] Не удалось опубликовать в Telegram: {item['player']}")

    if skipped_notifications and TELEGRAM_ADMIN_ID:
        report_lines = [msg for _, msg in skipped_notifications]
        report_text = "⚠️ <b>Пропущены новости (не справились ни шаблон, ни AI):</b>\n\n" + "\n\n".join(report_lines)
        if send_telegram_message(report_text, chat_id=TELEGRAM_ADMIN_ID):
            for s_hash, _ in skipped_notifications:
                mark_skip_alerted(s_hash)
            print(f"[i] Отправлен отчёт админу о {len(skipped_notifications)} пропущенных новостях.")

if __name__ == "__main__":
    main()
