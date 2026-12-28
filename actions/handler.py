"""Does what the user asked and fills in the form in contracts/response_form.md.

    form = handle("alarm_set", extract_entities("wake me up at nine am"))

Try it:  py -m actions.handler alarm_set time="nine am" date=friday
"""
import json
import logging
import sys
from datetime import date, datetime, timedelta

from actions import storage
from actions.normalize import AMBIGUOUS, parse_date, parse_time

DETAILS = ("event_name", "meal_type", "person", "relation", "place_name")


class Stop(Exception):
    """The action cannot be finished. Carries what the form should say."""

    def __init__(self, status, missing=(), results=()):
        self.status, self.missing, self.results = status, list(missing), list(results)


def handle(intent, entities, now=None, path=storage.DEFAULT_PATH, confirmed=False,
           choice=None):
    """entities: the list from extract_entities, or {type: [values]}.

    If the status is "needs_confirmation" and the user says yes, call this again
    with the same intent and entities and confirmed=True. If it is "multiple_matches",
    call it again with choice=the position of the right event in the form's results.
    """
    action = ACTIONS[intent]
    now = now or datetime.now()
    if isinstance(entities, list):
        grouped = {}
        for entity in entities:
            grouped.setdefault(entity["type"], []).append(entity["value"])
        entities = grouped
    # Keep one time and one list per request.
    entities = {kind: values[:1] if kind in ("time", "list_name") else list(values)
                for kind, values in entities.items()}
    form = {"intent": intent, "status": "success", "entities": entities,
            "missing": [], "results": []}
    try:
        time = _read_time(entities)
        data = storage.load(path)
        if intent == "lists_remove" and not confirmed:
            _check_whole_list(data, entities)
        extra = {} if choice is None else {"choice": choice}
        form["results"] = action(data, entities, time, now, **extra) or []
        if not intent.endswith("query"):
            storage.save(data, path)
    except Stop as stop:
        form.update(status=stop.status, missing=stop.missing, results=stop.results)
    except Exception:
        logging.exception("The action handler failed on %s", intent)
        form["status"] = "error"
    return form


# ------------------------------------------------- dates, times and searching

def _read_time(entities):
    """Write the time as 9:00 AM in the form. Returns it, AMBIGUOUS or None."""
    timeofday = entities.get("timeofday", [""])[0]
    if "time" not in entities and timeofday == "noon":
        entities["time"] = ["noon"]
    if "time" not in entities:
        return None
    time = parse_time(entities["time"][0], timeofday)
    if time not in (None, AMBIGUOUS):
        entities["time"] = [time]
    return time


def _read_date(entities, now):
    """Returns (first day, last day), or None if the user gave no date."""
    words = entities.get("date")
    if not words and entities.get("timeofday", [""])[0].startswith(("tonight", "this ")):
        words = ["today"]
    if not words:
        return None
    if len(set(words)) > 1:  # "friday" + "next week": do not guess which day
        raise Stop("missing_info", ["date"])
    span = parse_date(words[0], now.date())
    if span is None:
        raise Stop("missing_info", ["date"])
    return span


def _read_new_day(entities, now):
    """The day for a new alarm or event: one exact day that is not over."""
    span = _read_date(entities, now)
    if span is None:
        return None
    if span[0] != span[1] or span[0] < now.date():
        raise Stop("missing_info", ["date"])
    if "date" in entities:  # repeating is not supported, so do not promise it
        entities["date"] = [entities["date"][0].removeprefix("every ")]
    return span[0]


def _moment(entry):
    return datetime.strptime(f"{entry['date']} {entry['time']}", "%Y-%m-%d %I:%M %p")


def _entry(entities, day):
    entities.pop("general_frequency", None)  # repeating is not supported
    entry = {kind: " and ".join(entities[kind]) for kind in DETAILS if kind in entities}
    entry["date"] = day.isoformat()
    if "time" in entities:
        entry["time"] = entities["time"][0]
    return entry


def _words(text):
    """Lowercase words without 's or a plural s, so "meetings" finds "meeting"."""
    return {w.removesuffix("'s").removesuffix("s") for w in text.lower().split()}


def _order(entry):
    """For sorting: earliest first."""
    clock = parse_time(entry.get("time", ""))
    has_clock = clock not in (None, AMBIGUOUS)
    return entry["date"], _moment(entry).time().isoformat() if has_clock else ""


def _find(entries, entities, now):
    """Entries that match the user's date and details, earliest first.

    No date means from today on.
    """
    first, last = _read_date(entities, now) or (now.date(), date.max)
    wanted = set()
    for kind in DETAILS:
        for value in entities.get(kind, []):
            wanted |= _words(value)
    found = []
    for entry in entries:
        known = _words(" ".join(entry[kind] for kind in DETAILS if kind in entry))
        if wanted <= known and first <= date.fromisoformat(entry["date"]) <= last:
            found.append(entry)
    return sorted(found, key=_order)


def _describe(found, entities, now):
    """Turn stored entries into the form's results."""
    span = _read_date(entities, now)
    one_day = "date" in entities and span[0] == span[1]
    results = []
    for entry in found:
        day = date.fromisoformat(entry["date"])
        # "this week" would hide which day it is, so then we write "March 5".
        words = entities["date"][0] if one_day else f"{day:%B} {day.day}"
        results.append({**entry, "date": words})
    return results


# ------------------------------------------------- alarms

def alarm_set(data, entities, time, now):
    if time == AMBIGUOUS:
        raise Stop("ambiguous_time", ["time"])
    if time is None:
        raise Stop("missing_info", ["time"])
    day = _read_new_day(entities, now)
    entry = _entry(entities, day or now.date())
    if _moment(entry) <= now:  # that time has already passed
        if day is None:
            entities["date"] = ["tomorrow"]
            entry["date"] = (now.date() + timedelta(days=1)).isoformat()
        elif entities.get("date", ["today"])[0] == "today":
            raise Stop("missing_info", ["time"])
        else:  # "monday" said on a monday means next week
            entry["date"] = (day + timedelta(days=7)).isoformat()
    data["alarms"].append(entry)


def alarm_query(data, entities, time, now):
    active = [alarm for alarm in data["alarms"] if _moment(alarm) >= now]
    found = _find(active, entities, now)
    if not found:
        raise Stop("not_found")
    return _describe(found, entities, now)


# ------------------------------------------------- calendar

def calendar_set(data, entities, time, now):
    day = _read_new_day(entities, now)
    missing = []
    if "event_name" not in entities and "meal_type" not in entities:
        missing.append("event_name")
    if day is None:
        missing.append("date")
    if missing:
        raise Stop("missing_info", missing)
    if time == AMBIGUOUS:
        raise Stop("ambiguous_time", ["time"])
    data["events"].append(_entry(entities, day))


def calendar_query(data, entities, time, now):
    found = _find(data["events"], entities, now)
    if not found:
        raise Stop("not_found")
    return _describe(found, entities, now)


def calendar_remove(data, entities, time, now, choice=None):
    if not {"event_name", "meal_type", "date"} & set(entities):
        raise Stop("missing_info", ["event_name"])
    if time == AMBIGUOUS:
        raise Stop("ambiguous_time", ["time"])
    if "time" in entities and time is None:  # never remove something on a guess
        raise Stop("missing_info", ["time"])
    found = [event for event in _find(data["events"], entities, now)
             if time is None or event.get("time") == time]
    if not found:
        raise Stop("not_found")
    if len(found) > 1:
        results = _describe(found, entities, now)
        if choice is None:
            raise Stop("multiple_matches", results=results)
        found = [found[choice]]
        entities.clear()  # say exactly which event was removed
        entities.update({kind: [value] for kind, value in results[choice].items()})
    data["events"].remove(found[0])


# ------------------------------------------------- lists

def _list_name(entities):
    if "list_name" not in entities:
        raise Stop("missing_info", ["list_name"])
    return entities["list_name"][0].lower().replace("-", " ").removesuffix(" list")


def lists_createoradd(data, entities, time, now):
    items = data["lists"].setdefault(_list_name(entities), [])
    items += [item for item in entities.get("item_name", []) if item not in items]


def lists_query(data, entities, time, now):
    if "list_name" in entities:
        items = data["lists"].get(_list_name(entities), [])
        results = [{"item_name": item} for item in items]
    else:
        results = [{"list_name": name, "item_name": item}
                   for name, items in data["lists"].items() for item in items]
        if "item_name" not in entities:  # "what lists do i have"
            results = [{"list_name": name} for name in data["lists"]]
    if "item_name" in entities:  # "is milk on my list"
        asked = [_words(item) for item in entities["item_name"]]
        results = [row for row in results if _words(row["item_name"]) in asked]
    if not results:
        raise Stop("not_found")
    return results


def _check_whole_list(data, entities):
    """Ask before deleting a whole list: the model may just have missed the item."""
    if "item_name" not in entities and _list_name(entities) in data["lists"]:
        raise Stop("needs_confirmation")


def lists_remove(data, entities, time, now):
    name = _list_name(entities)
    if name not in data["lists"]:
        raise Stop("not_found")
    if "item_name" not in entities:
        del data["lists"][name]
        return
    items = data["lists"][name]
    removed = [item for item in entities["item_name"]
               if any(_words(item) == _words(old) for old in items)]
    if not removed:
        raise Stop("not_found")
    gone = [_words(item) for item in removed]
    data["lists"][name] = [old for old in items if _words(old) not in gone]
    entities["item_name"] = removed  # only report what was really removed


ACTIONS = {action.__name__: action for action in (
    alarm_set, alarm_query, calendar_set, calendar_query, calendar_remove,
    lists_createoradd, lists_query, lists_remove)}


if __name__ == "__main__":
    given = [dict(zip(("type", "value"), a.split("=", 1))) for a in sys.argv[2:]]
    print(json.dumps(handle(sys.argv[1], given), indent=2))
