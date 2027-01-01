import os
import re
import html
import requests
from typing import Optional, Set, List, Dict, Any, Tuple, Union

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

SHORT_POSITIONS = {
    "Defenseman": "D", "defense": "D", "d": "D",
    "Center": "C", "c": "C",
    "Left Wing": "LW", "left wing": "LW", "lw": "LW",
    "Right Wing": "RW", "right wing": "RW", "rw": "RW",
    "Forward": "F", "forward": "F", "f": "F",
    "Goalie": "G", "goalie": "G", "g": "G"
}

TEAMS_CLEAN = {
    "anaheim": "Anaheim Ducks", "ducks": "Anaheim Ducks",
    "boston": "Boston Bruins", "bruins": "Boston Bruins",
    "buffalo": "Buffalo Sabres", "sabres": "Buffalo Sabres",
    "calgary": "Calgary Flames", "flames": "Calgary Flames",
    "carolina": "Carolina Hurricanes", "hurricanes": "Carolina Hurricanes",
    "chicago": "Chicago Blackhawks", "blackhawks": "Chicago Blackhawks",
    "colorado": "Colorado Avalanche", "avalanche": "Colorado Avalanche",
    "columbus": "Columbus Blue Jackets", "blue jackets": "Columbus Blue Jackets",
    "dallas": "Dallas Stars", "stars": "Dallas Stars",
    "detroit": "Detroit Red Wings", "red wings": "Detroit Red Wings",
    "edmonton": "Edmonton Oilers", "oilers": "Edmonton Oilers",
    "florida": "Florida Panthers", "panthers": "Florida Panthers",
    "los angeles": "Los Angeles Kings", "kings": "Los Angeles Kings",
    "minnesota": "Minnesota Wild", "wild": "Minnesota Wild",
    "montreal": "Montreal Canadiens", "canadiens": "Montreal Canadiens",
    "nashville": "Nashville Predators", "predators": "Nashville Predators",
    "new jersey": "New Jersey Devils", "devils": "New Jersey Devils",
    "new york islanders": "New York Islanders", "islanders": "New York Islanders", "ny islanders": "New York Islanders",
    "new york rangers": "New York Rangers", "rangers": "New York Rangers", "ny rangers": "New York Rangers", "new york": "New York Rangers",
    "ottawa": "Ottawa Senators", "senators": "Ottawa Senators",
    "philadelphia": "Philadelphia Flyers", "flyers": "Philadelphia Flyers",
    "pittsburgh": "Pittsburgh Penguins", "penguins": "Pittsburgh Penguins",
    "san jose": "San Jose Sharks", "sharks": "San Jose Sharks",
    "seattle": "Seattle Kraken", "kraken": "Seattle Kraken",
    "st louis": "St. Louis Blues", "st. louis": "St. Louis Blues", "blues": "St. Louis Blues",
    "tampa bay": "Tampa Bay Lightning", "lightning": "Tampa Bay Lightning",
    "toronto": "Toronto Maple Leafs", "maple leafs": "Toronto Maple Leafs",
    "utah": "Utah Mammoth", "mammoth": "Utah Mammoth",
    "vancouver": "Vancouver Canucks", "canucks": "Vancouver Canucks",
    "vegas": "Vegas Golden Knights", "golden knights": "Vegas Golden Knights",
    "washington": "Washington Capitals", "capitals": "Washington Capitals",
    "winnipeg": "Winnipeg Jets", "jets": "Winnipeg Jets"
}

DAYS_MAP = {
    "sunday": "в воскресенье", "monday": "в понедельник", "tuesday": "во вторник",
    "wednesday": "в среду", "thursday": "в четверг", "friday": "в пятницу",
    "saturday": "в субботу", "today": "сегодня", "tonight": "сегодня ночью"
}

MONTHS_GENITIVE = {
    "january": "января", "february": "февраля", "march": "марта",
    "april": "апреля", "may": "мая", "june": "июня",
    "july": "июля", "august": "августа", "september": "сентября",
    "october": "октября", "november": "ноября", "december": "декабря"
}

INJURIES_MAP = {
    "upper-body": "травма верхней части тела", "upper body": "травма верхней части тела",
    "lower-body": "травма нижней части тела", "lower body": "травма нижней части тела",
    "undisclosed": "характер травмы не раскрывается", "illness": "болезнь",
    "fractured patella": "перелом надколенника", "patella": "коленная чашечка",
    "fractured skull": "перелом черепа", "skull fracture": "перелом черепа",
    "fractured throat": "перелом гортани", "throat": "травма горла",
    "concussion": "сотрясение мозга",
    "knee": "травма колена", "hip": "травма бедра", "groin": "травма паха", "shoulder": "травма плеча",
    "wrist": "травма запястья", "hand": "травма кисти", "calf": "травма икроножной мышцы",
    "leg": "травма ноги", "ankle": "травма голеностопа", "foot": "травма стопы",
    "back": "травма спины", "rib": "травма ребра", "collarbone": "травма ключицы", "thumb": "травма пальца",
    "personal": "личные причины",
    "maintenance": "плановый отдых"
}

NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8
}

CATEGORY_HEADERS = {
    "injury", "line change", "goalie start", "send down", "call up",
    "trade", "signing", "waiver move", "roster moves", "source:"
}

SHOW_INJURY_EVENTS = {
    "out", "gtd", "left_game", "injury_miss_period", "week_to_week",
    "ir_placed", "chance_return", "practice_skating", "practice_contact",
    "practice_after_leaving", "practice_morning_skate", "practice_returning",
    "practice_expected", "practice_day_to_day", "reevaluate",
    "will_play_probable", "will_play_possible", "missed_skate",
    "missed_practice", "day_to_day", "out_season", "out_indefinitely",
    "out_another_week", "out_month", "cleared_return", "no_travel_trip",
    "no_travel_game", "travel_unclear", "month_to_month",
    "lineup_return", "will_play_road_trip", "option_to_play"
}

SEEN_EVENTS: Set[str] = set()

# ==================== КАСКАД НЕЙРОСЕТЕЙ: ОТ САМЫХ УМНЫХ К САМЫМ ПРОСТЫМ ====================
AI_PROVIDERS: List[Dict[str, Any]] = []

raw_openai = os.getenv("OPENAI_API_KEY", "").strip()
raw_gemini = os.getenv("GEMINI_API_KEY", "").strip()
raw_groq = os.getenv("GROQ_API_KEY", "").strip()

if raw_openai and not raw_openai.startswith("sk-"):
    if (raw_openai.startswith("AIza") or raw_openai.startswith("AQ.")) and not raw_gemini:
        raw_gemini = raw_openai
    elif raw_openai.startswith("gsk_") and not raw_groq:
        raw_groq = raw_openai
    raw_openai = ""

groq_client = OpenAI(api_key=raw_groq, base_url="https://api.groq.com/openai/v1") if (OpenAI is not None and raw_groq) else None

if raw_gemini:
    AI_PROVIDERS.append({
        "name": "Gemini 4 Hydrogen",
        "type": "gemini_rest",
        "api_key": raw_gemini,
        "model": "gemini-4-hydrogen",
        "gen_config": {"maxOutputTokens": 2048, "thinkingConfig": {"thinkingLevel": "low"}},
        "timeout": 8
    })

if raw_gemini:
    AI_PROVIDERS.append({
        "name": "Gemini 3.8 Flash",
        "type": "gemini_rest",
        "api_key": raw_gemini,
        "model": "gemini-3.8-flash",
        "gen_config": {"temperature": 0.1, "maxOutputTokens": 1024},
        "timeout": 8
    })

if groq_client:
    AI_PROVIDERS.append({
        "name": "Groq (120B)",
        "type": "openai_compat",
        "client": groq_client,
        "model": "openai/gpt-oss-120b",
        "extra": {"temperature": 0.1, "max_tokens": 1024},
        "timeout": 12
    })

if groq_client:
    AI_PROVIDERS.append({
        "name": "Groq (Qwen 27B)",
        "type": "openai_compat",
        "client": groq_client,
        "model": "qwen/qwen3.8-27b",
        "extra": {"temperature": 0.1, "max_tokens": 1024},
        "timeout": 12
    })

if OpenAI is not None and raw_openai:
    AI_PROVIDERS.append({
        "name": "OpenAI (4o-mini)",
        "type": "openai_compat",
        "client": OpenAI(api_key=raw_openai),
        "model": "gpt-4o-mini",
        "extra": {"temperature": 0.1, "max_tokens": 300},
        "timeout": 12
    })

if raw_gemini:
    AI_PROVIDERS.append({
        "name": "Gemini 3.5 Flash-Lite",
        "type": "gemini_rest",
        "api_key": raw_gemini,
        "model": "gemini-3.5-flash-lite",
        "gen_config": {"temperature": 0.1, "maxOutputTokens": 1024},
        "timeout": 12
    })

if groq_client:
    AI_PROVIDERS.append({
        "name": "Groq (20B)",
        "type": "openai_compat",
        "client": groq_client,
        "model": "openai/gpt-oss-20b",
        "extra": {"temperature": 0.1, "max_tokens": 1024},
        "timeout": 12
    })

if not AI_PROVIDERS:
    print("[!] AI отключен: не найден ни один рабочий ключ (GEMINI_API_KEY / GROQ_API_KEY / OPENAI_API_KEY)")
else:
    active_names = " -> ".join(p["name"] for p in AI_PROVIDERS)
    print(f"[*] AI-модули подключены (от умных к простым: {active_names})")

AI_SYSTEM_PROMPT = """
Ты — строгий редактор русскоязычного Telegram-канала о хоккее и НХЛ.
Тебе дан краткий заголовок новости на английском (1 предложение). Твоя задача — точно перевести суть события и вернуть СТРОГО 2 строки:

Строка 1: Полное название команды игрока на английском (строго то, что передано в поле Команда игрока)
Строка 2: {Эмодзи} {Полное Имя и Фамилия НА АНГЛИЙСКОМ} ({Амплуа: D, C, LW, RW, G}) {травма в скобках на русском, если указана} {суть события на русском языке}

Примеры подходящего формата строки 2:
- ❌ останется в запасе [в день / в ближайшем матче]
- 🟢 возвращается в состав [в день / в ближайшем матче]
- ✅ сыграет [в день] / вероятно сыграет [в день] / возможно сыграет [в день] / активирован из списка травмированных
- ⭐️ проведёт свой дебютный матч в карьере в НХЛ [в день]
- 🥅 станет основным вратарем [в день] ИЛИ вероятно будет стартовым вратарем [в день]
- 🚫 внесен в список травмированных (IR) ИЛИ в долгосрочный список травмированных (LTIR)
- 🚑 получил повреждение [в день] и досрочно покинул площадку
- ⚠️ Berkly Catton (C) (перелом надколенника) перенёс операцию и пропустит 5+ месяцев
- ⏳ возобновил тренировки в форме для полноценных контактов [в день] / может вернуться после Рождества
- ⛔ не сыграет [в день / в ближайшем матче] / выбыл до конца сезона
- 🚀 вызван из [Клуб] (AHL)
- ⬇️ отправлен в [Клуб] (AHL)
- ℹ️ (личные причины / дисквалификация): лаконично опиши суть

СТРОГИЕ ЗАПРЕТЫ:
1. НИКОГДА не пиши заголовки вроде "Готовность:", "Состав:", "Запас:" перед именем игрока! Сразу: {Эмодзи} {Имя Фамилия} ({Амплуа})...
2. Имя и фамилию игрока пиши ВСЕГДА ПОЛНОСТЬЮ И ТОЛЬКО ЛАТИНИЦЕЙ (например: Berkly Catton, а НЕ Беркли Кэттон и НЕ просто Catton)!
3. Травму в скобках переводи на русский (например: (fractured patella) -> (перелом надколенника)). Никаких английских диагнозов!
4. НИКОГДА не додумывай IR или LTIR, если этих букв нет в английском заголовке!
5. НИКОГДА не пиши, против кого играет команда (никаких "против ...").
6. Команда в строке 1 ДОЛЖНА БЫТЬ строго командой самого игрока.
7. Верни SKIP только если текст полностью пустой или рекламный.
"""

def _call_single_provider(provider: Dict[str, Any], user_msg: str) -> str:
    timeout_sec = provider.get("timeout", 12)
    if provider["type"] == "gemini_rest":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{provider['model']}:generateContent?key={provider['api_key']}"
        payload = {
            "systemInstruction": {"parts": [{"text": AI_SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
            "generationConfig": provider["gen_config"]
        }
        resp = requests.post(url, json=payload, timeout=timeout_sec)
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:250]}")
        data = resp.json()
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text_parts = [p.get("text", "") for p in parts if not p.get("thought") and p.get("text")]
        return "".join(text_parts).strip()
    else:
        response = provider["client"].chat.completions.create(
            model=provider["model"],
            messages=[
                {"role": "system", "content": AI_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg}
            ],
            timeout=timeout_sec,
            **provider["extra"]
        )
        return (response.choices[0].message.content or "").strip()

def ai_format_or_filter(player: str, pos: str, team: str, clean_headline: str) -> Tuple[Optional[str], str]:
    if not AI_PROVIDERS:
        return None, ""

    user_msg = f"Игрок (имя писать латиницей точно так же!): {player} ({pos})\nКоманда игрока: {team}\nЗаголовок:\n{clean_headline}"

    for provider in AI_PROVIDERS:
        p_name = provider["name"]
        try:
            print(f"[AI -> {p_name}] Отправка новости ({player}): {clean_headline}")
            res = _call_single_provider(provider, user_msg)
            if not res:
                print(f"[AI -> {p_name}] Пустой ответ. Пробую следующую модель...")
                continue
            if res == "SKIP":
                print(f"[AI -> {p_name}] Модель вернула SKIP для {player}")
                return None, ""
            lines = [l.strip() for l in res.split("\n") if l.strip()]
            if len(lines) >= 2:
                team_line = html.escape(lines[0], quote=False)
                body_line = html.escape(lines[1], quote=False)
                return f"<b>{team_line}</b>\n{body_line}", p_name
            print(f"[AI -> {p_name}] Неверный формат ответа: {res}")
        except Exception as e:
            print(f"[AI -> {p_name} Error]: {e}. Пробую запасную нейросеть...")
            continue

    return None, ""

def format_years(years: int) -> str:
    if years == 1:
        return "1 год"
    elif 2 <= years <= 4:
        return f"{years} года"
    return f"{years} лет"

def clean_trade_assets(text: str) -> str:
    t = text.strip().rstrip(".,")
    t = re.sub(r"\bfuture considerations\b", "будущую компенсацию", t, flags=re.I)
    t = re.sub(r"(?:a\s+)?(\d{4})\s+(\d+)(?:st|nd|rd|th)[-\s]round\s+pick(?:\s*\([^\)]+\))?", r"драфт-пик \2-го раунда (\1)", t, flags=re.I)
    t = re.sub(r"(?:a\s+)?(\d+)(?:st|nd|rd|th)[-\s]round\s+pick(?:\s*\([^\)]+\))?", r"драфт-пик \1-го раунда", t, flags=re.I)
    t = re.sub(r"\((\d+)%\s+(?:retained\s+salary|salary\s+retained)\)", r"(с удержанием \1% зарплаты)", t, flags=re.I)
    t = re.sub(r"\((?:some\s+retained\s+salary|some\s+salary\s+retained)\)", r"(с удержанием части зарплаты)", t, flags=re.I)
    t = re.sub(r",?\s+and\s+", " и ", t, flags=re.I)
    return t

def get_day(text: str) -> str:
    for en, ru in DAYS_MAP.items():
        if re.search(rf"\b{en}\b", text, re.I):
            return ru
    return ""

def get_injury_type(text: str) -> str:
    lower = text.lower()
    for en in sorted(INJURIES_MAP.keys(), key=len, reverse=True):
        if en in lower:
            return INJURIES_MAP[en]
    return ""

def extract_farm_team(text: str, action: str = "from") -> str:
    if action == "from":
        m = re.search(r"from\s+(?:the\s+)?([A-Za-z0-9\s\.\/\-]+?)(?:\s*\((?:AHL|ECHL|OHL|WHL)\)|[\.\n$])", text, re.I)
    else:
        m = re.search(r"(?:to|at|report to|sent down to)\s+(?:the\s+)?([A-Za-z0-9\s\.\/\-]+?)(?:\s*\((?:AHL|ECHL|OHL|WHL)\)|[\.\n$])", text, re.I)
    if m:
        name = m.group(1).strip()
        # Очищаем служебные слова и фразы вроде "his conditioning loan with "
        name = re.sub(
            r"^(?:(?:his|her|a|the)\s+)?(?:conditioning\s+(?:loan|stint|assignment)|loan\s+(?:stint|on|to|with)|assignment\s+to|loan)\s*(?:with|at|in|from|to|on)?\s*(?:the\s+)?",
            "",
            name,
            flags=re.I
        ).strip()
        name = re.sub(r"^the\s+", "", name, flags=re.I).strip()
        if name:
            return name
    return "фарм-клуб"

def filter_unique_trades(posts_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    unique_trades = {}
    other_posts = []

    for item in posts_data:
        text_raw = item.get("text", "")
        text_low = text_raw.lower()
        if item.get("category") == "Trade" or "acquired" in text_low:
            clubs = []
            for k in sorted(TEAMS_CLEAN.keys(), key=len, reverse=True):
                if k in text_low and TEAMS_CLEAN[k] not in clubs:
                    clubs.append(TEAMS_CLEAN[k])
            if len(clubs) >= 2:
                trade_id = tuple(sorted(clubs[:2]))
                if trade_id not in unique_trades or len(text_raw) > len(unique_trades[trade_id]["text"]):
                    unique_trades[trade_id] = item
            else:
                other_posts.append(item)
        else:
            other_posts.append(item)

    return list(unique_trades.values()) + other_posts

def extract_only_bold_line(text: str) -> str:
    norm = text.replace("’", "'").replace("`", "'")
    
    span_match = re.search(r'<[^>]*class="[^"]*font-bold[^"]*"[^>]*>(.*?)</[^>]+>', norm, re.I | re.S)
    if span_match:
        return re.sub(r'<[^>]+>', '', span_match.group(1)).strip()
    
    lines = [line.strip() for line in norm.strip().split("\n") if line.strip()]
    
    headline = ""
    for line in lines:
        clean_line = line.strip().rstrip(".,")
        if clean_line.lower() in CATEGORY_HEADERS:
            continue
        headline = line
        break
        
    if not headline:
        headline = lines[0] if lines else norm.strip()
        
    sentence_match = re.split(r'(?<!\bvs)(?<!\bSt)(?<!\.[A-Z])\.\s+', headline, flags=re.I)
    if sentence_match and len(sentence_match[0].split()) >= 3:
        return sentence_match[0].strip().rstrip(".") + "."
        
    return headline

def _translate_period(raw_period: str) -> str:
    p = raw_period.strip()
    p = re.sub(r"\bmore\s+", "ещё ", p, flags=re.I)
    p = re.sub(r"-?to-?", "–", p, flags=re.I)
    p = re.sub(r"\s*-\s*", "–", p)
    p = re.sub(r"\bdays\b", "дней", p, flags=re.I)
    p = re.sub(r"\bday\b", "день", p, flags=re.I)
    p = re.sub(r"\bweeks\b", "недель", p, flags=re.I)
    p = re.sub(r"\bweek\b", "неделю", p, flags=re.I)
    p = re.sub(r"\bmonths\b", "месяцев", p, flags=re.I)
    p = re.sub(r"\bmonth\b", "месяц", p, flags=re.I)
    return p

def build_telegram_post(
    player: str, 
    pos_en: str, 
    team: str, 
    category: str, 
    text: str, 
    source: str = "",
    check_duplicates: bool = True,
    return_meta: bool = False
) -> Union[Optional[str], Tuple[Optional[str], str]]:
    def _ret(val: Optional[str], ai_name: str = ""):
        return (val, ai_name) if return_meta else val

    emoji: str = ""
    act: str = ""
    event_type: str = "unknown"

    if "|" in team:
        team = team.split("|")[-1]
    team = re.sub(r"\s+[A-Z]{2,4}$", "", team.strip(" |•-")).strip()

    pos = SHORT_POSITIONS.get(pos_en, "F")
    is_goalie = (pos == "G" or "goalie" in pos_en.lower() or category == "Goalie Start")
    
    clean = extract_only_bold_line(text)
    low = clean.lower()
    
    day = get_day(clean)
    day_str = f" {day}" if day else ""
    day_next_str = f" {day}" if day else " в ближайшем матче"

    # ==================== 1. СЛОЖНЫЕ СТАТУСЫ ВОССТАНОВЛЕНИЯ И ПОЕЗДОК ====================
    if ("travelling" in low or "traveling" in low) and ("unclear" in low or "uncertain" in low):
        event_type, emoji, act = "travel_unclear", "🤔", f"отправился с командой, но участие{day_str} под вопросом"

    elif any(s in low for s in ["skated", "skating"]) and "day-to-day" in low:
        event_type, emoji, act = "practice_day_to_day", "🟡", f"катался на льду{day_str}, статус day-to-day"

    elif any(s in low for s in ["skated", "skating"]) and any(c in low for c in ["getting close", "nearing a return", "near a return", "close to returning"]):
        event_type, emoji, act = "chance_return", "⏳", f"тренировался на льду{day_str} и близок к возвращению"

    elif "practice" in low and any(c in low for c in ["getting close", "nearing a return", "near a return", "close to returning"]):
        event_type, emoji, act = "practice_expected", "⏳", f"вероятно проведёт тренировку{day_str} и близок к возвращению"

    elif "reevaluated" in low or "re-evaluated" in low:
        event_type = "reevaluate"
        if "a few weeks" in low or "few weeks" in low:
            t_str = "через несколько недель"
        elif "couple of weeks" in low or "couple weeks" in low:
            t_str = "через пару недель"
        elif "a week" in low:
            t_str = "через неделю"
        else:
            m_re = re.search(r"in\s+(\d+[\-\d]*\s*(?:days?|weeks?|months?))", low)
            t_str = f"через {_translate_period(m_re.group(1))}" if m_re else "через некоторое время"
        surg_prefix = "операция не требуется, " if "not require surgery" in low or "no surgery" in low else ""
        emoji, act = "⏳", f"{surg_prefix}повторное обследование {t_str}"

    elif "road trip" in low and any(k in low for k in ["chance to travel", "could travel", "might travel", "possibility to travel"]):
        event_type, emoji, act = "chance_travel_trip", "✅", "может поехать в предстоящую выездную серию"

    elif any(k in low for k in [
        "chance to return", "could return", "hopeful to return", "hopes to return",
        "targeting a return", "aiming to return", "hopes to play", "nearing a return", "close to returning"
    ]):
        event_type = "chance_return"
        if "end of the week" in low:
            target = "к концу недели"
        elif "end of the month" in low:
            target = "к концу месяца"
        elif "after christmas" in low:
            target = "после Рождества"
        elif "before christmas" in low:
            target = "до Рождества"
        elif "next week" in low:
            target = "на следующей неделе"
        elif "this week" in low:
            target = "на этой неделе"
        elif "after the break" in low or "olympic break" in low or "all-star break" in low:
            target = "после перерыва"
        elif day:
            target = day
        else:
            target = "в ближайшее время"

        if any(s in low for s in ["resumed skating", "returned to skating", "back on the ice", "skating"]):
            emoji, act = "⏳", f"возобновил тренировки на льду и может вернуться {target}"
        else:
            emoji, act = "⏳", f"может вернуться в строй {target}"

    # ==================== 2. ТРАВМЫ ВО ВРЕМЯ МАТЧА И ДИСКВАЛИФИКАЦИИ ====================
    elif any(k in low for k in ["left", "leaves", "exited", "exits"]) and any(g in low for g in ["game", "ice", "match"]):
        event_type = "left_game"
        emoji, act = "🚑", f"получил повреждение{day_str} и досрочно покинул площадку"

    elif "suspended" in low:
        event_type = "suspended"
        m_susp = re.search(r"(\d+)\s+games?", low)
        if m_susp:
            g_num = int(m_susp.group(1))
            g_word = "матч" if g_num == 1 else ("матча" if 2 <= g_num <= 4 else "матчей")
            emoji, act = "⛔", f"дисквалифицирован на {g_num} {g_word}"
        elif "indefinitely" in low:
            emoji, act = "⛔", "отстранён на неопределённый срок"
        else:
            emoji, act = "⛔", f"отстранён от команды{day_str}"

    # ==================== 3. ДОПОЛНИТЕЛЬНЫЕ СТАТУСЫ ====================
    elif "another week" in low and ("sidelined" in low or "out" in low):
        event_type, emoji, act = "out_another_week", "⛔️", "не сыграет в течение еще одной недели"

    elif "month-to-month" in low:
        event_type, emoji, act = "month_to_month", "🚑", "выбыл на срок от нескольких недель до месяца"

    elif "week-to-week" in low:
        event_type, emoji, act = "week_to_week", "⚠️", "выбыл на несколько недель (статус week-to-week)"

    elif "cleared to return" in low:
        event_type, emoji, act = "cleared_return", "✅", "возвращается в основной состав"

    elif any(k in low for k in ["will not travel", "won't travel", "not expected to travel", "not travel", "not traveling"]):
        if "road trip" in low:
            event_type, emoji, act = "no_travel_trip", "⛔️", "не полетит с командой на предстоящую выездную серию"
        else:
            event_type, emoji, act = "no_travel_game", "⛔️", f"не поедет с командой на матч{day_str}"

    # ==================== 4. ПРОПУСК МАТЧА ====================
    elif any(k in low for k in [
        "remain out", "is out", "will be out", "expected to be out", "likely to be out",
        "slated to be out", "set to be out", "will not play", "won't play",
        "will not suit up", "won't suit up", "ruled out", "sidelined with", "out tonight",
        "remain sidelined", "remains sidelined", "will not be available", "won't be available",
        "is not available", "not available", "is unavailable",
        "not expected to join", "will not join", "won't join",
        "come out of the", "coming out of the"
    ]):
        event_type = "out"
        dt = " (day-to-day)" if "day-to-day" in low else ""
        emoji, act = "⛔", f"не сыграет{day_next_str}{dt}"

    # ==================== 5. ЗВЕНЬЯ: ЗАПАС / ВОЗВРАЩЕНИЕ / СЫГРАЕТ ====================
    elif "scratch" in low or "press box" in low:
        event_type, emoji, act = "scratch", "❌", f"останется в запасе{day_next_str}"

    elif any(k in low for k in ["possibility to return", "possibility to play", "possible to return", "possible for", "might play", "could play"]):
        event_type, emoji, act = "will_play_possible", "✅", f"возможно сыграет{day_next_str}"

    elif "road trip" in low and any(k in low for k in ["likely back", "expected back", "could return", "return"]):
        event_type, emoji, act = "will_play_road_trip", "✅", "вероятно сыграет в следующей гостевой серии команды"

    elif "is an option" in low or "an option" in low:
        event_type, emoji, act = "option_to_play", "✅", f"возможно сыграет{day_next_str}"

    elif (
        any(k in low for k in [
            "draw back into", "draws back into", "return to the lineup", "re-enter the lineup",
            "draw into", "draws into", "draw in", "draws in", "back in",
            "will return", "will likely return", "likely return", "expected to return",
            "set to return", "slated to return", "projected to return",
            "likely to return", "returns vs", "returns on",
            "expected back", "likely back", "should be back"
        ])
        or re.search(r"\b(?:back\s+(?:in|on)|returns?\s+to|draws?\s+(?:back\s+)?into|re-enters?)\s+(?:the\s+|[\w\.\'\-]+\s+)*lineup\b", low)
    ):
        event_type = "lineup_return"
        if any(w in low for w in ["likely", "expected", "projected", "should be"]):
            emoji, act = "🟢", f"вероятно вернётся в состав{day_next_str}"
        else:
            emoji, act = "🟢", f"возвращается в состав{day_next_str}"

    elif any(k in low for k in [
        "expected to play", "likely to play", "will likely play", "slated to play", "set to play",
        "should play", "expected to be available", "likely to be available", "probable to play", "is probable"
    ]):
        event_type, emoji, act = "will_play_probable", "✅", f"вероятно сыграет{day_next_str}"

    elif (
        any(k in low for k in [
            "will play", "will be available", "available to play",
            "is available", "available vs", "available on", "available for",
            "cleared to play", "in the lineup"
        ])
        or re.search(r"\b(?:join|joins|enter|enters)\s+(?:the\s+|[\w\.\'\-]+\s+)*lineup\b", low)
    ):
        event_type, emoji, act = "will_play", "✅", f"сыграет{day_next_str}"

    # ==================== 6. СТАРТОВЫЕ ВРАТАРИ ====================
    elif is_goalie and category != "Injury" and (category == "Goalie Start" or any(k in low for k in ["start", "crease", "in net", "pipes", "warmup", "morning skate", "first goalie off", "led the"])):
        if any(x in low for x in [
            "starter's crease", "starter crease", "morning skate", "warmup", "first goalie off", "led the"
        ]):
            event_type, emoji, act = "goalie_probable", "🥅", f"вероятно будет стартовым вратарем{day_str}"
        elif any(x in low for x in [
            "start", "starting", "in net", "between the pipes", "return to the crease", 
            "returns to the crease", "in the crease", "gets the nod"
        ]):
            event_type, emoji, act = "goalie_starter", "🥅", f"станет основным вратарем{day_next_str}"
        elif category == "Goalie Start":
            event_type, emoji, act = "goalie_probable", "🥅", f"вероятно будет стартовым вратарем{day_str}"

    # ==================== 7. ВОЗВРАЩЕНИЕ ИЗ ТРАВМЫ / АКТИВАЦИЯ ИЗ IR ====================
    elif any(k in low for k in [
        "activated from ir", "activated off ir",
        "activated from ltir", "activated off ltir",
        "activated from injured reserve", "activated off injured reserve"
    ]):
        if any(k in low for k in ["assigned", "loaned", "reassigned", "sent down"]):
            event_type = "ir_activated_assigned"
            dest = extract_farm_team(clean, action="to")
            cond_str = " для набора формы" if "conditioning" in low else ""
            emoji, act = "✅", f"активирован из списка травмированных и отправлен в {dest} (AHL){cond_str}"
        elif "will play" in low or "play" in low:
            event_type = "ir_activated_play"
            emoji, act = "✅", f"активирован из списка травмированных и сыграет{day_next_str}"
        else:
            event_type = "ir_activated"
            emoji, act = "✅", f"активирован из списка травмированных{day_str}"

    # ==================== 8. СРОКИ ТРАВМЫ И ОПЕРАЦИИ ====================
    elif any(k in low for k in ["will miss", "expected to miss", "out for", "miss the remainder", "out indefinitely", "weeks away", "months away", "days away"]):
        low_num = low
        for w, num in NUM_WORDS.items():
            low_num = re.sub(rf"\b{w}\b(?=\s+(?:more\s+)?(?:days?|weeks?|months?))", str(num), low_num)

        m_month = re.search(r"rest of\s+(january|february|march|april|may|june|july|august|september|october|november|december)", low)
        m_period = re.search(r"(?:will miss|expected to miss|out for|remains|is)\s+(?:at least\s+)?(?:the next\s+)?(\d+(?:[\-\+\s]*to[\-\s]*\d+|\s*-\s*\d+|\+)?\s*(?:more\s+)?(?:days?|weeks?|months?))", low_num)
        m_away = re.search(r"(\d+(?:\s*-\s*\d+|\+)?\s*(?:days?|weeks?|months?))\s+away", low_num)

        if m_month:
            m_ru = MONTHS_GENITIVE.get(m_month.group(1), m_month.group(1))
            event_type = "out_month"
            emoji, act = "🚫", f"пропустит остаток {m_ru}"
        elif m_period or m_away:
            raw_p = m_period.group(1) if m_period else m_away.group(1)
            period = _translate_period(raw_p)
            event_type = "injury_miss_period"
            at_least = "как минимум " if "at least" in low else ("ещё " if m_away else "")
            if "surgery" in low:
                emoji, act = "⚠️", f"перенёс операцию и пропустит {at_least}{period}"
            else:
                emoji, act = "⚠️", f"пропустит {at_least}{period}"
        elif any(k in low for k in ["remainder", "rest of the season", "for the season"]):
            event_type = "out_season"
            emoji, act = "⛔", "перенёс операцию и выбыл до конца сезона" if "surgery" in low else "выбыл до конца сезона"
        elif "out indefinitely" in low:
            event_type, emoji, act = "out_indefinitely", "⚠️", "выбыл на неопределенный срок"

    # ==================== 9. СПИСОК ТРАВМИРОВАННЫХ (IR / LTIR) ====================
    elif re.search(r"\b(?:placed|places|moved|moves)\b.+?\bon\s+(?:long-term\s+)?(?:ir|ltir|injured reserve)\b", low) or any(k in low for k in ["on injured reserve", "to ltir"]):
        if "ltir" in low or "long-term" in low:
            event_type, emoji, act = "ir_placed", "🚫", f"внесен в долгосрочный список травмированных (LTIR){day_str}"
        else:
            event_type, emoji, act = "ir_placed", "🚫", f"внесен в список травмированных{day_str}"

    # ==================== 10. ДЕБЮТ В НХЛ / СЕЗОНЕ ====================
    elif "debut" in low:
        if "nhl debut" in low:
            event_type, emoji, act = "nhl_debut", "⭐️", f"проведёт свой дебютный матч в карьере в НХЛ{day_next_str}"
        elif "season debut" in low:
            event_type, emoji, act = "season_debut", "⭐️", f"проведёт свой первый матч в сезоне{day_next_str}"
        else:
            event_type, emoji, act = "club_debut", "⭐️", f"проведёт свой дебютный матч за клуб{day_next_str}"

    # ==================== 11. ВЫЗОВЫ И ССЫЛКИ В АХЛ (С ОЧИСТКОЙ CONDITIONING LOAN!) ====================
    elif "recalled" in low or "called up" in low:
        event_type = "recalled"
        farm = extract_farm_team(clean, action="from")
        cond_str = " после набора формы" if "conditioning" in low else ""
        emoji, act = "🚀", f"вызван из {farm} (AHL){cond_str}"

    elif any(k in low for k in ["assigned", "loaned", "reassigned", "sent down"]):
        event_type = "assigned"
        dest = extract_farm_team(clean, action="to")
        cond_str = " для набора формы" if "conditioning" in low else ""
        emoji, act = "⬇️", f"отправлен в {dest} (AHL){cond_str}"

    # ==================== 12. ДРАФТ ОТКАЗОВ (WAIVERS) ====================
    elif category == "Waiver Move" or any(k in low for k in ["waiver", "waivers"]):
        claim_match_direct = re.search(r"([a-z\s\.\-]+?)\s+(?:has\s+)?(?:claimed|acquired)\s+(.+?)\s+off\s+(?:of\s+)?waivers\s+from\s+(?:the\s+)?([a-z\s\.\-]+?)(?:\s+on\s+[a-z]+)?\.?$", clean, re.I)
        claim_match_inv = re.search(r"([a-z\s\.\-]+?)\s+(?:has\s+)?claimed\s+(.+?)\s+from\s+(?:the\s+)?([a-z\s\.\-]+?)\s+(?:off\s+(?:of\s+)?waivers|on\s+[a-z]+)\.?$", clean, re.I)

        if claim_match_direct or claim_match_inv:
            m = claim_match_direct if claim_match_direct else claim_match_inv
            who_claimed_raw, who_got, from_c_raw = m.groups()
            for k in sorted(TEAMS_CLEAN.keys(), key=len, reverse=True):
                if k in who_claimed_raw.lower():
                    team = TEAMS_CLEAN[k]
                    break
            for k in sorted(TEAMS_CLEAN.keys(), key=len, reverse=True):
                if k in from_c_raw.lower():
                    from_c_raw = TEAMS_CLEAN[k]
                    break
            event_type = f"waiver_claim:{from_c_raw.lower()}:{team.lower()}"
            emoji, act = "📋", f"забран с драфта отказов у «{from_c_raw.strip()}»{day_str}"
        elif "unconditional waivers" in low or "contract termination" in low:
            event_type = "waiver_unconditional"
            emoji, act = "❌", f"выставлен на драфт отказов для расторжения контракта{day_str}"
        elif "cleared waivers" in low:
            event_type = "cleared_assigned"
            dest = extract_farm_team(clean, action="to")
            emoji, act = "⬇️", f"прошёл драфт отказов и отправлен в {dest} (AHL)"
        elif "placed on waivers" in low or ("placing" in low and "waivers" in low):
            event_type = "waiver_placed"
            emoji, act = "⚠️", f"выставлен на драфт отказов (waivers){day_str}"

    # ==================== 13. ОБМЕНЫ (TRADES) ====================
    elif "acquired" in low and ("from" in low or "for" in low):
        event_type = "trade"
        t_match = re.search(r"([a-z\s\.\-]+?)\s+(?:has\s+)?acquired\s+(.+?)\s+from\s+(?:the\s+)?([a-z\s\.\-]+?)\s+for\s+(.+?)\.?$", clean, re.I)
        if t_match:
            acq_raw, got_raw, from_raw, for_raw = t_match.groups()
            acq_team = team
            from_team = "клуба соперника"
            for k in sorted(TEAMS_CLEAN.keys(), key=len, reverse=True):
                if k in acq_raw.lower():
                    acq_team = TEAMS_CLEAN[k]
                    break
            for k in sorted(TEAMS_CLEAN.keys(), key=len, reverse=True):
                if k in from_raw.lower():
                    from_team = TEAMS_CLEAN[k]
                    break

            got_clean = clean_trade_assets(got_raw)
            for_clean = clean_trade_assets(for_raw)

            if player.lower() in got_raw.lower():
                team = acq_team
                emoji, act = "🔄", f"выменян у {from_team} в обмен на {for_clean}"
            else:
                team = from_team
                emoji, act = "🔄", f"обменян в {acq_team} на {got_clean}"

    # ==================== 14. ПОДПИСАНИЯ КОНТРАКТОВ ====================
    elif any(k in low for k in ["contract", "deal", "extension", "signed"]) and "claim" not in low:
        event_type = "signing"
        with_match = re.search(r"with\s+(?:the\s+)?([a-z\s\.\-]+)", low)
        if with_match:
            with_raw = with_match.group(1)
            for k in sorted(TEAMS_CLEAN.keys(), key=len, reverse=True):
                if k in with_raw:
                    team = TEAMS_CLEAN[k]
                    break

        y_match = re.search(r"(\d+|one|two|three|four|five|six|seven|eight)-year", low)
        years_str = ""
        if y_match:
            val = y_match.group(1)
            years_num = int(val) if val.isdigit() else NUM_WORDS.get(val, 1)
            years_str = f" на {format_years(years_num)}"

        money_str = ""
        aav_total_match = re.search(r"(\$[\d,\.]+(?:M|K)?\s*AAV)\s*\(([\$\d,\.]+(?:M|K)?\s*total)\)", clean, re.I)
        aav_match = re.search(r"(\$[\d,\.]+(?:M|K)?\s*AAV)", clean, re.I)
        std_money_match = re.search(r"(\$[\d,]+(?:\.\d+)?(?:M|K)?)", clean)

        if aav_total_match:
            money_str = f" ({aav_total_match.group(1)} / {aav_total_match.group(2)})"
        elif aav_match:
            money_str = f" ({aav_match.group(1)})"
        elif std_money_match:
            money_str = f" ({std_money_match.group(1)})"

        emoji, act = "✍️", f"подписал контракт{years_str}{money_str}".strip()

    # ==================== 15. РЕШЕНИЕ ПЕРЕД МАТЧЕМ (GTD) ====================
    elif any(k in low for k in ["game-time decision", "game time decision", "questionable", "doubtful", "up in the air"]):
        event_type = "gtd"
        match_str = f" перед матчем{day_str}" if day else " перед игрой"
        emoji, act = "🤔", f"Решение по участию будет принято{match_str}"

    # ==================== 16. DAY-TO-DAY ====================
    elif "day-to-day" in low:
        event_type, emoji, act = "day_to_day", "🚫", "статус day-to-day"

    # ==================== 17. ТРЕНИРОВКИ, ФОРМА И РАСКАТКИ ====================
    elif "non-contact jersey" in low:
        event_type, emoji, act = "practice_noncontact", "🟡", f"тренировался в бесконтактном свитере{day_str}"
    elif "full contact jersey" in low or "contact jersey" in low:
        event_type, emoji, act = "practice_contact", "⏳", f"возобновил тренировки в форме для полноценных контактов{day_str}"
    elif "full participant" in low or "regular jersey" in low:
        event_type, emoji, act = "practice_full", "🟢", f"тренировался в общей группе без ограничений{day_str}"
    elif any(k in low for k in ["returned to", "back at", "participated in", "skated at"]) and "morning skate" in low and "missed" not in low and "did not" not in low:
        event_type, emoji, act = "practice_morning_skate", "✅", f"вернулся на утреннюю тренировку{day_str}"
    elif "practicing" in low and "after leaving" in low:
        event_type, emoji, act = "practice_after_leaving", "✅", f"тренируется{day_str} после выхода из предыдущей игры"
    elif any(k in low for k in ["is practicing", "returned to practice", "returns to practice", "back at practice"]) or (any(k in low for k in ["returned to", "returns to", "back at"]) and "practice" in low and "missed" not in low and "did not" not in low and "not on" not in low):
        event_type, emoji, act = "practice_returning", "🟢", f"вернулся к тренировкам{day_str}"
    elif any(k in low for k in ["resumed skating", "returned to skating", "back on the ice", "skating on", "skated on"]):
        event_type, emoji, act = "practice_skating", "🟡", f"возобновил тренировки на льду{day_str}"
    elif "not on the ice" in low and "morning skate" in low:
        event_type, emoji, act = "missed_skate", "⛔", f"не принимает участия в утренней раскатке{day_str}"
    elif ("missed" in low or "did not participate" in low or "didn't skate" in low or "did not skate" in low) and "morning skate" in low:
        event_type, emoji, act = "missed_skate", "➖", f"пропустил утреннюю раскатку{day_str}"
    elif ("missed" in low or "did not practice" in low or "didn't practice" in low or "absent from practice" in low or "not on the ice" in low) and "practice" in low:
        event_type, emoji, act = "missed_practice", "➖", f"пропустил тренировку{day_str}"

    # ==================== 18. ВЫЕЗДЫ С КОМАНДОЙ ====================
    elif "will travel" in low and "road trip" in low:
        event_type, emoji, act = "travel_trip", "✈️", "отправится с командой на предстоящую выездную серию"

    # ==================== 19. ЕСЛИ ШАБЛОН НЕ ПОДОШЁЛ -> КАСКАД НЕЙРОСЕТЕЙ ====================
    if not emoji or not act or event_type == "unknown":
        ai_post, ai_name = ai_format_or_filter(player, pos, team, clean)
        if ai_post:
            return _ret(ai_post, ai_name=ai_name)
        return _ret(None, ai_name="")

    # ==================== ПРОВЕРКА НА ДУБЛИ ====================
    if check_duplicates:
        if event_type == "trade" and "acq_team" in locals() and "from_team" in locals():
            clubs = sorted([acq_team.lower(), from_team.lower()])
            dedup_key = f"trade:{clubs[0]}:{clubs[1]}"
        else:
            dedup_key = f"{player.strip().lower()}:{event_type}"

        if dedup_key in SEEN_EVENTS:
            return _ret(None, ai_name="DUPLICATE")
        SEEN_EVENTS.add(dedup_key)

    inj = get_injury_type(clean)
    inj_str = f" ({inj})" if inj and event_type in SHOW_INJURY_EVENTS else ""
    prefix = f"{player} ({pos}){inj_str}"

    safe_team = html.escape(team, quote=False)
    safe_prefix = html.escape(prefix, quote=False)
    safe_act = html.escape(act, quote=False)

    return _ret(f"<b>{safe_team}</b>\n{emoji} {safe_prefix} {safe_act}", ai_name="")

# ==================== АВТОТЕСТ НЕЙРОСЕТЕЙ ====================
if __name__ == "__main__":
    print("\n=== ТЕСТ ПОДКЛЮЧЁННЫХ НЕЙРОСЕТЕЙ ===")
    test_player = "Berkly Catton"
    test_pos = "C"
    test_team = "Seattle Kraken"
    test_headline = "Catton (fractured patella) will be out for the next 5+ months as he recovers from a successful surgery."
    user_msg = f"Игрок (имя писать латиницей точно так же!): {test_player} ({test_pos})\nКоманда игрока: {test_team}\nЗаголовок:\n{test_headline}"

    results_log = []
    for p in AI_PROVIDERS:
        p_name = p["name"]
        try:
            out = _call_single_provider(p, user_msg)
            print(f"[✓] {p_name} РАБОТАЕТ:\n{out}\n")
            results_log.append(f"✅ <b>{p_name}</b>:\n{html.escape(out, quote=False)}")
        except Exception as e:
            print(f"[✗] {p_name} ОШИБКА: {e}\n")
            results_log.append(f"❌ <b>{p_name}</b>: <code>{html.escape(str(e), quote=False)}</code>")

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    admin_id = os.getenv("TELEGRAM_ADMIN_ID")
    if bot_token and admin_id:
        msg = "🧪 <b>Тест подключённых нейросетей:</b>\n\n" + ("\n\n".join(results_log) if results_log else "⚠️ Нет подключённых ключей AI!")
        requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": admin_id, "text": msg, "parse_mode": "HTML"},
            timeout=15
        )
