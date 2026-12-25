import re
import json
import requests
from datetime import datetime
from bs4 import BeautifulSoup
from typing import List, Dict

URL = "https://www.dailyfaceoff.com/hockey-player-news"

KNOWN_CATEGORIES = [
    "Goalie Start",
    "Line Change",
    "Waiver Move",
    "Send Down",
    "Call Up",
    "Injury",
    "Signing",
    "Trade",
]


def _clean_team_name(raw_team: str) -> str:
    """Убирает разделители и мобильную аббревиатуру в конце (например, 'Seattle Kraken SEA' -> 'Seattle Kraken')."""
    if "|" in raw_team:
        raw_team = raw_team.split("|")[-1]
    t = raw_team.strip(" |•-")
    t = re.sub(r"\s+[A-Z]{2,4}$", "", t).strip()
    return t


def _parse_iso_to_short(iso_str: str) -> str:
    """Преобразует ISO-дату '2026-12-22T18:30:00Z' в 'Dec 22, 2026'."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(iso_str))
    if not m:
        return ""
    try:
        dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return dt.strftime("%b %d, %Y").replace(" 0", " ")
    except Exception:
        return ""


def _extract_dates_from_next_data(soup) -> Dict[str, str]:
    """Достаёт реальные даты публикаций из скрытого JSON Next.js (<script id='__NEXT_DATA__'>)."""
    dates_map: Dict[str, str] = {}
    script = soup.find("script", id="__NEXT_DATA__")
    if not script or not script.string:
        return dates_map

    try:
        data = json.loads(script.string)
    except Exception:
        return dates_map

    def _walk(obj):
        if isinstance(obj, dict):
            # Ищем объекты новостей, где есть заголовок/игрок и дата
            date_val = obj.get("createdAt") or obj.get("publishedAt") or obj.get("updatedAt") or obj.get("date")
            title_val = obj.get("newsTitle") or obj.get("headline") or obj.get("title") or obj.get("action")
            player_val = obj.get("playerName") or (obj.get("player", {}).get("fullName") if isinstance(obj.get("player"), dict) else None)

            if date_val:
                short_dt = _parse_iso_to_short(date_val)
                if short_dt:
                    if isinstance(title_val, str) and len(title_val) > 10:
                        dates_map[title_val.strip().lower()] = short_dt
                    if isinstance(player_val, str) and len(player_val) > 3:
                        dates_map[f"player:{player_val.strip().lower()}"] = short_dt

            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(data)
    return dates_map


def _extract_header_info(article) -> tuple[str, str, str, object]:
    """Читает строго блок <div class="flex flex-row items-end gap-1">."""
    header_div = article.find(
        "div",
        class_=lambda c: c and all(x in c for x in ["flex", "flex-row", "items-end", "gap-1"]),
    )

    if header_div:
        raw_header = header_div.get_text(" ", strip=True)

        if "|" in raw_header:
            left_part, right_part = raw_header.split("|", 1)
            m_left = re.match(r"^(.+?)\s*\(([^)]+)\)", left_part.strip())
            if m_left:
                player = m_left.group(1).strip()
                position = m_left.group(2).strip()
                team = _clean_team_name(right_part)
                return player, position, team, header_div
        else:
            m = re.match(r"^(.+?)\s*\(([^)]+)\)(?:\s*\([^)]+\))?\s*(.+)$", raw_header)
            if m:
                player = m.group(1).strip()
                position = m.group(2).strip()
                team = _clean_team_name(m.group(3))
                return player, position, team, header_div

    return "", "", "", header_div


def _extract_category(article, header_div) -> str:
    """Ищет категорию новости по всему блоку <article>."""
    for el in article.find_all(["span", "div", "p", "a"]):
        if header_div and (el == header_div or el in header_div.descendants):
            continue
        txt = el.get_text(" ", strip=True)
        for cat in KNOWN_CATEGORIES:
            if txt.lower() == cat.lower():
                return cat
    return "News"


def _extract_source_date(article, next_dates: Dict[str, str], headline: str, player: str) -> str:
    """Извлекает дату из <time>, текста Source или JSON __NEXT_DATA__."""
    # 1. Тег <time datetime="...">
    time_tag = article.find("time")
    if time_tag and time_tag.get("datetime"):
        dt = _parse_iso_to_short(time_tag["datetime"])
        if dt:
            return dt

    # 2. Текст внутри карточки (напр. "Dec 22, 2026" или "December 22, 2026")
    full_txt = article.get_text(" ", strip=True)
    m = re.search(r"\b([A-Z][a-z]{2,8}\s+\d{1,2},\s+\d{4})\b", full_txt)
    if m:
        raw_d = m.group(1)
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(raw_d, fmt).strftime("%b %d, %Y").replace(" 0", " ")
            except ValueError:
                continue

    # 3. Из скрытого JSON Next.js
    if headline and headline.strip().lower() in next_dates:
        return next_dates[headline.strip().lower()]
    if player and f"player:{player.strip().lower()}" in next_dates:
        return next_dates[f"player:{player.strip().lower()}"]

    return ""


def _extract_bold_headline(article, content_div, header_div, player: str) -> str:
    """Читает строго <span class="font-bold"> внутри основного блока новости."""
    search_root = content_div if content_div else article

    for sp in search_root.find_all("span", class_=lambda c: c and "font-bold" in c):
        if header_div and (sp == header_div or sp in header_div.descendants):
            continue

        txt = sp.get_text(" ", strip=True)
        if not txt:
            continue
        if player and txt.lower() == player.lower():
            continue
        if any(txt.lower() == cat.lower() for cat in KNOWN_CATEGORIES):
            continue

        return txt

    return ""


def fetch_player_news() -> List[Dict[str, str]]:
    """Скачивает и парсит новости с DailyFaceoff."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    }

    try:
        response = requests.get(URL, headers=headers, timeout=15)
        print(f"[*] Статус ответа сайта: {response.status_code}")
        if response.status_code != 200:
            return []
    except Exception as e:
        print(f"[!] Ошибка запроса к сайту: {e}")
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    next_dates = _extract_dates_from_next_data(soup)
    articles = soup.find_all("article")
    print(f"[*] Найдено блоков <article> на странице: {len(articles)}")

    news_list: List[Dict[str, str]] = []

    for article in articles:
        player, position, team, header_div = _extract_header_info(article)
        if not player or not team:
            continue

        content_div = article.find(
            "div",
            class_=lambda c: c and all(x in c for x in ["flex", "w-full", "shrink", "flex-col", "justify-between", "gap-2"]),
        )

        headline = _extract_bold_headline(article, content_div, header_div, player)
        if not headline:
            continue

        category = _extract_category(article, header_div)
        source_date = _extract_source_date(article, next_dates, headline, player)

        news_list.append(
            {
                "player": player,
                "position": position,
                "team": team,
                "category": category,
                "text": headline,
                "source": source_date,
            }
        )

    print(f"[*] Успешно распознано новостей: {len(news_list)}")
    return news_list
