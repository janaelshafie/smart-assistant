"""Turn the user's words for times and dates into real ones."""
import calendar
import re
from datetime import date, timedelta

NUMBERS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
NUMBERS.update(thirty=30, forty=40, fifty=50)
ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
    "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth "
    "twentieth".split(), 1)}
ORDINALS["thirtieth"] = 30
WEEKDAYS = [name.lower() for name in calendar.day_name]  # monday is 0
MONTHS = [name.lower() for name in calendar.month_name]  # january is 1

AMBIGUOUS = "ambiguous"


def _number(words):
    """['seven'] -> 7, ['twenty', 'first'] -> 21, ['5th'] -> 5, otherwise None."""
    if len(words) == 1 and re.fullmatch(r"\d{1,2}(st|nd|rd|th)?", words[0]):
        return int(re.sub(r"\D", "", words[0]))
    values = [NUMBERS.get(w, ORDINALS.get(w)) for w in words]
    if len(values) == 1:
        return values[0]
    if len(values) == 2 and None not in values and values[0] >= 20 and 1 <= values[1] <= 9:
        return values[0] + values[1]
    return None


def parse_time(text, timeofday=""):
    """'nine am' -> '9:00 AM', 'nine' -> AMBIGUOUS, 'after lunch' -> None."""
    text = text.lower().replace(".", "").replace("o'clock", "")
    text = re.sub(r"\b([ap]) m\b", r"\1m", text)        # "p m"  -> "pm"
    text = re.sub(r"(\d)([ap]m)\b", r"\1 \2", text)     # "9am"  -> "9 am"
    words = re.sub(r"^at ", "", text.strip()).split()
    if words in (["noon"], ["twelve", "noon"]):
        return "12:00 PM"
    if words == ["midnight"]:
        return "12:00 AM"

    half = words.pop() if words and words[-1] in ("am", "pm") else None
    if len(words) == 1 and re.fullmatch(r"\d{1,2}:\d\d", words[0]):
        hour, minute = map(int, words[0].split(":"))
    else:
        hour = _number(words[:1])
        minute = _number(words[1:]) if words[1:] else 0
        if words[1:] and minute is not None and minute < 10:  # "two four" is not a time
            return None
    if hour is None or minute is None or hour > 23 or minute > 59:
        return None

    if hour == 0 or hour > 12:  # 24-hour clock, such as 19:00
        half = "am" if hour == 0 else "pm"
    elif half is None and hour != 12:  # "nine" + "tonight" is clear enough
        half = {"morning": "am", "afternoon": "pm", "evening": "pm",
                "tonight": "pm"}.get(timeofday.split()[-1] if timeofday else "")
    if half is None:
        return AMBIGUOUS
    return f"{hour % 12 or 12}:{minute:02d} {half.upper()}"


def parse_date(text, today):
    """Return (first day, last day), or None if we do not understand it.

    "friday" and "next friday" both mean the first friday coming up.
    """
    text = re.sub(r"'s\b", "", text.lower())
    text = re.sub(r" (morning|afternoon|evening|night)$", "", text)
    words = [w for w in text.split() if w not in ("the", "of", "on", "this", "every")]
    text = " ".join(words)

    days = {"today": 0, "tonight": 0, "tomorrow": 1, "yesterday": -1}
    if text in days:
        day = today + timedelta(days=days[text])
        return day, day

    monday = today - timedelta(days=today.weekday())
    if text in ("week", "next week"):
        first = monday + timedelta(days=7 * (text == "next week"))
        return first, first + timedelta(days=6)
    if text == "weekend":
        return monday + timedelta(days=5), monday + timedelta(days=6)
    if text in ("month", "next month"):
        first = today.replace(day=1)
        if text == "next month":
            first = (first + timedelta(days=31)).replace(day=1)
        return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])

    name = text.removeprefix("next ")
    name = name if name in WEEKDAYS else name.removesuffix("s")
    if name in WEEKDAYS:
        ahead = (WEEKDAYS.index(name) - today.weekday()) % 7
        if ahead == 0 and text.startswith("next "):
            ahead = 7
        day = today + timedelta(days=ahead)
        return day, day

    for i, word in enumerate(words):  # "march fifth" or "fifth of march"
        if word in MONTHS:
            number = _number(words[:i] + words[i + 1:])
            try:
                day = date(today.year, MONTHS.index(word), number)
                if day < today:
                    day = day.replace(year=today.year + 1)
                return day, day
            except (TypeError, ValueError):  # no day given, or february 30
                return None
    return None
