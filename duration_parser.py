import re
from datetime import timedelta
from typing import Optional, Tuple

DURATION_TOKEN_RE = re.compile(r"(\d+)\s*([dhms])", re.IGNORECASE)


def parse_duration_and_reason(raw_input: Optional[str]) -> Tuple[Optional[timedelta], str]:
    """
    Парсит строку вида:
      '"1d 2h 30m 10s" причина' или '1d 2h причина' или 'причина без времени'
    Возвращает (timedelta_или_None, reason).
    Если длительность не задана — timedelta = None (означает навсегда для /ban).
    """
    if not raw_input:
        return None, "Причина не указана"

    text = raw_input.strip()
    if not text:
        return None, "Причина не указана"

    # Сначала проверяем строку в кавычках в начале: "1d 2h" причина
    quoted_match = re.match(r'^"([^"]+)"\s*(.*)$', text)
    if quoted_match:
        dur_part = quoted_match.group(1)
        reason_part = quoted_match.group(2).strip()
        td = _parse_tokens(dur_part)
        if td is not None:
            return td, reason_part if reason_part else "Причина не указана"
        return None, text

    # Иначе пробуем считать подряд идущие токены времени в начале: 1d 2h 30m 15s причина
    parts = text.split()
    days = hours = minutes = seconds = 0
    consumed = 0

    for token in parts:
        m = re.fullmatch(r"(\d+)([dhms])", token, re.IGNORECASE)
        if not m:
            break
        val = int(m.group(1))
        unit = m.group(2).lower()
        if unit == "d":
            days += val
        elif unit == "h":
            hours += val
        elif unit == "m":
            minutes += val
        elif unit == "s":
            seconds += val
        consumed += 1

    if consumed > 0:
        td = timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)
        reason = " ".join(parts[consumed:]).strip()
        return td, reason if reason else "Причина не указана"

    return None, text


def _parse_tokens(dur_text: str) -> Optional[timedelta]:
    matches = DURATION_TOKEN_RE.findall(dur_text)
    if not matches:
        return None
    days = hours = minutes = seconds = 0
    for val_str, unit in matches:
        val = int(val_str)
        u = unit.lower()
        if u == "d":
            days += val
        elif u == "h":
            hours += val
        elif u == "m":
            minutes += val
        elif u == "s":
            seconds += val
    return timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)


def format_timedelta(td: Optional[timedelta]) -> str:
    if td is None:
        return "навсегда"
    total_seconds = int(td.total_seconds())
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    out = []
    if days:
        out.append(f"{days}д")
    if hours:
        out.append(f"{hours}ч")
    if minutes:
        out.append(f"{minutes}м")
    if seconds or not out:
        out.append(f"{seconds}с")
    return " ".join(out)
